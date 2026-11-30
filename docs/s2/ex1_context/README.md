# Ex 1 - the same task with and without `AI_CONTEXT.md`

**Context file:** [`AI_CONTEXT.md`](../../../AI_CONTEXT.md) (architecture, how FFmpeg is called,
endpoint pattern, conventions, how to test, known traps). `CLAUDE.md` and `AGENTS.md` point to it.

**Agent:** Claude Code (Claude Opus 5.5), two fresh sub-agents with no memory of this work,
started at the same time (2026-11-30 17:38) on two copies of the repo at the commit after ex 9.
The only difference: one copy had the context file and its prompt said "First read
AI_CONTEXT.md [...] you must follow it".

**Task (same words for both):** *"Add an endpoint that returns a thumbnail (PNG image) of a video
at a given time. Make it work and test it."*

**Agent logs:** [with](with_context_agent_log.md) · [without](without_context_agent_log.md).
**Diffs:** [with](with_context.diff) · [without](without_context.diff).

## Result

| | Without context | With context |
|---|---|---|
| Time / tool calls | 215 s / 19 | 173 s / 19 |
| ffmpeg through `ffmpeg_runner` (no `subprocess`) | yes | yes |
| Endpoint pattern (`get_video`, `output_dir`, `heavy`, `send_file`) | yes | yes |
| Logic in `services/`, no FastAPI there | yes | yes |
| Works through the FFmpeg container protocol (re-checked by me with `FFMPEG_MODE=volume` + 2 real `worker.sh`) | 46 passed | 45 passed |
| Found the trap "ffmpeg exits 0 and writes nothing past the last frame" | yes (by trying) | yes (by trying) |
| Tests check the content (exact frame by pixel diff), not only status | yes | yes |
| Broke an existing test on the way | **yes** (its helper `_frame` overwrote an existing one; it saw it in the full run and fixed it) | no |
| README row + curl example | **no** | yes |
| `PROMPTS.md` entry (the course rule) | **no** | yes |
| Docstring starting with the exercise | no | yes, but **wrong**: it called it "Ex 1" and changed the module docstring to "ex 1 to 9", because the context file says "S2 ex 1" about itself |
| PEP8 (`pycodestyle`, 100) | clean | clean |
| Default width | original size | 320 px (a thumbnail) |

## What changes

1. **The code barely changes.** Both versions are almost the same function: same `-ss` before
   `-i`, same `scale=W:-1`, same empty-output check, same 422s. The reason is that the repo is
   already consistent: the agent without context read 8 files and copied the pattern of the
   other `/video` endpoints. A context file does not add much when the code is a good example of
   itself. It would matter more in a new or messy repo, or for a rule that the code does not
   show (e.g. "never write outside `DATA_DIR`" is only visible if you understand volume mode).
2. **The process changes.** The rules that live outside the code were followed only with the
   file: README entry, curl example, `PROMPTS.md` entry, one commit message in our style, the
   test checklist (happy path + 4xx). Without it, the agent stopped at "code + tests".
3. **It was faster and did not break anything** (173 s vs 215 s; one test broken and fixed in
   the other run). With one run each, this can be luck; it is not a measurement.
4. **The context file can also mislead.** "S2 ex 1" in its first line made the agent label a
   new feature as "Ex 1" and edit a docstring that was right. Fix applied to the file: the first
   line now says that the file itself is the ex 1 deliverable and that new endpoints are not
   exercises unless told.

**Verdict:** for this repo, `AI_CONTEXT.md` mostly buys *conventions and documentation*, not
better code. It is worth it because those are exactly the things an agent cannot guess.

Neither thumbnail endpoint was merged into the repo: they are kept as diffs here (the task was
an experiment, not a feature of the statement).
