"""Small functions that insert valid rows, so each test can focus on the ONE
rule it is trying to break. Every function returns the new row's id."""
import uuid

from app.hashing import content_hash, normalize_text


def make_user(conn, role="annotator"):
    row = conn.execute(
        "INSERT INTO users (name, role) VALUES (%s, %s) RETURNING id",
        ("Test User", role),
    ).fetchone()
    return row[0]


def make_project(conn, labels):
    # Random name: project names are UNIQUE and the dev database may already
    # hold a seeded project.
    name = f"test-{uuid.uuid4().hex[:8]}"
    project_id = conn.execute(
        "INSERT INTO projects (name) VALUES (%s) RETURNING id", (name,)
    ).fetchone()[0]
    for label in labels:
        conn.execute(
            "INSERT INTO project_labels (project_id, label) VALUES (%s, %s)",
            (project_id, label),
        )
    return project_id


def make_item(conn, project_id, text, status="pending"):
    # Same rule as the real upload code: store the trimmed text and its hash.
    clean = normalize_text(text)
    row = conn.execute(
        "INSERT INTO items (project_id, text, content_hash, status)"
        " VALUES (%s, %s, %s, %s) RETURNING id",
        (project_id, clean, content_hash(clean), status),
    ).fetchone()
    return row[0]


def make_review(conn, item_id, project_id, reviewer_id, decision="approve", final_label=None):
    row = conn.execute(
        "INSERT INTO reviews (item_id, project_id, reviewer_id, decision, final_label) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (item_id, project_id, reviewer_id, decision, final_label),
    ).fetchone()
    return row[0]

def make_annotation(conn, item_id, project_id, label, source, annotator_id=None, confidence=None):
    row = conn.execute(
        "INSERT INTO annotations (item_id, project_id, source, annotator_id, label, confidence) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (item_id, project_id, source, annotator_id, label, confidence),
    ).fetchone()
    return row[0]

def make_committed_project(api_env, labels=("billing", "bug"), suffix="proj"):
    """A COMMITTED project with labels, named under the api_env prefix so the
    fixture deletes it afterwards. For API tests (the server uses its own connections)."""
    conn = api_env.conn
    project_id = conn.execute(
        "INSERT INTO projects (name) VALUES (%s) RETURNING id",
        (f"{api_env.prefix}{suffix}",),
    ).fetchone()[0]
    for label in labels:
        conn.execute(
            "INSERT INTO project_labels (project_id, label) VALUES (%s, %s)",
            (project_id, label),
        )
    # every user of this test belongs to the project (the ownership check)
    conn.execute(
        "INSERT INTO project_members (project_id, user_id)"
        " SELECT %s, id FROM users WHERE name LIKE %s",
        (project_id, api_env.prefix + "%"),
    )
    return project_id


def add_committed_items(api_env, project_id, texts):
    """Insert 'pending' items straight into the database (committed). Returns their ids."""
    return [
        api_env.conn.execute(
            "INSERT INTO items (project_id, text, content_hash) VALUES (%s, %s, %s) RETURNING id",
            (project_id, normalize_text(t), content_hash(t)),
        ).fetchone()[0]
        for t in texts
    ]


def add_prelabeled_items(api_env, project_id, pairs):
    """Committed items that are already 'pre_labeled', each with its AI annotation.
    `pairs` is a list of (text, ai_label); ai_label None = human-only (no AI row)."""
    ids = []
    for text, ai_label in pairs:
        item_id = api_env.conn.execute(
            "INSERT INTO items (project_id, text, content_hash, status)"
            " VALUES (%s, %s, %s, 'pre_labeled') RETURNING id",
            (project_id, normalize_text(text), content_hash(text)),
        ).fetchone()[0]
        if ai_label is not None:
            api_env.conn.execute(
                "INSERT INTO annotations (item_id, project_id, source, label, confidence)"
                " VALUES (%s, %s, 'ai', %s, 0.8)",
                (item_id, project_id, ai_label),
            )
        ids.append(item_id)
    return ids


def add_committed_user(api_env, role, suffix):
    """One more committed user under the api_env prefix (deleted afterwards),
    a member of every project this test made so far."""
    user_id = api_env.conn.execute(
        "INSERT INTO users (name, role) VALUES (%s, %s) RETURNING id",
        (f"{api_env.prefix}{suffix}", role),
    ).fetchone()[0]
    api_env.conn.execute(
        "INSERT INTO project_members (project_id, user_id)"
        " SELECT id, %s FROM projects WHERE name LIKE %s",
        (user_id, api_env.prefix + "%"),
    )
    return user_id


# --- login -----------------------------------------------------------------
import secrets as _secrets

from app.db import get_conn as _get_conn
from app.deps import SESSION_COOKIE, hash_token

_tokens: dict[int, str] = {}


def auth(user_id):
    """Headers that make an API test call as `user_id`: a real session row in the
    database plus its cookie, exactly what logging in would give the browser."""
    if user_id not in _tokens:
        token = _secrets.token_urlsafe(32)
        with _get_conn() as c:
            c.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at)"
                " VALUES (%s, %s, now() + interval '1 hour')",
                (hash_token(token), user_id),
            )
        _tokens[user_id] = token
    return {"Cookie": f"{SESSION_COOKIE}={_tokens[user_id]}"}
