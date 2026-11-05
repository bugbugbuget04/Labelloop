from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

CSV = "text,note\nI was charged twice,x\n  I can't log in  ,y\n"


def make_project_row(api_env, suffix="items") -> int:
    """A committed project for the upload tests (cleaned up by api_env)."""
    conn = api_env.conn
    project_id = conn.execute(
        "INSERT INTO projects (name) VALUES (%s) RETURNING id",
        (f"{api_env.prefix}{suffix}",),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO project_labels (project_id, label) VALUES (%s, 'billing')",
        (project_id,),
    )
    return project_id


def upload(project_id, body, user_id, content_type="text/csv"):
    return client.post(
        f"/projects/{project_id}/items",
        content=body,
        headers={"X-User-Id": str(user_id), "Content-Type": content_type},
    )


def test_admin_uploads_csv_items_are_trimmed_pending_and_audited(api_env):
    project_id = make_project_row(api_env)
    admin = api_env.users["admin"]

    response = upload(project_id, CSV, admin)

    assert response.status_code == 200
    assert response.json() == {"inserted": 2, "skipped_duplicates": 0, "invalid": 0}

    rows = api_env.conn.execute(
        "SELECT text, status FROM items WHERE project_id = %s ORDER BY text", (project_id,)
    ).fetchall()
    assert rows == [("I can't log in", "pending"), ("I was charged twice", "pending")]  # trimmed

    action, payload = api_env.conn.execute(
        "SELECT action, payload FROM audit_log WHERE entity = 'project' AND entity_id = %s"
        " AND action = 'upload_items'",
        (project_id,),
    ).fetchone()
    assert payload == {"inserted": 2, "skipped_duplicates": 0, "invalid": 0}


def test_uploading_the_same_csv_twice_skips_everything_the_second_time(api_env):
    project_id = make_project_row(api_env)
    admin = api_env.users["admin"]

    upload(project_id, CSV, admin)
    second = upload(project_id, CSV, admin)

    assert second.json() == {"inserted": 0, "skipped_duplicates": 2, "invalid": 0}
    count = api_env.conn.execute(
        "SELECT count(*) FROM items WHERE project_id = %s", (project_id,)
    ).fetchone()[0]
    assert count == 2
