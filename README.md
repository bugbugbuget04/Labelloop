# LabelLoop

**AI labels your data first, a human reviews each label, and the system tracks how often the AI was right.**
Faster than labelling everything by hand, and every final label is still checked by a person.

**Live app:** https://labelloop-xi.vercel.app · **API docs:** https://labelloop-api.onrender.com/docs · **2-minute video:** _add link_ ([script](docs/demo-script.md))

_The API runs on Render's free plan, so the first visit after a quiet spell can take about a minute to wake it up._

_Add a screenshot of the review screen here once it is live._

## Walkthrough
1. **Upload:** an admin creates a project with its labels and uploads a CSV of texts. Duplicates are skipped.
2. **AI pre-label:** a labeler suggests one label per item with a confidence. The default is a free
   keyword labeler; set `LABELER=claude` to use Claude.
3. **Review:** reviewers get one item at a time and press **A** (approve), **C** (correct) or **R** (reject).
4. **Dashboard:** status counts, how often the AI agreed with the reviewer, and a table of which labels it mixes up.

Demo data: 200 synthetic support messages, and 300 real prompt + answer pairs from
[openbmb/UltraFeedback](https://huggingface.co/datasets/openbmb/UltraFeedback) (MIT) to grade as
helpful / partly helpful / unhelpful. See [data/README.md](data/README.md).

## Engineering decisions
- **Correctness rules live in the database**, not only in Python ([db/schema.sql](db/schema.sql)):
  - no duplicate items per project (unique content hash);
  - a label must be one of the project's labels (foreign key to `project_labels`);
  - AI labels have a confidence and no person, human labels have a person and no confidence;
  - at most one AI label per item, and one final review per item;
  - "correct" without a corrected label is impossible.
- **Two reviewers never get the same item.** The queue claims items with `FOR UPDATE SKIP LOCKED`:
  the first reviewer locks a row, the second skips it and takes the next. An item left open for
  10 minutes goes back on the pile. A test sends 25 reviewers at 20 items at the same instant and
  checks that 20 different items are handed out
  ([tests/test_review.py](tests/test_review.py)).
- **Real login and ownership checks.** Passwords are hashed with scrypt, the session cookie is
  HttpOnly, Secure and SameSite=Lax, five wrong passwords lock an account for 15 minutes, and every
  route checks the user belongs to the project ([app/auth.py](app/auth.py), [tests/test_auth.py](tests/test_auth.py)).
- **Every change writes an audit row in the same transaction**, so the log can never disagree with the data.
- **Never trust the AI.** Every label is checked against the project's labels; a bad answer is
  retried once, then the item goes to a human with no AI suggestion. If the AI service is down,
  the run stops and saves nothing, so it can be re-run.
- **Measured index speed-up:** the queue query on 50,000 items went from **4.8–5.3 ms to 0.9–1.2 ms
  (4–6x)** with an index on `(project_id, status, created_at)`
  ([docs/measurements.md](docs/measurements.md)).

More in [docs/decisions.md](docs/decisions.md).

## What broke
Real bugs and their fixes: [docs/what-broke.md](docs/what-broke.md).

## Stack
Python, FastAPI, PostgreSQL (Neon) with plain SQL through psycopg 3, pytest (63 tests),
React + TypeScript (Vite), Claude (optional labeler). Hosted on Render (API) and Vercel (screens).

## Run it on your laptop
```
python -m venv .venv
.venv/Scripts/activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # then put your database link in DATABASE_URL
python scripts/apply_schema.py
python scripts/seed.py
python scripts/seed.py --dataset ultrafeedback
uvicorn app.main:app --reload     # API on http://localhost:8000 (try /docs)
pytest -q
```
Screens: `cd web`, `npm install`, `npm run dev`, then open http://localhost:5173.

## Known limitations
- Login is email and password only: no sign-up page, no password reset, no two-factor. New users are added with `scripts/set_password.py`.
- Lockout is per account, so someone who knows an email can keep that account locked by guessing wrong. Rate limits per IP address are the next step.
- The role check (who may review) is in the API, not the database.

## If I joined your team: 30-60-90 days
- **30:** instrument label quality per labeler and per label; alert when agreement drops.
- **60:** review sampling: send only low-confidence AI labels plus a random sample of the rest to humans.
- **90:** image and audio items stored in S3, with the same queue and review flow.
