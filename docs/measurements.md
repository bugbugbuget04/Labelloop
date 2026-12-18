# Measurements

Real numbers only, with the date and how they were measured.

## M0: test count
- **Date:** 2026-11-05
- **Command:** `.venv/Scripts/python -m pytest -q` (run by Claude, not copied from chat)
- **Result:** 2 passed, 1 warning in 2.29s (`test_health_ok`, `test_health_db_down`)
- **Warning:** StarletteDeprecationWarning about `httpx` (see decisions.md)
- **Python:** 3.14.5

## M1: test suite and seed data
- **Date:** 2026-11-06. All runs by Claude with `.venv/Scripts/python -m pytest -q`
  against the Neon database (remote), Python 3.14.5.
- **Result:** 11 passed, 1 warning (the `httpx` deprecation, see decisions.md), in
  **10.21s, 10.83s, 11.41s** (three consecutive runs).
- **Earlier, different test count:** 8 passed in 31.53s on 2026-11-05 (Claude, `--durations=5`;
  slowest test `test_annotation_source_rules` at 7.48s). The cause of the 3x gap
  to today's runs was not investigated; it may be network or Neon start-up, but
  that is a guess.
- **Cleanup check:** 0 projects named `test-%` left in the database after the
  runs, so the rollback fixture works.
- **Seed:** `python scripts/seed.py --n 200` run twice. Re-run result: 0 inserted,
  200 skipped. Database afterwards: 1 project (`demo-support`, id 50), 5 labels,
  3 users (annotator, reviewer, admin), 200 items, all `pending`.

## M2–M5: test suite (Dec 18, 2026)
- **Command:** `pytest -q`, run by Claude in a cloud container against a local
  PostgreSQL 16 (not Neon), Python 3.13.
- **Result:** 63 passed in 3.98s. Before this work: 37 passed (same machine).

## M2: concurrency test (`test_20_parallel_claims_get_20_different_items`)
- 25 reviewers, each on their own connection, released at the same instant by a
  `threading.Barrier`, claim from 20 queued items.
- **With the real query:** 20 different items claimed, 5 got nothing. Passed.
- **Check that the test can fail** (code changed temporarily, then restored):
  - query with no `FOR UPDATE` at all: **25 claims for 20 items**, so some items went
    to two reviewers. The test failed, as it should.
  - query with `FOR UPDATE` but no `SKIP LOCKED`: the test still passed on this fast local
    database. `SKIP LOCKED`'s benefit is that the second reviewer doesn't wait; that
    wasn't measurable here.

## M3: queue query on 50,000 items, without vs with the index
- **Command:** `python scripts/benchmark_queue.py` (median of 7 `EXPLAIN ANALYZE` runs each,
  every run rolled back). Local PostgreSQL 16 in a cloud container, Dec 18, 2026.
- **Data:** one project with 50,000 items: 1,000 waiting (`pre_labeled`), 49,000 `approved`.
- **Run 1:** without 4.832 ms (Seq Scan on items) → with 1.162 ms (Bitmap Heap Scan): 4.2x
- **Run 2:** without 5.300 ms (Seq Scan on items) → with 0.914 ms (Bitmap Heap Scan): 5.8x
- **Not yet measured on Neon.** Run the script there and add the numbers; network time to
  Neon is not part of these figures (Execution Time only).

## M5: mock vs Claude agreement
- Not measured yet: needs an `ANTHROPIC_API_KEY` (a few cents for 100 items).
