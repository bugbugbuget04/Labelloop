"""M3: how is the labelling going, and how often was the AI right?"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.deps import User, current_user, get_db

router = APIRouter()

STATUSES = ["pending", "pre_labeled", "in_review", "approved", "corrected", "rejected"]


class ConfusionCell(BaseModel):
    ai_label: str
    final_label: str
    count: int


class ReviewerCount(BaseModel):
    reviewer_id: int
    name: str
    reviewed: int


class Stats(BaseModel):
    total: int
    by_status: dict[str, int]
    reviewed: int
    agreement_pct: float | None   # approved / (approved + corrected); None until something is reviewed
    human_only: int               # reviewed items the AI could not label
    confusion: list[ConfusionCell]
    per_reviewer: list[ReviewerCount]


@router.get("/projects/{project_id}/stats", response_model=Stats)
def project_stats(project_id: int, user: User = Depends(current_user), conn=Depends(get_db)):
    if conn.execute("SELECT 1 FROM projects WHERE id = %s", (project_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail="project not found")

    by_status = dict.fromkeys(STATUSES, 0)
    for status, count in conn.execute(
        "SELECT status, count(*) FROM items WHERE project_id = %s GROUP BY status", (project_id,)
    ):
        by_status[status] = count

    # One row per (AI label, final label) pair among items a human decided on.
    # Rejected items have no final label, so they don't count as agree or disagree.
    confusion = [
        ConfusionCell(ai_label=r[0], final_label=r[1], count=r[2])
        for r in conn.execute(
            "SELECT a.label, r.final_label, count(*)"
            " FROM reviews r JOIN annotations a ON a.item_id = r.item_id AND a.source = 'ai'"
            " WHERE r.project_id = %s AND r.final_label IS NOT NULL"
            " GROUP BY a.label, r.final_label ORDER BY a.label, r.final_label",
            (project_id,),
        )
    ]
    agree = sum(c.count for c in confusion if c.ai_label == c.final_label)
    compared = sum(c.count for c in confusion)

    human_only = conn.execute(
        "SELECT count(*) FROM reviews r WHERE r.project_id = %s AND NOT EXISTS"
        " (SELECT 1 FROM annotations a WHERE a.item_id = r.item_id AND a.source = 'ai')",
        (project_id,),
    ).fetchone()[0]

    per_reviewer = [
        ReviewerCount(reviewer_id=r[0], name=r[1], reviewed=r[2])
        for r in conn.execute(
            "SELECT u.id, u.name, count(*) FROM reviews r JOIN users u ON u.id = r.reviewer_id"
            " WHERE r.project_id = %s GROUP BY u.id, u.name ORDER BY count(*) DESC, u.id",
            (project_id,),
        )
    ]

    reviewed = by_status["approved"] + by_status["corrected"] + by_status["rejected"]
    return Stats(
        total=sum(by_status.values()),
        by_status=by_status,
        reviewed=reviewed,
        agreement_pct=round(100 * agree / compared, 1) if compared else None,
        human_only=human_only,
        confusion=confusion,
        per_reviewer=per_reviewer,
    )
