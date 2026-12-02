# P2 ex 3 - Codec Wars: which codec wins, and at what cost?

## Setup (what was measured, by `scripts/codec_wars.py`)
- Clip: Big Buck Bunny 1080p30, first 20 s (600 frames). Reference for the metrics: the same
  20 s decoded and stored lossless (FFV1), so the reference adds no loss.
- Codecs (`services/transcode.py`, `CODECS`): VP8 (libvpx, good, cpu-used 2), VP9 (libvpx-vp9,
  good, cpu-used 2, row-mt), H.265 (libx265, preset medium), AV1 (SVT-AV1, preset 8). Same
  single-pass target bitrate for all four: 500k, 1M, 2M, 4M.
- Measured: encoding wall time on the same machine with nothing else running, file size,
  real bitrate, quality: VMAF when ffmpeg has libvmaf, PSNR-Y and SSIM always.

## Results
| Target | Codec | Encoder | Encode time (s) | Speed (fps) | Size (KB) | Real kbps | VMAF | PSNR-Y (dB) | SSIM |
|---|---|---|---|---|---|---|---|---|---|
| 500k | VP8 | libvpx | 47.2 | 12.7 | 1652 | 678 | - | 31.42 | 0.9056 |
| 500k | VP9 | libvpx-vp9 | 58.1 | 10.3 | 1863 | 764 | - | 35.74 | 0.9631 |
| 500k | H265 | libx265 | 33.2 | 18.1 | 1535 | 630 | - | 34.55 | 0.9557 |
| 500k | AV1 | libsvtav1 | 41.1 | 14.6 | 1255 | 515 | - | 35.15 | 0.9597 |
| 1M | VP8 | libvpx | 49.2 | 12.2 | 2710 | 1112 | - | 33.12 | 0.9314 |
| 1M | VP9 | libvpx-vp9 | 63.9 | 9.4 | 3231 | 1326 | - | 37.95 | 0.9752 |
| 1M | H265 | libx265 | 37.2 | 16.1 | 3131 | 1285 | - | 37.23 | 0.9738 |
| 1M | AV1 | libsvtav1 | 46.6 | 12.8 | 2523 | 1035 | - | 38.26 | 0.9778 |
| 2M | VP8 | libvpx | 48.8 | 12.3 | 5075 | 2082 | - | 36.02 | 0.9611 |
| 2M | VP9 | libvpx-vp9 | 71.2 | 8.4 | 5785 | 2373 | - | 40.59 | 0.9851 |
| 2M | H265 | libx265 | 42.9 | 14.0 | 6425 | 2636 | - | 40.1 | 0.9853 |
| 2M | AV1 | libsvtav1 | 48.8 | 12.3 | 4985 | 2045 | - | 41.14 | 0.9876 |
| 4M | VP8 | libvpx | 49.6 | 12.1 | 9991 | 4099 | - | 39.3 | 0.9796 |
| 4M | VP9 | libvpx-vp9 | 77.1 | 7.8 | 10385 | 4261 | - | 43.24 | 0.9911 |
| 4M | H265 | libx265 | 49.5 | 12.1 | 13229 | 5428 | - | 43.13 | 0.9922 |
| 4M | AV1 | libsvtav1 | 52.8 | 11.3 | 9866 | 4048 | - | 43.63 | 0.9927 |

Notes on the data (facts, not analysis):
- **VMAF is missing** (`-`): the sandbox's ffmpeg has no libvmaf. To fill that column, run the
  same script inside the FFmpeg container built from `ffmpeg/Dockerfile` (static build with
  libvmaf):
  `docker compose run --rm api python scripts/codec_wars.py /videos/bbb_20s_src.mp4 --bitrates 500k 1M 2M 4M --out evidence/p2/ex3`
  (the api container sends ffmpeg to the FFmpeg container, which has libvmaf).
- **"Same bitrate" is the target, not the result:** single-pass rate control overshoots
  differently per encoder (e.g. VP9 at 500k target -> 764 kbps real, AV1 -> 515 kbps). That
  is why the left chart uses the *real* bitrate on the x axis.
- Encoding time: wall clock on a 2-CPU x86-64 sandbox with nothing else running, encoders
  at the presets of `services/transcode.py` (VP8/VP9 `good` cpu-used 2, x265 `medium`,
  SVT-AV1 preset 8). Other presets move these times a lot.
- A first run of this experiment had a broken quality metric (H.265/AV1 ~31 dB at any
  bitrate); it was found and fixed before these numbers: see `AI_EVALUATION.md` F1.

![Codec Wars](../../evidence/p2/ex3/codec_wars.png)

Raw data: [`evidence/p2/ex3/results.json`](../../evidence/p2/ex3/results.json).

## Trade-off analysis: when is AV1 worth it? (written by Marc, without AI)

> Course rule: the analysis of ex 3 is written by you, without AI. Nothing below this line
> was written or edited by an AI agent.

<!-- Marc: write here -->
