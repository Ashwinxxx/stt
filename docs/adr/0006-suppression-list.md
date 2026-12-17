# ADR 0006: Suppression list in PostgreSQL, hashed numbers, fail closed

- Status: accepted
- Date: 2026-11-25
- Decided by: the owner

## Context and problem statement

When a caller asked not to be called again, or asked for their data to be deleted, the request lived only in the in-memory
call timeline and a log file. Nothing stopped the next campaign from calling the same person. Where do we keep these
requests, and how do we check them before a call without storing phone numbers?

## Decision drivers

- A person who said no is never called again, including when a part of the system is down.
- No phone number and no word of a call is stored.
- The dialler checks before dialling; the gateway checks again when the call arrives.
- A request is not lost if the database is down for a moment.

## Considered options

1. A list in a file
2. Plain numbers in a PostgreSQL table
3. **Keyed hashes (HMAC-SHA256) in an append-only PostgreSQL table, a spool file first, failing closed**
4. Leave it to the dialler or the provider

## Decision outcome

Chosen: **option 3.** Table `suppression_list` (`db/migrations/0005_suppression.sql`): HMAC-SHA256 of the normalised number
with a key kept outside the database, the key id, the reason, the time and the call id. Every request is written first to
`logs/gateway_actions.jsonl`, then to the table from a background thread, retried until it is in. The dialler calls
`POST /v1/outbound/check`; the gateway checks again on `start`. **Anything that cannot be checked is refused**: no key, no
database, an unreadable number, a key id that does not match the table.

### Consequences

- Good: no number is stored; a stolen table without the key cannot be reversed by trying every number.
- Good: a request is effective in the process at once and in the table within seconds.
- Bad: a lost key makes every check fail; the key is backed up with the database (`data/private/backups/`).
- Bad: a call that arrives without a number cannot be suppressed by itself; such requests wait for a person.
- Open: how long a number stays on the list is a legal question.

## Pros and cons of the options

### File

- Good: no database needed.
- Bad: no safe concurrent writes from several gateway processes; no shared check for the dialler.

### Plain numbers

- Good: simple, easy to inspect.
- Bad: a stored list of phone numbers is personal data we do not need to keep.

### Keyed hashes, spool, fail closed

- Good: privacy and safety together; the same check for dialler and gateway.
- Bad: the key is one more secret to keep and back up.

### Dialler or provider

- Good: nothing to build here.
- Bad: we cannot test it, and the requests are made in our calls; the gateway would still have to pass them on.

## More information

[DATABASE.md](../DATABASE.md), [INTEGRATION_GUIDE.md §2](../INTEGRATION_GUIDE.md#2-the-dialler); code
`src/runamarga_gateway/suppression.py`, `scripts/ops/suppression.py`; tests `tests/unit/test_suppression.py`,
`tests/integration/test_suppression_db.py`.
