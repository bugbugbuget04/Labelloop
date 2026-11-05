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