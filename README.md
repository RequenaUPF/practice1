# practice1 - the Monster API (S1 -> P1 -> S2 -> P2)

*Sistemes de Codificació d'Àudio i Vídeo* (UPF, 2026). One repo that grows lab by lab:
S1 (mini-JPEG) -> P1 (the same code behind a FastAPI API in two Docker containers) -> S2
(MPEG-4 lab: `/video/*` endpoints on Big Buck Bunny) -> **P2 (Codec Wars: transcoding,
encoding ladder, HLS streaming, GUI, AI pipelines)**. P2 comes first below, then S2 and P1
unchanged.

# P2 - Codec Wars & the Monster API (final chapter)

Transcoding, adaptive streaming and AI agents on top of everything above. Built by an AI
coding agent (Claude Code) and evaluated by Marc: agent log in [`PROMPTS.md`](PROMPTS.md#p2---codec-wars--the-monster-api-agent-log),
evaluation in [`AI_EVALUATION.md`](AI_EVALUATION.md), context in [`AI_CONTEXT.md`](AI_CONTEXT.md).

```bash
docker compose up --build        # API + GUI on http://localhost:8000  (Swagger: /docs)
docker compose run --rm api pytest
```
GUI: **http://localhost:8000/ui/** (upload or pick a server video -> codec or ladder ->
progress bar -> play the result). The FFmpeg container is now a static ffmpeg build with
**libvmaf** (Ubuntu's ffmpeg has none), SVT-AV1, libaom, libvpx and x265.

## P2 endpoints

| Ex | Method + path | In (besides `source` or `file`, `start`, `duration`) | Out |
|---|---|---|---|
| 2 | POST `/video/convert` | `codec` vp8 / vp9 / h265 / av1 (/ h264), `bitrate` or `crf`, `height` | WebM (VP8/VP9 + Opus) or MP4 (H.265 `hvc1` / AV1 + AAC); headers `X-Codec`, `X-Bytes`, `X-Encode-Seconds` |
| 3 | POST `/video/codec-wars` | `bitrate` (same for all), `codecs`, `duration` (<= 20 s) | JSON: time, size, real kbps, VMAF / PSNR-Y / SSIM per codec |
| 4 | POST `/video/ladder` | `ladder` (`1080:4500k,720:2500k,...`), `codec` h264/h265/av1, `segment_s` | ZIP: one MP4 per rung + `ladder.json` |
| 5 | POST `/video/hls` | same as ladder | JSON: `master` playlist URL (`/streams/<id>/master.m3u8`) + `player` URL |
| 7 | POST `/video/dash` | same as ladder | JSON: `mpd` URL (`/streams/<id>/manifest.mpd`); built by the AI pipeline (issue #1) |
| 6 | POST `/jobs/convert`, POST `/jobs/hls` | same as `/video/convert`, `/video/hls` | 202 + job id (background) |
| 6 | GET `/jobs/{id}`, GET `/jobs/{id}/file` | - | status, %, stage / the output file |
| 5-6 | GET `/ui/`, `/ui/player.html?src=...` | - | GUI and HLS player (hls.js) |

```bash
B=bbb_sunflower_1080p_30fps_normal.mp4
curl -X POST localhost:8000/video/convert -F source=$B -F duration=20 -F codec=av1 -F bitrate=1M -D - -o bbb_av1.mp4
curl -X POST localhost:8000/video/convert -F source=$B -F duration=20 -F codec=vp9 -F crf=33 -o bbb_vp9.webm
curl -X POST localhost:8000/video/codec-wars -F source=$B -F duration=5 -F bitrate=1M
curl -X POST localhost:8000/video/ladder -F source=$B -F duration=20 -o ladder.zip
curl -X POST localhost:8000/video/hls -F source=$B -F duration=60 -F segment_s=4     # -> open "player"
curl -X POST localhost:8000/video/dash -F source=$B -F duration=60                    # -> "mpd"
curl -X POST localhost:8000/jobs/convert -F source=$B -F codec=h265 -F duration=20   # -> {"id": ...}
curl localhost:8000/jobs/<id>
python scripts/codec_wars.py videos/$B --bitrates 500k 1M 2M 4M --out evidence/p2/ex3   # ex 3, full
```

## P2 deliverables

| Ex | Deliverable | Where |
|---|---|---|
| 1 | improved agent setup + log of its first task | [`docs/p2/ex1_agent/`](docs/p2/ex1_agent/README.md), `AI_CONTEXT.md`, [`.claude/`](.claude/) |
| 2 | endpoint + what the agent did and what had to be fixed | `/video/convert`, [`docs/p2/ex1_agent/first_task_log.md`](docs/p2/ex1_agent/first_task_log.md), `PROMPTS.md` |
| 3 | table + chart + trade-off analysis (Marc + Claude, AI allowed by the professor in class) | [`docs/p2/ex3_codec_wars.md`](docs/p2/ex3_codec_wars.md), [`evidence/p2/ex3/`](evidence/p2/ex3/) |
| 4 | endpoint + ladder with justification | `/video/ladder`, [`docs/p2/ex4_ladder.md`](docs/p2/ex4_ladder.md) |
| 5 | GIF of the player switching quality | [`evidence/p2/ex5/player_quality_switching.gif`](evidence/p2/ex5/player_quality_switching.gif) (forced), [`player_abr_auto_throttled.gif`](evidence/p2/ex5/player_abr_auto_throttled.gif) (ABR under throttling) |
| 6 | working demo | `/ui/`, screenshots in [`evidence/p2/ex6/`](evidence/p2/ex6/) |
| 7 | PR with AI review + decision | [issue #1](https://github.com/RequenaUPF/practice1/issues/1) -> [PR #2](https://github.com/RequenaUPF/practice1/pull/2) (Claude implements, Copilot reviews, decision: merge), [`docs/p2/ex7_pipeline/`](docs/p2/ex7_pipeline/README.md) |
| 8 | `git diff --stat` + metrics table | [`docs/p2/ex8_refactor.md`](docs/p2/ex8_refactor.md), [`evidence/p2/ex8/`](evidence/p2/ex8/) |
| 9 | `AI_EVALUATION.md` with real cases | [`AI_EVALUATION.md`](AI_EVALUATION.md) |
| 10 | 3-minute video + one-page reflection (Marc's ideas, structured by Claude; AI allowed by the professor in class) | **[video](https://youtu.be/znt1JDag85M)**, [`docs/p2/ex10_final.md`](docs/p2/ex10_final.md), how the video was made: [`docs/p2/ex10_video/`](docs/p2/ex10_video/README.md) |
| Bonus | AV1 speedrun / ladder leaderboard | search script ([`scripts/bonus.py`](scripts/bonus.py)), tested with PSNR; **not submitted**: the challenges are judged on VMAF, which could not be measured |

## Results in one view (BBB 1080p, first 20 s)

![Codec Wars](evidence/p2/ex3/codec_wars.png)

Codec Wars (PSNR-Y and SSIM; **VMAF could not be measured**, see below), from [`evidence/p2/ex3/table.md`](evidence/p2/ex3/table.md):

| Target | VP8 | VP9 | H.265 | AV1 |
|---|---|---|---|---|
| 1M: real kbps / PSNR-Y / encode s | 1112 / 33.12 / 49.2 | 1326 / 37.95 / 63.9 | 1285 / 37.23 / 37.2 | 1035 / 38.26 / 46.6 |
| 2M: real kbps / PSNR-Y / encode s | 2082 / 36.02 / 48.8 | 2373 / 40.59 / 71.2 | 2636 / 40.10 / 42.9 | 2045 / 41.14 / 48.8 |

Default ladder (H.264): 1080p 4.5M / 720p 2.5M / 480p 1.2M / 360p 700k, PSNR-Y 42.1 / 36.2 /
32.7 / 30.9 dB against the source ([`docs/p2/ex4_ladder.md`](docs/p2/ex4_ladder.md)).

![GUI](evidence/p2/ex6/gui_4_hls_result.png)

### Known limitations (P2)
- **VMAF was not measured.** None of the ffmpeg builds available to us has libvmaf
  (Ubuntu's ffmpeg, the agent's sandbox, the VM). The code computes VMAF whenever the
  ffmpeg has the `libvmaf` filter (`transcode.has_vmaf()`), and `ffmpeg/Dockerfile` points to a
  static build that includes it, but that image was not built and tested. Ex 3 therefore
  compares quality with PSNR-Y and SSIM, measured on the same frames.
- Jobs live in the memory of one uvicorn process (restart = lost jobs). HLS outputs are
  deleted after 1 h.
- H.265 plays in Safari/Edge only; AV1 HLS needs a browser with AV1 decoding.
- hls.js is loaded from jsDelivr (no build step): the GUI needs internet for the player.


# S2 - MPEG-4 lab: containers, GOP, motion vectors, AI agents

The mission: take an MP4 apart. Ten exercises, each one a new endpoint (or an AI experiment),
built by an AI coding agent (Claude Code) on this repo and reviewed; the agent log of every
exercise and how it was verified are in [`PROMPTS.md`](PROMPTS.md). Context for agents:
[`AI_CONTEXT.md`](AI_CONTEXT.md).

## Run it with Big Buck Bunny

```bash
git clone https://github.com/RequenaUPF/practice1.git && cd practice1
# Big Buck Bunny is NOT in git (.gitignore). Download it from the official site
# (https://peach.blender.org/download/ -> https://download.blender.org/demo/movies/BBB/),
# unzip bbb_sunflower_1080p_30fps_normal.mp4.zip and put the .mp4 in videos/
docker compose up --build             # API on http://localhost:8000/docs
docker compose run --rm api pytest    # 108 tests through the FFmpeg container
```

`videos/` is mounted read-only at `/videos` in both containers, so every video in it can be
used by name (`-F source=...`) instead of uploading it. Any endpoint also accepts an upload
(`-F file=@my.mp4`, up to 200 MB) and `start` / `duration` (seconds) to work on a part.
Save an output into `videos/` and it becomes a `source` too: that is how
`bbb_20s_4tracks.mp4` (ex 5) is reused by the other exercises.

Architecture: the same as P1 (diagram below). New in S2: the job file's first line chooses
`ffmpeg` or `ffprobe` (and nothing else, anything else gets exit 127), ffprobe's JSON comes back
in `<id>.out`, video jobs can take up to 600 s, and the request folder is deleted after the
response file has been sent.

## S2 endpoints

| Ex | Method + path | In (besides `source` or `file`, `start`, `duration`) | Out |
|---|---|---|---|
| - | GET `/video/library` | - | videos in `videos/` |
| 2 | POST `/video/resolution` | `width`, `height` (-1 = keep aspect), `algorithm`, `crf` | MP4 H.264+AAC, header `X-Resolution` |
| 3 | POST `/video/chroma` | `scheme` 4:4:4 / 4:2:2 / 4:2:0, `crf` | MP4, header `X-Bytes` |
| 3 | POST `/video/chroma/compare` | `crf`, `duration` (default 10 s) | JSON: sizes of the 3 schemes, 2 ways |
| 4 | POST `/video/info` | - | JSON: codec, profile, level, bitrate, fps, pix_fmt, duration... |
| 5 | POST `/video/bbb-container` | `duration` (20), `aac_bitrate`, `mp3_bitrate`, `ac3_bitrate` | MP4 with 4 tracks, headers `X-Track-Count`, `X-Tracks` |
| 6 | POST `/video/tracks` | - | JSON: number of tracks, type and codec of each |
| 7 | POST `/video/motion-vectors` | `show_blocks` | MP4 with macroblocks + motion vectors drawn |
| 8 | POST `/video/yuv-histogram` | `layout` side / only, `height` | MP4 with the Y, U, V histograms |
| 9 | POST `/video/gop` | `gop` (-g), `bframes` (-bf), `scenecut`, `crf`, `max_frames` | JSON: I/P/B sequence, size of every frame, stats, GOP lengths |
| 9 | POST `/video/gop/chart` | same | PNG bar chart of the frame sizes |

```bash
B=bbb_sunflower_1080p_30fps_normal.mp4
curl http://localhost:8000/video/library
curl -X POST localhost:8000/video/bbb-container -F source=$B -o videos/bbb_20s_4tracks.mp4  # ex 5 first
curl -X POST localhost:8000/video/resolution -F source=bbb_20s_4tracks.mp4 -F width=640 -o bbb_640.mp4
curl -X POST localhost:8000/video/chroma -F source=bbb_20s_4tracks.mp4 -F scheme=4:2:2 -D - -o c422.mp4
curl -X POST localhost:8000/video/chroma/compare -F source=bbb_20s_4tracks.mp4
curl -X POST localhost:8000/video/info -F source=$B
curl -X POST localhost:8000/video/tracks -F file=@videos/bbb_20s_4tracks.mp4
curl -X POST localhost:8000/video/motion-vectors -F source=$B -F start=74 -F duration=3 -o mv.mp4
curl -X POST localhost:8000/video/yuv-histogram -F source=bbb_20s_4tracks.mp4 -o hist.mp4
curl -X POST localhost:8000/video/gop -F source=bbb_20s_4tracks.mp4 -F gop=12 -F bframes=2 -F scenecut=false
curl -X POST localhost:8000/video/gop/chart -F source=bbb_20s_4tracks.mp4 -F gop=12 -F bframes=2 -o gop.png
```

Errors: 400 (no input / both inputs / not a video), 404 (unknown `source`), 413 (upload over
200 MB, video over 3840x2160 or 15 min), 422 (bad parameter, odd size for H.264, motion
vectors on a codec without them, ffmpeg failed), 503 (busy), 504 (timeout).

All the evidence below was produced on the real BBB (`bbb_sunflower_1080p_30fps_normal.mp4`:
H.264 High 1080p30, MP3 stereo 160k + AC3 5.1, 10:34) with the API running as in compose
(uvicorn + `FFMPEG_MODE=volume` + 2 `worker.sh`). Big Buck Bunny (c) Blender Foundation,
CC BY 3.0.

## Deliverables per exercise

| Ex | Deliverable | Where |
|---|---|---|
| 1 | `AI_CONTEXT.md` + before/after comparison | [`AI_CONTEXT.md`](AI_CONTEXT.md), [`docs/s2/ex1_context/`](docs/s2/ex1_context/README.md) |
| 2 | endpoint + prompt | `/video/resolution`, [`evidence/s2/ex2_resolution.txt`](evidence/s2/ex2_resolution.txt), `PROMPTS.md` |
| 3 | endpoint + prompt + size comparison | `/video/chroma`, `/video/chroma/compare`, [table below](#ex-3---chroma-subsampling-file-sizes) |
| 4 | endpoint + example JSON | `/video/info`, [`evidence/s2/ex4_info_bbb_full.json`](evidence/s2/ex4_info_bbb_full.json) |
| 5 | endpoint + ffprobe of the final MP4 with 4 tracks | `/video/bbb-container`, [`evidence/s2/ex5_ffprobe_4_tracks.txt`](evidence/s2/ex5_ffprobe_4_tracks.txt) |
| 6 | endpoint tested with the ex 5 MP4 | `/video/tracks`, [`evidence/s2/ex6_tracks_bbb_20s_4tracks.json`](evidence/s2/ex6_tracks_bbb_20s_4tracks.json), tests |
| 7 | the video + first AI command and what was wrong | `/video/motion-vectors`, [GIF](evidence/s2/ex7_mv_blocks.gif), [`ex7_first_ai_command.txt`](evidence/s2/ex7_first_ai_command.txt) |
| 8 | endpoint + screenshot | `/video/yuv-histogram`, [screenshot](evidence/s2/ex8_yuv_histogram_bbb_75s.png) |
| 9 | JSON or chart + own paragraph | `/video/gop`, [`evidence/s2/ex9/`](evidence/s2/ex9/), [paragraph below](#ex-9---gop-explorer) |
| 10 | comparison table + verdict | [`docs/s2/ex10_prompt_battle/`](docs/s2/ex10_prompt_battle/README.md) |
| Bonus | prompt golf / CI | not done |

### Ex 2 - Resolution

`scale` filter in the FFmpeg container, H.264 + AAC MP4. `height=-1` becomes `-2` for ffmpeg
(even height, needed by 4:2:0); odd sizes are rejected with 422. On `bbb_20s_4tracks.mp4`:

| Request | Output | Size |
|---|---|---|
| `width=1280` | 1280x720 | 3.2 MB |
| `width=640 algorithm=lanczos` | 640x360 | 1.6 MB |
| `width=320 height=240` | 320x240 (aspect not kept, on purpose) | 0.7 MB |
| `width=160 crf=30` | 160x90 | 0.37 MB (video 13 kb/s, the 128k AAC is now most of the file) |
| full BBB, `width=854 start=60 duration=10` | 854x480, 10 s | 0.64 MB |

![resolutions](evidence/s2/ex2_resolutions_frame12s.png)

### Ex 3 - Chroma subsampling: file sizes

`/video/chroma/compare` on 10 s of `bbb_20s_4tracks.mp4` (1920x1080, 300 frames, CRF 23,
[JSON](evidence/s2/ex3_chroma_compare_bbb.json)):

| Scheme | Raw (8 bit, uncompressed) | H.264, x264 defaults | H.264, same chroma QP (`psy=0`) |
|---|---|---|---|
| 4:4:4 (High 4:4:4) | 1866 MB (3 samples/pixel) | **1.69 MB** (x264 chroma QP offset **+6**) | 2.27 MB (1.00) |
| 4:2:2 (High 4:2:2) | 1244 MB (2) | 2.04 MB | 2.04 MB (0.90) |
| 4:2:0 (High) | 933 MB (1.5) | 1.88 MB | 1.88 MB (0.83) |

- Uncompressed, the subsampling is exactly what the theory says: 4:2:0 is half of 4:4:4.
- Compressed, the difference is much smaller (17 %), because the chroma planes of a cartoon
  are smooth and cost little to code; most of the bits are luma.
- **Surprise found while testing:** with x264's defaults the 4:4:4 file is the *smallest*.
  x264 prints `chroma_qp_offset=6` for 4:4:4 (0 for the others): it quantizes the chroma 6 QP
  harder by itself, so "same CRF" is not "same chroma quality". With psy optimizations off the
  offset is 0 everywhere and the order is the expected one. My first test asserted
  `4:2:0 < 4:2:2 < 4:4:4` and failed: this is why both columns are reported.
- BBB is already 4:2:0, so the 4:4:4 and 4:2:2 versions only contain interpolated chroma: they
  cost more bits without adding real colour detail.

### Ex 4 - Video info (excerpt, [full JSON](evidence/s2/ex4_info_bbb_full.json))

```json
{"container": "mov,mp4,m4a,3gp,3g2,mj2", "size_bytes": 276134947, "duration_s": 634.533,
 "total_bitrate_bps": 3481058,
 "video": {"codec": "h264", "profile": "High", "level": "4.1", "width": 1920, "height": 1080,
           "pix_fmt": "yuv420p", "chroma_subsampling": "4:2:0", "fps": 30.0,
           "bitrate_bps": 2998715, "nb_frames": 19036, "has_b_frames": 2, ...},
 "audio": [{"codec": "mp3", "channels": 2, "bitrate_bps": 160000, ...},
           {"codec": "ac3", "channels": 6, "channel_layout": "5.1(side)", "bitrate_bps": 320000, ...}]}
```

### Ex 5 - The BBB container

Three ffmpeg calls: (1) cut 20 s (H.264 re-encoded so the cut is exact, first audio copied),
(2) one call that exports the audio three ways, (3) pack the 4 tracks with stream copy.
Final `ffprobe` ([full output](evidence/s2/ex5_ffprobe_4_tracks.txt)):

```
stream|index=0|codec_name=h264|profile=High|codec_type=video|duration=20.000000|nb_read_frames=600|disposition:default=1|tag:handler_name=H.264 video
stream|index=1|codec_name=aac|profile=LC|codec_type=audio|channels=1|channel_layout=mono|bit_rate=124447|disposition:default=1|tag:handler_name=AAC mono 128k
stream|index=2|codec_name=mp3|codec_type=audio|channels=2|channel_layout=stereo|bit_rate=96000|disposition:default=0|tag:handler_name=MP3 stereo 96k
stream|index=3|codec_name=ac3|codec_type=audio|channels=2|channel_layout=stereo|bit_rate=384000|disposition:default=0|tag:handler_name=AC3 384k
```

MP3 stereo at 96 kb/s = lower than the source's 160 kb/s. Only the AAC track is `default`.
Two bugs found on the real BBB, not on the synthetic test video (both have regression tests):
the first cut had **602 frames** instead of 600 (BBB's video starts at 0.067 s and with `-t`
as an *input* option the MP4 muxer duplicated the first frame; now `-t` is an output option),
and the track names were lost (MP4 drops `title`; the name players show is `handler_name`).

### Ex 6 - Track counter

`/video/tracks` with the ex 5 MP4 uploaded ([JSON](evidence/s2/ex6_tracks_bbb_20s_4tracks.json)):
`track_count: 4`, `by_type: {video: 1, audio: 3}`, tracks `h264`, `aac` (1 ch), `mp3` (2 ch),
`ac3` (2 ch), each with bitrate, title and default flag. Tested in `tests/test_video.py`
(`test_tracks_of_the_4_track_mp4`).

### Ex 7 - Macroblocks and motion vectors

`-flags2 +export_mvs -export_side_data +venc_params` (decoder options) +
`codecview=mv=pf+bf+bb:block=1`: arrows = forward MVs of P frames and forward/backward MVs of
B frames, grid = the 16x16 macroblocks. Most of BBB moves slowly, so most vectors are dots;
the clip at 1:14 (the bunny stretching) shows them best. 1:1 crop of one frame:

![motion vectors](evidence/s2/ex7_mv_blocks_crop_1to1.png)

Animated: [`ex7_mv_blocks.gif`](evidence/s2/ex7_mv_blocks.gif) (the full MP4 is not in git;
regenerate it with the curl above).

**The first command the AI gave and what was wrong** ([run on BBB](evidence/s2/ex7_first_ai_command.txt)):
`ffmpeg -flags2 +export_mvs -debug vis_mb_type -i in.mp4 -vf codecview=mv=pf+bf+bb out.mp4`.
1. `-debug vis_mb_type` (the old way to colour macroblock types) was removed from FFmpeg:
   the decoder does not open, nothing is produced.
2. Removing it and asking codecview for the blocks (`block=1`) runs with exit code 0 and **no
   warning**, but draws **no grid**: the H.264 decoder only exports the per-macroblock data with
   `-export_side_data +venc_params`. Measured: 8 386 pixels changed by the overlay without it
   (only arrows), 325 689 with it. A test now checks that the grid is really drawn.

### Ex 8 - YUV histogram

ffmpeg `histogram` filter (`display_mode=stack`, the three components), after `format=yuv420p`
so the graphs are always Y, U, V (with an RGB input they would be R, G, B). Next to the video:

![yuv histogram](evidence/s2/ex8_yuv_histogram_bbb_75s.png)

Top: Y (brightness, two groups: the green grass and the bright sky/bunny). Middle and bottom:
U and V, narrow peaks near the centre (128): the colours of BBB are not very saturated.

### Ex 9 - GOP explorer

`/video/gop` returns the frame types in display order and the size of every frame (ffprobe
`pict_type` and `pkt_size`), stats per type and GOP lengths; `gop`/`bframes` re-encode first.
`scripts/gop_experiment.py` encoded `bbb_20s_4tracks.mp4` (600 frames, CRF 23) with 7
settings ([table](evidence/s2/ex9/gop_table.md), [JSON](evidence/s2/ex9/gop_results.json),
one chart each in [`evidence/s2/ex9/`](evidence/s2/ex9/)):

| -g | -bf | scenecut | file | I | P | B | mean I | mean P | mean B | max B in a row | first frames |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 250 | 3 | yes | 6.23 MB | 5 | 178 | 417 | 160.7 KB | 24.3 KB | 2.6 KB | 3 | `IBPIBPPBBBPBBBPBBBP...` |
| 250 | 3 | no | 6.23 MB | 3 | 177 | 420 | 160.0 KB | 26.2 KB | 2.7 KB | 3 | `IBBPBPPBBBPBBBPBBBP...` |
| 12 | 2 | no | 14.09 MB | 50 | 211 | 339 | 190.8 KB | 17.7 KB | 2.4 KB | 2 | `IBBPBPPBBPBPIBBPBBP...` |
| 30 | 0 | no | 11.77 MB | 20 | 580 | 0 | 174.0 KB | 14.3 KB | - | 0 | `IPPPPPPPPPPPPPPPPPP...` |
| 30 | 3 | no | 8.83 MB | 20 | 177 | 403 | 186.3 KB | 22.7 KB | 2.7 KB | 3 | `IBBPBPPBBBPBBBPBBBP...` |
| 60 | 8 | no | 6.63 MB | 10 | 138 | 452 | 176.4 KB | 25.6 KB | 3.0 KB | 8 | `IBBPBPPBBBPBBBBPBBB...` |
| 1 | 0 | no | 45.54 MB | 600 | 0 | 0 | 75.9 KB | - | - | 0 | `IIIIIIIIIIIIIIIIIII...` |

The original BBB file (not re-encoded, 19 036 frames,
[summary](evidence/s2/ex9/gop_endpoint_bbb_original_summary.json)): 149 I, 5 952 P,
12 935 B, mean I 247 KB, P 25 KB, B 4 KB, up to 16 B frames in a row, GOPs of up to 250
frames with extra I frames at scene cuts.

![gop chart](evidence/s2/ex9/gop_endpoint_chart_g12_bf2.png)

**What I see** (written by Marc, in Catalan, without AI writing it). Original, verbatim:

> Basicament, al insertar més frames I el file va pesant més, de manera que hem d'anar alterant amb B i P per fer-ho més petit, ja que aquests pesen menys tot i que son més dificils de calcular, pero permeten reconstruir frames sense haver de guardar tot el frame sencer. Com més ptit es -g, més pesara el fitxer, ja que permetra menys distancia entre frames I, de manera que hi huran menys B. Quant més gran -bf, més B  seguits podrem usar, de manera que acabara pesant menys el fitxer. Aixo ajuda, ja que quants més B tinguem, menys pesara el fitxer. Tot i aixo, hem de continuar usant I, ja que representen checkpoints els cuals pots usar de referencia ambles B per poder fer les reconstruccions.

English translation (literal, done by Claude at Marc's request; nothing added or corrected):

> Basically, inserting more I frames makes the file heavier, so we have to alternate with B and P frames to make it smaller, since these weigh less even though they are harder to compute, but they allow frames to be reconstructed without having to store the whole frame. The smaller -g is, the more the file will weigh, since it allows less distance between I frames, so there will be fewer B frames. The larger -bf is, the more consecutive B frames we can use, so the file will end up weighing less. This helps, since the more B frames we have, the less the file will weigh. Even so, we have to keep using I frames, since they act as checkpoints that you can use as a reference with the B frames to do the reconstructions.

_Honesty note: the text and the interpretation are Marc's, unedited. Before writing it he asked
Claude what I/P/B frames are; Claude corrected his concepts with questions and did not give him
the paragraph (see `PROMPTS.md`, ex 9). Claude only translated it into English. A first commit
of this paragraph (d6e5a15) was cut off after the second sentence; fixed in the next commit._

### Ex 10 - Prompt battle

Same prompt to Claude and Gemini for the track counter. Both pass all 7 acceptance tests
(also through the FFmpeg worker), but Gemini's version lets an uploaded `.m3u8` make ffprobe
read a file outside the request folder and blocks the event loop (4 requests: 4.27 s vs
1.16 s). Claude's rejects AC3 files. Verdict and full table:
[`docs/s2/ex10_prompt_battle/README.md`](docs/s2/ex10_prompt_battle/README.md).

### Notes and limitations (S2)

* The evidence was produced in a Linux sandbox **without Docker Hub access**, so the
  compose stack itself was not rebuilt there: the API ran with uvicorn in `FFMPEG_MODE=volume`
  with two real `ffmpeg/worker.sh` processes sharing the job folder, which is exactly what the
  containers do (same code, same protocol, ffmpeg 6.1.1 = the version of the Ubuntu 24.04
  image). `docker compose up --build` and `docker compose run --rm api pytest` should be run
  once on a machine with Docker before trusting this note.
* Tests: 108 (S1 + P1 + 38 for S2), coverage 94 %, `pycodestyle` clean. Video tests use a 4 s
  synthetic video, so they run in seconds and need no BBB.
* No video is committed (`.gitignore`): outputs are regenerated with the curls above.
* Bonus (prompt golf, CI): not done.

---

# P1 - JPEG as a Service

P1 of *Sistemes de Codificació d'Àudio i Vídeo* (UPF, 2026). It is the next chapter of the S1
repo ([s1-build-your-own-jpeg](https://github.com/RequenaUPF/s1-build-your-own-jpeg)): the same
mini-JPEG, colour and JPEG vs JPEG2000 code, now behind a **FastAPI** API, in **two Docker
containers** (API + FFmpeg) launched with **docker compose**, tested, documented and attacked.
S1 docs are kept in [`docs/s1/`](docs/s1/).

| What | Where |
|---|---|
| API (FastAPI) | `app/` |
| S1 logic, split into modules | `services/` |
| Tests (S1 + endpoints + attacks) | `tests/` |
| API image / FFmpeg image | `Dockerfile` / `ffmpeg/Dockerfile`, `ffmpeg/worker.sh` |
| Compose | `compose.yaml` |
| AI usage | `PROMPTS.md`, `AI_REVIEW.md`, `AI_ATTACKS.md` |
| Screenshots and command outputs | `evidence/` |

## Architecture

```mermaid
flowchart LR
    client["Client<br/>curl · browser · /docs"]

    subgraph compose["docker compose"]
        subgraph api["api container (FastAPI, uvicorn, user app)"]
            mw["BodySizeLimit middleware<br/>413 over 20 MB / 1 MB JSON"]
            routes["routes<br/>/health · /color/* · /image/resize · /image/chroma<br/>/jpeg/encode · /battle"]
            heavy["heavy(): thread pool<br/>max 4 at once, else 503"]
            svc["services/<br/>color · jpeg (mini-JPEG) · dwt<br/>metrics · battle · ffmpeg_runner"]
            mw --> routes -- "image, jpeg, battle" --> heavy --> svc
            routes -- "/color/*" --> svc
        end
        vol[("named volume data<br/>/data/work/&lt;request&gt;/  input and output files<br/>/data/jobs/&lt;id&gt;.job · .rc · .log")]
        subgraph ff["ffmpeg service, 2 replicas (user app, read-only fs)"]
            worker["worker.sh<br/>claims *.job by rename, runs ffmpeg"]
        end
    end

    client -- "HTTP :8000" --> mw
    svc -- "writes input + job file,<br/>waits for .rc" --> vol
    worker -- "reads job + input,<br/>writes output, .log, .rc" --> vol
```

`/color/*` and `/jpeg/encode` are pure Python (numpy/scipy) and never touch FFmpeg.
`/image/resize`, `/image/chroma` and `/battle` (encoding, decoding, PSNR and SSIM filters) do
all their ffmpeg work in the FFmpeg container. The API container has no ffmpeg at all
(`evidence/ex5_compose.txt`).

**How the diagram was checked (ex 8).** The AI's first diagram
([`docs/architecture_ai_first_draft.mmd`](docs/architecture_ai_first_draft.mmd)) came from
`compose.yaml` and was wrong in three places, all fixed above:
1. It drew an arrow *API -> FFmpeg*. There is no network call between them (no port, no HTTP):
   they only share the volume. Checked in `services/ffmpeg_runner.py` and `ffmpeg/worker.sh`.
2. It drew one FFmpeg container; `compose.yaml` has `replicas: 2` since ex 10.
3. It sent every endpoint to FFmpeg. `grep -rn "ffmpeg(" app services` shows only the image
   endpoints and `/battle` do; `/jpeg/encode` and `/color/*` are pure Python.

## Run it (from scratch)

Needs **Docker Desktop** (Windows/macOS) or Docker Engine + compose plugin (Linux), and git.

```bash
git clone https://github.com/RequenaUPF/practice1.git
cd practice1
docker compose up --build          # first build: a few minutes
```

Open **http://localhost:8000/docs** (Swagger UI: every endpoint can be tried from there).
Stop with `Ctrl+C`, or `docker compose down` (add `-v` to also delete the volume).

Tests, inside Docker, with coverage (ex 7):

```bash
docker compose run --rm api pytest
```

Without Docker (needs Python 3.10+ and `ffmpeg` in the PATH):

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload      # API on :8000, ffmpeg runs locally
pytest
python -m scripts.s1_report        # reproduces the S1 numbers
```

## Endpoints and curl examples

Run from the repo root. **On Windows PowerShell write `curl.exe`**, not `curl` (that is an alias
of `Invoke-WebRequest`), and put the JSON in single quotes as shown.

| Method | Path | In | Out |
|---|---|---|---|
| GET | `/health` | - | `{"status": "ok"}` |
| POST | `/color/rgb-to-yuv` | JSON list of `{r,g,b}` (0-255, max 10000) | JSON list of `{y,u,v}` (BT.601 full range) |
| POST | `/color/yuv-to-rgb` | JSON list of `{y,u,v}` | JSON list of `{r,g,b}` |
| POST | `/image/resize` | image + `width`, `height` (-1 = keep aspect), `algorithm` | PNG |
| POST | `/image/chroma` | image + `scheme` (4:4:4, 4:2:2, 4:2:0, 4:1:1) | PNG + header `X-FFV1-Bytes` |
| POST | `/jpeg/encode` | image + `quality` (1-100) | JSON: RLE pairs, estimated bytes, PSNR |
| POST | `/battle` | image + `target_bytes` | JSON: bytes, PSNR, SSIM of JPEG and JPEG2000 |

```bash
curl http://localhost:8000/health
# {"status":"ok"}

curl -X POST http://localhost:8000/color/rgb-to-yuv -H "Content-Type: application/json" \
     -d '{"pixels": [{"r": 255, "g": 0, "b": 0}, {"r": 100, "g": 100, "b": 100}]}'
# {"pixels":[{"y":76,"u":85,"v":255},{"y":100,"u":128,"v":128}]}

curl -X POST http://localhost:8000/image/resize -F file=@images/test_image.png \
     -F width=128 -F algorithm=lanczos -o resized.png

curl -X POST http://localhost:8000/image/chroma -F file=@images/test_image.png \
     -F scheme=4:2:0 -D - -o chroma420.png
# ... x-chroma-scheme: 4:2:0   x-ffv1-bytes: 74399

curl -X POST http://localhost:8000/jpeg/encode -F file=@images/test_image.png -F quality=50
# {"width":512,"height":512,"quality":50,"raw_bytes":262144,"rle_pairs":30346,
#  "estimated_bytes":91038,"compression_ratio":2.88,"psnr_db":31.61}

curl -X POST http://localhost:8000/battle -F file=@images/test_image.png -F target_bytes=12000
# {"target_bytes":12000,"results":{
#   "jpeg":{"codec":"jpeg","q:v":28,"bytes":11939,"psnr_db":27.71,"ssim":0.8364},
#   "jpeg2000":{"codec":"jpeg2000","compression_level":33,"bytes":11750,"psnr_db":28.92,"ssim":0.8715}},
#  "winner_by_psnr":"jpeg2000"}
```

Errors: 400 (not an image / empty), 413 (body over 20 MB, JSON over 1 MB, image over
16 MP, or over 4 MP for `/jpeg/encode` and `/battle`), 422 (invalid parameter, or ffmpeg
could not read the image), 503 (busy, retry after 10 s), 504 (ffmpeg timeout).

## Deliverables per exercise

| Ex | Deliverable | Where |
|---|---|---|
| 1 | `/health` + Dockerfile, `/docs` from the container | `app/main.py`, `Dockerfile`, `evidence/ex1_docs_from_container.png`, `evidence/ex1_container.txt` |
| 2 | FFmpeg container + `docker run ... -version` | `ffmpeg/Dockerfile`, `evidence/ex2_ffmpeg_version.txt` (bonus multi-stage build **not done**) |
| 3 | `app/ services/ tests/`, S1 tests passing | `evidence/ex3_structure_and_tests.txt` |
| 4 | Four endpoints working in `/docs` | `evidence/ex4_*.png` |
| 5 | `docker compose up` + justification | `compose.yaml`, `evidence/ex5_compose.txt`, paragraph below (AI-written, see note) |
| 6 | `/battle` + prompts | `services/battle.py`, `PROMPTS.md`, `evidence/ex6_battle.png` |
| 7 | Coverage >= 70 % in Docker + one wrong AI test | `evidence/ex7_coverage.png` (**94 %**), section below |
| 8 | This README + checked Mermaid diagram | above |
| 9 | Infra review, image size before/after | `AI_REVIEW.md` (API image 2.09 GB -> 809 MB), `evidence/ex9_image_sizes.txt` |
| 10 | Attacks, fixes with commit links | `AI_ATTACKS.md`, `tests/test_attacks.py`, `evidence/attacks/` |

### Ex 5 - Why a shared volume

> Idea and structure by Marc; the wording was corrected with Claude (see `PROMPTS.md`). The
> statement asks for this paragraph to be written without AI, so it is marked.

The API and the FFmpeg container are two separate containers, but they work on the same
files: the API receives the image, ffmpeg encodes it, and then the API has to read what ffmpeg
produced to send it back and to compute PSNR and SSIM. A shared volume (`/data`) is the
simplest way to do it: the API writes the input and a job file there, ffmpeg writes the output
there, and the API reads it. Each container keeps its own job (the API handles HTTP, ffmpeg
only encodes) but both see the same folder. The alternatives were an HTTP server inside the
FFmpeg container or a queue like Redis; both add one more service to write and secure, which is
too much for a small service like this one. The price is that the API has to poll for the
result, which adds some tens of milliseconds per ffmpeg call.

How it works: the API writes the input to `/data/work/<request>/` and a job file
`/data/jobs/<id>.job` (one ffmpeg argument per line). A loop in the FFmpeg container
(`ffmpeg/worker.sh`) claims it by renaming it to `.running` (atomic, so two workers never take
the same job), runs ffmpeg and writes `<id>.log` and `<id>.rc`. The API waits for `.rc`.
Both containers run as the same UID (10001) so both can read and delete the files.

### Ex 7 - The AI test that was wrong

The AI wrote `test_chroma_444_keeps_gray_image_intact`: upload a gray image to
`/image/chroma` and expect the result to differ by at most 1 from the input ("a gray image has
no chroma to lose"). Two problems:

1. The name says 4:4:4 but the code sent `scheme=4:2:0`. The name promised one thing, the code
   tested another.
2. Fixing it by testing **every** scheme made it fail for 4:1:1 with an error of **2**. Running
   ffmpeg by hand showed that the error is not chroma loss: ffmpeg converts RGB to
   *limited-range* YUV (Y in 16-235), and rounding to 220 levels moves the luma. With
   full-range YUV (`yuvj411p` or `scale=out_range=full`) the error is 0 for every scheme.

Fix: renamed to `test_chroma_does_not_change_a_gray_image`, parametrized over the four schemes,
tolerance 2 with a comment explaining why (`tests/test_api.py`).

## Notes and limitations

* **Numbers vs S1.** Mini-JPEG gives exactly the S1 numbers (30346 RLE pairs, 31.61 dB at
  quality 50; there is a test for it). The JPEG of the battle does not: S1 measured 33.59 dB
  at ~12 KB with ffmpeg 9.0.2 on Windows, the container (ffmpeg 6.1, Ubuntu) gives 27.71 dB
  at 11939 B. Checked with numpy on the same files: the encoder defaults differ between
  versions, the code is the same.
* `/battle` uses binary search instead of S1's exhaustive search (41 s -> 5 s through the
  container), with the same result on the test image (`PROMPTS.md`).
* Ex 2 bonus (compiling FFmpeg in a multi-stage build) not done; it is also what would make
  the FFmpeg image smaller (`AI_REVIEW.md` #10).
* Screenshots were taken from containers built in a Linux machine; on Windows the commands
  above are the same with Docker Desktop.
