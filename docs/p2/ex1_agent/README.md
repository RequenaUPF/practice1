# P2 ex 1 - Level up your agent

Starting point: the S2 setup (`AI_CONTEXT.md` + `CLAUDE.md`/`AGENTS.md` pointing to it, see
`docs/s2/ex1_context/`). Agent used in P2: **Claude Code** (Claude Opus 5.5).

## What changed and why

| Change | Where | Why (what went wrong in S2 without it) |
|---|---|---|
| **Hard rules** section at the top (no push, no videos in git, no AI in ex 3/10 analysis, paste test output, probe outputs, no invented numbers, one commit per exercise) | `AI_CONTEXT.md` | In S2 the rules were spread over the file; agents "forgot" the ones at the bottom. The course AI policy (ex 3 and ex 10 written by Marc) had to be in the context, or an agent would happily write them. |
| **P2 map**: `services/transcode.py` (`Codec` objects), `app/jobs.py`, `app/static/` | `AI_CONTEXT.md` | So a new codec or endpoint reuses `Codec.args` instead of hardcoding encoder flags (ex 4 asks "don't repeat code"). |
| **New known traps** (6) found while building P2 | `AI_CONTEXT.md` | Each one cost at least one failed run (see the log below); written down once so the next agent does not pay again. |
| **Reusable commands**: `/new-endpoint`, `/evidence`, `/review-diff`, `/exercise-log` | `.claude/commands/*.md` | The 4 prompts typed again and again in S2 (`PROMPTS.md`), now one command each with `$ARGUMENTS`. Plain markdown: other agents can read them too. |
| **Project settings**: allow-list (pytest, pycodestyle, ffprobe, read-only git), deny-list (`git push`, `gh pr merge`, reading `videos/*.mp4`) | `.claude/settings.json` | The agent asks fewer permissions for safe commands, and can't push or merge even if a prompt says so. Reading a 350 MB MP4 as text once filled a whole context window. |
| **Hook**: `pycodestyle` after every Edit/Write, exit 2 = the agent sees the error and fixes it | `.claude/settings.json` | In S2 PEP8 errors were found only at the end. |
| `pycodestyle`, `radon`, `matplotlib` pinned in dev requirements | `requirements-dev.txt` | Tools the rules and ex 3/8 need must be installable in one command. |

Diff of the setup: `git diff 7099625 -- AI_CONTEXT.md .claude requirements-dev.txt`
(136 lines added).

## First real task with the new setup

Task given: *"Build P2: start with ex 2 (a `/video/convert` endpoint for VP8, VP9, H.265 and
AV1). Reuse what exists, follow AI_CONTEXT.md, tests that probe the output."*
Log: [`first_task_log.md`](first_task_log.md).
