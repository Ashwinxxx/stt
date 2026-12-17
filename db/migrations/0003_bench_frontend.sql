-- 0003: noise front end per response (docs/NOISE_FRONTEND.md). Additive only: one new column, existing rows keep
-- the default. The append-only triggers of 0002 are row triggers and stay in force.
-- frontend: what the front end did for this response: denoise method, its CPU ms per 20 ms frame and algorithmic
-- delay, echo handling, the enrolment clip (caller profile), and the turns it dropped (reason, level, voice cosine).
ALTER TABLE bench_responses ADD COLUMN frontend jsonb NOT NULL DEFAULT '{}'::jsonb;
