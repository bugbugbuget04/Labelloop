"""Get a database ready, safely, every time the API is deployed.

    python scripts/setup_db.py

- Empty database (a new Neon project): create every table from db/schema.sql.
- Tables already there: leave them alone, and run the migrations in db/migrations/
  (each is written so running it twice does nothing).
- Then load the two demo sets (seed.py skips anything already there).

Render runs this in its build step (see render.yaml), so a fresh database works on the
first deploy and a redeploy never wipes data.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import get_conn  # noqa: E402


def main() -> None:
    with get_conn() as conn:  # one transaction: all of it, or none of it
        exists = conn.execute("SELECT to_regclass('public.items')").fetchone()[0]
        if exists is None:
            conn.execute((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
            print("empty database: schema applied")
        else:
            for migration in sorted((ROOT / "db" / "migrations").glob("*.sql")):
                conn.execute(migration.read_text(encoding="utf-8"))
                print(f"ran {migration.name}")
    for args in ([], ["--dataset", "ultrafeedback"]):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "seed.py"), *args], check=True)


if __name__ == "__main__":
    main()
