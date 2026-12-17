-- 0004: dialog state of the loan-qualification agent (src/runamarga_brain/state.py, docs/DIALOG_API.md).
-- One row per call in dialog_calls; everything else cascades from it (deleting a call deletes all of its data).
-- History tables are append-only (who said / changed / called what, in order). No audio here.

CREATE TABLE dialog_calls (
    call_id         text PRIMARY KEY,               -- the orchestrator's call id (pseudonymous, never a phone number)
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    product         text,                           -- personal_loan | business_loan | home_loan | other (unsupported)
    status          text NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'ended', 'handoff', 'callback')),
    end_reason      text,
    consent         text NOT NULL DEFAULT 'unknown' CHECK (consent IN ('unknown', 'given', 'refused')),
    consent_at      timestamptz,
    notice_version  text,                           -- the consent notice the caller heard (Req §11.3)
    ai_disclosed    boolean NOT NULL DEFAULT false,
    policy_version  text,
    last_lang       text,
    expected        text,                           -- the field the agent asked for last
    pending_confirm text,                           -- a field waiting for the caller's yes / no
    callback        jsonb,                          -- {day, part, hour} when a callback was agreed
    policy_result   jsonb,                          -- the last evaluate_policy result
    synthetic       boolean NOT NULL DEFAULT false  -- test / synthetic calls (CP4 test set)
);

CREATE TABLE dialog_fields (                        -- current value per field
    call_id     text NOT NULL REFERENCES dialog_calls (call_id) ON DELETE CASCADE,
    field       text NOT NULL,
    value       jsonb,
    confidence  real,
    source      text,                               -- parser | llm | confirmation
    confirmed   boolean NOT NULL DEFAULT false,
    turn_idx    integer,
    flags       jsonb NOT NULL DEFAULT '[]'::jsonb,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (call_id, field)
);

CREATE TABLE dialog_asked (                         -- never ask twice; unclear twice -> handoff
    call_id    text NOT NULL REFERENCES dialog_calls (call_id) ON DELETE CASCADE,
    field      text NOT NULL,
    times      integer NOT NULL DEFAULT 0,
    unclear    integer NOT NULL DEFAULT 0,
    last_turn  integer,
    PRIMARY KEY (call_id, field)
);

CREATE TABLE dialog_turns (                         -- append-only transcript of the dialog (customer and agent)
    id              bigserial PRIMARY KEY,
    call_id         text NOT NULL REFERENCES dialog_calls (call_id) ON DELETE CASCADE,
    idx             integer NOT NULL,
    role            text NOT NULL CHECK (role IN ('customer', 'agent')),
    text            text NOT NULL,
    lang            text,
    lang_confidence real,
    stt_confidence  real,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (call_id, idx, role)
);

CREATE TABLE dialog_field_history (                 -- append-only: every value set, confirmed, changed or cleared
    id          bigserial PRIMARY KEY,
    call_id     text NOT NULL REFERENCES dialog_calls (call_id) ON DELETE CASCADE,
    turn_idx    integer,
    field       text NOT NULL,
    action      text NOT NULL CHECK (action IN ('set', 'confirm', 'change', 'clear')),
    value       jsonb,
    confidence  real,
    flags       jsonb NOT NULL DEFAULT '[]'::jsonb,
    at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE dialog_tool_calls (                    -- append-only: every tool the manager called, with its result
    id          bigserial PRIMARY KEY,
    call_id     text NOT NULL REFERENCES dialog_calls (call_id) ON DELETE CASCADE,
    turn_idx    integer,
    tool        text NOT NULL,
    args        jsonb NOT NULL DEFAULT '{}'::jsonb,
    result      jsonb,
    at          timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX dialog_turns_call ON dialog_turns (call_id, idx);
CREATE INDEX dialog_field_history_call ON dialog_field_history (call_id, id);
CREATE INDEX dialog_tool_calls_call ON dialog_tool_calls (call_id, id);
