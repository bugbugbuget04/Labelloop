from fastapi.testclient import TestClient

from app.main import app
from tests.helpers import auth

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
    conn.execute(
        "INSERT INTO project_members (project_id, user_id)"
        " SELECT %s, id FROM users WHERE name LIKE %s",
        (project_id, api_env.prefix + "%"),
    )
    return project_id


def upload(project_id, body, user_id, content_type="text/csv"):
    return client.post(
        f"/projects/{project_id}/items",
        content=body,
        headers={**auth(user_id), "Content-Type": content_type},
    )


def count_items(api_env, project_id) -> int:
    return api_env.conn.execute(
        "SELECT count(*) FROM items WHERE project_id = %s", (project_id,)
    ).fetchone()[0]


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
    assert count_items(api_env, project_id) == 2


def test_blank_rows_count_as_invalid(api_env):
    project_id = make_project_row(api_env)
    admin = api_env.users["admin"]
    body = "text,note\nHello there,a\n   ,b\n,c\n"  # one real row, two blank texts

    response = upload(project_id, body, admin)

    assert response.status_code == 200
    assert response.json() == {"inserted": 1, "skipped_duplicates": 0, "invalid": 2}


def test_file_with_only_blank_rows_works(api_env):
    """Exercises the empty-list guard in insert_items."""
    project_id = make_project_row(api_env)
    admin = api_env.users["admin"]
    body = "text,note\n   ,a\n,b\n"

    response = upload(project_id, body, admin)

    assert response.status_code == 200
    assert response.json() == {"inserted": 0, "skipped_duplicates": 0, "invalid": 2}
    assert count_items(api_env, project_id) == 0


def test_csv_without_text_column_returns_422(api_env):
    project_id = make_project_row(api_env)
    response = upload(project_id, "message\nhello\n", api_env.users["admin"])
    assert response.status_code == 422


def test_wrong_content_type_returns_415(api_env):
    project_id = make_project_row(api_env)
    response = upload(project_id, CSV, api_env.users["admin"], content_type="application/json")
    assert response.status_code == 415
    assert count_items(api_env, project_id) == 0


def test_unknown_project_returns_404(api_env):
    response = upload(999999999, CSV, api_env.users["admin"])
    assert response.status_code == 404


def test_reviewer_gets_403_and_nothing_is_inserted(api_env):
    project_id = make_project_row(api_env)
    response = upload(project_id, CSV, api_env.users["reviewer"])
    assert response.status_code == 403
    assert count_items(api_env, project_id) == 0


def test_spaces_around_text_count_as_duplicates(api_env):
    project_id = make_project_row(api_env)
    response = upload(project_id, "text\nHi\n Hi \n", api_env.users["admin"])
    assert response.json() == {"inserted": 1, "skipped_duplicates": 1, "invalid": 0}


def test_case_is_kept_so_hi_and_HI_are_different(api_env):
    project_id = make_project_row(api_env)
    response = upload(project_id, "text\nHi\nhi\n", api_env.users["admin"])
    assert response.json() == {"inserted": 2, "skipped_duplicates": 0, "invalid": 0}