# P2 ex 4 - Encoding ladder: what we chose and why

Endpoint: `POST /video/ladder` (ZIP of renditions + `ladder.json`), also used by `POST
/video/hls` (ex 5). Code: `services/transcode.py` (`Rendition`, `DEFAULT_LADDER`,
`encode_ladder`), which reuses the `Codec` objects of ex 2 (`Codec.args`, `audio_args`,
`mux_args`): the ladder only adds scaling, VBV and a fixed GOP.

## The ladder (H.264, default)

| Rung | Resolution | Video target | Maxrate (VBV) | Audio | Real kbps on BBB 20 s | PSNR-Y vs source | SSIM |
|---|---|---|---|---|---|---|---|
| 1080p | 1920x1080 | 4500k | 6750k | AAC 128k | 5308 | 42.14 dB | 0.990 |
| 720p | 1280x720 | 2500k | 3750k | AAC 128k | 3053 | 36.15 dB | 0.973 |
| 480p | 854x480 | 1200k | 1800k | AAC 96k | 1584 | 32.67 dB | 0.943 |
| 360p | 640x360 | 700k | 1050k | AAC 64k | 918 | 30.88 dB | 0.914 |

Measured with `curl -X POST localhost:8000/video/ladder -F source=bbb_20s_src.mp4`
([`evidence/p2/ex4/ladder.json`](../../evidence/p2/ex4/ladder.json)); quality of each rung
scaled back to 1080p (bicubic) against a lossless copy of the source
([`ladder_quality.json`](../../evidence/p2/ex4/ladder_quality.json)). The clip has no audio, so
the real kbps are video only. VMAF: not measured (no libvmaf in the sandbox, see ex 3).

## Why these resolutions
- **4 rungs from 1080p (the source) to 360p**: the screens people actually use (TV/laptop
  1080p, tablet/small window 720p, phone 480p, bad mobile network 360p). Below 360p a cartoon
  becomes unreadable on any screen, and above 1080p there is nothing (the source is 1080p).
- **Standard 16:9 sizes with even dimensions** (`scale=-2:H`, 4:2:0 needs even sizes): every
  device scales them without artefacts.
- Apple's reference H.264 ladder has 9 rungs (416x234 at 145 kbps up to 1920x1080 at
  7800 kbps). We use fewer: one 20 s cartoon and a 2-CPU server do not need 9 encodes, and
  each rung clearly differs from the next one (below).

## Why these bitrates
- **Steps of ~1.8-2x** between rungs (4500/2500/1200/700): smaller steps waste encodes
  (the player would switch between almost identical qualities), bigger ones make every
  switch visible.
- **Lower than Apple's live-action numbers** because Big Buck Bunny is animation: flat
  colours and clean edges compress much better than film grain (ex 3: H.264-class codecs
  already reach ~40 dB at 2 Mbps at 1080p).
- **Capped VBR, not CBR**: `-maxrate = 1.5 x target`, `-bufsize = 2 x maxrate`. Each segment
  stays close to the target (what the player's bandwidth estimate needs) without forcing bits
  on easy scenes. The `BANDWIDTH` of the master playlist is the peak (maxrate + audio), as
  the HLS spec requires.
- **Fixed GOP = 30 fps x 4 s = 120 frames, no scene-cut keyframes** (`-sc_threshold 0`):
  every rendition starts a segment with an I frame at exactly the same instant, so the
  player can switch at any segment boundary (checked: the first frame of segments 0-2 is an
  I frame in 1080p and 360p, `evidence/p2/ex5/`).
- **Audio scales down too** (128k -> 64k): at 360p / 918 kbps, 128k of audio would be ~14 % of
  the budget.

## What the measurements say against our ladder (convex hull check)
Same bitrate, different resolution ([`convex_hull_check.json`](../../evidence/p2/ex4/convex_hull_check.json)):

| Bitrate | Our rung | PSNR-Y | Alternative | PSNR-Y |
|---|---|---|---|---|
| 2.5M | 720p (3053 kbps real) | 36.15 dB | 1080p (2993 kbps real) | **39.18 dB** |
| 1.2M | 480p (1584 kbps real) | 32.67 dB | 720p (1470 kbps real) | **34.76 dB** |
| 1.2M | 480p | 32.67 dB | 1080p (1440 kbps real) | **35.46 dB** |
| 700k | 360p (918 kbps real) | 30.88 dB | 480p (911 kbps real) | **32.04 dB** |

For this clip, **at every bitrate the higher resolution wins** in PSNR: animation is so
cheap to code that the bits are better spent on pixels than on fewer, cleaner pixels. A
per-title ladder for BBB (the Netflix approach) would switch resolution at lower bitrates
than ours. We keep the standard ladder because (1) it is a generic ladder, not tuned to
20 s of one cartoon, (2) PSNR at 1080p punishes the upscaling of the small rungs more than a
phone screen would, and (3) lower resolutions are cheaper to decode on weak devices. Custom
ladders can be passed with `ladder=1080:2500k,720:1200k,...`.

## Known limitation
The 20 s cut of BBB starts at 0.066 s; with `-r 30` the MP4 muxer fills that gap and every
rendition has 601 frames, so HLS ends with a 1-frame segment (`#EXTINF:0.033`). Players handle
it; a fix would be to trim the output to a whole number of segments.
