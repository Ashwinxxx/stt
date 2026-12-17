-- 0001: real-call test schema (docs/DATABASE.md). Plain PostgreSQL, no extensions: portable to the India server or
-- self-hosted Supabase. Audio stays as files on D:; the database stores paths (relative to the real-calls root) only.
-- Every child row is removed with its call (ON DELETE CASCADE): deleting a call deletes all of its data.

CREATE TABLE model_versions (
    id          bigserial PRIMARY KEY,
    name        text        NOT NULL,
    sha256      text        NOT NULL UNIQUE,
    settings    jsonb       NOT NULL DEFAULT '{}'::jsonb,
    released_at timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE calls (
    id               text        PRIMARY KEY CHECK (id ~ '^[A-Za-z0-9_-]{1,64}$'),
    started_at       timestamptz NOT NULL,
    ended_at         timestamptz,
    consent          boolean     NOT NULL CHECK (consent),          -- only consented calls are ever stored
    ai_disclosed     text        NOT NULL DEFAULT 'unknown' CHECK (ai_disclosed IN ('yes', 'no', 'unknown')),
    customer_hash    text        NOT NULL,                          -- salted hash, never the customer reference
    holdout          boolean     NOT NULL,                          -- locked real_calls test set
    model_version_id bigint      REFERENCES model_versions (id) ON DELETE RESTRICT,
    sample_rate      integer     NOT NULL,
    retention_until  timestamptz NOT NULL,
    synthetic        boolean     NOT NULL DEFAULT false,            -- generated test data, never exported for training
    created_at       timestamptz NOT NULL DEFAULT now(),
    CHECK (NOT synthetic OR id LIKE 'SYNTH-%')
);
CREATE INDEX calls_retention_until ON calls (retention_until);
CREATE INDEX calls_customer_hash ON calls (customer_hash);

CREATE TABLE call_audio (
    call_id    text    NOT NULL REFERENCES calls (id) ON DELETE CASCADE,
    side       text    NOT NULL CHECK (side IN ('customer', 'agent')),
    audio_path text    NOT NULL,                                    -- relative to the real-calls root (D:)
    sha256     text    NOT NULL,
    seconds    real,
    PRIMARY KEY (call_id, side)
);

CREATE TABLE turns (
    id                   bigserial PRIMARY KEY,
    call_id              text      NOT NULL REFERENCES calls (id) ON DELETE CASCADE,
    side                 text      NOT NULL CHECK (side IN ('customer', 'agent')),
    idx                  integer   NOT NULL,
    text                 text      NOT NULL DEFAULT '',
    raw_text             text,
    confidence           real,
    low_confidence_words jsonb     NOT NULL DEFAULT '[]'::jsonb,
    start_ms             integer,
    end_ms               integer,
    latency              jsonb     NOT NULL DEFAULT '{}'::jsonb,    -- model_ms, received_ms, ... (breakdown)
    forced_cut           boolean   NOT NULL DEFAULT false,
    audio_path           text,                                      -- the side's file; the turn is start_ms..end_ms
    UNIQUE (call_id, side, idx)
);
CREATE INDEX turns_call ON turns (call_id);

CREATE TABLE slots (
    id         bigserial PRIMARY KEY,
    turn_id    bigint NOT NULL REFERENCES turns (id) ON DELETE CASCADE,
    name       text   NOT NULL,
    value      jsonb,
    confidence real,
    UNIQUE (turn_id, name)
);

CREATE TABLE flags (
    id      bigserial PRIMARY KEY,
    turn_id bigint NOT NULL REFERENCES turns (id) ON DELETE CASCADE,
    reason  text   NOT NULL,
    UNIQUE (turn_id, reason)
);
CREATE INDEX flags_reason ON flags (reason);

CREATE TABLE reviews (
    id             bigserial   PRIMARY KEY,
    turn_id        bigint      NOT NULL REFERENCES turns (id) ON DELETE CASCADE,
    status         text        NOT NULL CHECK (status IN ('approved', 'rejected')),
    corrected_text text,
    reviewer       text        NOT NULL,
    reviewed_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX reviews_turn ON reviews (turn_id, reviewed_at DESC);

-- live demo UI: a session is written only when the user clicks Save
CREATE TABLE demo_sessions (
    id               bigserial   PRIMARY KEY,
    created_at       timestamptz NOT NULL DEFAULT now(),
    saved_by         text,
    title            text,
    model_version_id bigint      REFERENCES model_versions (id) ON DELETE RESTRICT,
    audio_path       text,                                          -- file on D:, relative to its store
    transcript       jsonb       NOT NULL,
    settings         jsonb       NOT NULL DEFAULT '{}'::jsonb,
    synthetic        boolean     NOT NULL DEFAULT false
);
