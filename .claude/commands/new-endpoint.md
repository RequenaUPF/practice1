---
description: Add a new endpoint following the repo pattern (route + service + tests + docs)
argument-hint: <what the endpoint does>
---
Add this endpoint to the monster API: $ARGUMENTS

Follow AI_CONTEXT.md exactly:
1. Logic in `services/` (no FastAPI imports). Reuse `services/transcode.py` (`CODECS`,
   `Codec.args`, `convert`, `encode_ladder`) and `services/video.py` (`input_args`, `probe`,
   `video_info`) instead of writing new ffmpeg flags. ffmpeg only via `services.ffmpeg_runner`.
2. Route in `app/routes/`: input with `get_video()`, parameters as `Form(...)` with limits,
   blocking work through `heavy()` (or `app/jobs.py` if it takes minutes).
3. Tests in `tests/`: happy path checked by probing the output + at least one 4xx.
4. README endpoint table + one curl example; agent log entry in PROMPTS.md.
5. Run `pytest` and `pycodestyle app services tests scripts`; paste the last lines.
Do not commit or push. Tell me what you could not verify.
