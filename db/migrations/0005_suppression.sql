-- 0005: the suppression list (docs/DATABASE.md): numbers nobody may call again. Plain PostgreSQL, no extensions.
-- No phone number and no word of a call is ever stored: number_hash is an HMAC-SHA256 of the normalised number with a
-- secret key that is not in the database (src/runamarga_gateway/suppression.py). key_id tells which key (its first 8 hex
-- characters of SHA-256): a check with another key must fail, not find nothing.
-- Append-only: rows are never edited, and deleted only by an admin who first runs
-- SET suppression.allow_delete = 'owner-approved'. A row without a number (the call came without one) waits for a person:
-- it is resolved by adding a row with the same call_id and reason that has the hash.

CREATE TABLE suppression_list (
    id          bigserial   PRIMARY KEY,
    number_hash text        CHECK (number_hash ~ '^[0-9a-f]{64}$'),
    key_id      text        CHECK (key_id ~ '^[0-9a-f]{8}$'),
    reason      text        NOT NULL CHECK (reason IN ('do_not_call', 'data_deletion_request', 'manual')),
    confirmed   boolean,                                -- data_deletion_request: did the caller confirm it?
    call_id     text        CHECK (call_id ~ '^[A-Za-z0-9_.:-]{1,128}$'),   -- pseudonymous, never a phone number
    source      text        NOT NULL DEFAULT 'gateway' CHECK (source IN ('gateway', 'operator')),
    synthetic   boolean     NOT NULL DEFAULT false,     -- test calls: kept apart, never block a real number
    asked_at    timestamptz NOT NULL,                   -- when the caller asked
    created_at  timestamptz NOT NULL DEFAULT now(),
    CHECK ((number_hash IS NULL) = (key_id IS NULL)),
    CHECK (number_hash IS NOT NULL OR call_id IS NOT NULL)
);
CREATE INDEX suppression_list_number ON suppression_list (number_hash) WHERE NOT synthetic;
-- the same request arrives more than once (several actions of one call, a repeated import of the spool file)
CREATE UNIQUE INDEX suppression_list_once ON suppression_list
    (COALESCE(number_hash, ''), reason, COALESCE(call_id, ''), COALESCE(confirmed, false), source);

CREATE FUNCTION suppression_no_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' AND current_setting('suppression.allow_delete', true) = 'owner-approved' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'suppression_list is append-only';
END $$;
CREATE TRIGGER suppression_list_append_only BEFORE UPDATE OR DELETE ON suppression_list
    FOR EACH ROW EXECUTE FUNCTION suppression_no_change();
CREATE TRIGGER suppression_list_no_truncate BEFORE TRUNCATE ON suppression_list
    FOR EACH STATEMENT EXECUTE FUNCTION suppression_no_change();
