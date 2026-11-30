# Ex 10 - Prompt battle: Claude vs Gemini on the same endpoint

**Endpoint:** the track counter of ex 6 (`POST /tracks`: number of tracks + type and codec of
each). Chosen because it is small, has a clear right answer and can be tested automatically.

**Prompt:** [`prompt.md`](prompt.md), identical for both, pasted as one message in a new chat
(2026-11-30). It explains our two rules (ffprobe only through `services/ffmpeg_runner.py`,
every file ffprobe reads must be inside `job_dir()`), the JSON format and the 400 cases.

| | Claude | Gemini |
|---|---|---|
| Model / where | Claude Opus 5.5, fresh agent without tools (chat answer) | Gemini app, UPF account, mode "Hidrogen" |
| Answer | [`claude/`](claude/) | [`gemini/`](gemini/) |
| Time to answer | 77 s | ~5 min: first attempt "Sorry, something went wrong", second attempt OK |

## How they were judged

1. Each answer was pasted unchanged into a clean copy of the repo.
2. **Its own tests**: the test file each AI wrote.
3. **Acceptance tests** ([`acceptance_test.py`](acceptance_test.py)), written from the prompt
   *before* reading the answers: 2-track MP4, the 4-track MP4 of ex 5, audio only, empty
   file, garbage, malicious file name, missing field. Run locally and through the FFmpeg
   worker (`FFMPEG_MODE=volume`).
4. **Extra checks** ([`extra_checks.py`](extra_checks.py)), added after reading the code: 10
   real media formats; an `.m3u8` playlist that points to a file outside the request folder;
   4 requests at once with a slow ffprobe (does it block the server?).

## Results

| | Claude | Gemini |
|---|---|---|
| Lines of code (non-blank) | 77 | **48** |
| Lines of tests (non-blank) | 84 (7 tests) | 66 (3 tests) |
| Own tests | 7/7 pass | 3/3 pass |
| Acceptance tests, local | **7/7** | **7/7** |
| Acceptance tests, through the FFmpeg worker | **7/7** | **7/7** |
| PEP8 (100 cols) | clean | clean |
| Uses `ffmpeg_runner.ffprobe` in the endpoint (rule 1) | yes | yes |
| Tests create the video with `subprocess` (rule 1 said "never") | yes, and says so | yes, does not say so |
| **Playlist trick: ffprobe reads a file outside `job_dir()` (rule 2)** | blocked (400): `-protocol_whitelist file` + a list of allowed demuxers | **broken (200)**: keeps the client's extension, so `evil.m3u8` is parsed as HLS and ffprobe opens the other file. The same trick with `http://...` lines is a server-side request forgery |
| **Blocks the event loop** (4 requests, ffprobe = 1 s) | no: 1.16 s (sync `def`, runs in the thread pool) | **yes: 4.27 s** (`async def` calling the blocking ffprobe; it is P1 attack A6 again) |
| Valid media rejected | **AC3 and PNG** (not in its demuxer list). AC3 is one of the ex 5 tracks | none |
| Size limit | its own 2 GB limit (the API's middleware already has one) | none (relies on the middleware) |
| Notes to the user | 6 honest caveats (incl. "I did not run the playlist test") | none |
| Fix needed | 1 line ([`claude/fix.diff`](claude/fix.diff)): add `ac3`, `eac3`, `mpeg` to the list | 2 changes ([`gemini/fix.diff`](gemini/fix.diff)): fixed file name + `run_in_threadpool` |
| Time spent fixing | 0 to pass the tests. The fixes themselves took seconds; the time (~15 min for both) went into *finding* the problems with the extra checks | same |
| After the fixes | all checks pass (PNG still 400: fine, it is not a video) | all checks pass |

## Verdict

Both answers **work**: both pass every acceptance test, also through the FFmpeg container,
and neither needed a fix to pass them. Gemini's is shorter and simpler and accepts every
format. But the acceptance tests did not catch the two things that matter in a server:
Gemini's version **breaks the one security rule written in the prompt** (a playlist makes
ffprobe read other files) and **blocks the whole API** while ffprobe runs. Claude's version
anticipated both, explained its trade-offs and even wrote a test for the playlist case; its
cost is a whitelist that was too strict for AC3. **Winner: Claude**, but not because Gemini's
code "did not work": the difference only appeared with tests written after reading the code.

Lessons:
- "Tests pass" is not enough to compare AI code; the extra checks found the real differences
  (same lesson as P1 ex 7).
- Our own `/video/tracks` was safe from the playlist trick only because it saves uploads
  without an extension. That is now a regression test
  (`test_playlist_cannot_make_ffprobe_read_outside_the_request_folder`).
- Neither AI could follow "never use subprocess" in the tests, because the prompt only showed
  them `ffprobe()`. Missing context produces rule-breaking code (see ex 1).
