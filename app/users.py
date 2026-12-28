"""The people who share your projects (admins only). Used to be public, as the demo's
stand-in for a login page; real login replaced that."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.deps import User, get_db, require_role

router = APIRouter()


class UserOut(BaseModel):
    id: int
    name: str
    role: str


@router.get("/users", response_model=list[UserOut])
def list_users(user: User = Depends(require_role("admin")), conn=Depends(get_db)):
    return [UserOut(id=r[0], name=r[1], role=r[2]) for r in conn.execute(
        "SELECT DISTINCT u.id, u.name, u.role FROM users u"
        " JOIN project_members theirs ON theirs.user_id = u.id"
        " JOIN project_members mine ON mine.project_id = theirs.project_id AND mine.user_id = %s"
        " ORDER BY u.id",
        (user.id,),
    )]
