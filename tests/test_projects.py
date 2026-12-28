from fastapi.testclient import TestClient

from app.audit import write_audit as real_write_audit
from app.main import app
from tests.helpers import auth

client = TestClient(app)


def as_user(user_id):
    return auth(user_id)


def test_admin_creates_project_with_labels_and_audit_row(api_env):
    name = f"{api_env.prefix}shop"
    admin = api_env.users["admin"]

    response = client.post(
        "/projects",
        json={"name": name, "labels": ["Billing", " bug "]},  # messy on purpose
        headers=as_user(admin),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == name
    assert body["labels"] == ["billing", "bug"]  # cleaned by the API

    # Look in the database itself, not only at the reply.
    conn = api_env.conn
    labels = [r[0] for r in conn.execute(
        "SELECT label FROM project_labels WHERE project_id = %s ORDER BY label",
        (body["id"],),
    )]
    assert labels == ["billing", "bug"]

    audit = conn.execute(
        "SELECT action, actor_id, payload FROM audit_log"
        " WHERE entity = 'project' AND entity_id = %s",
        (body["id"],),
    ).fetchall()
    assert len(audit) == 1
    action, actor_id, payload = audit[0]
    assert (action, actor_id) == ("create", admin)
    assert payload["name"] == name


def test_failed_audit_write_rolls_back_the_project(api_env, monkeypatch):
    """The point of 'audit in the same transaction': if the audit insert fails,
    the project must NOT survive."""
    def broken_audit(*args, **kwargs):
        raise RuntimeError("audit table unavailable")

    monkeypatch.setattr("app.projects.write_audit", broken_audit)
    # By default TestClient re-raises server errors; we want to see the 500 reply.
    quiet_client = TestClient(app, raise_server_exceptions=False)
    name = f"{api_env.prefix}doomed"

    response = quiet_client.post(
        "/projects",
        json={"name": name, "labels": ["billing"]},
        headers=as_user(api_env.users["admin"]),
    )

    assert response.status_code == 500
    count = api_env.conn.execute(
        "SELECT count(*) FROM projects WHERE name = %s", (name,)
    ).fetchone()[0]
    assert count == 0


def test_audit_row_and_project_commit_together(api_env, monkeypatch):
    """The audit row is written, THEN something fails: neither may survive."""
    def audit_then_crash(*args, **kwargs):
        real_write_audit(*args, **kwargs)        # the audit row IS written...
        raise RuntimeError("crash after audit")  # ...then the request fails

    monkeypatch.setattr("app.projects.write_audit", audit_then_crash)
    quiet_client = TestClient(app, raise_server_exceptions=False)
    admin = api_env.users["admin"]
    name = f"{api_env.prefix}halfdone"

    response = quiet_client.post(
        "/projects",
        json={"name": name, "labels": ["billing"]},
        headers=as_user(admin),
    )
    assert response.status_code == 500

    conn = api_env.conn
    projects = conn.execute(
        "SELECT count(*) FROM projects WHERE name = %s", (name,)
    ).fetchone()[0]
    audits = conn.execute(
        "SELECT count(*) FROM audit_log WHERE entity = 'project' AND actor_id = %s",
        (admin,),
    ).fetchone()[0]
    assert projects == 0
    assert audits == 0  # only true if the audit row was in the SAME transaction


def test_empty_labels_returns_422(api_env):
    response = client.post(
        "/projects",
        json={"name": f"{api_env.prefix}empty", "labels": []},
        headers=as_user(api_env.users["admin"]),
    )
    assert response.status_code == 422


def test_duplicate_project_name_returns_409(api_env):
    name = f"{api_env.prefix}twice"
    headers = as_user(api_env.users["admin"])
    body = {"name": name, "labels": ["billing"]}

    assert client.post("/projects", json=body, headers=headers).status_code == 201
    assert client.post("/projects", json=body, headers=headers).status_code == 409

    count = api_env.conn.execute(
        "SELECT count(*) FROM projects WHERE name = %s", (name,)
    ).fetchone()[0]
    assert count == 1


def test_bad_identity_returns_401(api_env):
    body = {"name": f"{api_env.prefix}nobody", "labels": ["billing"]}
    bad_headers = [
        {},                                       # not logged in
        {"Cookie": "ll_session=made-up-token"},   # a token we never gave out
        {"X-User-Id": str(api_env.users["admin"])},  # the old demo header no longer works
    ]
    for headers in bad_headers:
        response = client.post("/projects", json=body, headers=headers)
        assert response.status_code == 401


def test_non_admins_get_403(api_env):
    for role in ("reviewer", "annotator"):
        name = f"{api_env.prefix}by-{role}"
        response = client.post(
            "/projects",
            json={"name": name, "labels": ["billing"]},
            headers=as_user(api_env.users[role]),
        )
        assert response.status_code == 403
        count = api_env.conn.execute(
            "SELECT count(*) FROM projects WHERE name = %s", (name,)
        ).fetchone()[0]
        assert count == 0  # refused AND nothing was created