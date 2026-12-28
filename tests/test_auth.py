"""Real login: passwords, the session cookie, lockout, and the ownership check."""
from fastapi.testclient import TestClient

from app.main import app
from app.passwords import hash_password, verify_password
from tests.helpers import add_prelabeled_items, auth, make_committed_project

PASSWORD = "correct horse battery"


def https_client():
    # The cookie is Secure (HTTPS only), so the test browser must "visit" over https.
    return TestClient(app, base_url="https://testserver")


def give_login(api_env, role="reviewer"):
    """Give one of the test users an email and password. Returns (user_id, email)."""
    user_id = api_env.users[role]
    email = f"{api_env.prefix}{role}@example.com"
    api_env.conn.execute("UPDATE users SET email = %s, password_hash = %s WHERE id = %s",
                         (email, hash_password(PASSWORD), user_id))
    return user_id, email


def test_passwords_are_hashed_not_stored():
    stored = hash_password(PASSWORD)
    assert PASSWORD not in stored and stored.startswith("scrypt$")
    assert verify_password(PASSWORD, stored)
    assert not verify_password("wrong password", stored)
    assert hash_password(PASSWORD) != stored          # random salt each time
    assert not verify_password(PASSWORD, None)        # no password set: never matches


def test_login_sets_a_safe_cookie_and_me_works(api_env):
    user_id, email = give_login(api_env)
    client = https_client()
    response = client.post("/auth/login", json={"email": email.upper(), "password": PASSWORD})
    assert response.status_code == 200
    assert response.json()["id"] == user_id
    cookie = response.headers["set-cookie"].lower()
    assert "ll_session=" in cookie and "httponly" in cookie and "secure" in cookie
    assert "samesite=lax" in cookie

    assert client.get("/auth/me").json()["id"] == user_id
    # the database holds only a hash of the token, never the token itself
    token = client.cookies.get("ll_session")
    assert api_env.conn.execute("SELECT count(*) FROM sessions WHERE token_hash = %s",
                                (token,)).fetchone()[0] == 0


def test_wrong_password_and_unknown_email_look_the_same(api_env):
    _, email = give_login(api_env)
    client = https_client()
    a = client.post("/auth/login", json={"email": email, "password": "nope nope"})
    b = client.post("/auth/login", json={"email": "nobody@example.com", "password": "nope nope"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()
    assert "set-cookie" not in a.headers


def test_five_wrong_passwords_lock_the_account(api_env):
    user_id, email = give_login(api_env)
    client = https_client()
    for _ in range(5):
        assert client.post("/auth/login", json={"email": email, "password": "guess guess"}).status_code == 401
    # locked: even the right password is refused for now
    locked = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert locked.status_code == 429
    # the lock runs out (pretend 15 minutes passed): the right password works again
    api_env.conn.execute("UPDATE users SET locked_until = now() - interval '1 second' WHERE id = %s",
                         (user_id,))
    assert client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    assert api_env.conn.execute("SELECT failed_logins, locked_until FROM users WHERE id = %s",
                                (user_id,)).fetchone() == (0, None)


def test_a_right_password_resets_the_count(api_env):
    user_id, email = give_login(api_env)
    client = https_client()
    for _ in range(4):
        client.post("/auth/login", json={"email": email, "password": "guess guess"})
    assert client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    assert api_env.conn.execute("SELECT failed_logins FROM users WHERE id = %s",
                                (user_id,)).fetchone()[0] == 0


def test_logout_ends_the_session_on_the_server(api_env):
    _, email = give_login(api_env)
    client = https_client()
    client.post("/auth/login", json={"email": email, "password": PASSWORD})
    token = client.cookies.get("ll_session")
    assert client.post("/auth/logout").status_code == 204
    # even a copy of the old cookie no longer works
    assert https_client().get("/auth/me", headers={"Cookie": f"ll_session={token}"}).status_code == 401


def test_expired_session_is_refused(api_env):
    headers = auth(api_env.users["admin"])
    api_env.conn.execute("UPDATE sessions SET expires_at = now() - interval '1 second'"
                         " WHERE user_id = %s", (api_env.users["admin"],))
    assert https_client().get("/auth/me", headers=headers).status_code == 401


def test_outsiders_cannot_see_or_touch_a_project(api_env):
    """The ownership check on every route: a reviewer who is NOT a member gets 404,
    exactly as if the project or item did not exist."""
    project_id = make_committed_project(api_env)                 # all test users are members
    item_id = add_prelabeled_items(api_env, project_id, [("I was charged twice", "billing")])[0]
    outsider = api_env.users["reviewer"]
    api_env.conn.execute("DELETE FROM project_members WHERE project_id = %s AND user_id = %s",
                         (project_id, outsider))
    client = https_client()
    h = auth(outsider)
    assert project_id not in [p["id"] for p in client.get("/projects", headers=h).json()]
    assert client.get(f"/projects/{project_id}/stats", headers=h).status_code == 404
    assert client.post(f"/projects/{project_id}/queue/next", headers=h).status_code == 404
    assert client.get(f"/items/{item_id}", headers=h).status_code == 404
    assert client.post(f"/items/{item_id}/review", headers=h,
                       json={"decision": "reject"}).status_code == 404

    # an admin who isn't a member can't upload, pre-label or add people either
    admin = api_env.users["admin"]
    api_env.conn.execute("DELETE FROM project_members WHERE project_id = %s AND user_id = %s",
                         (project_id, admin))
    ha = auth(admin)
    assert client.post(f"/projects/{project_id}/items", headers={**ha, "Content-Type": "text/csv"},
                       content="text\nhello\n").status_code == 404
    assert client.post(f"/projects/{project_id}/prelabel", headers=ha).status_code == 404
    assert client.post(f"/projects/{project_id}/members", headers=ha,
                       json={"email": "x@example.com"}).status_code == 404


def test_creator_belongs_to_new_project_and_can_add_a_member(api_env):
    client = https_client()
    admin = auth(api_env.users["admin"])
    project = client.post("/projects", headers=admin,
                          json={"name": f"{api_env.prefix}team", "labels": ["billing"]}).json()
    reviewer_id, email = give_login(api_env, "reviewer")
    api_env.conn.execute("DELETE FROM project_members WHERE user_id = %s", (reviewer_id,))
    reviewer = auth(reviewer_id)
    assert client.get(f"/projects/{project['id']}/stats", headers=reviewer).status_code == 404
    assert client.post(f"/projects/{project['id']}/members", headers=admin,
                       json={"email": email}).status_code == 204
    assert client.get(f"/projects/{project['id']}/stats", headers=reviewer).status_code == 200
