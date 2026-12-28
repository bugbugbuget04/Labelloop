-- Real login (replaces the X-User-Id demo header). Safe to run twice.

ALTER TABLE users ADD COLUMN IF NOT EXISTS email text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS failed_logins integer NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN IF NOT EXISTS locked_until timestamptz;
CREATE UNIQUE INDEX IF NOT EXISTS users_email_key ON users (email);

-- One row per logged-in browser. We store a hash of the cookie's token, never the token,
-- so a leaked database copy can't be used to log in.
CREATE TABLE IF NOT EXISTS sessions (
    token_hash  text PRIMARY KEY,
    user_id     bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions (user_id);

-- Who may see and work on which project (the "do you own this record?" check).
-- First run only: everyone already in the database keeps access to every existing project,
-- so nothing breaks. Later runs must NOT do this, or every redeploy would hand every user
-- every new project.
DO $$
BEGIN
    IF to_regclass('public.project_members') IS NULL THEN
        CREATE TABLE project_members (
            project_id  bigint NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
            user_id     bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            PRIMARY KEY (project_id, user_id)
        );
        CREATE INDEX project_members_user_idx ON project_members (user_id);
        INSERT INTO project_members (project_id, user_id)
            SELECT p.id, u.id FROM projects p CROSS JOIN users u;
    END IF;
END $$;
