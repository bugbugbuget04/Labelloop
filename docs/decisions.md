# Decisions

Each real choice: options considered, what we picked, and why.

## M0: one new database connection per request (no pool yet)
- **Options:** (a) open a new connection in each request, (b) a connection pool
  (psycopg_pool) that reuses connections.
- **Picked:** (a). `get_conn()` in `app/db.py` calls `psycopg.connect` each time.
- **Why:** it is the simplest thing that works and keeps the SQL and the
  lifecycle (`with` closes it) easy to see while learning. A pool adds a package
  and lifecycle code.
- **Revisit:** if M3 measurements show connection setup dominating request time,
  or the concurrency test (M2) needs many simultaneous connections.

## M0: keep `httpx` and tolerate the Starlette deprecation warning
- **What pytest shows:** `StarletteDeprecationWarning: Using httpx with
  starlette.testclient is deprecated; install httpx2 instead.`
- **Options:** (a) keep `httpx` and leave the warning, (b) switch to `httpx2`.
- **Picked:** (a) for now. All tests pass (2 passed, 1 warning).
- **Why:** the warning is only about a future change in the test client, not
  about our code. Switching means adding a new package, and CLAUDE.md says to
  ask before adding any. I have not checked how `httpx2` differs, so that
  comparison is still to do.
- **Revisit:** if a later Starlette release makes this an error, or when we next
  review dependencies.

## M1: how to enforce "a label must be one of the project's labels"
- **Options:**
  - (A) check in Python before inserting
  - (B) a trigger on `annotations` / `reviews` that checks `label = ANY(projects.labels)`
  - (C) a `project_labels (project_id, label)` table, with `annotations` and
    `reviews` pointing at it through a foreign key
- **Picked:** C.
- **Why (Shezy's reasoning):** tested with "a project removes the label `bug`
  while 50 items are labeled `bug`". With A and B, those 50 rows keep a label
  that no longer exists and nothing warns us. With C, Postgres refuses to delete
  the label while rows still use it, because the foreign key blocks it. Correctness
  matters more than a simpler schema here.
- **Accuracy note:** B could also catch this if we added a second trigger on
  `projects`. That is more hidden procedural code to write and test, which is
  part of why C is simpler to trust.
- **Costs we accept:**
  - extra columns and joins (`annotations` carries `project_id` so a composite
    foreign key can stop an annotation using another project's label)
  - this **changes SPEC §4**: `projects.labels text[]` is replaced by the
    `project_labels` table
  - the spec's "at least 1 label per project" can no longer be a simple CHECK
    on one column; we will enforce it another way or note it as a known gap

## M1: what happens to labels when a project is deleted
- **Options:** `ON DELETE CASCADE` or the default (block the delete) on
  `project_labels.project_id`.
- **Picked:** CASCADE for `project_labels`.
- **Why (Shezy's reasoning):** labels have no meaning without their project.
  Annotations that use a label keep the default (no cascade), so a project that
  has labeled data cannot be deleted. The chain is: delete project -> cascade
  tries to delete its labels -> blocked by annotations that use them.
- **Note:** the default is `NO ACTION`, not `RESTRICT`. Both refuse the delete;
  they differ only in when the check happens inside a statement. Not important here.

## Known gap: "a project has at least 1 label"
- SPEC §4 wanted at least one label per project. After choosing `project_labels`
  (see above) that can no longer be a CHECK on one column.
- **Enforced in:** the API only. Create the project and its labels in one
  transaction and reject an empty list.
- **Gap:** this rule is not protected by the database. A direct SQL insert can
  create a project with zero labels, and deleting a project's last label is
  allowed. A trigger or deferred constraint could close it; not done in the MVP.

## M1: label and project-name case
- **Labels must be lowercase:** `CHECK (label = lower(label))` on
  `project_labels`. Otherwise `billing` and `Billing` would be two different
  labels, which would confuse reviewers, stats and the Claude labeler.
- **Project names stay case-sensitive (accepted):** `Support` and `support`
  can both exist. They are only display names, nothing else depends on them.

## M1: `in_review` requires a lock holder
- `items` has `CHECK (status <> 'in_review' OR locked_by IS NOT NULL)`.
  An item cannot be in review without someone holding it. Not in the SPEC;
  added so the database refuses a half-claimed row, which the queue relies on.

## M1: stricter AI/human annotation rule than the SPEC (Claude's addition, confirmed by Shezy)
- SPEC: "ai rows have no annotator; human rows must have one", confidence null for human.
- Implemented: that, plus **ai rows must have a confidence**. Reason: the labeler
  always returns one, and a failed Claude call produces no ai row at all
  (the item goes to human-only review).

## Known gap: the database cannot check that `reviewer_id` has the reviewer role
- `reviews.reviewer_id` is a foreign key to `users`, so it must be a real user,
  but any user (even an `annotator`) passes. The same applies to
  `annotations.annotator_id`.
- **Enforced in:** the API, which checks the caller's role before writing.
- **Gap:** a seed script or manual SQL can insert a review by a non-reviewer.
- **How it could be closed (not done):** add `UNIQUE (id, role)` on `users`,
  store the role on `reviews`, and use a composite foreign key plus
  `CHECK (reviewer_role IN ('reviewer','admin'))`. More columns for a rule the
  MVP does not need.

## M1: a lock always has both who and when
- `items` has `CHECK ((locked_by IS NULL) = (locked_at IS NULL))`. Both are
  set or both are empty, so the 10-minute expiry rule can never meet a lock
  with a holder but no time (or the reverse).

## M1: how "the same text" is decided (content_hash)
- **Picked:** `content_hash = sha256(text)` exactly as given (`app/hashing.py`).
  No trimming, no lower-casing.
- **Consequence:** `"Hi"`, `"hi"` and `"Hi "` count as three different items.
  Simple and predictable, but an upload with stray spaces can slip past the
  duplicate check.
- **Revisit:** when the M2 CSV upload exists, decide whether to trim whitespace
  before hashing (and store the trimmed text, so hash and text always agree).
- **Loose end:** `tests/helpers.py` still has its own copy of the hash code.

## M2: how the API commits (autocommit connection + `with conn.transaction()`)
- **Options:** (a) commit in the `get_db` dependency after `yield`, (b) each
  write endpoint wraps its writes in `with conn.transaction()` on an
  autocommit connection.
- **Picked:** (b).
- **Why:** per the FastAPI docs (checked with Context7), the code after `yield`
  runs *after the response is sent* in current FastAPI (installed 0.162), so (a)
  could answer "created" before the commit happens or fails. Also, on a normal
  psycopg connection, `transaction()` after any earlier query is only a
  savepoint and commits nothing (psycopg docs); autocommit avoids that trap,
  because the user lookup in `current_user` runs on the same connection first.
- **Cost:** every write endpoint must remember its `with conn.transaction()`.

## M2: project input is cleaned, not just checked
- Names are stripped; labels are stripped and lower-cased (`" Billing "` ->
  `"billing"`); blank labels, an empty list and duplicates after cleaning are
  rejected with 422. The database CHECKs stay as the safety net.

## M2: API tests commit real rows and clean up
- Each API test gets users and project names under a random `apitest-<hex>-`
  prefix; the fixture deletes everything with that prefix in a `finally`, so a
  failing test still cleans up. A separate Neon branch is a possible later upgrade.

## M2: CSV arrives as the plain request body (`Content-Type: text/csv`), not multipart
- **Options:** (a) multipart file upload (needs the new package `python-multipart`),
  (b) the CSV as the raw request body.
- **Picked:** (b).
- **Why:** no new dependency (CLAUDE.md: ask before adding one). The React upload
  page can send it with `fetch(url, { method: "POST", headers: { "Content-Type": "text/csv" }, body: file })`.
- **Trade-offs:** (1) a browser `<form>` with a file input won't work without
  JavaScript; (2) the upload carries no file name or extra form fields (the project
  id is already in the URL); (3) FastAPI does not limit a raw body, so we set our
  own limit (5 MB -> 413) and require the header (otherwise 415). Multipart streams
  large files to disk; ours reads the whole body into memory, fine for CSVs of this size.
- **Revisit:** if uploads of tens of MB are needed.

## M2: item text is trimmed before hashing AND before storing (supersedes "exact sha256")
- **Picked:** `normalize_text` in `app/hashing.py` = `text.strip()`. `content_hash`
  hashes the normalized text; every writer (upload, seed, test helpers) stores
  `normalize_text(text)`. Case is kept; spaces inside are kept.
- **Why:** `"Hi"` and `"Hi "` were two items. One shared function means upload,
  seed and tests cannot disagree; storing the trimmed text means hash and text
  always describe the same string.
- **Not covered:** `"a  b"` vs `"a b"` (inner spaces) and `"Hi"` vs `"hi"` are still different.
- **Loose end closed:** `tests/helpers.py` no longer has its own hash code.

## M2: prelabel design
- **Audit:** one `audit_log` row per item (`entity='item'`, `action='prelabel'`,
  payload = label, confidence, labeler name). More rows, but the log's job is to
  trace one item's history.
- **Database guard against double labeling:** partial unique index
  `annotations_one_ai_per_item ON annotations (item_id) WHERE source = 'ai'`
  (a human may still add their own annotations). Applied with `apply_schema.py --reset`
  + `seed.py` (dev data only; the reset script refused to run unless only demo data was present).
- **Two prelabel runs at once:** the endpoint takes its items with
  `FOR UPDATE SKIP LOCKED`, so the second run skips rows the first holds.
- **Speed:** three batched statements (annotations, status update, audit rows),
  not three per item, because every statement is a network trip to Neon.
  `?limit=` (default 500, max 5000) keeps one request short; the reply says how many
  are `remaining_pending`.
- **The labeler's answer is never trusted:** label must be one of the project's,
  confidence a number in 0..1, else the item is counted as `failed` and stays `pending`.
- **`LABELER` is now `Literal["mock","claude"]`:** any other value stops the app at start-up.
  `claude` answers 501 until M5.
- **Known limitation (accepted):** an item that keeps failing validation stays
  `pending` and is retried on every call. Worse, failed items sort first by id, so if
  `limit` or more items fail permanently, later items are never reached. The mock cannot
  fail, so this is not reachable today. M5 (SPEC §7: retry once, then mark the item for
  human-only review) removes it by moving failed items out of `pending`.

## M2: review queue and review step (Dec 18, 2026)
- **Claim = the SPEC section 5 query**, in `app/review.py` as `CLAIM_SQL`, so the API
  and the benchmark run the exact same SQL. `ORDER BY created_at, id`: the id breaks ties
  when many items share a timestamp (bulk uploads do).
- **Asking twice gives the same item back.** If a reviewer already holds an unexpired item
  in that project, `queue/next` returns it instead of locking a second one. Without this, a
  page refresh would quietly lock items nobody is looking at for 10 minutes.
- **Empty queue = 204 No Content**, not 404: the project exists, there's just nothing to do.
- **Review rules** (409 = the lock, 422 = the input):
  - only the reviewer holding an unexpired lock may review (409 otherwise);
  - `approve` stores the AI's label as `final_label`, so stats only ever compare two columns;
  - `correct` needs a label from the project, and not the AI's own (that's an approve);
  - `reject` = the item itself is unusable, so no `final_label`.
- **The label rule stays in the database.** A wrong `final_label` is caught by the foreign key
  `(project_id, final_label) -> project_labels`; the API only turns that error into a 422.
- **The item row is locked (`SELECT ... FOR UPDATE`) during a review**, so two clicks on
  Submit can't both pass the checks. `reviews.item_id UNIQUE` is the database's backstop.

## M3: stats and the queue index
- **Agreement % = approved / (approved + corrected).** Rejected items have no final label,
  and human-only items have no AI label, so neither can agree or disagree; they're counted
  separately (`by_status.rejected`, `human_only`).
- **Index `items (project_id, status, created_at)`**, matching the queue query's filter and
  order. Added to `schema.sql`; an existing database gets it from
  `db/migrations/001_queue_index.sql` (no data loss, unlike `apply_schema.py --reset`).
- **Finding from EXPLAIN:** the plan is a Bitmap Heap Scan plus a sort, not a straight
  index scan, because the query asks for two statuses (`pre_labeled` OR expired
  `in_review`). The index still skips the 49,000 rows that are already reviewed, which is
  where the time went. Possible next step, not done: split it into two queries so each can
  read the index in order.

## M4: frontend
- One page with three tabs (Review, Dashboard, Upload) and no router package: fewer
  dependencies, and nothing here needs separate URLs.
- "Who are you" is a dropdown filled from `GET /users` (public on purpose; the demo's stand-in
  for a login, the same known limitation as the `X-User-Id` header).
- A 409 on the review screen means the 10-minute lock ran out: the screen says so and loads
  the next item.
- CORS: the browser blocks calls from the Vercel site to the Render API unless the API lists
  that site in `ALLOWED_ORIGINS`.

## M5: Claude labeler
- **Retry once, then human-only (SPEC section 7).** If the labeler's answer fails
  `is_valid_result` twice, the item moves to `pre_labeled` with **no** AI annotation. It
  enters the review queue and the reviewer must use Correct (Approve is refused). This
  closes the M2 known limitation: a bad item can no longer sit in `pending` forever.
- **A bad answer is not the same as the service being down.** No key, network errors,
  rate limits and server errors raise `LabelerUnavailable`; the whole prelabel run then
  returns 503 and rolls back, so nothing is half-saved and it can simply be run again.
- **Model:** `claude-haiku-5-5` by default (SPEC section 7: small and cheap), set with
  `CLAUDE_MODEL`. `effort: low`, because one label is a short task.
- **Structured outputs** make Claude answer as `{"label", "confidence"}` with `label` limited
  to the project's labels, but the endpoint still checks every answer.
- **New package: `anthropic`** (the official SDK), only imported when `LABELER=claude`.
- **Deploy:** `render.yaml` (API on Render, free plan) + Vercel for `web/` + Neon for the
  database. Secrets are entered in Render's dashboard, never committed.

## Real login (replaces the X-User-Id header)

- **Passwords:** hashed with scrypt from Python's standard library (`app/passwords.py`), so
  there's no extra package. A random salt per password; only the hash is stored.
- **Sessions in the database, not signed tokens:** the cookie holds a random token and the
  `sessions` table holds its SHA-256 hash. Logging out deletes the row, so a stolen cookie
  stops working at once. Sessions last 7 days.
- **Cookie:** HttpOnly (page scripts can't read it), Secure (HTTPS only), SameSite=Lax
  (not sent on requests other sites start, which blocks CSRF).
- **Same site on purpose:** the site calls `/api/...` on its own address and Vercel passes
  those calls on to Render (`web/vercel.json`). A cookie set by a different site
  (onrender.com) would be a third-party cookie, which Safari and Chrome block.
- **Lockout:** 5 wrong passwords in a row lock the account for 15 minutes, even for the
  right password. Wrong password and unknown email give the same answer, and an unknown
  email still does the slow hash, so timing doesn't give it away. Known gap: a lock
  reveals that the email exists, and anyone can lock a known account (rate limits next).
- **Ownership:** `project_members` says who may see which project. Every project route
  calls `require_member`; a project or item you don't belong to answers 404, the same as
  one that doesn't exist. The creator of a project joins it; admins add others with
  `POST /projects/{id}/members`. The migration's first run gives every existing user
  every existing project, so nothing breaks on the live database.
