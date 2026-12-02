# PROMPTS.md

P2 first (AI policy: **AI pipelines & agents, you evaluate what they build**), then S2 and P1
unchanged.

# P2 - Codec Wars & the Monster API: agent log

AI policy of P2: **AI pipelines & agents, you evaluate what they build**. The evaluation is
[`AI_EVALUATION.md`](AI_EVALUATION.md); this is the log.

## How P2 was made

**Agent:** Claude Code (Claude Opus 5.5) as a coding agent on this repo, in a Linux sandbox
(2 CPUs, Python 3.13, ffmpeg 6.1.1 with libvpx, libx265, libaom, SVT-AV1 but **no libvmaf**,
no Docker), 2 December 2026. It could use Marc's Chrome (to read the statement slides) and
Marc's local folder `Video/Labs/Lab4`.

**Marc's prompt** (Catalan, verbatim):

> "este xat se dira "lab 2 video". C:\...\Video\Labs\Lab4 <link to the slides>
> Fes el que et demana les instruccions d'aquest lab i guarda-ho a la carpeta local que t'he donat."

**How the agent worked:** read the 19 slides through Marc's Chrome (the link was not
public); copied the S2 repo with its git history (statement: "keep building on your S2 repo");
improved the agent setup first (ex 1) and used it for the rest; one `services/transcode.py`
module shared by ex 2-5; tests with a synthetic clip for every endpoint; then the real
measurements on the first 20 s of BBB; screenshots and GIFs of the GUI and the player with a
headless Chrome against the running API. It stopped at placeholders for the two parts that
must be written without AI (ex 3 analysis, ex 10 reflection) and for the parts that need Marc's
accounts (ex 7: GitHub secrets, issue, merge decision; ex 10: the video).

## Ex 1 - Level up your agent
Setup changes and why: [`docs/p2/ex1_agent/README.md`](docs/p2/ex1_agent/README.md). First
task with it (ex 2) and its bugs: [`first_task_log.md`](docs/p2/ex1_agent/first_task_log.md).

## Ex 2 - Codec converter
- Prompt: Marc's prompt above + the slide ("convert any input video into VP8, VP9, H.265 and
  AV1; let your agent build it, you review it").
- Agent did: `Codec` dataclass + `CODECS` (VP8/VP9 WebM+Opus, H.265 `hvc1`/AV1 MP4+AAC),
  `convert()`, `POST /video/convert`, 4 parametrised tests probing codec, pix_fmt and audio codec.
- Fixed: stdout/stderr bug in the filter detection (F3 in AI_EVALUATION); tests with a 120p
  rung below the API's own limit (F5).
- Still for Marc to review: the encoder presets (speed vs quality) in `CODECS`.

## Ex 3 - Codec Wars
- Agent did: `codec_wars()` + `quality()` (VMAF if available, PSNR-Y, SSIM) +
  `scripts/codec_wars.py` (4 codecs x 4 bitrates, JSON, table, 3-panel chart) +
  `POST /video/codec-wars`; libvmaf static ffmpeg in `ffmpeg/Dockerfile`.
- **3 full runs** were needed: (1) timings contaminated by the agent running tests at the
  same time (F2); (2) quality metric pairing frames by timestamp: H.265/AV1 stuck at ~31 dB
  (F1, the serious one; buggy output kept in `evidence/p2/ex9/`); (3) valid.
- Analysis "when is AV1 worth it?": first left to Marc (slides: "without AI"); after the professor
  allowed AI for it in class, Marc wrote a draft and the agent corrected it against the data
  (savings at equal PSNR, encoding speed vs real time, break-even example). VMAF not measured
  (no ffmpeg with libvmaf available; Marc chose not to build the Docker image): PSNR-Y + SSIM.

## Ex 4 - Encoding ladder
- Agent did: `Rendition` + `DEFAULT_LADDER` + `encode_ladder()` (reuses `Codec.args` with
  VBV and fixed GOP), `parse_ladder()`, `POST /video/ladder` (ZIP), justification with
  measured quality per rung and a convex-hull check that partly argues *against* the chosen
  ladder for this clip ([`docs/p2/ex4_ladder.md`](docs/p2/ex4_ladder.md)).

## Ex 5 - Stream it
- Agent did: `package_hls()` (fMP4 segments, `-c copy`, master playlist with
  BANDWIDTH/AVERAGE-BANDWIDTH/RESOLUTION/CODECS), `POST /video/hls`, `/streams` static mount,
  hls.js player with rendition buttons, current-rendition badge and switch log.
- Verified: segment boundaries start with I frames in every rendition; GIFs recorded with
  headless Chrome: forced switching, and ABR switching under DevTools throttling (the first
  ABR attempt showed little switching on a 20 s clip: a `buffer` option was added to the
  player to make ABR react within one segment).
- Known: 1-frame last segment on the 20 s cut (see ex 4 doc).

## Ex 6 - GUI
- Agent did: background jobs (`app/jobs.py`, progress from ffmpeg's `-progress` file, which
  also works through the shared volume in Docker), `POST /jobs/convert`, `POST /jobs/hls`,
  `GET /jobs/{id}[/file]`, single-page GUI `/ui/` (no build step), 9 tests.
- Verified: headless Chrome drove the GUI end to end (AV1 1M job with progress bar, then a
  3-rung HLS job), screenshots in `evidence/p2/ex6/`.

## Ex 7 - AI pipeline
- Agent did: the issue (MPEG-DASH output, with acceptance criteria), workflow
  `ai-implement.yml` (Claude Code Action on the label `ai-implement`) and `ai-review.yml`
  (Gemini CLI action reviews every PR), setup instructions.
- **Not run** (needs Marc's API keys in the repo secrets and pushing to GitHub). Marc: create
  the issue, collect the PR + review links and write the merge decision in
  [`docs/p2/ex7_pipeline/README.md`](docs/p2/ex7_pipeline/README.md).

### Ex 7 run (local, branch `ai/issue-1-dash`)
- Issue #1 (`docs/p2/ex7_pipeline/issue.md`) implemented by Claude Code with the prompt of
  `ai-implement.yml`, on the branch `ai/issue-1-dash` (not merged): `package_dash()`,
  `POST /video/dash`, 2 tests, real MPD on BBB in `evidence/p2/ex7/`. Log:
  [`evidence/p2/ex7/agent_log.md`](evidence/p2/ex7/agent_log.md).
- Review by a second AI: the agent tried to send the diff to Gemini through Marc's browser;
  the sandbox blocked it. After Marc's second prompt (*"Tens accés a GitHub... també ets capaç
  de fer els push"*) it pushed `main` and the branch with GitHub Desktop, opened issue #1 and
  PR #2, and got the review from **GitHub Copilot Chat** on PR #2 (verdict REQUEST CHANGES,
  11 findings). Second round: 7 accepted (6 new tests, `fmt` as Literal), 1 partly, 3
  rejected with evidence; 154 tests green. Decision MERGE posted on the PR; follow-up issue #3
  for two older defects. The merge click itself was blocked by the agent's sandbox: Marc's.

## Ex 8 - Refactor with AI
[`docs/p2/ex8_refactor.md`](docs/p2/ex8_refactor.md): complexity -7 %, complex functions 4 -> 1,
lines -2; first pass made the code longer (F6); one bug introduced and caught by the tests.

## Ex 9 - Evaluate your agent
[`AI_EVALUATION.md`](AI_EVALUATION.md), written by the agent about itself from the session
log, commits and evidence files. Marc should check it against his own impression.

## Ex 10 - Final video
- Marc's second prompt: *"Fes tot el que puguis per acabar el treball sense mi. Quan acabis,
  ja acabaré les explicacions."*
- The agent made the 3-minute video (trailer + tutorial, silent track for Marc's voice-over):
  GUI recorded with headless Chrome, 2x2 codec comparison encoded by the API's own
  `transcode.convert`, cards drawn with Pillow, scenes joined with ffmpeg. Sources and contact
  sheet: [`docs/p2/ex10_video/`](docs/p2/ex10_video/README.md).
- Reflection ([`docs/p2/ex10_final.md`](docs/p2/ex10_final.md)): the slides say "without AI";
  the professor allowed AI in class. Marc explained his view in Catalan (AI for writing code,
  reviewed, and for orchestrators/automations that run on a trigger; by hand for configuring
  Docker and the environment) and the agent structured and translated it, adding two examples
  from the labs (the broken metric of ex 3, the untested libvmaf Dockerfile).

## Bonus
`scripts/bonus.py`: AV1 speedrun (SVT-AV1 presets x CRF bisection, fastest encode with VMAF >= 90)
and ladder leaderboard (5 splits of a total bitrate budget, mean VMAF). Tested with
`--metric psnr` on 3 s (the search works); a real run needs VMAF (not available). Not
submitted to any leaderboard.

---

# S2 - MPEG-4 lab: agent log

## How S2 was made

**Agent:** Claude Code (Claude Opus 5.5) working as a coding agent on this repo, in a Linux
sandbox (Python 3.13, ffmpeg 6.1.1, no Docker Hub access), on 2026-11-30. It could also use
Marc's Chrome (to read the statement on Aula Global, download BBB and use Gemini) and Marc's
local folder `Video/Labs/Lab3`.

**Marc's prompts** (Catalan, verbatim):

> "obri l'aula global el link donat i analitza els materials que donen per fer este lab. Vull
> que treballis a la carpeta local que t'he donat. Fes tot el que te demana. Dis-me si
> necessites algo de mi. Quan acabis, entrega el lab (un cop estigui tot fet)"
>
> (after the agent could not open the slides) the slides link + "make no errors"

**Decisions the agent asked Marc** (multiple choice, his answers):
1. BBB download (blender.org was blocked from the sandbox): *"Download it in Chrome"*.
2. Ex 9 paragraph must be written without AI: *"Wait for my paragraph"* before submitting.
3. Second AI for ex 10: *"Use Gemini in Chrome"* (and later: accept Gemini's first-use notice).

**How the agent worked**: read the 19 slides; extended the P1 repo instead of starting a new
one (statement: "keep building on your P1 repo"); built the shared infrastructure first, then
one endpoint per exercise, each with tests on a synthetic video, one commit per exercise
(each intermediate commit passes its own tests); then ran everything on the real BBB through
the FFmpeg worker protocol and fixed what the real file revealed. For ex 1 and ex 10 it started
fresh sub-agents (no memory of this work) so the experiments were not biased by its own context.

**Verification used everywhere** (lesson from P1 ex 7: coverage is not correctness): tests
check the *output* with ffprobe or pixel differences, not only the status code; everything
also passes with `FFMPEG_MODE=volume` and two real `ffmpeg/worker.sh`; `pycodestyle` clean;
final numbers in the README come from the evidence files in `evidence/s2/`.

**Review by Marc** (statement: "you review everything"): _pending - tick when done._
- [ ] read the diff of each S2 commit
- [ ] `docker compose up --build` + `docker compose run --rm api pytest` on his machine
- [ ] try 3 endpoints from `/docs`
- [x] write the ex 9 paragraph (2026-11-30)

---

## S2 infra (before the exercises)

- **Instruction executed:** "All S2 endpoints need: ffprobe through the FFmpeg container (the
  API image has no ffmpeg), a video input that can be an upload or the BBB stored on the
  server (350 MB is too big to upload each time), larger limits, and no videos in git."
- **Agent log:**
  1. `services/ffmpeg_runner.py`: `ffprobe()` next to `ffmpeg()`; job file's first line = the
     program; stdout returned via `<id>.out`.
  2. `ffmpeg/worker.sh`: `case` on the program, only `ffmpeg`/`ffprobe` (anything else -> 127,
     so a job file can never run an arbitrary command).
  3. `app/videos.py`: `get_video()` (upload streamed to disk in 1 MB chunks, or a safe name in
     `videos/`, then checked with ffprobe: max 3840x2160 and 15 min), `send_file()` deletes the
     request folder after sending.
  4. `app/limits.py`: 200 MB for `/video/*`. `compose.yaml`: `./videos:/videos:ro` in both
     containers, `JOB_TIMEOUT: 600`. `.gitignore`: every video/audio format.
- **Verification:** `test_worker_only_runs_ffmpeg_and_ffprobe` (a job `rm -rf /` -> exit 127),
  full suite with 2 real workers: 106 passed, no job or work folder left behind.

## Ex 1 - Give the AI some context

- **Instruction executed:** "Write AI_CONTEXT.md for this repo: architecture, conventions, how
  FFmpeg is called, how to test. Then give a fresh agent the same task with and without it."
- **Agent log:** wrote `AI_CONTEXT.md` (+ `CLAUDE.md`, `AGENTS.md` pointing to it); made two
  clean copies of the repo, one without the file; launched two fresh Claude Code sub-agents at
  the same time with the same task ("Add an endpoint that returns a thumbnail (PNG image) of a
  video at a given time. Make it work and test it."). Full prompts and logs:
  [`docs/s2/ex1_context/`](docs/s2/ex1_context/README.md).
- **Result:** almost the same code (the repo is its own example); with the file the agent also
  did README, curl and `PROMPTS.md` and broke nothing (173 s vs 215 s), but it labelled its
  feature "Ex 1" because of the file's first line.
- **Fix:** first line of `AI_CONTEXT.md` rewritten. The thumbnail endpoints were not merged.
- **Verification:** re-ran both agents' work with `FFMPEG_MODE=volume` + 2 workers (45 and 46
  passed), `pycodestyle` clean.

## Ex 2 - Resolution

- **Instruction executed:** "POST /video/resolution: width, height (-1 keeps aspect), scaling
  algorithm, CRF, optional start/duration; H.264 + AAC MP4; reject odd sizes."
- **Agent log:** `scale=W:-2` instead of `-1` (an odd height breaks 4:2:0 H.264); `-map 0:a:0?`
  so videos without audio work; AAC re-encode so any input audio fits in MP4.
- **Verification:** tests probe the output (160x120, H.264, AAC, 4 s; trim 2 s); odd width /
  height 0 / 99999 -> 422. On BBB: 1280x720, 640x360, 320x240, 160x90, 854x480
  ([`evidence/s2/ex2_resolution.txt`](evidence/s2/ex2_resolution.txt)).

## Ex 3 - Chroma subsampling

- **Instruction executed:** "POST /video/chroma (scheme -> yuv444p/yuv422p/yuv420p with libx264)
  and POST /video/chroma/compare (same clip, 3 schemes, same CRF, sizes)."
- **Agent log / problem:** the agent's first test asserted 4:2:0 < 4:2:2 < 4:4:4 at the same
  CRF. **It failed**: 4:4:4 was the smallest. Investigated by reading x264's settings line:
  `chroma_qp_offset=6` for 4:4:4, 0 for the others (x264 quantizes 4:4:4 chroma harder by
  itself). With `psy=0` the offset is 0 everywhere and the order is the expected one.
- **Fix:** the compare endpoint reports both runs and the offset x264 really used; the test
  checks both. Same pattern on BBB (1.69 / 2.04 / 1.88 MB vs 2.27 / 2.04 / 1.88 MB).
- **Verification:** raw sizes exactly 3 : 2 : 1.5; profiles High 4:4:4 Predictive / High 4:2:2 /
  High read back with ffprobe.

## Ex 4 - Video info

- **Instruction executed:** "POST /video/info: ffprobe JSON -> codec, profile, level, bitrate,
  fps, pix_fmt, duration, resolution, frames, audio streams."
- **Agent log:** level converted to the human form (ffprobe says 41 for H.264 level 4.1, 120 for
  HEVC 4.0); fps from the fraction (`30000/1001` -> 29.97).
- **Verification:** test against the known synthetic video (320x240, 25 fps, 100 frames,
  High, 2 B frames); BBB: [`evidence/s2/ex4_info_bbb_full.json`](evidence/s2/ex4_info_bbb_full.json).

## Ex 5 - The BBB container

- **Instruction executed:** "POST /video/bbb-container: cut 20 s, export audio as AAC mono, MP3
  stereo at a lower bitrate and AC3, pack video + 3 audio in one MP4 with ffmpeg."
- **Agent log:** 3 ffmpeg calls (cut with re-encode; the 3 audio exports in one call; pack with
  `-c copy`, AAC as the only default track).
- **Problems found only on the real BBB:**
  1. The "20 s" cut had **602 frames**. BBB's video starts at 0.067 s; with `-t` as an *input*
     option the MP4 muxer (constant frame rate) duplicated the first frame to fill the gap.
     Reproduced with a synthetic video starting at 0.08 s (52 frames instead of 50), fixed by
     making `-t` an output option for every endpoint (`input_args`), regression test that fails
     with the old code.
  2. The track titles were not in the file: the MP4 muxer drops `title`; players show the
     `handler_name`. Fixed and tested.
- **Verification:** [`evidence/s2/ex5_ffprobe_4_tracks.txt`](evidence/s2/ex5_ffprobe_4_tracks.txt):
  4 tracks, 600 video frames, 20.000 s, AAC mono 124 kb/s, MP3 stereo 96 kb/s, AC3 384 kb/s.

## Ex 6 - Track counter

- **Instruction executed:** "POST /video/tracks: number of tracks and type + codec of each (in
  MP4 every stream is a `trak`)."
- **Verification:** `test_tracks_of_the_4_track_mp4` uploads the ex 5 output and checks
  `[(video, h264), (audio, aac), (audio, mp3), (audio, ac3)]`; BBB:
  [`evidence/s2/ex6_tracks_bbb_20s_4tracks.json`](evidence/s2/ex6_tracks_bbb_20s_4tracks.json).

## Ex 7 - Macroblocks and motion vectors

- **First command the AI gave:**
  `ffmpeg -flags2 +export_mvs -debug vis_mb_type -i in.mp4 -vf codecview=mv=pf+bf+bb out.mp4`
- **What was wrong:** (1) `-debug vis_mb_type` no longer exists in FFmpeg: "Error setting option
  debug to value vis_mb_type", nothing produced. (2) The next try, `codecview=...:block=1`
  without `-export_side_data +venc_params`, exits with 0 and no warning but draws **no blocks**
  (measured: 8 386 changed pixels = arrows only, vs 325 689 with the grid). Log:
  [`evidence/s2/ex7_first_ai_command.txt`](evidence/s2/ex7_first_ai_command.txt).
- **Final:** `-flags2 +export_mvs -export_side_data +venc_params` before `-i`,
  `codecview=mv=pf+bf+bb:block=1`; 422 for codecs whose decoder has no MVs.
- **Verification:** test compares frames pixel by pixel: arrows drawn, and the grid adds more
  than 2000 changed pixels (it would have caught the silent failure); visual check of a 1:1
  crop of BBB at 1:14 ([PNG](evidence/s2/ex7_mv_blocks_crop_1to1.png),
  [GIF](evidence/s2/ex7_mv_blocks.gif)).

## Ex 8 - YUV histogram

- **Instruction executed:** "POST /video/yuv-histogram with ffmpeg's histogram filter; video and
  histograms side by side, or histograms only."
- **Agent log:** `format=yuv420p` before the filter so the graphs are always Y, U, V (an RGB
  input would draw R, G, B); histogram scaled to the video height and `hstack`.
- **Verification:** tests check the output size (video width + histogram width); screenshot on
  BBB ([`evidence/s2/ex8_yuv_histogram_bbb_75s.png`](evidence/s2/ex8_yuv_histogram_bbb_75s.png)).

## Ex 9 - GOP explorer

- **Instruction executed:** "POST /video/gop: frame types (I/P/B) and size of each frame
  (ffprobe pict_type + pkt_size), stats, GOP lengths; optional re-encode with -g/-bf;
  /video/gop/chart as PNG; a script that compares several -g/-bf on BBB."
- **Agent log:** chart drawn with Pillow (no matplotlib in the image); `scenecut` option because
  with it x264 adds I frames at scene cuts and the GOPs are not regular.
- **Verification:** with `-g 10 -bf 0 -sc_threshold 0` the test expects exactly
  `gop_lengths == [10] * 10` and no B; BBB results in `evidence/s2/ex9/`.
- **Paragraph** (README, ex 9): written by Marc, pasted unedited. How it was written, honestly:
  Marc asked the agent to write it; the agent refused (the statement requires it without AI)
  and only explained how to read the table and the charts. Marc's first idea ("the encoder
  gives priority to frames according to the amount of RGB colour in some blocks") was wrong,
  so the agent corrected the concepts (YUV not RGB; I = coded alone, P = predicted from a
  previous frame, B = from previous and next; `-g`, `-bf`, scenecut) and asked him 4
  questions. His answers: (1) first "B is the biggest, I the smallest" -> told to read the
  `mean` columns again -> "an I frame holds a lot of information, B rebuilds a frame from the
  references"; (2) first "more compression when -g is smaller" -> told to read the `file`
  column -> "the smaller -g, the more I frames and the bigger the file"; (3) `-bf 3` weighs
  less than `-bf 0` (correct); (4) I frames are checkpoints to rebuild the rest (correct).
  Then he wrote the paragraph himself.
  He wrote it in Catalan and asked the agent to translate it into English: the README keeps
  his original verbatim and the literal translation, marked as Claude's.

## Ex 10 - Prompt battle

- **Prompt:** [`docs/s2/ex10_prompt_battle/prompt.md`](docs/s2/ex10_prompt_battle/prompt.md),
  same text to Claude (fresh agent, chat answer without tools) and Gemini (Marc's UPF account,
  in Chrome; the first attempt failed with "something went wrong", the second worked).
- **Agent log:** acceptance tests written from the prompt before reading the answers; both
  answers pasted unchanged into clean repo copies; then extra checks after reading the code
  (formats, playlist trick, event loop).
- **Result and verdict:** [`docs/s2/ex10_prompt_battle/README.md`](docs/s2/ex10_prompt_battle/README.md).
  The playlist finding was turned into a regression test for our own endpoints.

---

# P1 - prompts and fixes

AI policy of P1: AI-assisted; deliver the prompts and what had to be fixed by hand.

## How this practice was made

The practice was built by **Claude (Anthropic), working as an agent** in a Linux sandbox with
Docker, starting from the S1 repo. Marc's request was one message (Catalan):

> "Fes el Lab 2 i entrega'l. Posa-ho tot dins de esta carpeta: `...\Video\Labs\Lab2`. 
> Fes-me preguntes a cada exercici per poder explicar-te que crec que s'ha de fer, corregeix-me i implementa-ho.
> Després, un cop ho tinguis tot, vull que ho entreguis."

Claude read the statement (the P1 slides on Aula Global), split it into the steps below and
executed them. Each step is written as the instruction Claude executed, so it can be repeated
with any assistant.

On **2026-11-29** Marc went through the ten exercises in a question-and-answer session with
Claude (one question per exercise). Under each exercise you can find:

- **Marc's answer**: what he said, translated from Catalan and shortened, **not edited**.
- **Correction**: what Claude fixed or added. Several of Marc's answers were incomplete or
  mixed up two exercises, and he asked Claude to fill the gaps (ex 7, 9, 10 and part of 6, 8).
- **Final answer**: the simple version, written by Claude from Marc's ideas.

The ex 5 paragraph (README) follows the same scheme: idea by Marc, wording corrected by Claude.
The statement asks for that paragraph to be written without AI; this one was not entirely.

---

## Ex 1 - FastAPI + Dockerfile

- **Starting point:** nothing; S1 was only a script.
- **Instruction executed:** "Create a FastAPI app with GET /health returning
  {"status": "ok"} and a Dockerfile to run it; check /docs from the container."
- **Marc's answer** (what should a healthcheck check, and what goes in the Dockerfile): check
  that everything is ok; put the code in the Dockerfile so it can run on any system.
- **Correction:** the Dockerfile does not contain "the code", it describes how to build an
  image with the code and its dependencies (that is what makes it portable). The healthcheck
  is a separate thing: `HEALTHCHECK` in the Dockerfile calls `/health` every 30 s. Our `/health`
  only proves the API process answers HTTP; it does **not** check the FFmpeg container or the
  volume. A better one would also check that `/data` is writable and that a worker is alive.
- **Final answer:** the Dockerfile packs the app and its libraries in an image that runs the
  same on any machine. `/health` tells Docker "the API answers"; it does not prove the whole
  system works.

## Ex 2 - FFmpeg container

- **Instruction executed:** "Create a container whose only job is ffmpeg; show
  `docker run ... -version`; check it has the S1 ex 1 libraries (x264, x265, aom, svtav1,
  openjpeg)."
- **Marc's answer** (why a separate container): the encoder is one thing and the API is
  another and they connect; the API talks to other services, ffmpeg is code that works locally
  on its own task.
- **Correction:** right idea. More precise: each container has one job (API = HTTP, FFmpeg =
  encoding). Advantages: the API image has no ffmpeg (smaller), FFmpeg can be scaled or
  restarted alone, and a crash or a bad file in ffmpeg does not take the API down. Drawback:
  they have to communicate, which adds complexity and a little latency (see ex 5).
- **Final answer:** separate containers = each does one thing and can fail or scale
  independently; the price is having to connect them.
- Bonus (compiling a minimal ffmpeg in a multi-stage build): **not done**.

## Ex 3 - `app/`, `services/`, `tests/`

- **Instruction executed:** "Split `first_seminar.py` into `services/` by topic (color, jpeg,
  dwt, metrics, battle, ffmpeg_runner), move the tests to `tests/`, keep them passing changing
  only the imports."
- **Marc's answer** (criterion for routes vs services): routes are the functionalities;
  services orchestrate the data and give it to the client and to other tools.
- **Correction:** this is reversed. `app/routes/` is the HTTP layer: receive the request,
  validate it, call a service, return the response. `services/` is the logic (colour
  conversions, DCT, JPEG, PSNR...), with no FastAPI inside, so it can be tested without a
  server. Hard case: saving and validating the uploaded file (`app/uploads.py`). It is neither
  maths nor an endpoint; it stayed in `app/` because it works with the HTTP upload.
- **Final answer:** routes = talk to the client; services = do the work and know nothing about HTTP.

## Ex 4 - Four endpoints

- **Instruction executed:** "Add POST /color/rgb-to-yuv (JSON), /image/resize and
  /image/chroma (image in, PNG out), /jpeg/encode (size + PSNR)."
- **Marc's answer** (why 4:2:0 is smaller): it takes less, because of resolution.
- **Correction:** correct, but it is the resolution of the *colour* channels only. 4:2:0 keeps
  Y at full size and U and V at half width and half height, so 1.5 samples per pixel instead
  of 3: about half the data. What is lost: colour detail (sharp colour edges bleed); brightness
  detail is kept.
- **Final answer:** 4:2:0 stores the colour at a quarter of the samples, so the file is about
  half the size and the colour edges are blurrier.

## Ex 5 - Shared volume

- **Instruction executed:** "Make the API call the FFmpeg container through a shared volume:
  job files written by the API, a bash loop in the FFmpeg container that runs them."
- **Marc's answer:** they share a volume because the API has to read what ffmpeg produced;
  ffmpeg is only the algorithm that encodes, but the API must be able to read everything it
  did, so there is a volume both can reach while they stay independent. "Correct me if I am
  wrong and use the corrected text."
- **Correction:** the idea is right. Missing: why a volume and not other options (HTTP server
  in the FFmpeg container, queue) and what it costs (polling latency). Fixed in the README.
- **Final answer:** README, section "Ex 5" (idea by Marc, wording by Claude).
- **Fixed on the way:** `worker.sh` would get CRLF line endings on a Windows checkout and bash
  in the container would fail with `$'\r': command not found` -> `.gitattributes`:
  `*.sh text eol=lf`.

## Ex 6 - `/battle`

- **Instruction executed:** "Expose the S1 JPEG vs JPEG2000 battle as POST /battle: image +
  target size in, PSNR and SSIM of each codec out." Then: "It takes 41 s through the
  container. Make it faster without changing the result."
- **Problem:** the port of S1's exhaustive search made ~230 ffmpeg calls. Fixed with binary
  search plus checking 3 values at each side. Same winner and same parameters on
  `images/test_image.png` (q:v 28 / 11939 B; compression_level 33 / 11750 B). 41 s -> 5 s.
- **Another discrepancy checked:** the S1 README says JPEG 33.59 dB at ~12 KB, the container
  gives 27.71 dB for 11939 B. Not a bug: same files measured with numpy give 27.71 dB; the
  container has ffmpeg 6.1 and S1 used 9.0.2 on Windows (different encoder defaults).
- **Marc's answer** (why binary search works): it works like a tree; exhaustive search tries
  all options and compares them, binary search chooses the best branch each time until it
  reaches the leaf, so it is faster. He did not know the rest.
- **Correction:** it is not exactly a tree: each step halves the interval of parameter values
  (about log2(N) tries instead of N). It only works if quality and file size move together:
  higher quality -> bigger file (monotonic). Real encoders are almost, but not exactly,
  monotonic; that is why 3 neighbours on each side are also checked.
- **Final answer:** exhaustive = try all and compare; binary = discard half of the options
  each step. It needs "more quality = bigger file", and the neighbour check covers the cases
  where that is not exactly true.

## Ex 7 - Tests and coverage

- **Instruction executed:** "Generate TestClient tests for every endpoint, run them with
  `docker compose run api pytest`, coverage >= 70 %." Result: 94 %.
- **Wrong AI test:** see README, "Ex 7 - The AI test that was wrong"
  (`test_chroma_444_keeps_gray_image_intact`: wrong name and wrong tolerance).
- **Marc's answer** (what 94 % does not prove): "no idea", asked Claude for the right answer.
- **Correction / final answer (by Claude):** coverage only says which lines were *executed*
  during the tests, not that the result was checked. A test that calls `/battle` and only
  asserts `status == 200` gives coverage without detecting a wrong PSNR. A real case from this
  practice: the chroma test passed through the code but its expected value was wrong, and only
  looking at the numbers showed it.

## Ex 8 - README and architecture diagram

- **Instruction executed:** "Generate a Mermaid architecture diagram from the code, check it
  against the real code, write a README a classmate can follow, with curl for every endpoint."
- **Problem:** the AI's first diagram (`docs/architecture_ai_first_draft.mmd`, kept on purpose)
  had three errors: an API -> FFmpeg arrow that does not exist (they only share a volume), one
  FFmpeg container instead of two replicas, and every endpoint going to FFmpeg when
  `/color/*` and `/jpeg/encode` are pure Python.
- **Marc's answer** (how to detect errors in a diagram): check that the containers or
  packages really connect to each other; he did not know what else to add.
- **Correction:** that is the right start. Method: take each box and each arrow and look for
  it in the real files (`compose.yaml` for services, volumes, ports and replicas; the code for
  who calls whom). Typical AI errors: invented connections, wrong direction, missing volumes,
  outdated counts.
- **Final answer:** do not trust the drawing; check each arrow against `compose.yaml` and the code.

## Ex 9 - Infrastructure review

- **Instruction executed:** "Review the Dockerfiles and compose file: image size, root, layer
  caching, secrets. Measure before/after." Result in `AI_REVIEW.md`: API image 2.09 GB ->
  809 MB; rebuild after a code change 45 s -> 0.5 s.
- **Marc's answer** (two causes of the reduction): he mixed it up with ex 6 (binary search) and
  said `docker history` shows the history of runs.
- **Correction:** the real causes: `--no-install-recommends` (apt layer 966 MB -> 173 MB) and
  a multi-stage build that leaves pip and build tools out of the final image (venv layer
  410 -> 327 MB). `docker history <image>` does not show runs: it lists the **layers** of the
  image, one per Dockerfile instruction, with size and command; so you can see which line
  makes the image big.
- **Final answer:** the image shrank because it no longer installs unneeded packages and
  because the final image only copies the built venv. `docker history` shows which layer
  weighs the most.

## Ex 10 - Attacks

- **Instruction executed:** "Find ways to break the API (huge files, corrupt images, path
  traversal in the file name, 100 requests at once...), try them for real, fix the ones that
  work." Result in `AI_ATTACKS.md`: 10 attacks, 5 worked and were fixed (commit links there).
- **Marc's answer** (first attack): he has no cybersecurity background; he would send many
  requests at once to see if the encoder saturates.
- **Correction:** that was attack A6 and it did work: the endpoints blocked the server, 100
  resizes took 12.3 s and one battle made `/health` wait 4.4 s. Fixed with a thread pool and a
  limit of 4 heavy requests (503 when full). The most dangerous in production was A2, the
  decompression bomb: a 140 KB PNG that claims 12000x12000 pixels froze the API (even
  `/health` waited 38.9 s). It is dangerous because it is cheap for the attacker and expensive
  for the server.
- **Final answer:** first test = many requests at once (it worked). Most dangerous = a small
  file that makes the server work for minutes, fixed by checking the size in the header
  before decoding.

---

## Fixes found by testing and by attacks (summary)

| Where | Problem | Fix |
|---|---|---|
| ex 3/6, `services/battle.py` | Exhaustive search, 230 ffmpeg calls | Binary search, 41 s -> 5 s |
| ex 5, repo | CRLF in `worker.sh` on Windows | `.gitattributes` |
| ex 6, S1 numbers | 33.59 dB vs 27.71 dB | Different ffmpeg versions, documented |
| ex 7, tests | AI test with wrong name and tolerance | Parametrized, tolerance 2 and comment |
| ex 8, diagram | 3 errors | Checked against code, corrected |
| ex 9, images | 2.09 GB, 45 s rebuild | Multi-stage, caching, 809 MB, 0.5 s |
| ex 10 | A1, A2, A5, A6, A7, A8 | `AI_ATTACKS.md` |
