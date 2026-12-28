"""Shared FastAPI dependencies: the database connection and who is calling.

A "dependency" is a function FastAPI runs BEFORE your endpoint and whose
result it passes in as a parameter (`Depends(...)`).
"""
import hashlib
from dataclasses import dataclass

from fastapi import Cookie, Depends, HTTPException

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


SESSION_COOKIE = "ll_session"


def hash_token(token: str) -> str:
    """The database keeps only this hash of a session token, never the token itself."""
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(
    ll_session: str | None = Cookie(default=None),
    conn=Depends(get_db),
) -> User:
    """Who is calling, from the login cookie. The cookie holds a long random token;
    we look up its hash in `sessions`. No cookie, an unknown token or an expired
    session: 401, log in again."""
    if not ll_session:
        raise HTTPException(status_code=401, detail="please log in")
    row = conn.execute(
        "SELECT u.id, u.name, u.role FROM sessions s JOIN users u ON u.id = s.user_id"
        " WHERE s.token_hash = %s AND s.expires_at > now()",
        (hash_token(ll_session),),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="your login has expired; please log in again")
    return User(id=row[0], name=row[1], role=row[2])


def require_member(conn, project_id: int, user: User) -> None:
    """The ownership check: you may only see or change a project you belong to
    (project_members). A project you don't belong to answers 404, exactly like one that
    doesn't exist, so nobody can find out which project ids are real."""
    if conn.execute(
        "SELECT 1 FROM project_members WHERE project_id = %s AND user_id = %s",
        (project_id, user.id),
    ).fetchone() is None:
        raise HTTPException(status_code=404, detail="project not found")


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
