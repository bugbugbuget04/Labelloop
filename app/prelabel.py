from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.audit import write_audit_many
from app.deps import User, get_db, require_role
from app.labelers import Labeler, LabelerUnavailable, get_labeler

router = APIRouter()


class PrelabelResult(BaseModel):
    labeled: int
    failed: int
    remaining_pending: int
    labeler: str


def is_valid_result(result, labels: list[str]) -> bool:
    """Never trust a labeler: the label must be one of the project's, the
    confidence a number from 0 to 1. (Claude will sometimes break this in M5.)"""
    try:
        label, confidence = result
    except (TypeError, ValueError):
        return False
    return (
        isinstance(label, str) and label in labels
        and isinstance(confidence, (int, float)) and not isinstance(confidence, bool)
        and 0 <= confidence <= 1
    )


@router.post("/projects/{project_id}/prelabel", response_model=PrelabelResult)
def prelabel(
    project_id: int,
    limit: int = Query(default=500, ge=1, le=5000),
    user: User = Depends(require_role("admin")),
    labeler: Labeler = Depends(get_labeler),
    conn=Depends(get_db),
):
    if conn.execute("SELECT 1 FROM projects WHERE id = %s", (project_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail="project not found")
    labels = [r[0] for r in conn.execute(
        "SELECT label FROM project_labels WHERE project_id = %s ORDER BY label", (project_id,)
    )]
    if not labels:
        raise HTTPException(status_code=409, detail="the project has no labels")

    with conn.transaction():
        # FOR UPDATE SKIP LOCKED: lock the rows we take; a second prelabel run at the
        # same moment skips them instead of labeling them twice.
        items = conn.execute(
            "SELECT id, text FROM items"
            " WHERE project_id = %s AND status = 'pending'"
            " ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED",
            (project_id, limit),
        ).fetchall()

        accepted = []  # (item_id, label, confidence)
        human_only = []  # item ids the labeler could not label, even on a second try
        for item_id, text in items:
            try:
                result = labeler.label(text, labels)
                if not is_valid_result(result, labels):
                    result = labeler.label(text, labels)  # SPEC section 7: retry once
            except LabelerUnavailable as err:
                # The AI service itself is down (no key, network, rate limit). Nothing in
                # this run is saved (the transaction rolls back), so it is safe to retry later.
                raise HTTPException(status_code=503, detail=f"labeler unavailable: {err}") from None
            if is_valid_result(result, labels):
                accepted.append((item_id, result[0], float(result[1])))
            else:
                human_only.append(item_id)
        failed = len(human_only)

        if human_only:
            # Bad answer twice: skip the AI for this item. It goes into the review queue
            # with no AI label, and the reviewer labels it from scratch ("human-only").
            # This also stops a bad item from blocking the pending queue forever.
            conn.execute(
                "UPDATE items SET status = 'pre_labeled' WHERE id = ANY(%s)", (human_only,)
            )
            write_audit_many(conn, [
                ("item", i, "prelabel_failed", user.id, {"labeler": labeler.name})
                for i in human_only
            ])

        if accepted:
            # Three batches instead of three statements per item: each statement is a
            # network trip to the database.
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO annotations (item_id, project_id, source, label, confidence)"
                    " VALUES (%s, %s, 'ai', %s, %s)",
                    [(i, project_id, label, conf) for i, label, conf in accepted],
                )
            conn.execute(
                "UPDATE items SET status = 'pre_labeled' WHERE id = ANY(%s)",
                ([i for i, _, _ in accepted],),
            )
            write_audit_many(conn, [
                ("item", i, "prelabel", user.id,
                 {"label": label, "confidence": conf, "labeler": labeler.name})
                for i, label, conf in accepted
            ])

    remaining = conn.execute(
        "SELECT count(*) FROM items WHERE project_id = %s AND status = 'pending'", (project_id,)
    ).fetchone()[0]
    return PrelabelResult(
        labeled=len(accepted), failed=failed, remaining_pending=remaining, labeler=labeler.name
    )
