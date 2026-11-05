# LabelLoop: instructions for Claude Code

LabelLoop is a small AI-assisted annotation and human-review system. The full plan
is in `SPEC.md`; read it before any work.

## Who you're working with
Shezy is a final-year AI & ML student. He can read, change and debug Python, but he
is still learning to write it from scratch, and he hasn't used Postgres, FastAPI or
React before. **This project is his proof of work for engineering interviews, so he
must understand every line that ships.**

## Teaching mode (always on)
1. **Plan first, in plain words.** Before writing code for a step, say in 3–6 short
   lines what you'll build and why. Wait for Shezy's "go".
2. **Small steps.** One milestone task at a time (see SPEC.md). Never build ahead.
3. **Explain after writing.** For each new file, explain the important lines in plain
   English: what they do and why they're there. Skip the obvious boilerplate.
4. **One check question.** End each task with one question Shezy should be able to
   answer (e.g. "Why does the queue query use SKIP LOCKED?"). If his answer is shaky,
   explain again in a different way.
5. **Let him type sometimes.** For small functions (under ~15 lines), offer to let
   Shezy write it first and then review his attempt.
6. **Record decisions and failures** as they happen:
   - `docs/decisions.md`: each real choice, the options considered, and why
   - `docs/what-broke.md`: each real bug, its cause and its fix (never invented)
   - `docs/measurements.md`: real numbers only (query timings, test counts, row counts)

## Stack
- Python 3.12, FastAPI, Pydantic, psycopg 3 (plain SQL, no ORM, so the SQL is visible)
- PostgreSQL (Neon free tier), schema in `db/schema.sql`
- pytest for tests
- Frontend: React + TypeScript with Vite, in `web/`
- AI pre-labeling: a pluggable labeler. `LABELER=mock` (free, default) or
  `LABELER=claude` (needs `ANTHROPIC_API_KEY`)

## Rules
- Tests come with every API change. `pytest` must pass before a task counts as done.
- Every database rule that protects correctness lives in the database (constraints),
  not only in Python.
- Secrets live in `.env`, which is git-ignored. Commit `.env.example` instead.
- Shezy is on Windows: write paths with forward slashes in commands. Prefer
  cross-platform commands.
- Keep dependencies few. Ask before adding any new package.
- Be cost-aware: don't re-read large files you've already read, and don't run
  long exploratory searches.

## Commands
- Run API: `uvicorn app.main:app --reload`
- Run tests: `pytest -q`
- Apply schema: `python scripts/apply_schema.py`
- Seed data: `python scripts/seed.py --n 200` (or `--n 50000` for the index benchmark)
- Frontend: `cd web && npm run dev`
