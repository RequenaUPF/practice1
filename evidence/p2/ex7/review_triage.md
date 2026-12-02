# Ex 7 - triage of Copilot's review of PR #2 (by the implementing agent)

Every finding of [`review_copilot.md`](review_copilot.md), checked against the code and
the files, not answered from memory. Result: 7 accepted, 1 partly accepted, 3 rejected with
evidence (code or tests changed in commit "Ex7 (P2, #1) review round").

| # | Copilot finding | Verdict | Evidence / change |
|---|---|---|---|
| 1 | [blocker] audio mapping may create a wrong/duplicate audio representation | **Accepted as a test gap** (the code was right) | The real MPD of a clip with audio has exactly 1 audio Representation (`mp4a.40.2`). New assertion in `test_dash_mpd_has_one_representation_per_rung`: 1 audio Representation, codec `mp4a*`. |
| 2 | [blocker] the test only counts AdaptationSets | **Accepted** | Same test now checks the content of each set (video sizes + bandwidth, audio codec). |
| 3 | [blocker] segment alignment assumed, not proven | **Accepted as a test gap** | New `test_dash_segments_are_aligned_across_rungs`: downloads init + every media segment of every Representation, checks the same number of segments in each and that **every segment starts with an I frame** (`ffprobe` on init+segment). Passes: the fixed GOP of the ladder already guaranteed it. |
| 4 | [should fix] no PROMPTS.md entry | **Rejected** | The entry exists on `main` (commit `ef1325e`, "Ex7 run (local, branch ai/issue-1-dash)"), written before the PR was opened; Copilot only read the PR diff. |
| 5 | [should fix] one-rung ladder not tested | **Accepted** | `test_dash_single_rung_without_audio`. |
| 6 | [should fix] no-audio input not tested | **Accepted** | Same test: a video without audio gives one AdaptationSet (video), no audio set. |
| 7 | [should fix] `segment_s` limits / error exposure | **Half rejected, half accepted** | Limits already existed (`ladder_params`: `segment_s` 1-10, ladder 1-6 rungs, heights 144-2160, 100-20000k). Now tested: `segment_s` 0 and 11 -> 422. Error sanitising tested: an ffmpeg error containing `/data/...` -> 422 without the path (`test_dash_ffmpeg_error_hides_server_paths`). |
| 8 | [should fix] disk filling, partial outputs left in STREAMS_DIR | **Rejected** | The package is moved to STREAMS_DIR only after ffmpeg succeeded; on failure `job_dir()` deletes the request folder. Streams expire after 1 h (`cleanup_streams`, run before every new stream); concurrency is capped by `heavy()` (4 at once, then 503); input limited to 200 MB / 15 min / 4K. Docstring of `_make_stream` now says so. |
| 9 | [should fix] `fmt` should be a Literal | **Accepted** | `fmt: Literal["hls", "dash"]` + `PACKAGERS[fmt]` (an unknown value raises instead of silently becoming HLS). |
| 10 | [nit] README numbering, remove "built by AI pipeline" | **Rejected** | The row is ex 7 because DASH *is* ex 7 of P2; the sentence is true and the course asks to document how things were built. |
| 11 | [nit] init URL test brittle (replaces "0") | **Accepted** | Tests now read each Representation's `id` and build its init/media URLs from the SegmentTemplate. |

Also checked and **not** a problem, as Copilot itself concluded in its "Security/Rule
Review": ffmpeg only through `ffmpeg_runner`, files only in DATA_DIR / STREAMS_DIR, the stream
id is an internal UUID (no path traversal), no server paths in the JSON.

Verification after the changes: `pytest` -> **154 passed**, coverage 95 %;
`pycodestyle app services tests scripts` clean.
