-- LabelLoop schema. Rules that protect correctness live here, not only in Python.

-- users
CREATE TABLE users (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        text NOT NULL CHECK (btrim(name) <> ''),
    role        text NOT NULL CHECK (role IN ('annotator', 'reviewer', 'admin')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    -- login (db/migrations/002_login.sql adds these to an older database)
    email          text,                       -- stored lowercase by the API
    password_hash  text,                       -- scrypt; NULL = can't log in yet
    failed_logins  integer NOT NULL DEFAULT 0, -- wrong passwords in a row
    locked_until   timestamptz                 -- set after too many wrong passwords
);
CREATE UNIQUE INDEX users_email_key ON users (email);
-- Names are not UNIQUE: two real people can share a name (e.g. two "Rahul"s); the id is what identifies a user.

-- projects
CREATE TABLE projects (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        text NOT NULL UNIQUE CHECK (btrim(name) <> ''),
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- project_members: who may see and work on which project. Every route checks it.
CREATE TABLE project_members (
    project_id  bigint NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    user_id     bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    PRIMARY KEY (project_id, user_id)
);
CREATE INDEX project_members_user_idx ON project_members (user_id);

-- sessions: one row per logged-in browser. Only a hash of the cookie's token is stored.
CREATE TABLE sessions (
    token_hash  text PRIMARY KEY,
    user_id     bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL
);
CREATE INDEX sessions_user_idx ON sessions (user_id);

-- project_labels: the allowed labels for each project (option C, see docs/decisions.md)
CREATE TABLE project_labels (
    project_id  bigint NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    label       text NOT NULL CHECK (btrim(label) <> '' AND label = lower(label)),
    PRIMARY KEY (project_id, label)
);

-- items: each piece of text to label
CREATE TABLE items (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id    bigint NOT NULL REFERENCES projects(id),
    text          text NOT NULL CHECK (btrim(text) <> ''),
    content_hash  text NOT NULL,
    status        text NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'pre_labeled', 'in_review',
                                    'approved', 'corrected', 'rejected')),
    locked_by     bigint REFERENCES users(id),
    locked_at     timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, content_hash),
    UNIQUE (id, project_id),
    CHECK ((locked_by IS NULL) = (locked_at IS NULL)),
    CHECK (status <> 'in_review' OR locked_by IS NOT NULL)
);
-- The review queue's index (M3). Measured before/after with scripts/benchmark_queue.py;
-- numbers in docs/measurements.md. Matches the queue query: one project, one status,
-- oldest first.
CREATE INDEX items_queue_idx ON items (project_id, status, created_at);

-- annotations: one row per label suggestion (AI) or human label
CREATE TABLE annotations (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_id       bigint NOT NULL,
    project_id    bigint NOT NULL,
    source        text NOT NULL CHECK (source IN ('ai', 'human')),
    annotator_id  bigint REFERENCES users (id),
    label         text NOT NULL,
    confidence    double precision CHECK (confidence BETWEEN 0 AND 1),
    created_at    timestamptz NOT NULL DEFAULT now(),

    -- the item must exist AND belong to this project_id
    FOREIGN KEY (item_id, project_id) REFERENCES items (id, project_id),
    -- the label must be one of THIS project's labels
    FOREIGN KEY (project_id, label) REFERENCES project_labels (project_id, label),

    -- ai rows: no annotator, confidence required. human rows: annotator required, no confidence.
    CHECK (
        (source = 'ai'    AND annotator_id IS NULL     AND confidence IS NOT NULL)
     OR (source = 'human' AND annotator_id IS NOT NULL AND confidence IS NULL)
    )
);
CREATE INDEX annotations_item_idx ON annotations (item_id);
-- At most ONE ai annotation per item (a human may add their own, any number of times).
-- A partial unique index: only rows WHERE source = 'ai' take part in the uniqueness.
CREATE UNIQUE INDEX annotations_one_ai_per_item ON annotations (item_id) WHERE source = 'ai';

-- reviews: the one final human decision per item
CREATE TABLE reviews (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_id      bigint NOT NULL UNIQUE,
    project_id   bigint NOT NULL,
    reviewer_id  bigint NOT NULL REFERENCES users (id),
    decision     text NOT NULL CHECK (decision IN ('approve', 'correct', 'reject')),
    final_label  text,
    note         text,
    created_at   timestamptz NOT NULL DEFAULT now(),

    FOREIGN KEY (item_id, project_id) REFERENCES items (id, project_id),
    -- if final_label is NULL this check is skipped (Postgres default, MATCH SIMPLE)
    FOREIGN KEY (project_id, final_label) REFERENCES project_labels (project_id, label),

    -- "correct" without a corrected label makes no sense
    CHECK (decision <> 'correct' OR final_label IS NOT NULL)
);
CREATE INDEX reviews_reviewer_idx ON reviews (reviewer_id);

-- audit_log: a diary of every change
CREATE TABLE audit_log (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entity      text NOT NULL,
    entity_id   bigint NOT NULL,
    action      text NOT NULL,
    actor_id    bigint REFERENCES users(id),
    payload     jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);
-- actor_id can be NULL: system actions like AI pre-labeling have no human actor.
