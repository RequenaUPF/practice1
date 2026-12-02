# Ex 7 step 3 - review of PR #2 by a second AI: GitHub Copilot

Reviewer: **GitHub Copilot Chat** (Copilot Free, model "Auto"), on github.com/copilot with
PR #2 attached, 2 December 2026. Not Claude: a different model family from the implementer.
Prompt (typed in the chat): *"Help me review this pull request as a strict reviewer. Check:
does it implement issue #1 (MPEG-DASH output) correctly, edge cases (no audio, one rung,
segment alignment), repo rules in AI_CONTEXT.md (ffmpeg only via services/ffmpeg_runner.py,
files only in DATA_DIR, limits on parameters, no server paths in errors), what is not tested,
security (path traversal, disk filling). Give a verdict APPROVE or REQUEST CHANGES and a list
of findings tagged blocker / should fix / nit with file and fix."*

Copilot first read the PR, issue #1, AI_CONTEXT.md and the CI state (its tool calls:
`/repos/RequenaUPF/practice1/pulls/2`, `/issues/1`, ...). Its answer, copied as shown
(the chat page's text, markdown formatting lost):

---

Verdict: REQUEST CHANGES

The implementation largely matches issue #1, but the MPD logic has correctness and test gaps that could produce incorrect or unusable DASH output.

Findings

[blocker] — package_dash silently creates a second audio representation with no valid mapping

File: services/transcode.py:387-393
With one rung or a source containing no audio, -map 0:a:0 is added even though the rung function requires probing the first ladder file. For an MP4 ladder with no audio, the probe can report no audio and the map is not added. However, when audio exists, "-map", "0:a:0" maps audio only from input 0, which is then duplicated for every rung by the DASH muxer's adaptation set? That may work but it is not explicitly per-video mapping, and FFmpeg's adaptation syntax does not guarantee one shared audio representation. The PR also claims "audio set only if input has audio", but should dynamically map all audio? Fix by validate probe and explicitly test no-audio/same-audio behavior.
A strict fix is to define a one-track mapping convention and test it: if no audio, no -map and no audio AdaptationSet; if audio, map 0:a:0 and ensure it appears exactly once. If rung MP4s can differ, probe each rung rather than first rung.

[blocker] — Audio AdaptationSet mapping is likely wrong for the implementation

File: services/transcode.py:389-397
-adaptation_sets "id=0,streams=v id=1,streams=a" maps all video streams to set 0 and all audio streams to set 1. With -map 0:a:0, but for input 0 only, FFmpeg muxing might assign the correct ID. The MPD test merely checks "2 AdaptationSets" and does not verify that the audio set has an AudioRepresentation with matching codec/channels. Add a real probe/assertion of MPD audio stream, codec, and segment init. Currently a missing audio track may still pass XML checks.

[blocker] — Segment alignment is assumed, not enforced

File: services/transcode.py:390-397
Fixed GOP/HLS ladder does not prove DASH segment alignment. The existing encode ladder sets fixed GOP, but -seg_duration alone does not guarantee that every rung cuts at identical frame timestamps. The test only reads MPD duration fields, not actual segment timestamps or keyframe positions. -c copy with fixed GOP can still create 1 second segment differences due to duration, FPS, or GOP rounding. Fix by encode keyframes consistently and verify segment boundaries ($Number, SegmentTemplate) or reject/probe mismatches.
Add tests that probe each rung's segment start/end and verify initial keyframe offsets and segment durations match.

[should fix] — Missing PROMPTS.md entry

File: PROMPTS.md
Issue #1 acceptance criteria explicitly require an entry in PROMPTS.md; the PR only changes README and code. Add the Ex 7 prompt/log entry.

[should fix] — One-rung ladder not tested

File: tests/test_transcode.py:266-297
The implementation should handle the valid one-rung edge case. Test with a ladder containing exactly one rung and assert one Representation + one video adaptation set. This is not covered.

[should fix] — No-audio input not tested

File: tests/test_transcode.py
Add synthetic no-audio video test and assert one AdaptationSet, no audio stream/mapping, and successful MPD generation.

[should fix] — Parameter limits and error exposure

File: app/routes/transcode.py:161-213
The shared _make_stream refactor does not add DASH-specific limits. segment_s should be validated (positive, bounded) and ladder should remain max count/resolution/bitrate as existing ladder validators. Verify no server paths leak through 422/500. FFmpeg RuntimeError can expose stderr paths but existing handler might sanitize; add a test for a bad segment or encoder failure and assert 422/504 only, not absolute paths.

[should fix] — Disk-filling risk

File: app/routes/transcode.py:206-213
/video/dash performs encoding and packages into STREAMS_DIR, with cleanup only by stream age. It should enforce an output size limit and clean partial failures. The context deletes the workdir but leaves already-moved DASH content under STREAMS_DIR. Existing cleanup_streams should be called before and after. Also add concurrent request bounds to prevent disk exhaustion.

[should fix] — _make_stream untrusted fmt

File: app/routes/transcode.py:162-181
fmt is only internal but should be a controlled enum or Literal. The fallback currently treats any non-DASH value as HLS, which is harmless today but brittle. Use fmt: Literal["hls","dash"] or a direct branch.

[nit] — README exercise numbering

File: README.md:28
The DASH row is labeled exercise 7, while HLS is 5 and HLS/job rows follow 6. Keep numbering consistent, and remove the claim "built by AI pipeline" from user documentation.

[nit] — Test is brittle

File: tests/test_transcode.py:278-288
The test locates init by replacing "0" in initialization; if FFmpeg emits other Representation IDs, it will fail. Parse Representation IDs and request each init segment explicitly.

Security/Rule Review
FFmpeg calls go through services.ffmpeg_runner.ffmpeg, satisfying the repository rule.
Inputs and outputs appear to be under DATA_DIR/job_dir() and STREAMS_DIR, satisfying file-location rules in normal mode.
_public(files) may expose absolute paths? It likely does not from the diff. Verify test assertions and error handling.
No path traversal occurs via sid, as it derives from an internal UUID. But manifest, rung path, and stream ID should still be sanitized and DATA_DIR resolved before joining.
The existing HLS/DASH result does not expose server paths in successful JSON.

What is not tested

No-audio MP4
One-rung ladder
Segment duration alignment across real keyframes
Audio track presence, codec, and sample rate
Init/media segment serving
Segment corruption or partial MPD cleanup
Disk limits and concurrent requests
Invalid segment_s
FFmpeg failure/error sanitization
A ladder with invalid values beyond "720p"
Reusing identical encoded renditions rather than reencoding differently
DASH in background jobs (issue only mentions direct endpoint)
