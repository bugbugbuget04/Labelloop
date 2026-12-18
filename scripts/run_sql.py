"""Run one .sql file against DATABASE_URL, all-or-nothing (one transaction).

    python scripts/run_sql.py db/migrations/001_queue_index.sql
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import get_conn  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/run_sql.py path/to/file.sql")
    sql = (ROOT / sys.argv[1]).read_text(encoding="utf-8")
    with get_conn() as conn:   # commits at the end, rolls back on any error
        conn.execute(sql)
    print(f"ran {sys.argv[1]}")


if __name__ == "__main__":
    main()
