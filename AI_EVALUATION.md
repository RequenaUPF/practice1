# AI_EVALUATION.md - P2 ex 9: evaluate your agent

Agent: **Claude Code (Claude Opus 5.5)**, used as the coding agent for all of P2 in one long
session (2 December 2026), with the setup of ex 1 (`AI_CONTEXT.md`, `.claude/`). The
implementer of ex 7 is the same agent family running in GitHub Actions; its reviewer is Gemini.
Every case below is real and has a commit, a file or a log line behind it.

## In numbers

| | |
|---|---|
| Iterations to get the P2 test suite green | 3 runs of `tests/test_transcode.py` (failures: 1 then 4, all in the tests), + 1 red run after the refactor (3 failures, a real bug) |
| Bugs in the code it wrote | 6: F1 metric, F3 stdout, F4 crash, F5 tests, F8 Enum default, F8 double upload read |
| ...found by the agent itself | 4 (sanity check on its own numbers, re-reading code, reading the diff, smoke run) |
| ...found by the tests | 2 (F5, F8 Enum default) |
| Process mistakes | 3: timing contaminated (F2), wrong "second bug" explanation (F4), risky `rm -rf` (F7) |
| Full Codec Wars runs needed | **3** (1st: timing contaminated; 2nd: quality metric wrong; 3rd: valid) |
| Attempts to get a visible ABR switch in the GIF | 3 (20 s clip too short for hls.js' bandwidth estimator; added a `buffer` option to the player) |
| Things it could not verify and said so | VMAF numbers, the libvmaf Docker image, the GitHub Actions of ex 7, playback of H.265/AV1 HLS in Safari |

## Where it failed

### F1. The wrong measurement that looked like a result (ex 3) - the important one
- **What:** the first complete Codec Wars run gave H.265 and AV1 a flat PSNR-Y of ~31 dB from
  500 kbps to 4 Mbps, while VP9 reached 43 dB. Taken at face value: "VP9 beats AV1 by 12 dB".
- **Cause (agent's code):** the PSNR/SSIM/VMAF filters pair frames by timestamp. The reference
  was FFV1 in MKV (1 ms time base, 0.033 s) and the H.265/AV1 outputs MP4 (exact 1/30 s): frames
  were compared with their neighbour. VP8/VP9 were in WebM (also 1 ms), so they looked fine:
  a bug that only hits *some* codecs is the most dangerous kind for a comparison.
- **How it was found:** the agent's own sanity check: quality must rise with bitrate, and it
  did not. Then a 4 s reproduction: the same H.265 file, 32.3 dB -> **53.9 dB** after the fix.
- **Fix:** `setpts=N/FRAME_RATE/TB` on both inputs (pair by frame number) + a regression test
  (`test_quality_pairs_frames_by_number_not_timestamp`).
- **Evidence:** buggy table and chart kept in
  [`evidence/p2/ex9/codec_wars_run1_BUGGY_table.md`](evidence/p2/ex9/codec_wars_run1_BUGGY_table.md).
- **Lesson:** an agent will produce a clean table and a nice chart from a broken metric.
  The only defence is checking that the numbers obey what must be true (monotonic in bitrate,
  identical inputs = perfect score).

### F2. It ruined its own timing measurement (ex 3)
- Started the 15-minute Codec Wars run in the background, then ran the test suite on the same
  2 CPUs. Encoding time is one of the 3 things ex 3 asks to measure.
- Found by the agent itself when it noticed the overlap; run killed and restarted with nothing
  else running. Not used anywhere.

### F3. stdout vs stderr (ex 2)
- `available_filters()` parsed the value of `ffmpeg()`, which returns *stderr*; `ffmpeg -filters`
  writes to *stdout*. The VMAF detection would always say "no". The agent had even written a
  confused comment ("the list also goes to stderr... No, so parse both") and left it.
  Found on re-reading, before running. Fix: `ffmpeg_stdout()`.

### F4. A crash, a fix, and a wrong "second bug" (ex 3)
- Crash: MKV has no `nb_frames`. The agent's fix: frames = duration x fps -> 599. The agent
  then *assumed* 599 was an off-by-one (the clip has 600 frames) and replaced the formula by
  a real packet count (`count_frames`). The packet count also says **599**: the source cut starts
  at 0.066 s, and `-t 20` keeps 599 frames. The number was right; the agent's explanation was
  not, and it had already written the wrong explanation here before checking. Kept as an
  example of an agent "fixing" something without verifying the premise. (All codecs are
  compared on the same 599 frames, so the results are not affected.)

### F5. Tests that contradicted its own API (ex 4-5)
- The agent set the API limits (height >= 144) and then wrote tests with a 120p rung and
  `height=120`: 4 failures with 422. The code was right, the tests wrong.

### F6. A "refactor" that made the code bigger (ex 8)
- First pass split complex functions: average complexity went down, but code lines went **up**
  (1728 -> 1735). Ex 8 asks to *reduce*. Second pass removed real duplication (shared FastAPI
  dependencies for the sync endpoints and their job twins, one H.264 helper for 6 commands).
  See [`docs/p2/ex8_refactor.md`](docs/p2/ex8_refactor.md).

### F7. A risky delete (tooling)
- To clear old results it ran `rm -rf evidence/p2/ex3/*`; the environment's safety check
  blocked it. Not needed: the script overwrites its outputs. Harmless here, but it is the kind
  of command that should never run unattended in Marc's folder.

### F8. The refactor introduced two bugs (ex 8)
- `Form("h264")` as the default of an Enum parameter: FastAPI passes the plain string, the
  code calls `.value` -> 3 tests red. Found by the tests, fixed with `Form(LadderCodec("h264"))`.
- `_gop` (S2 ex 9) rewritten with the new `VideoIn` dependency read the input twice
  (`await v.path(d)`); with an upload the second read is empty. Found by the agent reading
  its diff before running anything. No test covered "upload + re-encode" in `/video/gop`,
  so the tests would not have caught it: regression test added
  (`test_gop_reencode_of_an_upload`).

### F9. It claimed what it had not proven (ex 7)
- The first DASH commit said "aligned segments" and the PR said "same segment duration for
  all"; the test only read the duration attribute of the MPD. GitHub Copilot, as the second
  reviewer, called it out ("segment alignment is assumed, not enforced"). The claim turned
  out to be true, but only after a new test downloaded every segment of every rung and checked
  that each one starts with an I frame. Copilot also caught two other test gaps (no-audio
  input, one rung). Lesson for the pipeline: the implementer's description of its own PR is
  not evidence.
- The reviewer was not reliable either: 3 of its 11 findings were wrong (a PROMPTS.md entry it
  could not see because it only read the diff, limits that already existed, a "partial
  output" path that cannot happen). See `evidence/p2/ex7/review_triage.md`.

## Where it shined
- **Reading the existing repo before writing:** reused `input_args`, `probe`, `video_info`,
  `get_video`, `heavy`, the job-folder protocol and the test fixtures instead of reinventing
  them. P2 writes every file inside the request folder, as the 2-container setup requires,
  but only `FFMPEG_MODE=local` was actually run (no Docker in the sandbox).
- **Design for ex 4 "don't repeat code":** one `Codec` object per encoder, used by convert,
  codec wars, ladder and HLS. Adding a codec = one line.
- **Knowing the domain traps:** `hvc1` tag for H.265 in MP4 (Safari), `-row-mt` for VP9,
  `-b:v 0` for libvpx CRF, fixed GOP = fps x segment for aligned HLS segments, fMP4 instead of
  MPEG-TS for HEVC/AV1 HLS, libvmaf input order.
- **Reviewing beyond its task (ex 7):** while implementing issue #1 (DASH) it spotted two
  pre-existing flaws in its own earlier work from the real MPD: the HLS master playlist
  claims H.264 level 4.0 (`avc1.640028`) for every rung, and the 480p rung has a non-square
  pixel aspect (`sar 1280:1281`, from `scale=-2:480` -> 854 px). It reported them in the agent
  log instead of silently widening the PR.
- **Respecting the AI policy:** it did not write the ex 3 analysis or the ex 10 reflection; it
  left marked placeholders (rule 3 of `AI_CONTEXT.md`).

## When it lied or got lost
- **It did not invent numbers**, but it came close to *publishing wrong ones* (F1): the
  first table was produced, formatted and charted before any sanity check. Had the session
  ended there, the README would have contained a confident, false conclusion.
- **Single-pass "same bitrate" is not the same bitrate:** libvpx overshot the 500k target
  by up to 53 % (VP9: 764 kbps). The agent kept the experiment but reports the *real* kbps and
  plots quality vs real bitrate, instead of pretending the target was met.
- **Asking a second AI from Marc's account:** to complete ex 7 it tried to paste the PR diff
  into Gemini through Marc's browser; the sandbox blocked it, and it left the prompt ready
  instead of looking for another way around.
- **Claims it could not check, flagged as such:** the static-ffmpeg Dockerfile (no Docker in
  the sandbox), the two GitHub Actions (need secrets), VMAF values (no libvmaf in the sandbox).

## Verdict
Fast and good at structure and domain knowledge; unreliable at judging its own measurements.
Useful as long as a human (or a test) checks *the numbers*, not only that the code runs.
