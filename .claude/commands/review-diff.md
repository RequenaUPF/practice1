---
description: Critical review of the current diff before Marc commits it
---
Review `git diff` (staged and unstaged) as a strict senior reviewer of this repo:

1. Correctness: does it do what the exercise asks? Edge cases (odd sizes, no audio, short
   videos, VP8/VP9 in MP4, H.265 without hvc1, AV1 speed)?
2. Rules of AI_CONTEXT.md: ffmpeg only through ffmpeg_runner, files only in DATA_DIR or
   VIDEOS_DIR, no FastAPI in services/, limits on every parameter, no paths in error messages.
3. Tests: do they check the output (probe) or only the status code? What is not tested?
4. Security: path traversal, unbounded work (duration, number of rungs), leaking files.
Answer with a list: [blocker] / [should fix] / [nit], file:line, and the fix. No praise.
