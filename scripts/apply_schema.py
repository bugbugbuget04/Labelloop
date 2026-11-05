"""Apply db/schema.sql to the database named in DATABASE_URL.

Run from the project root (so .env is found):
    python scripts/apply_schema.py            # create the tables (fails if they exist)
    python scripts/apply_schema.py --reset    # DROP all LabelLoop tables first. DESTROYS DATA.
"""
import sys
from pathlib import Path

# `python scripts/apply_schema.py` puts scripts/ on the import path, not the
# project root, so `import app` would fail. Add the root ourselves.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import get_conn  # noqa: E402  (must come after the path line above)

# Children first, parents last (a table can't be dropped while another points at it).
DROP_ALL = """
DROP TABLE IF EXISTS audit_log, reviews, annotations, items,
                     project_labels, projects, users CASCADE;
"""


def main() -> None:
    schema = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    # `with` = one transaction: it commits if everything worked and rolls back
    # if anything fails, so a broken schema.sql leaves the database untouched
    # (even the --reset drop is undone).
    with get_conn() as conn:
        if "--reset" in sys.argv:
            conn.execute(DROP_ALL)
        conn.execute(schema)
    print("schema applied")


if __name__ == "__main__":
    main()
