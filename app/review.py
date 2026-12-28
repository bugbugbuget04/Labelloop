"""M2: the review queue, the review decision, and reading one item.

The hard part is `claim_next`: two reviewers clicking "next" at the same moment
must never get the same item (SPEC section 5).
"""
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app.audit import write_audit
from app.deps import User, current_user, get_db, require_member, require_role

router = APIRouter()

LOCK_MINUTES = 10  # an item claimed but not reviewed for this long goes back on the pile

# The SQL from SPEC section 5.
# FOR UPDATE   = put a hand on the row we picked ("mine").
# SKIP LOCKED  = if another reviewer's transaction already holds a row, don't wait
#                for it, take the next free one.
CLAIM_SQL = f"""
UPDATE items
SET status = 'in_review', locked_by = %(user)s, locked_at = now()
WHERE id = (
  SELECT id FROM items
  WHERE project_id = %(project)s
    AND (status = 'pre_labeled'
         OR (status = 'in_review' AND locked_at < now() - interval '{LOCK_MINUTES} minutes'))
  ORDER BY created_at, id
  LIMIT 1
  FOR UPDATE SKIP LOCKED
)
RETURNING id
"""


def claim_next(conn, project_id: int, user_id: int) -> int | None:
    """Give `user_id` the next item to review in `project_id`, or None if the queue is empty.

    If this reviewer already holds an item that hasn't expired (say they refreshed
    the page), they get that one back instead of locking a second one.
    Must run inside the caller's transaction (the audit row goes in the same one).
    """
    held = conn.execute(
        "SELECT id FROM items WHERE project_id = %s AND status = 'in_review'"
        f" AND locked_by = %s AND locked_at >= now() - interval '{LOCK_MINUTES} minutes'"
        " ORDER BY locked_at LIMIT 1",
        (project_id, user_id),
    ).fetchone()
    if held:
        return held[0]
    row = conn.execute(CLAIM_SQL, {"user": user_id, "project": project_id}).fetchone()
    if row is None:
        return None
    write_audit(conn, "item", row[0], "claim", user_id)
    return row[0]


class Annotation(BaseModel):
    source: str
    label: str
    confidence: float | None
    annotator_id: int | None


class ReviewOut(BaseModel):
    reviewer_id: int
    decision: str
    final_label: str | None
    note: str | None


class ItemOut(BaseModel):
    id: int
    project_id: int
    text: str
    status: str
    locked_by: int | None
    labels: list[str]                 # the project's allowed labels (for the Correct dropdown)
    ai_label: str | None              # None = the AI failed: human-only review
    ai_confidence: float | None
    annotations: list[Annotation]
    review: ReviewOut | None


def load_item(conn, item_id: int) -> ItemOut | None:
    row = conn.execute(
        "SELECT id, project_id, text, status, locked_by FROM items WHERE id = %s", (item_id,)
    ).fetchone()
    if row is None:
        return None
    labels = [r[0] for r in conn.execute(
        "SELECT label FROM project_labels WHERE project_id = %s ORDER BY label", (row[1],))]
    annotations = [
        Annotation(source=a[0], label=a[1], confidence=a[2], annotator_id=a[3])
        for a in conn.execute(
            "SELECT source, label, confidence, annotator_id FROM annotations"
            " WHERE item_id = %s ORDER BY id", (item_id,))
    ]
    ai = next((a for a in annotations if a.source == "ai"), None)
    review = conn.execute(
        "SELECT reviewer_id, decision, final_label, note FROM reviews WHERE item_id = %s",
        (item_id,),
    ).fetchone()
    return ItemOut(
        id=row[0], project_id=row[1], text=row[2], status=row[3], locked_by=row[4],
        labels=labels,
        ai_label=ai.label if ai else None,
        ai_confidence=ai.confidence if ai else None,
        annotations=annotations,
        review=ReviewOut(reviewer_id=review[0], decision=review[1],
                         final_label=review[2], note=review[3]) if review else None,
    )


@router.post("/projects/{project_id}/queue/next", response_model=ItemOut,
             responses={204: {"description": "nothing left to review"}})
def queue_next(
    project_id: int,
    user: User = Depends(require_role("reviewer", "admin")),
    conn=Depends(get_db),
):
    require_member(conn, project_id, user)  # 404 unless you belong to this project
    with conn.transaction():
        item_id = claim_next(conn, project_id, user.id)
    if item_id is None:
        return Response(status_code=204)
    return load_item(conn, item_id)


class ReviewIn(BaseModel):
    decision: Literal["approve", "correct", "reject"]
    final_label: str | None = None
    note: str | None = None


STATUS_AFTER = {"approve": "approved", "correct": "corrected", "reject": "rejected"}


@router.post("/items/{item_id}/review", response_model=ItemOut)
def review_item(
    item_id: int,
    body: ReviewIn,
    user: User = Depends(require_role("reviewer", "admin")),
    conn=Depends(get_db),
):
    final_label = body.final_label.strip().lower() if body.final_label else None
    with conn.transaction():
        # Lock the item row for the rest of this transaction, so two "submit"
        # clicks can't both pass the checks below.
        item = conn.execute(
            "SELECT project_id, status, locked_by,"
            f" locked_at < now() - interval '{LOCK_MINUTES} minutes' AS expired"
            " FROM items WHERE id = %s FOR UPDATE",
            (item_id,),
        ).fetchone()
        if item is None:
            raise HTTPException(status_code=404, detail="item not found")
        project_id, status, locked_by, expired = item
        require_member(conn, project_id, user)
        if status != "in_review" or locked_by != user.id:
            raise HTTPException(status_code=409, detail="you don't hold this item; claim it first")
        if expired:
            raise HTTPException(status_code=409, detail="your 10-minute lock ran out; claim it again")

        ai = conn.execute(
            "SELECT label FROM annotations WHERE item_id = %s AND source = 'ai'", (item_id,)
        ).fetchone()
        ai_label = ai[0] if ai else None

        if body.decision == "approve":
            if ai_label is None:
                raise HTTPException(status_code=422,
                                    detail="there is no AI label to approve; use correct")
            final_label = ai_label          # approving = "the AI's label is the final one"
        elif body.decision == "correct":
            if final_label is None:
                raise HTTPException(status_code=422, detail="correct needs a final_label")
            if final_label == ai_label:
                raise HTTPException(status_code=422,
                                    detail="that is the AI's label; use approve")
        else:  # reject: the item itself is unusable (spam, empty, wrong language...)
            final_label = None

        try:
            conn.execute(
                "INSERT INTO reviews (item_id, project_id, reviewer_id, decision, final_label, note)"
                " VALUES (%s, %s, %s, %s, %s, %s)",
                (item_id, project_id, user.id, body.decision, final_label, body.note),
            )
        except psycopg.errors.ForeignKeyViolation:
            # The database rule (project_id, final_label) -> project_labels caught it.
            raise HTTPException(status_code=422,
                                detail="final_label is not one of this project's labels") from None
        conn.execute(
            "UPDATE items SET status = %s, locked_by = NULL, locked_at = NULL WHERE id = %s",
            (STATUS_AFTER[body.decision], item_id),
        )
        write_audit(conn, "item", item_id, "review", user.id,
                    {"decision": body.decision, "final_label": final_label, "ai_label": ai_label})
    return load_item(conn, item_id)


@router.get("/items/{item_id}", response_model=ItemOut)
def get_item(item_id: int, user: User = Depends(current_user), conn=Depends(get_db)):
    item = load_item(conn, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item not found")
    try:
        require_member(conn, item.project_id, user)
    except HTTPException:  # someone else's item looks exactly like a missing one
        raise HTTPException(status_code=404, detail="item not found") from None
    return item
