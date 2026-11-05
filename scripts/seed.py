"""Load demo data into the database.

Run from the project root:
    python scripts/seed.py --n 200        # the demo set
    python scripts/seed.py --n 50000      # the M3 index benchmark

Safe to run twice: existing rows are skipped, not duplicated.
"""
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import get_conn  # noqa: E402
from app.hashing import content_hash, normalize_text  # noqa: E402

CSV_PATH = ROOT / "data" / "seed.csv"
PROJECT_NAME = "demo-support"
LABELS = ["billing", "bug", "feature_request", "account", "other"]
DEMO_USERS = [
    ("Demo Annotator", "annotator"),
    ("Demo Reviewer", "reviewer"),
    ("Demo Admin", "admin"),
]


def load_texts(n: int) -> list[str]:
    """First n messages from the CSV. Past 200, repeat them with ' (ref i)' added
    so every text (and so every content_hash) is still unique."""
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        base = [row["text"] for row in csv.DictReader(f)]
    return [base[i] if i < len(base) else f"{base[i % len(base)]} (ref {i})"
            for i in range(n)]


def ensure_users(conn) -> None:
    # users.name is NOT unique (our decision), so the database can't skip
    # duplicates for us: we look first, then insert only what's missing.
    for name, role in DEMO_USERS:
        exists = conn.execute(
            "SELECT 1 FROM users WHERE name = %s", (name,)
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO users (name, role) VALUES (%s, %s)", (name, role)
            )


def ensure_project(conn) -> int:
    conn.execute(
        "INSERT INTO projects (name) VALUES (%s) ON CONFLICT (name) DO NOTHING",
        (PROJECT_NAME,),
    )
    project_id = conn.execute(
        "SELECT id FROM projects WHERE name = %s", (PROJECT_NAME,)
    ).fetchone()[0]
    for label in LABELS:
        conn.execute(
            "INSERT INTO project_labels (project_id, label) VALUES (%s, %s)"
            " ON CONFLICT (project_id, label) DO NOTHING",
            (project_id, label),
        )
    return project_id


def insert_items(conn, project_id: int, texts: list[str]) -> int:
    """Insert items, skipping any that already exist. Returns how many were inserted."""
    rows = [(project_id, normalize_text(text), content_hash(text)) for text in texts]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO items (project_id, text, content_hash) VALUES (%s, %s, %s) "
            "ON CONFLICT (project_id, content_hash) DO NOTHING",
            rows,
        )
        return cur.rowcount


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=200, help="how many items")
    args = parser.parse_args()

    texts = load_texts(args.n)
    # One transaction: either everything is seeded or nothing is.
    with get_conn() as conn:
        ensure_users(conn)
        project_id = ensure_project(conn)
        inserted = insert_items(conn, project_id, texts)
    print(f"project {PROJECT_NAME!r} (id {project_id}): "
          f"{inserted} items inserted, {len(texts) - inserted} skipped as duplicates")


if __name__ == "__main__":
    main()