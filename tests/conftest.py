import pytest

from app.db import get_conn


@pytest.fixture
def conn():
    """A database connection whose changes are ALWAYS thrown away.

    psycopg starts a transaction on the first statement and only saves it on
    commit(). We never commit, so every INSERT a test makes is rolled back at
    the end and your real Neon data stays untouched.
    """
    c = get_conn()
    try:
        yield c          # the test runs here, using `c`
    finally:
        c.rollback()     # undo everything the test did
        c.close()


# ---------------------------------------------------------------------------
# API tests: the server opens its OWN connections, so the rollback trick above
# can't hide their writes. Instead these tests really commit rows with a unique
# name prefix, and the fixture deletes everything with that prefix afterwards.
# ---------------------------------------------------------------------------
import uuid
from types import SimpleNamespace


def _purge(conn, prefix: str) -> None:
    """Delete every row an API test could have created under `prefix`.
    Order matters: children first (a row can't be deleted while another points at it).
    Extend this as later endpoints create items, annotations and reviews."""
    like = prefix + "%"
    with conn.transaction():
        conn.execute(
            "DELETE FROM audit_log WHERE actor_id IN (SELECT id FROM users WHERE name LIKE %s)",
            (like,),
        )
        conn.execute(
            "DELETE FROM reviews WHERE project_id IN (SELECT id FROM projects WHERE name LIKE %s)",
            (like,),
        )
        conn.execute(
            "DELETE FROM annotations WHERE project_id IN (SELECT id FROM projects WHERE name LIKE %s)",
            (like,),
        )
        conn.execute(
            "DELETE FROM items WHERE project_id IN (SELECT id FROM projects WHERE name LIKE %s)",
            (like,),
        )
        conn.execute("DELETE FROM projects WHERE name LIKE %s", (like,))  # labels cascade
        conn.execute("DELETE FROM users WHERE name LIKE %s", (like,))


@pytest.fixture
def api_env():
    """Committed test users (one per role) plus guaranteed cleanup.

    `finally` runs even when the test fails or errors, so leftovers can't pile up.
    The prefix is random per test, so two test runs can't delete each other's rows.
    """
    prefix = f"apitest-{uuid.uuid4().hex[:8]}-"
    conn = get_conn()
    conn.autocommit = True
    try:
        users = {}
        for role in ("admin", "reviewer", "annotator"):
            users[role] = conn.execute(
                "INSERT INTO users (name, role) VALUES (%s, %s) RETURNING id",
                (f"{prefix}{role}", role),
            ).fetchone()[0]
        yield SimpleNamespace(prefix=prefix, users=users, conn=conn)
    finally:
        _purge(conn, prefix)
        conn.close()
