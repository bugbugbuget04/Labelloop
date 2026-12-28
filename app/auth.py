"""Log in, log out, and "who am I?".

Logging in checks the email and password, then gives the browser a cookie holding a long
random token. The cookie is:
  HttpOnly  - page JavaScript can't read it, so an injected script can't steal it
  Secure    - only ever sent over HTTPS
  SameSite=Lax - not sent on requests started by other websites (blocks CSRF)

Too many wrong passwords in a row lock the account for a while (brute-force protection).
"""
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel

from app.audit import write_audit
from app.config import settings
from app.deps import SESSION_COOKIE, User, current_user, get_db, hash_token
from app.passwords import verify_password

router = APIRouter(prefix="/auth")

MAX_FAILED = 5        # wrong passwords in a row before the account locks
LOCK_MINUTES = 15     # how long it stays locked


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    role: str


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, response: Response, conn=Depends(get_db)):
    email = body.email.strip().lower()
    wrong = HTTPException(status_code=401, detail="wrong email or password")
    with conn.transaction():
        # FOR UPDATE: two wrong guesses sent at the same moment are both counted.
        row = conn.execute(
            "SELECT id, name, role, password_hash, failed_logins, locked_until"
            " FROM users WHERE email = %s FOR UPDATE",
            (email,),
        ).fetchone()
        if row is None:
            verify_password(body.password, None)  # same slow work, so timing doesn't reveal the email is unknown
            raise wrong
        user_id, name, role, password_hash, failed, locked_until = row

        now = datetime.now(timezone.utc)
        if locked_until is not None and locked_until > now:
            minutes = max(1, round((locked_until - now).total_seconds() / 60))
            raise HTTPException(status_code=429,
                                detail=f"too many wrong passwords; try again in {minutes} min")
        if locked_until is not None:   # an old lock ran out: start counting again
            failed = 0

        if not verify_password(body.password, password_hash):
            failed += 1
            lock = now + timedelta(minutes=LOCK_MINUTES) if failed >= MAX_FAILED else None
            conn.execute(
                "UPDATE users SET failed_logins = %s, locked_until = %s WHERE id = %s",
                (0 if lock else failed, lock, user_id),
            )
            write_audit(conn, "user", user_id, "login_failed", user_id, {"locked": lock is not None})
            # Raising here would roll back the UPDATE above, so leave the transaction first.
            failed_result = True
        else:
            failed_result = False
            token = secrets.token_urlsafe(32)
            conn.execute("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = %s",
                         (user_id,))
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                (hash_token(token), user_id, now + timedelta(days=settings.session_days)),
            )
            write_audit(conn, "user", user_id, "login", user_id)
    if failed_result:
        raise wrong

    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=settings.session_days * 24 * 3600,
        httponly=True, secure=settings.cookie_secure, samesite="lax", path="/",
    )
    return UserOut(id=user_id, name=name, role=role)


@router.post("/logout", status_code=204)
def logout(ll_session: str | None = Cookie(default=None), conn=Depends(get_db)):
    if ll_session:   # end the session on the server too, not just in the browser
        conn.execute("DELETE FROM sessions WHERE token_hash = %s", (hash_token(ll_session),))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, httponly=True, secure=settings.cookie_secure,
                           samesite="lax", path="/")
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return UserOut(id=user.id, name=user.name, role=user.role)
