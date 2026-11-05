# LabelLoop lesson notes: M0 (setup) and M1 (schema)

Written for Shezy. Everything here comes from what we actually built and
decided; numbers are from `docs/measurements.md`. Goal: you can explain
SPEC sections 4 (data model), 5 (queue, still to come) and 9 (measurements)
without notes.

**How to study this:** read Part 1 once. Then for Parts 2-6, cover the text,
explain the section out loud in your own words, and check yourself. Do the
quiz in Part 8 last, answers are at the very end.

---

## Part 1: Glossary (in the order the words appeared)

### Setup and configuration
- **Environment variable:** a setting that lives outside the code, in the place
  the program runs. The same code can use different settings on your laptop
  and on a live server.
- **`.env` file:** a local file listing environment variables (`DATABASE_URL=...`).
  It holds secrets, so it is **never committed** (it is in `.gitignore`).
- **`.env.example`:** the same variable names with fake values. It *is*
  committed, so a stranger knows what to set without seeing your secrets.
- **Secret:** anything that grants access (a password, an API key, a connection
  string with a password in it). Git keeps history forever, so a committed
  secret is leaked; the only fix is to rotate it (reset the password).
- **Dependency / `requirements.txt`:** a package your code needs, and the file
  that lists them. CLAUDE.md rule: ask before adding one.
- **Virtual environment (`.venv/`):** a private folder of packages for this
  project only, so projects don't interfere with each other.
- **Fail fast:** crash immediately and clearly when something is wrong (a
  missing `DATABASE_URL`) instead of carrying on with a guess. We chose this
  over a default like `localhost`, which could silently point at the wrong
  database.
- **Pydantic / `pydantic-settings`:** a library that reads settings from
  environment variables and checks their types. `config.py` uses it.

### Web API
- **API:** a program other programs talk to over the network.
- **FastAPI:** the Python framework we use to build the API.
- **Endpoint:** one URL + method the API answers, like `GET /health`.
- **Health check:** an endpoint that answers "is the service alive and can it
  reach the database?".
- **HTTP status code:** the number in a reply. **200** = OK. **500** = our code
  is broken. **503** = Service Unavailable: the server is fine but something it
  depends on (the database) is temporarily down. A client may retry on 503.
- **`HTTPException`:** FastAPI's way to return an error status from inside code.
- **Connection pool:** a set of reusable database connections. We did **not**
  use one yet: each request opens its own connection (simplest; revisit in M3).

### Database basics
- **PostgreSQL (Postgres):** the database. **Neon:** the company hosting our
  Postgres online (free tier).
- **Connection string (`DATABASE_URL`):** one line holding the host, user,
  password and database name.
- **psycopg:** the Python library that talks to Postgres. We write plain SQL
  (no ORM) so the SQL stays visible.
- **Schema:** the full design of the tables and rules (`db/schema.sql`).
- **Table / row / column:** a table is a grid; each row is one record; each
  column is one field.
- **Primary key:** the column that identifies a row uniquely.
- **Identity column (`GENERATED ALWAYS AS IDENTITY`):** Postgres hands out the
  ids itself. The counter behind it is a **sequence**, and sequences are *not*
  rolled back, so ids can have gaps (a failed insert still uses up a number).
- **`timestamptz`:** a moment in time (not a local clock reading).
- **`jsonb`:** a column holding flexible JSON (used for `audit_log.payload`).
- **Index:** an extra lookup structure that makes certain searches fast. A
  primary key and a UNIQUE constraint build one automatically; a foreign key's
  columns are **not** indexed for you.
- **Hash (sha256) / `content_hash`:** a fixed-length fingerprint of a text.
  Same text gives the same hash. We store it to detect duplicates cheaply.

### Constraints (rules the database enforces)
- **Constraint:** a rule Postgres checks on every write, whoever writes (the
  API, a script, manual SQL, a future service).
- **`NOT NULL`:** the value must exist.
- **`DEFAULT`:** the value used when none is given (`status` defaults to `pending`).
- **`CHECK`:** a rule about the values inside one row. A CHECK *passes* when its
  result is "unknown" (which is what NULL gives), which is why `role` needs
  both `NOT NULL` and the CHECK.
- **`UNIQUE`:** no two rows may share these values.
- **Foreign key:** a value must match a row that exists in another table, and
  that row can't be deleted while something points at it.
- **Composite key (multi-column):** a key made of two columns together, like
  `(project_id, label)`. A foreign key may point at one, but only if there is a
  unique constraint on *exactly* those columns.
- **`ON DELETE CASCADE`:** deleting the parent row deletes the child rows too.
  The default (**`NO ACTION`**) refuses the delete instead.
- **Implication in a CHECK:** `CHECK (a <> 'x' OR b IS NOT NULL)` reads
  "if a is x, then b must be set".
- **`MATCH SIMPLE` (Postgres default):** if any column of a composite foreign
  key is NULL, the check is skipped. That is why an `approve` review may have
  no `final_label`.

### Transactions
- **Transaction:** a group of statements that succeed or fail together.
- **Commit / rollback:** save everything / undo everything.
- **`with get_conn() as conn:`:** commits if the block succeeds, rolls back if
  it raises, and closes the connection.
- **Savepoint (`conn.transaction()`):** a mini-transaction inside a bigger one.
  After an error Postgres marks the whole transaction **aborted** and every
  later statement fails; a savepoint undoes only the failing part.
- **Transactional DDL:** in Postgres, `CREATE TABLE` / `DROP TABLE` can be
  rolled back too. That is why a broken `schema.sql` can't leave the database
  half built.
- **`ON CONFLICT ... DO NOTHING`:** if the insert would break a UNIQUE rule,
  skip that row quietly instead of raising an error.
- **Idempotent:** safe to run twice with the same result (`seed.py`).

### Testing
- **pytest:** the test runner. **Assertion:** a check that must be true.
- **Fixture:** setup/teardown code a test receives as a parameter (`conn`).
  Code after `yield` runs when the test ends.
- **`conftest.py`:** the file where shared fixtures live.
- **`monkeypatch`:** temporarily replaces something during one test (we
  replaced `get_conn` with a function that raises, to simulate a dead database).
- **`pytest.raises(...)`:** the test passes only if that exact error happens.
- **Positive check:** also proving the *valid* version works, so a rule isn't
  just blocking everything.
- **Passing for the wrong reason:** a test where something else caused the
  failure. Fix: change one thing at a time, and assert the constraint name.

### Process words
- **Seed data:** demo data loaded for development. **Synthetic:** made up, not
  real customer data (the README must say so).
- **Known gap:** a rule we do not enforce in the database, written down
  honestly in `docs/decisions.md`.
- **Audit log:** a diary row for every change (built in M2).
- **Labeler:** the pluggable AI that suggests labels (mock first, Claude later).

---

## Part 2: M0, what we built and why

**The request path of `GET /health`:** browser -> FastAPI -> `health()` ->
`get_conn()` opens a connection -> `SELECT 1` -> reply `{"status":"ok","db":true}`.
If psycopg raises, we return **503** with `database unreachable`.

| File | Job |
|---|---|
| `app/config.py` | reads `DATABASE_URL` and `LABELER` from the environment; no default for the URL (fail fast) |
| `app/db.py` | `get_conn()`: opens one new connection |
| `app/main.py` | the FastAPI app and `/health` |
| `tests/test_health.py` | happy path + the 503 path |
| `.env` / `.env.example` | real secrets (ignored) / fake template (committed) |

**Lines worth being able to explain**
- `except psycopg.Error` (not a bare `except`): only database errors become 503;
  a typo in our own code still shows as a real error.
- `raise HTTPException(...) from None`: keeps the log clean (no "during
  handling of the above exception..." chain).
- `monkeypatch.setattr("app.main.get_conn", broken)` patches the name **where it
  is used** (`app.main`), because `from app.db import get_conn` copied the
  name into `main.py`. Patching `app.db.get_conn` would change nothing.

**Notes:** CLAUDE.md says Python 3.12; this machine runs 3.14.5 and everything
works. A `StarletteDeprecationWarning` about `httpx` appears in every run; we
kept `httpx` for now (decision recorded).

---

## Part 3: M1, the data model (SPEC section 4)

Seven tables. Read each as a sentence.

| Table | One row is... | Notable rules |
|---|---|---|
| `users` | a person | `role` in annotator/reviewer/admin; name not blank, **not unique** (people share names; `id` identifies) |
| `projects` | a labeling job | name unique + not blank (case-sensitive, accepted) |
| `project_labels` | one allowed label of one project | PK `(project_id, label)`; label not blank **and lowercase**; `ON DELETE CASCADE` from `projects` |
| `items` | one text to label | `status` is one of 6 values; `UNIQUE (project_id, content_hash)`; `UNIQUE (id, project_id)`; lock fields |
| `annotations` | one label suggestion (AI) or human label | source/annotator/confidence shape rule; two composite foreign keys |
| `reviews` | the one final human decision for an item | `item_id` UNIQUE; `correct` requires `final_label`; composite foreign keys |
| `audit_log` | one change event | `entity_id` is **not** a foreign key (it points at different tables); `actor_id` may be NULL (AI actions) |

**Item life cycle:** `pending` -> `pre_labeled` (AI suggested) -> `in_review`
(a reviewer holds it) -> `approved` / `corrected` / `rejected`.

---

## Part 4: Every rule, what it stops, and the test that proves it

| Rule | It stops | Proof |
|---|---|---|
| `UNIQUE (project_id, content_hash)` | the same text twice in one project (same text in another project is fine) | the duplicate-item test |
| `role` CHECK + NOT NULL | a user with role `boss` (and a NULL role) | the bad-role test, and the `boss` experiment |
| `status` CHECK | a typo status like `aproved` | the bad-status test |
| `status <> 'in_review' OR locked_by IS NOT NULL` | an item "in review" that nobody holds | the in_review-without-lock test |
| `(locked_by IS NULL) = (locked_at IS NULL)` | a lock with a holder but no time, or the reverse | `test_lock_needs_both_who_and_when` |
| `reviews.item_id UNIQUE` | two final reviews for one item | the second-review test |
| annotation shape CHECK | AI+person, human without person, AI without confidence, human with confidence | the annotation-source test (four bad cases) |
| `UNIQUE (id, project_id)` | nothing by itself: it makes the pair a legal foreign-key target | needed by the foreign-key tests below |
| FK `(item_id, project_id) -> items(id, project_id)` | an annotation lying about which project its item is in | foreign-key test, "wrong project" case |
| FK `(project_id, label) -> project_labels` | a label that isn't this project's (insert), and deleting a label in use (delete) | foreign-key test, "other project's label" case; the delete-label-in-use test |
| `correct` needs `final_label` CHECK | "corrected" with no right answer saved | the correct-without-label test |
| FK `(project_id, final_label)` on reviews | a `final_label` that isn't valid for the project, even though it is present | `test_review_final_label_must_belong_to_project` (asserts `reviews_project_id_final_label_fkey`) |

**CHECK vs FK, the question that closed M1:** the CHECK on `reviews` only says
a label must be *present*; the foreign key says it must be *real for this
project*. `correct` + `billing` in a project that only has `bug`/`other`
passes the CHECK and is refused by the foreign key.

---

## Part 5: The decisions (and the reasoning, so you can defend them)

| Decision | Options | Picked | Why |
|---|---|---|---|
| Connection handling | new per request / pool | new per request | simplest; revisit if M3 numbers show setup cost |
| `httpx` warning | keep / switch to `httpx2` | keep | no new package without asking; warning is about a future change |
| Label validation | Python / trigger / `project_labels` + FK | **`project_labels` + FK** | tested with "remove `bug` while 50 items use it": A and B leave 50 orphaned rows, FK blocks it |
| Project delete | cascade / block | cascade for labels | labels mean nothing without their project; annotations still block it |
| Label case | free / lowercase | lowercase CHECK | `billing` vs `Billing` would be two labels |
| "At least 1 label" | CHECK / API | **API only (known gap)** | no longer a one-column CHECK after `project_labels` |
| Reviewer role | DB / API | **API only (known gap)** | needs extra columns for a rule the MVP doesn't need |
| AI confidence | optional / required | required | the labeler always returns one; failed Claude calls produce no AI row |
| Same text | trim+lower / exact | exact sha256 | simple; revisit in M2 upload |
| Queue index | create now / later | **later (M3)** | M3 needs a "before" `EXPLAIN ANALYZE` without it |

Also: this **changed SPEC section 4** (`projects.labels text[]` was replaced
by the `project_labels` table). Be ready to say why.

---

## Part 6: The tooling you wrote

- **`scripts/apply_schema.py`:** reads `schema.sql`, runs it in one
  transaction. `--reset` drops all tables first (destructive, opt-in). It
  needs `sys.path.insert(...)` because running a script puts `scripts/` on
  the import path, not the project root.
- **`scripts/make_seed_csv.py`:** one-off generator; templates + slots; fixed
  random seed (42) so the file is reproducible; 200 unique rows, 40 per label.
- **`scripts/seed.py --n N`:** project + labels + users + items in one
  transaction; safe to re-run (`ON CONFLICT DO NOTHING`; users looked up by
  name first because names aren't unique).
- **`tests/conftest.py`:** the `conn` fixture rolls back everything, so tests
  never leave data in Neon.
- **`tests/helpers.py`:** `make_user`, `make_project`, `make_item`,
  `make_review`, `make_annotation`: valid rows, so each test breaks one rule.

---

## Part 7: What broke, and measurements

**What broke** (`docs/what-broke.md`): editing `schema.sql` broke it three
times: a lone `-` replacing a comment header (`syntax error at or near "-"`),
a comment swallowing a `CREATE TABLE`, and a truncated paste (`syntax error at
end of input`). Lesson: run `apply_schema.py` after **every** edit, and keep
the file in git.

**Measurements** (real, `docs/measurements.md`)
- M0: 2 passed in 2.29s.
- M1: **11 passed**, 1 warning, in 10.21s / 10.83s / 11.41s (three runs, remote Neon).
- An earlier run of 8 tests took 31.53s; cause not investigated.
- Seed: 200 items inserted on the first run; 0 inserted / 200 skipped on the second.
- Database after seeding: 1 project, 5 labels, 3 users, 200 pending items.

---

## Part 8: Self-quiz (answers below)

1. What is an environment variable, and why isn't `.env` committed?
2. Why 503 and not 500 when the database is down?
3. Why is `database_url` without a default?
4. Why must `monkeypatch` patch `app.main.get_conn`?
5. Why does a failed statement need `conn.transaction()` around it in a test?
6. Why do ids have gaps, and why don't tests care?
7. `id` is already unique. Why `UNIQUE (id, project_id)`?
8. Give the four bad annotation combinations.
9. CHECK vs foreign key: which one refuses `correct` + a label from another project?
10. Why does `role` need both NOT NULL and a CHECK?
11. Why is the queue index missing from `schema.sql`?
12. What happens to a half-broken `schema.sql` when applied, and why?
13. Name two known gaps and say where each is enforced instead.
14. What does `ON CONFLICT DO NOTHING` rely on?

### 60-second interview version
"LabelLoop has seven tables. Items carry a status, a content hash that is
unique per project to block duplicate uploads, and lock fields for the review
queue. Allowed labels live in their own table, and annotations and reviews
point at it with composite foreign keys, so a label can only be one the
project allows, and a label in use can't be deleted. I picked that over a
Python check or a trigger because it's the only option where Postgres
itself blocks the delete. Where I couldn't enforce a rule in the database,
like 'a project has at least one label', I wrote it down as a known gap."

---

## Coming in M2 (not built yet)
The API endpoints, the pre-label step, and the review queue claim using
`FOR UPDATE SKIP LOCKED`, plus the rule that every write inserts its
`audit_log` row **in the same transaction**. The SPEC section 5 query is the
hardest part of the project.

---

## Answers to the quiz
1. A setting outside the code, so the same code runs with different settings
   in different places. `.env` holds secrets (the Neon password); git history
   is permanent, so a committed secret must be treated as leaked.
2. 500 means our code broke; 503 means a dependency is temporarily down, so
   retrying may work and monitoring can tell the two apart.
3. A missing URL should stop the app with an error naming the setting, not
   silently use a default that might point at the wrong database.
4. `main.py` copied the name with `from ... import`, and `health()` looks it up
   there. Patching `app.db` would not change what `main` sees.
5. After an error Postgres aborts the whole transaction and every later
   statement fails; the savepoint undoes only the failing statement.
6. Sequences aren't rolled back, so a failed or rolled-back insert still uses
   a number. Tests only check relationships, never specific ids.
7. A foreign key's target columns must be unique exactly together; this makes
   the pair `(id, project_id)` a legal target so annotations/reviews can prove
   an item belongs to a project.
8. AI with an annotator; human without an annotator; AI without a confidence;
   human with a confidence.
9. The foreign key. The CHECK only asks whether a label is present.
10. A CHECK passes on NULL (unknown), so NOT NULL is what rejects a missing role.
11. M3 measures the queue query before and after the index; creating it now
    would destroy the "before" number.
12. Nothing is created: the whole run is one transaction, and Postgres can
    roll back DDL (even a `--reset` drop is undone).
13. "At least one label per project": the API. "Reviewer has the reviewer
    role": the API. (Also: same-text matching only exact text.)
14. The UNIQUE constraint named in the brackets, `(project_id, content_hash)`.
