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
