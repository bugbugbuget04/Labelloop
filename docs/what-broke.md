# What broke

Real bugs only: what happened, the cause, the fix.

## M1: editing `db/schema.sql` broke it three times
Same root cause each time: hand-editing the file (mostly comment headers, then a
whole-file paste) without applying it straight afterwards. `apply_schema.py` is
what exposed each one. Only the first and third were seen by Claude directly.

1. **Lone `-` where a comment header was** (seen by Claude, 2026-11-05)
   - **Symptom:** `psycopg.errors.SyntaxError: syntax error at or near "-"`, `LINE 68: -`
   - **Cause:** the line `-- reviews: ...` was shortened to one dash, so SQL read it as a minus sign.
   - **Fix:** Shezy restored it as a `--` comment.
2. **A comment swallowing a `CREATE TABLE`** (reported by Shezy; not seen by Claude)
   - **Cause (as reported):** a header edit merged a comment with the line below it,
     and SQL ignores everything after `--` on a line, so the statement vanished.
3. **Truncated paste** (seen by Claude, 2026-11-05)
   - **Symptom:** the file ended at line 74 inside `reviews` (`reviewer_id  bigint`,
     no newline); `apply_schema.py` failed with `syntax error at end of input`.
   - **Cause:** the file was cut off while pasting.
   - **Fix:** Claude restored the rest of `reviews` and `audit_log` from the agreed
     design. A `diff` against a copy of the truncated file showed only line 74
     onward changed. `python scripts/apply_schema.py` then printed `schema applied`
     and all 7 tables exist.
- **Lesson:** run `apply_schema.py` after every schema edit. The project is not a
  git repository, so there was no history to restore from; the file was only
  recoverable because the design was written down.
