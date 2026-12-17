# ADR 0004: The gateway runs a pinned copy of the brain

- Status: accepted
- Date: 2026-11-24
- Decided by: the owner, with the brain team

## Context and problem statement

The dialogue component ("brain") lives in its own repository, Runamarga-LLM, where work goes on every day. The gateway
imports it in process. A running test or a call must not change because someone edited a file in the brain's working
folder, and a measurement must say which brain it measured.

## Decision drivers

- Reproducible measurements: every acceptance result names one brain version.
- No edits to Runamarga-LLM from this repository.
- Switching versions should take seconds, not a reinstall.

## Considered options

1. Import the brain's working folder directly
2. Install the brain as a package (`pip install` of a tag or wheel)
3. **A git worktree of a release tag, imported from `configs/gateway.yaml` `brain_src`**
4. Run the brain as its own service on the dialogue WebSocket

## Decision outcome

Chosen: **option 3.** `brain_src` points to `../Runamarga-LLM-pinned/src`, a detached worktree of a release tag
(`llm-v0.9.2` on 2026-11-28). Nothing is edited there. A new pin is a new tag, switched only on the owner's word and with no
call running: `git -C ..\Runamarga-LLM-pinned checkout --detach <tag>`, then restart the gateway.

### Consequences

- Good: each result file names its tag (`experiments/2026-11-25_gateway_acceptance.json`: llm-v0.7;
  `experiments/2026-11-28_gateway_check10_llm-v0.9.json`: llm-v0.9).
- Good: the contract is the brain's own `docs/DIALOG_API.md`; this repo keeps only a pointer ([DIALOG_API.md](../DIALOG_API.md)).
- Bad: git-ignored runtime files of the brain (word lists, configs under `data/runtime`) are not in a worktree and are
  copied in by hand; `outputs_dir` points back to the main folder.
- Bad: a brain crash is a gateway crash, and the brain's Python packages must fit the gateway's environment.

## Pros and cons of the options

### Working folder

- Good: nothing to set up.
- Bad: a half-edited file changes a running test; results cannot be tied to a version.

### Package install

- Good: a clean version number.
- Bad: needs a build and an install for every tag (and the owner's approval for every install); the runtime files are still
  outside the package.

### Worktree of a tag

- Good: one git command to switch; exact version; no install.
- Bad: runtime files by hand; in-process coupling.

### Separate service

- Good: no import, separate crashes, separate environments, the brain can be restarted alone.
- Bad: one more network hop per message, and the brain team has not built the service side yet. This is the planned next
  step.

## More information

[GATEWAY.md](../GATEWAY.md), [ARCHITECTURE.md §11](../ARCHITECTURE.md#11-risks-and-technical-debt).
