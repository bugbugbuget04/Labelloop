import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator

from app.audit import write_audit
from app.deps import User, current_user, get_db, require_member, require_role

router = APIRouter()


class ProjectCreate(BaseModel):
    name: str
    labels: list[str] = Field(min_length=1)  # at least one label (the known gap, closed in the API)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("labels")
    @classmethod
    def clean_labels(cls, values: list[str]) -> list[str]:
        # Same rules as the database CHECKs (not blank, lowercase), but here we
        # fix what we can instead of rejecting: " Billing " becomes "billing".
        cleaned = [v.strip().lower() for v in values]
        if any(not v for v in cleaned):
            raise ValueError("labels must not be blank")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("labels must be unique")
        return cleaned


class ProjectOut(BaseModel):
    id: int
    name: str
    labels: list[str]


@router.post("/projects", status_code=201, response_model=ProjectOut)
def create_project(
    body: ProjectCreate,
    user: User = Depends(require_role("admin")),
    conn=Depends(get_db),
):
    try:
        # One real transaction (the connection is autocommit): the project, its
        # labels and the audit row are all saved, or none of them are.
        with conn.transaction():
            project_id = conn.execute(
                "INSERT INTO projects (name) VALUES (%s) RETURNING id", (body.name,)
            ).fetchone()[0]
            for label in body.labels:
                conn.execute(
                    "INSERT INTO project_labels (project_id, label) VALUES (%s, %s)",
                    (project_id, label),
                )
            # whoever creates a project belongs to it (and can add others below)
            conn.execute(
                "INSERT INTO project_members (project_id, user_id) VALUES (%s, %s)",
                (project_id, user.id),
            )
            write_audit(
                conn, "project", project_id, "create", user.id,
                {"name": body.name, "labels": body.labels},
            )
    except psycopg.errors.UniqueViolation as err:
        # Only the name rule is a client mistake. Any other unique clash is our bug.
        if err.diag.constraint_name == "projects_name_key":
            raise HTTPException(status_code=409, detail="a project with that name already exists") from None
        raise
    return ProjectOut(id=project_id, name=body.name, labels=body.labels)


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(user: User = Depends(current_user), conn=Depends(get_db)):
    """The projects YOU belong to, with their labels, newest first (the project picker)."""
    rows = conn.execute(
        "SELECT p.id, p.name, array_agg(l.label ORDER BY l.label)"
        " FROM projects p"
        " JOIN project_members m ON m.project_id = p.id AND m.user_id = %s"
        " JOIN project_labels l ON l.project_id = p.id"
        " GROUP BY p.id, p.name ORDER BY p.id DESC",
        (user.id,),
    ).fetchall()
    return [ProjectOut(id=r[0], name=r[1], labels=r[2]) for r in rows]


class MemberIn(BaseModel):
    email: str


@router.post("/projects/{project_id}/members", status_code=204)
def add_member(
    project_id: int,
    body: MemberIn,
    user: User = Depends(require_role("admin")),
    conn=Depends(get_db),
):
    """An admin of a project lets another user (found by email) see and work on it."""
    require_member(conn, project_id, user)
    row = conn.execute("SELECT id FROM users WHERE email = %s",
                       (body.email.strip().lower(),)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="no user with that email")
    with conn.transaction():
        conn.execute(
            "INSERT INTO project_members (project_id, user_id) VALUES (%s, %s)"
            " ON CONFLICT DO NOTHING",
            (project_id, row[0]),
        )
        write_audit(conn, "project", project_id, "add_member", user.id, {"user_id": row[0]})
    return Response(status_code=204)
