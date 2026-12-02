# Agent log - first task with the P2 setup (ex 2: codec converter)

Agent: Claude Code (Claude Opus 5.5), 2 December 2026. Condensed from the session; every
step below happened, including the mistakes. Commands and results are literal.

## 1. Reading the context
- Read `AI_CONTEXT.md`, `services/video.py`, `services/ffmpeg_runner.py`, `app/routes/video.py`,
  `app/videos.py`, `tests/test_video.py`, `compose.yaml`, both Dockerfiles.
- Baseline: `pytest` -> **108 passed**, coverage 94 %.
- Checked the encoders before writing code (`ffmpeg -encoders`): libvpx, libvpx-vp9, libx265,
  libaom-av1, libsvtav1 present. `ffmpeg -filters | grep vmaf` -> only `vmafmotion`:
  **no libvmaf** (needed in ex 3). Decision: compute PSNR/SSIM always, VMAF when available,
  and change the FFmpeg container to a static build with libvmaf.

## 2. Design (before code)
One `Codec` dataclass per encoder (encoder, container, speed knobs, extra args) in a new
`services/transcode.py`; `convert()` builds the command from it. Same object later reused by
codec wars (ex 3), the ladder (ex 4) and HLS (ex 5), which is what ex 4 asks ("don't repeat
code"). Choices: VP8/VP9 -> WebM + Opus, H.265/AV1 -> MP4 + AAC; `-tag:v hvc1` for H.265 (Safari);
`-row-mt 1` for VP9; SVT-AV1 preset 8 rather than libaom (10x slower on 2 cores).

## 3. Implementation and the bugs the agent introduced
| # | Bug (introduced by the agent) | Found by | Fix |
|---|---|---|---|
| 1 | `available_filters()` parsed the return value of `ffmpeg()`, which is **stderr**; `ffmpeg -filters` prints to **stdout** -> the list was always empty | the agent, re-reading its own code before running it (it had even left a confused comment) | new `ffmpeg_stdout()` in `ffmpeg_runner.py`; trap added to AI_CONTEXT |
| 2 | `codec_wars()` crashed: `%d format: a real number is required, not NoneType` | first smoke run (2 s clip) | FFV1/MKV reference has no `nb_frames` -> frames = duration x fps; trap added |
| 3 | Tests used a 120p rung and `height=120`, but the agent's own API limits say `>= 144` -> 3 tests failed with 422 | pytest | the tests were wrong, not the code: changed to 144p |
| 4 | **Encoding times of Codec Wars were invalid**: the agent ran the test suite while the measurement was running on the same 2 CPUs | the agent, comparing timings (H.265 500k: 32.9 s with tests running vs 34.7 s alone; VP9 differed more) | measurement killed and restarted with nothing else running; contaminated log kept apart, not used |

## 4. Verification
- `pytest tests/test_transcode.py` -> 37 passed (4 codecs probed: codec, pix_fmt, audio codec
  per container; hvc1 tag; CRF + downscale size; bad params -> 422).
- `pycodestyle app services tests scripts` -> no output.

## 5. What the setup changed in practice
- The hard rule "never write the ex 3 analysis" made the agent stop at a placeholder in
  `docs/p2/ex3_codec_wars.md` instead of writing a conclusion from its own numbers.
- The traps list was used immediately (`-2` for even sizes, `-ss` before `-i`).
- Not used in this task: the reusable commands (they were written in the same session).
