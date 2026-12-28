# What was built for M2 to M6, in plain words

Read this once, then try the check questions at the end without looking.

## M2: the review queue (`app/review.py`)
- **`claim_next`** gives a reviewer the next item. First it checks whether this reviewer
  already holds one (so a page refresh doesn't lock a second item). Otherwise it runs
  `CLAIM_SQL`, the query from SPEC section 5:
  - the inner `SELECT` finds the oldest item that is waiting (`pre_labeled`), or one whose
    reviewer walked away more than 10 minutes ago;
  - `FOR UPDATE` locks that row; `SKIP LOCKED` makes a second reviewer skip it instead of waiting;
  - the outer `UPDATE` marks it `in_review` and writes who has it and since when.
- **`POST /items/{id}/review`** saves the decision. It first locks the item row
  (`SELECT ... FOR UPDATE`) and checks that *you* hold it and the 10 minutes haven't run out
  (otherwise 409). Then it writes the review, unlocks the item, sets its new status and writes
  the audit row, all in one transaction.
- **`GET /items/{id}`** shows one item with its AI label and its review.
- **The concurrency test** starts 25 threads, each with its own database connection, makes them
  all wait at a `Barrier`, then lets them claim at the same instant. 20 items, so 20 must get
  different items and 5 must get nothing. With `FOR UPDATE` removed, the test failed with 25
  claims, which proves the test can catch the bug.

## M3: stats and the index (`app/stats.py`, `scripts/benchmark_queue.py`)
- **Agreement %**: of the items where both the AI and a human gave a label, how often they
  matched. Approve counts as a match, correct as a miss.
- **Confusion table**: one row per (AI label, final label) pair with a count. The diagonal is
  where they agreed.
- **The index** on `items (project_id, status, created_at)` is like a book's index: Postgres can
  jump to the waiting items of one project instead of reading all 50,000 rows. Measured:
  about 5 ms down to about 1 ms.

## M4: the screens (`web/`)
- `src/api.ts`: every call to the API, in one place. It sends calls to `/api`, and the browser adds the login cookie by itself.
- `src/pages/Review.tsx`: shows the item and the AI's guess; A, C and R keys work.
- `src/pages/Dashboard.tsx`: the stats as tiles and tables.
- `src/pages/Upload.tsx`: create a project, upload a CSV, run pre-labelling.

## M5: Claude labeler and deploy
- `ClaudeLabeler` in `app/labelers.py` asks Claude (a small, cheap model) to choose one of the
  project's labels and answer as JSON. Bad answer: retried once, then the item goes to a human
  with no AI label. Service down: the run stops with 503 and saves nothing.
- `render.yaml` tells Render how to run the API. Vercel runs `web/`.

## Check questions
1. Two reviewers click Next at the same moment. Walk through what `FOR UPDATE SKIP LOCKED` does.
2. Why does the review endpoint return 409 and not 422 when your lock ran out?
3. Why are rejected items left out of the agreement %?
4. The EXPLAIN plan with the index says "Bitmap Heap Scan", not "Index Scan". Why? (Hint: the OR.)
5. What happens when Claude returns a label that isn't in the project's list?
