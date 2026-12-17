# CLAUDE.md

## Token discipline
- Never read whole large files: grep first, then read only the needed line range.
- Don't re-read files that haven't changed since the last read.
- Logs: show only the last relevant lines (tail / filtered), never full output.
- Reports: short bullet points, no long explanations.
- Suggest `/compact` when context is large; `/clear` between unrelated tasks.
- Ask first before installing packages or touching files outside this project folder; long runs (tests, benchmarks, G3) are fine when I've asked for them.
