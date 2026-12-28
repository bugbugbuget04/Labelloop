"""Load demo data into the database.

Run from the project root:
    python scripts/seed.py --n 200        # the demo set
    python scripts/seed.py --n 50000      # a bigger support set
    python scripts/seed.py --dataset ultrafeedback   # 300 real AI answers to grade

Safe to run twice: existing rows are skipped, not duplicated.
"""
import argparse
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import get_conn  # noqa: E402
from app.hashing import content_hash, normalize_text  # noqa: E402
from app.passwords import MIN_LENGTH, hash_password  # noqa: E402

# Two demo sets. "support": synthetic customer messages (the default).
# "ultrafeedback": real prompt + answer pairs from openbmb/UltraFeedback (see data/README.md);
# the job is to grade how helpful each AI answer is.
DATASETS = {
    "support": (ROOT / "data" / "seed.csv", "demo-support",
                ["billing", "bug", "feature_request", "account", "other"]),
    "ultrafeedback": (ROOT / "data" / "ultrafeedback_demo.csv", "demo-ultrafeedback",
                      ["helpful", "partly_helpful", "unhelpful"]),
}
CSV_PATH, PROJECT_NAME, LABELS = DATASETS["support"]
DEMO_USERS = [
    ("Demo Annotator", "annotator", "annotator@example.com"),
    ("Demo Reviewer", "reviewer", "reviewer@example.com"),
    ("Demo Admin", "admin", "admin@example.com"),
]
# The demo users' password comes from the DEMO_PASSWORD environment variable (set it on
# Render). Without it, the demo users get no password and can't log in.


def load_texts(n: int) -> list[str]:
    """First n messages from the CSV. Past 200, repeat them with ' (ref i)' added
    so every text (and so every content_hash) is still unique."""
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        base = [row["text"] for row in csv.DictReader(f)]
    return [base[i] if i < len(base) else f"{base[i % len(base)]} (ref {i})"
            for i in range(n)]


def ensure_users(conn) -> list[int]:
    # users.name is NOT unique (our decision), so the database can't skip
    # duplicates for us: we look first, then insert only what's missing.
    demo_password = os.environ.get("DEMO_PASSWORD")
    if demo_password is not None and len(demo_password) < MIN_LENGTH:
        sys.exit(f"DEMO_PASSWORD must be at least {MIN_LENGTH} characters")
    ids = []
    for name, role, email in DEMO_USERS:
        row = conn.execute("SELECT id FROM users WHERE email = %s", (email,)).fetchone() \
            or conn.execute("SELECT id FROM users WHERE name = %s AND email IS NULL",
                            (name,)).fetchone()
        if row is None:
            row = conn.execute(
                "INSERT INTO users (name, role) VALUES (%s, %s) RETURNING id", (name, role)
            ).fetchone()
        conn.execute("UPDATE users SET email = %s WHERE id = %s", (email, row[0]))
        if demo_password:
            conn.execute("UPDATE users SET password_hash = %s WHERE id = %s",
                         (hash_password(demo_password), row[0]))
        ids.append(row[0])
    return ids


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
    parser.add_argument("--dataset", choices=DATASETS, default="support")
    args = parser.parse_args()

    global CSV_PATH, PROJECT_NAME, LABELS
    CSV_PATH, PROJECT_NAME, LABELS = DATASETS[args.dataset]
    if args.dataset == "ultrafeedback":
        args.n = min(args.n, 300) if args.n != 200 else 300  # the file has 300 rows

    texts = load_texts(args.n)
    # One transaction: either everything is seeded or nothing is.
    with get_conn() as conn:
        user_ids = ensure_users(conn)
        project_id = ensure_project(conn)
        for user_id in user_ids:  # the demo users belong to the demo projects
            conn.execute(
                "INSERT INTO project_members (project_id, user_id) VALUES (%s, %s)"
                " ON CONFLICT DO NOTHING",
                (project_id, user_id),
            )
        inserted = insert_items(conn, project_id, texts)
    print(f"project {PROJECT_NAME!r} (id {project_id}): "
          f"{inserted} items inserted, {len(texts) - inserted} skipped as duplicates")


if __name__ == "__main__":
    main()