-- M3: add the review-queue index to a database created before it was in schema.sql.
-- Safe to run more than once. Run: python scripts/run_sql.py db/migrations/001_queue_index.sql
CREATE INDEX IF NOT EXISTS items_queue_idx ON items (project_id, status, created_at);
