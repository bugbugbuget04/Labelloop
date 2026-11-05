# Measurements

Real numbers only, with the date and how they were measured.

## M0: test count
- **Date:** 2026-11-05
- **Command:** `.venv/Scripts/python -m pytest -q` (run by Claude, not copied from chat)
- **Result:** 2 passed, 1 warning in 2.29s (`test_health_ok`, `test_health_db_down`)
- **Warning:** StarletteDeprecationWarning about `httpx` (see decisions.md)
- **Python:** 3.14.5
