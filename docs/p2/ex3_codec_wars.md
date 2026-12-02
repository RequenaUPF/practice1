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
- **VMAF could not be measured**: none of the ffmpeg builds we had (Ubuntu's, the agent's
  sandbox, the VM) includes libvmaf, and the static build with libvmaf referenced in
  `ffmpeg/Dockerfile` was not built. The script fills the VMAF column automatically when it
  runs on an ffmpeg with libvmaf; until then quality is PSNR-Y (luma, dB) and SSIM, computed on
  the same 599 frames for every codec.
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

## Trade-off analysis: when is AV1 worth it?

> Written by Marc with Claude's help: the professor allowed AI for this part in class
> (2 December 2026), after the statement slides said "without AI". Marc's ideas, corrected
> against the measured data.

**1. AV1 compresses the most at every bitrate.** In every row it has the lowest *real*
bitrate (515 / 1035 / 2045 / 4048 kbps) and the highest PSNR-Y (35.2 / 38.3 / 41.1 / 43.6 dB).
Read on the rate-quality curve (log interpolation between measured points), to get the same
PSNR as AV1, H.265 needs about **30-39 % more bits** (739 vs 515 kbps at 35.2 dB, 1663 vs 1035 at
38.3 dB, 3378 vs 2045 at 41.1 dB), VP9 about **24-27 % more** and VP8 about **70 % more**.

**2. The gain matters most when bits are scarce.** At a 4M target all codecs except VP8 end up
between 43.1 and 43.6 dB: at that quality the differences are small in dB and hard to see.
At 500k-1M the same saving is the difference between a watchable and a blocky picture
(VP8: 31.4 dB at 500k). So AV1 pays off most for low-bandwidth delivery: mobile networks,
lower rungs of a ladder, many simultaneous viewers.

**3. The price is encoding time, not file size.** Encoding time depends on the codec and its
preset, not on the target bitrate (AV1: 41-53 s for the 20 s clip at every target). AV1
(SVT-AV1 preset 8) is 7-25 % slower than H.265 (x265 medium): 41 vs 33 s at 500k, 53 vs 50 s
at 4M. It is faster than VP9 (58-77 s), which compresses worse, so VP9 loses on both axes.

**4. Not for live with this setup.** Real time needs 30 frames/s; AV1 reached 11-15 fps on
2 CPUs (H.265 12-18, VP9 8-10). Live AV1 needs a faster preset (with less compression), more
cores, or a hardware encoder. For live on modest hardware H.264/H.265 are the safe choice.

**5. When is AV1 worth it?** When a video is **encoded once and watched many times**: the extra
encoding is paid once, the saved bits are saved on every view. Example with our numbers for
a 10-minute video at the ~1 Mbps level: AV1 saves about 630 kbps vs H.265 (1663 -> 1035), i.e.
about 47 MB per view, and costs about 280 s more of 2-CPU encoding. With illustrative cloud
prices (assumptions, not measured: 0.05 EUR/GB of CDN traffic, 0.04 EUR per vCPU-hour) that
is ~0.002 EUR saved per view against ~0.006 EUR paid once: it pays back after about three views.
That is why YouTube and Netflix use it. It is **not** worth it for videos watched once or twice,
for live streaming without hardware encoders, or when viewers have old devices without AV1
hardware decoding (H.264 plays everywhere).

**Limits of these conclusions.** Quality is PSNR-Y and SSIM, not VMAF (no ffmpeg with libvmaf
available); PSNR does not measure perceived quality, and x265 and SVT-AV1 tune for the eye, not
for PSNR. One 20 s animated clip (easy to compress) on one machine. One preset per encoder:
slower presets change both compression and time. Single-pass rate control does not hit the
target (VP9 +53 % at 500k), so codecs are compared at equal quality, not at equal target.
