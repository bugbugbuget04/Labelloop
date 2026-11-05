# LabelLoop: Build Spec

## 1. The problem
Teams training AI models need large amounts of labeled data, and **correctness
matters**: a wrong label teaches the model the wrong thing. AI can pre-label data
quickly but makes mistakes; humans are accurate but slow. The bottleneck is
**human review throughput without losing correctness**.

LabelLoop: **AI labels first → a human reviews → the system tracks quality.**

## 2. Scope
**MVP (must ship)**
- Projects with a fixed set of allowed labels
- Bulk upload of text items (CSV)
- AI pre-labeling (mock labeler by default; Claude optional)
- A review queue that two reviewers can use at once without ever getting the same item
- Review actions: approve / correct / reject
- Stats: counts by status, AI-vs-human agreement %, per-label confusion
- Audit log of every change
- React review screen + stats dashboard
- Deployed live, plus a README proof page

**Stretch (only after the MVP is live)**
- Real login (replaces the demo `X-User-Id` header)
- Two-annotator agreement (two humans label the same item)
- Deploy on AWS (App Runner or EC2 + RDS)
- Image items stored in S3

**Out of scope:** payments, multi-tenant orgs, mobile app.

## 3. Demo dataset
About 200 synthetic customer-support messages (e.g. "I was charged twice this month"),
generated once into `data/seed.csv` and clearly labeled *synthetic* in the README.
Labels: `billing`, `bug`, `feature_request`, `account`, `other`.

## 4. Data model (`db/schema.sql`)

```
users        id · name · role ∈ {annotator, reviewer, admin} · created_at
projects     id · name (unique) · labels text[] (≥1 label) · created_at
items        id · project_id → projects · text · content_hash · status · locked_by → users
             · locked_at · created_at
             status ∈ {pending, pre_labeled, in_review, approved, corrected, rejected}
             UNIQUE (project_id, content_hash)          -- no duplicate uploads
annotations  id · item_id → items · source ∈ {ai, human} · annotator_id → users (null for ai)
             · label · confidence (0–1, null for human) · created_at
             CHECK: ai rows have no annotator; human rows must have one
reviews      id · item_id → items (UNIQUE: one final review per item) · reviewer_id → users
             · decision ∈ {approve, correct, reject} · final_label · note · created_at
             CHECK: decision = correct ⇒ final_label is not null
audit_log    id · entity · entity_id · action · actor_id · payload jsonb · created_at
```

**Indexes**
- `items (project_id, status, created_at)`: powers the review queue
- `annotations (item_id)`, `reviews (reviewer_id)`

**Known design question to discuss (don't just decide):** a label must be one of the
project's labels. Enforce it in Python, in a trigger, or with a `project_labels` table
plus a foreign key? Write the trade-off in `docs/decisions.md`.

## 5. The review queue (the hardest part)
Claiming the next item must be safe when two reviewers click "next" at the same moment:

```sql
UPDATE items
SET status = 'in_review', locked_by = %(user)s, locked_at = now()
WHERE id = (
  SELECT id FROM items
  WHERE project_id = %(project)s
    AND (status = 'pre_labeled'
         OR (status = 'in_review' AND locked_at < now() - interval '10 minutes'))
  ORDER BY created_at
  LIMIT 1
  FOR UPDATE SKIP LOCKED
)
RETURNING *;
```
- `FOR UPDATE` locks the chosen row; `SKIP LOCKED` makes the other reviewer take the
  next free row instead of waiting.
- The 10-minute rule frees items a reviewer opened and abandoned.
- **Test:** 20 parallel claims → 20 different items, no duplicates.

## 6. API (FastAPI)
| Method | Path | Does |
|---|---|---|
| GET | `/health` | DB reachable? |
| POST | `/projects` | Create project with labels |
| POST | `/projects/{id}/items` | Upload CSV of texts (skips duplicates, reports counts) |
| POST | `/projects/{id}/prelabel` | Run the labeler on pending items |
| POST | `/projects/{id}/queue/next` | Claim the next item to review (section 5) |
| POST | `/items/{id}/review` | approve / correct / reject (must hold the lock) |
| GET | `/projects/{id}/stats` | Counts, agreement %, confusion table |
| GET | `/items/{id}` | Item with its annotations and review |

Demo identity: an `X-User-Id` header. Document it as a known limitation.
Every write also inserts an `audit_log` row **in the same transaction**.

## 7. Labeler interface
```python
class Labeler(Protocol):
    def label(self, text: str, labels: list[str]) -> tuple[str, float]: ...
```
- `MockLabeler`: keyword rules ("charged" → billing). Free and deterministic, used in tests.
- `ClaudeLabeler`: asks Claude to pick exactly one label and return JSON
  `{"label": ..., "confidence": ...}`. Validate the output; on bad output, retry once,
  then mark the item for human-only review. Use a small, cheap model.

## 8. Frontend (`web/`)
- **Review screen:** the text, the AI label + confidence, and buttons
  Approve (A) / Correct (C + dropdown) / Reject (R). Keyboard shortcuts. Auto-loads the next item.
- **Dashboard:** status counts, AI-vs-human agreement %, a confusion table, items reviewed per reviewer.
- **Upload page:** create a project, upload a CSV, run pre-labeling.

## 9. Measurements to capture (real numbers only → `docs/measurements.md`)
1. Queue query on 50,000 items: `EXPLAIN ANALYZE` **before and after** the index.
2. Concurrency test: N parallel claims → N unique items.
3. Mock vs Claude labeler: agreement with human review on the same 100 items (if a Claude key is available).
4. Test count and pass rate.

## 10. Milestones (each ends with "explain it" questions)

**M0: Setup (1–2 h).** Repo, `.env`, Neon database, FastAPI `/health`, first passing test.
- *Explain it:* What is an environment variable, and why aren't secrets committed?

**M1: Schema (2–3 h).** `schema.sql`, apply script, seed script, constraint tests
(e.g. inserting a duplicate item fails).
- *Explain it:* What does each CHECK and UNIQUE protect against? What's a foreign key?

**M2: Core API (4–6 h).** Projects, upload, mock pre-label, queue claim, review, audit log, tests incl. concurrency.
- *Explain it:* Walk through `FOR UPDATE SKIP LOCKED`. Why must the audit row be in the same transaction?

**M3: Stats + performance (2–3 h).** Stats endpoint; seed 50k rows; measure the queue query before/after the index.
- *Explain it:* What did EXPLAIN show before vs after, and why did the index help?

**M4: Frontend (4–6 h).** Review screen, dashboard, upload page.
- *Explain it:* How does the React page talk to the API? What happens on a 409 error?

**M5: Claude + deploy (3–4 h).** Optional Claude labeler; API on Render, DB on Neon, frontend on Vercel.
- *Explain it:* What happens when Claude returns an invalid label?

**M6: Proof page (2 h).** README in the structure below, a 2-minute demo video, LinkedIn post, a message to Rightfit.

## 11. Proof page (README) outline
1. One-line problem, in the company's language
2. **Live app · GitHub · 2-minute video** links at the top
3. Walkthrough: upload → AI pre-label → review → dashboard (screenshots)
4. Engineering decisions: schema diagram, data-integrity rules, queue locking, measured index speed-up
5. What broke (from `docs/what-broke.md`)
6. If I joined: a 30-60-90 day plan (instrument quality → review sampling → media/S3 pipeline)

## 12. Definition of done
- Live URL works for a stranger in under 30 seconds
- `pytest` green, including the concurrency test
- Every number in the README comes from `docs/measurements.md`
- Shezy can explain sections 4, 5 and 9 without notes
