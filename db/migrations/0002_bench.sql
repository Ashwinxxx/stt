-- 0002: benchmark storage (docs/BENCHMARK.md). Plain PostgreSQL, no extensions.
-- Append-only: rows are never edited or deleted. Triggers refuse DELETE on every bench table and UPDATE on every
-- table except bench_runs, where only status / finished_at / progress may change while a run closes. A delete needs
-- the owner's explicit OK and is done by hand by an admin that first runs: SET bench.allow_delete = 'owner-approved'.
-- Every aggregate on the dashboard is computed from bench_responses / bench_timings rows; nothing aggregate is stored.
-- Audio stays as files on D:: test clips are referenced by path (never copied); noise / codec / dropout variants are
-- re-created from their seed (variant jsonb); only flagged / worst variants, uploads and live turns are saved
-- (bench_audio, paths relative to the project root).

CREATE TABLE bench_runs (
    id           bigserial   PRIMARY KEY,
    created_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    type         text        NOT NULL CHECK (type IN ('full', 'single', 'live')),
    label        text        NOT NULL DEFAULT '',
    model        text        NOT NULL,                 -- sv1_D, sv1_E2, indicconformer, sravaani1, ...
    model_sha256 text,                                 -- file hash of the model actually loaded
    model_version text,                                -- the recogniser's own version string
    git_commit   text,
    git_dirty    boolean,
    hardware     jsonb       NOT NULL DEFAULT '{}'::jsonb,   -- GPU, VRAM, CPU, RAM, driver, OS
    config       jsonb       NOT NULL DEFAULT '{}'::jsonb,   -- full snapshot: service config, bench config, sets, seeds
    status       text        NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'done', 'failed', 'aborted')),
    progress     jsonb       NOT NULL DEFAULT '{}'::jsonb    -- counts while running (not used for any metric)
);

CREATE TABLE bench_responses (
    id              bigserial PRIMARY KEY,
    run_id          bigint    NOT NULL REFERENCES bench_runs (id) ON DELETE RESTRICT,
    created_at      timestamptz NOT NULL DEFAULT now(),
    clip_id         text      NOT NULL,
    test_set        text      NOT NULL,                -- primary set: test_v2, test_new_speakers, bench_noisy_v1, upload, live, nospeech
    sets            text[]    NOT NULL DEFAULT '{}',   -- every locked set this clip belongs to (test_v2_core, ...)
    condition       text      NOT NULL DEFAULT 'clean', -- clean | noise:<type>@<snr> | pitch:<low|high> | gain:<soft|loud>
                                                       -- | codec:<name> | loss:<pct> | jitter | gap | bargein | reconnect | nospeech:<kind>
    family          text      NOT NULL DEFAULT 'clean', -- clean | noise | pitch | gain | codec | reliability | nospeech | upload | live
    audio_path      text,                              -- source audio, relative to the project root
    sample_rate     integer,
    variant         jsonb     NOT NULL DEFAULT '{}'::jsonb,  -- seed + everything needed to re-create the variant audio
    noise_type      text,
    snr_db          real,
    codec           text,
    pitch_band      text,                              -- low | mid | high (median F0 of the source clip)
    pitch_hz        real,
    pitch_shift     real,                              -- semitones applied (pitch variants)
    gain_db         real,
    dropout         jsonb,                             -- loss / jitter / gap / barge-in / reconnect settings
    speaker         text,
    gender          text,
    side            text,
    duration_s      real,
    reference       text,                              -- NULL: no reference (upload without text, live turn)
    raw_output      text      NOT NULL DEFAULT '',
    cleaned_output  text      NOT NULL DEFAULT '',
    confidence      real,
    low_conf_words  jsonb     NOT NULL DEFAULT '[]'::jsonb,
    turns           integer   NOT NULL DEFAULT 0,
    -- word level (scorer normalisation): N = reference words, H hits, S / D / I. WER = (S+D+I)/N, MER = (S+D+I)/(H+S+D+I)
    n_words integer, hits integer, subs integer, dels integer, ins integer,
    -- the same split by script: reference word's script for S / D / H, hypothesis word's script for I
    kn_n integer, kn_hits integer, kn_subs integer, kn_dels integer, kn_ins integer,
    en_n integer, en_hits integer, en_subs integer, en_dels integer, en_ins integer,
    -- character level (normalised text, spaces kept): CER = (S+D+I)/N
    n_chars integer, c_hits integer, c_subs integer, c_dels integer, c_ins integer,
    -- gate metrics, same functions as scripts/eval_gate.py
    cer_ne_err integer, cer_ne_n integer,              -- CER, names either script (gate headline)
    kn_ref integer, kn_kept integer, kn_latinised integer,  -- Kannada kept
    en_ref integer, en_latin integer,                  -- English written in Latin
    alignment       jsonb,                             -- [[op, ref_word, hyp_word], ...] op: = S D I
    slots           jsonb     NOT NULL DEFAULT '{}'::jsonb,  -- {slot: {expected, got, outcome}} outcome: correct|wrong|missed|extra|none
    hallucination   boolean,                           -- nospeech clips: any text at all
    flags           jsonb     NOT NULL DEFAULT '[]'::jsonb,
    rtf             real,                              -- model compute seconds / audio seconds
    model_calls     integer,
    model_ms_total  real
);
CREATE INDEX bench_responses_run ON bench_responses (run_id, family, condition);
CREATE INDEX bench_responses_clip ON bench_responses (clip_id, condition);

CREATE TABLE bench_timings (
    id                bigserial PRIMARY KEY,
    response_id       bigint  NOT NULL REFERENCES bench_responses (id) ON DELETE RESTRICT,
    run_id            bigint  NOT NULL REFERENCES bench_runs (id) ON DELETE RESTRICT,
    turn_idx          integer NOT NULL,
    speech_start_s    real,                            -- stream time
    speech_end_s      real,
    final_candidate_ms real,                           -- end of speech -> usable text (STT latency)
    end_of_turn_ms    real,                            -- end of speech -> end_of_turn
    vad_ms            real,                            -- endpointer / VAD CPU time for the turn
    model_ms          real,
    cleanup_ms        real,
    slots_ms          real,
    endpoint_wait_ms  real,
    first_turn        boolean NOT NULL DEFAULT false,  -- the first turn of its session (cold); later turns are warm
    run_cold          boolean NOT NULL DEFAULT false,  -- the first turn after the model loaded (with service warm-up)
    streams           integer NOT NULL DEFAULT 1,      -- concurrent real-time streams when measured
    realtime          boolean NOT NULL DEFAULT false,  -- fed in real time (resources test) vs offline stream time
    candidate_cancelled integer NOT NULL DEFAULT 0,
    forced_cut        boolean NOT NULL DEFAULT false,
    reason            text                             -- end-of-turn reason
);
CREATE INDEX bench_timings_run ON bench_timings (run_id);
CREATE INDEX bench_timings_response ON bench_timings (response_id);

CREATE TABLE bench_resources (
    id            bigserial PRIMARY KEY,
    run_id        bigint      NOT NULL REFERENCES bench_runs (id) ON DELETE RESTRICT,
    t             timestamptz NOT NULL DEFAULT now(),
    phase         text        NOT NULL,                -- accuracy | streams_1 | streams_2 | streams_4 | idle | ...
    streams       integer,
    vram_used_mib real,                                -- whole card (nvidia-smi)
    vram_proc_mib real,                                -- dedicated GPU memory of the benchmark process(es)
    gpu_util      real,                                -- %
    cpu_pct       real,                                -- whole machine %
    ram_used_mib  real,                                -- whole machine
    proc_rss_mib  real                                 -- benchmark process working set
);
CREATE INDEX bench_resources_run ON bench_resources (run_id, phase);

CREATE TABLE bench_events (
    id           bigserial PRIMARY KEY,
    run_id       bigint  NOT NULL REFERENCES bench_runs (id) ON DELETE RESTRICT,
    response_id  bigint  REFERENCES bench_responses (id) ON DELETE RESTRICT,
    kind         text    NOT NULL,                     -- dropout | late_frames | gap | barge_in | reconnect | candidate_cancelled
    at_s         real,                                 -- stream time
    duration_ms  real,
    recovery_ms  real,                                 -- gap end / reconnect -> the stream works again
    detail       jsonb   NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX bench_events_run ON bench_events (run_id, kind);

CREATE TABLE bench_audio (                             -- saved audio files (uploads, live turns, flagged / worst variants)
    id           bigserial PRIMARY KEY,
    response_id  bigint  NOT NULL REFERENCES bench_responses (id) ON DELETE RESTRICT,
    path         text    NOT NULL,                     -- relative to the project root (data/bench/audio/...)
    reason       text    NOT NULL,                     -- upload | live | worst | flagged
    sha256       text,
    bytes        bigint,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX bench_audio_response ON bench_audio (response_id);

-- ---------------------------------------------------------------- append-only guards
CREATE FUNCTION bench_no_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF current_setting('bench.allow_delete', true) = 'owner-approved' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'bench tables are append-only: % rows are never deleted without the owner''s OK', TG_TABLE_NAME;
END $$;

CREATE FUNCTION bench_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'bench tables are append-only: % rows are never edited', TG_TABLE_NAME;
END $$;

CREATE FUNCTION bench_run_close_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.id, NEW.created_at, NEW.type, NEW.label, NEW.model, NEW.model_sha256, NEW.model_version, NEW.git_commit,
        NEW.git_dirty, NEW.hardware, NEW.config)
       IS DISTINCT FROM
       (OLD.id, OLD.created_at, OLD.type, OLD.label, OLD.model, OLD.model_sha256, OLD.model_version, OLD.git_commit,
        OLD.git_dirty, OLD.hardware, OLD.config) THEN
        RAISE EXCEPTION 'bench_runs: only status, finished_at and progress may change';
    END IF;
    IF OLD.status <> 'running' AND NEW.status IS DISTINCT FROM OLD.status THEN
        RAISE EXCEPTION 'bench_runs: a closed run (%) is never reopened or changed', OLD.status;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER bench_runs_no_delete BEFORE DELETE ON bench_runs FOR EACH ROW EXECUTE FUNCTION bench_no_delete();
CREATE TRIGGER bench_runs_close_only BEFORE UPDATE ON bench_runs FOR EACH ROW EXECUTE FUNCTION bench_run_close_only();
CREATE TRIGGER bench_responses_no_delete BEFORE DELETE ON bench_responses FOR EACH ROW EXECUTE FUNCTION bench_no_delete();
CREATE TRIGGER bench_responses_no_update BEFORE UPDATE ON bench_responses FOR EACH ROW EXECUTE FUNCTION bench_no_update();
CREATE TRIGGER bench_timings_no_delete BEFORE DELETE ON bench_timings FOR EACH ROW EXECUTE FUNCTION bench_no_delete();
CREATE TRIGGER bench_timings_no_update BEFORE UPDATE ON bench_timings FOR EACH ROW EXECUTE FUNCTION bench_no_update();
CREATE TRIGGER bench_resources_no_delete BEFORE DELETE ON bench_resources FOR EACH ROW EXECUTE FUNCTION bench_no_delete();
CREATE TRIGGER bench_resources_no_update BEFORE UPDATE ON bench_resources FOR EACH ROW EXECUTE FUNCTION bench_no_update();
CREATE TRIGGER bench_events_no_delete BEFORE DELETE ON bench_events FOR EACH ROW EXECUTE FUNCTION bench_no_delete();
CREATE TRIGGER bench_events_no_update BEFORE UPDATE ON bench_events FOR EACH ROW EXECUTE FUNCTION bench_no_update();
CREATE TRIGGER bench_audio_no_delete BEFORE DELETE ON bench_audio FOR EACH ROW EXECUTE FUNCTION bench_no_delete();
CREATE TRIGGER bench_audio_no_update BEFORE UPDATE ON bench_audio FOR EACH ROW EXECUTE FUNCTION bench_no_update();
-- TRUNCATE bypasses row triggers: refuse it too
CREATE FUNCTION bench_no_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF current_setting('bench.allow_delete', true) = 'owner-approved' THEN
        RETURN NULL;
    END IF;
    RAISE EXCEPTION 'bench tables are append-only: TRUNCATE % refused', TG_TABLE_NAME;
END $$;
CREATE TRIGGER bench_runs_no_truncate BEFORE TRUNCATE ON bench_runs EXECUTE FUNCTION bench_no_truncate();
CREATE TRIGGER bench_responses_no_truncate BEFORE TRUNCATE ON bench_responses EXECUTE FUNCTION bench_no_truncate();
CREATE TRIGGER bench_timings_no_truncate BEFORE TRUNCATE ON bench_timings EXECUTE FUNCTION bench_no_truncate();
CREATE TRIGGER bench_resources_no_truncate BEFORE TRUNCATE ON bench_resources EXECUTE FUNCTION bench_no_truncate();
CREATE TRIGGER bench_events_no_truncate BEFORE TRUNCATE ON bench_events EXECUTE FUNCTION bench_no_truncate();
CREATE TRIGGER bench_audio_no_truncate BEFORE TRUNCATE ON bench_audio EXECUTE FUNCTION bench_no_truncate();
