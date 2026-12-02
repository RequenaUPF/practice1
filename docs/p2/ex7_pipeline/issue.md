<!-- P2 ex 7 - step 1: the GitHub issue, written by Marc. Copy it into a new issue on
     RequenaUPF/practice1 and add the label `ai-implement`. -->
# Add MPEG-DASH output next to HLS (`POST /video/dash`)

## Why
Ex 5 packages the encoding ladder only as HLS. Chrome/Firefox/Android players (dash.js,
Shaka) prefer MPEG-DASH, and a monster API should serve both from the same renditions.

## What
- New endpoint `POST /video/dash`, same inputs as `POST /video/hls` (`file` or `source`,
  `ladder`, `codec` h264/h265/av1, `segment_s`, `start`, `duration`).
- Reuse `transcode.encode_ladder` (do NOT re-encode differently) and add
  `transcode.package_dash(files, outdir, segment_s)` using ffmpeg's `dash` muxer with
  `-c copy` (`-seg_duration`, `-use_template 1`, `-use_timeline 0`,
  `-adaptation_sets "id=0,streams=v id=1,streams=a"`), one `manifest.mpd`.
- Output in `DATA_DIR/streams/<id>/` like HLS; answer JSON with `"mpd": "/streams/<id>/manifest.mpd"`.

## Acceptance criteria
- [ ] The MPD has one video AdaptationSet with one Representation per rung (check width,
      height and bandwidth) and an audio AdaptationSet.
- [ ] All representations have the same segment duration (aligned keyframes).
- [ ] Tests: happy path that parses the MPD XML + 422 for a bad ladder.
- [ ] README table + curl example; entry in PROMPTS.md.
- [ ] `pytest` and `pycodestyle` pass.
