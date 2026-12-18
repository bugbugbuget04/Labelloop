"""M3: time the review-queue query on 50,000 items, without and then with the index.

    python scripts/benchmark_queue.py            # 50,000 items (default)
    python scripts/benchmark_queue.py --n 5000

What it does:
 1. Creates (once) a project called bench-50k holding --n items: 98% already
    reviewed and 2% waiting in the queue, like a project that is well under way.
    Re-running reuses it.
 2. Drops the queue index, runs the queue query 7 times with EXPLAIN ANALYZE,
    then creates the index and runs it 7 times again.
 3. Prints the median execution time and the plan's first line for each.

EXPLAIN ANALYZE really runs the UPDATE, so every run is inside a transaction
that is rolled back: nothing is claimed. The index is left in place at the end.
Paste the printed numbers into docs/measurements.md.
"""
import argparse
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import get_conn  # noqa: E402
from app.review import CLAIM_SQL  # noqa: E402  (the exact query the API runs)

PROJECT = "bench-50k"
RUNS = 7


def ensure_data(conn, n: int) -> tuple[int, int]:
    row = conn.execute("SELECT id FROM projects WHERE name = %s", (PROJECT,)).fetchone()
    if row is None:
        project_id = conn.execute(
            "INSERT INTO projects (name) VALUES (%s) RETURNING id", (PROJECT,)).fetchone()[0]
        conn.execute("INSERT INTO project_labels VALUES (%s, 'billing'), (%s, 'bug')",
                     (project_id, project_id))
    else:
        project_id = row[0]
    have = conn.execute("SELECT count(*) FROM items WHERE project_id = %s",
                        (project_id,)).fetchone()[0]
    if have < n:
        # Built inside Postgres with generate_series: one statement, not 50,000 round trips.
        # Every 50th item is waiting in the queue; the rest are already approved.
        conn.execute(
            "INSERT INTO items (project_id, text, content_hash, status, created_at)"
            " SELECT %(p)s, 'bench item ' || g, md5('bench item ' || g),"
            "        CASE WHEN g %% 50 = 0 THEN 'pre_labeled' ELSE 'approved' END,"
            "        now() - (g || ' seconds')::interval"
            " FROM generate_series(%(start)s, %(end)s) AS g",
            {"p": project_id, "start": have + 1, "end": n},
        )
    conn.commit()
    conn.execute("ANALYZE items")  # fresh statistics, so the planner sees the real sizes
    conn.commit()
    user_id = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
    if user_id is None:
        user_id = conn.execute("INSERT INTO users (name, role) VALUES ('Bench Reviewer',"
                               " 'reviewer') RETURNING id").fetchone()[0]
        conn.commit()
    else:
        user_id = user_id[0]
    return project_id, user_id


def time_query(conn, project_id: int, user_id: int) -> tuple[float, str]:
    times, first_plan_line = [], ""
    for _ in range(RUNS):
        rows = conn.execute("EXPLAIN (ANALYZE, FORMAT TEXT) " + CLAIM_SQL,
                            {"user": user_id, "project": project_id}).fetchall()
        conn.rollback()  # undo the claim the UPDATE just made
        lines = [r[0] for r in rows]
        times.append(float(next(l for l in lines if l.startswith("Execution Time"))
                           .split(":")[1].strip().split()[0]))
        # The line that reads the items table shows whether it scanned all of it.
        first_plan_line = next((l.strip() for l in lines
                                if "on items" in l and "Update" not in l), lines[0])
    return statistics.median(times), first_plan_line


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=50_000)
    args = parser.parse_args()

    with get_conn() as conn:
        project_id, user_id = ensure_data(conn, args.n)
        total = conn.execute("SELECT count(*) FROM items").fetchone()[0]
        conn.rollback()
        print(f"items in bench project: {args.n:,} (whole items table: {total:,}); "
              f"median of {RUNS} runs each")

        conn.execute("DROP INDEX IF EXISTS items_queue_idx")
        conn.commit()
        before, plan_before = time_query(conn, project_id, user_id)
        print(f"WITHOUT index: {before:.3f} ms   {plan_before}")

        conn.execute("CREATE INDEX items_queue_idx ON items (project_id, status, created_at)")
        conn.execute("ANALYZE items")
        conn.commit()
        after, plan_after = time_query(conn, project_id, user_id)
        print(f"WITH index:    {after:.3f} ms   {plan_after}")
        print(f"speed-up: {before / after:.1f}x")


if __name__ == "__main__":
    main()
