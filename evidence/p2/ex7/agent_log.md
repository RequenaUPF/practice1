# Ex 7 - agent log of issue #1 (MPEG-DASH output)

Implementer: Claude Code (Claude Opus 5.5), run locally on branch `ai/issue-1-dash` with the
same prompt as `.github/workflows/ai-implement.yml` (the GitHub Action needs the
`ANTHROPIC_API_KEY` secret, not available to the agent).

1. Read the issue (`docs/p2/ex7_pipeline/issue.md`) and AI_CONTEXT.md.
2. `services/transcode.py`: new `package_dash(files, outdir, segment_s)`: one ffmpeg call,
   one `-i` per rendition, `-map i:v:0` each + audio of the first one if present,
   `-c copy -f dash -seg_duration -use_template 1 -use_timeline 0 -adaptation_sets`.
3. `app/routes/transcode.py`: `_make_stream(..., fmt="hls"|"dash")` reuses the ladder and the
   stream folder logic; new `POST /video/dash` (same dependencies as `/video/hls`).
4. Tests: MPD parsed as XML: 2 AdaptationSets (video + audio), one Representation per rung
   with the right width/height and a bandwidth, same segment duration for all, init segment
   served; bad ladder -> 422.
5. `pytest` -> 149 passed, coverage 95 %; `pycodestyle app services tests scripts` -> clean.
6. Real run on BBB 20 s: `dash_request.txt`, `dash_response.json`, `manifest.mpd.txt`.

Agent's own notes on the result (things a reviewer should look at):
- The MPD shows the real H.264 level of each rung (`avc1.640028` 1080p, `avc1.64001f` 720p...),
  while the HLS master playlist (ex 5) writes `avc1.640028` for every rung: harmless (players
  accept a level higher than the real one) but inaccurate. Not part of this issue.
- The 480p rung has `sar="1280:1281"`: `scale=-2:480` gives 854 px, not exactly 16:9, and ffmpeg
  compensates with a non-square pixel aspect. Comes from the ladder (ex 4), not from DASH.
