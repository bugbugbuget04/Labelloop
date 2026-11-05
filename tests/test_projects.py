from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def as_user(user_id):
    return {"X-User-Id": str(user_id)}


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
