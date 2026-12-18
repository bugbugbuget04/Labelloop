"""The demo user list, so the screens can offer "who are you?" without a login."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.deps import get_db

router = APIRouter()


class UserOut(BaseModel):
    id: int
    name: str
    role: str


@router.get("/users", response_model=list[UserOut])
def list_users(conn=Depends(get_db)):
    """Public on purpose: it is the demo's stand-in for a login page (a known limitation,
    like the X-User-Id header itself). Real login is a stretch goal in SPEC section 2."""
    return [UserOut(id=r[0], name=r[1], role=r[2])
            for r in conn.execute("SELECT id, name, role FROM users ORDER BY id")]
