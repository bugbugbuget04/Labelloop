"""Shared FastAPI dependencies: the database connection and who is calling.

A "dependency" is a function FastAPI runs BEFORE your endpoint and whose
result it passes in as a parameter (`Depends(...)`).
"""
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException

from app.db import get_conn


def get_db():
    """One database connection per request, closed afterwards.

    autocommit=True means a plain statement is saved immediately, and a write
    that must be all-or-nothing goes inside `with conn.transaction():`, which
    sends a real BEGIN ... COMMIT. We do NOT commit here after the endpoint
    runs: FastAPI runs the code after `yield` only AFTER the response is sent,
    so the client could be told "created" before the commit has happened.
    """
    conn = get_conn()
    conn.autocommit = True
    try:
        yield conn
    finally:
        conn.close()


@dataclass
class User:
    id: int
    name: str
    role: str


def current_user(
    x_user_id: str | None = Header(default=None),
    conn=Depends(get_db),
) -> User:
    """Demo identity: the caller says who they are in the X-User-Id header.
    NOT real authentication (anyone can send any id); a known limitation.
    """
    if x_user_id is None:
        raise HTTPException(status_code=401, detail="missing X-User-Id header")
    try:
        user_id = int(x_user_id)
    except ValueError:
        raise HTTPException(status_code=401, detail="X-User-Id must be a number") from None

    row = conn.execute(
        "SELECT id, name, role FROM users WHERE id = %s", (user_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="unknown user")
    return User(id=row[0], name=row[1], role=row[2])


def require_role(*allowed_roles: str):
    """Build a dependency that lets only the given roles through.

    Usage:  user: User = Depends(require_role("admin"))
    Roles are checked here in the API; the database cannot (known gap).
    """

    def check(user: User = Depends(current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="your role may not do this")
        return user

    return check
