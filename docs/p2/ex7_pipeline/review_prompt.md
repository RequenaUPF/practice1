<!-- P2 ex 7 - step 3 by hand (if the GitHub Action is not set up): paste everything below into Gemini (or any model that is NOT Claude) and save its answer as review_gemini.md -->

You are a strict reviewer of a university FastAPI + FFmpeg project (video transcoding API). This is the diff of a pull request written by another AI agent (Claude Code) to implement this GitHub issue:

ISSUE #1: Add MPEG-DASH output next to HLS (POST /video/dash). Same inputs as POST /video/hls; reuse transcode.encode_ladder (no different re-encode); add transcode.package_dash(files, outdir, segment_s) using ffmpeg's dash muxer with -c copy; output in DATA_DIR/streams/<id>/; answer JSON with "mpd". Acceptance: one video AdaptationSet with one Representation per rung, audio AdaptationSet, same segment duration for all, tests parsing the MPD XML + 422 for a bad ladder, README + PROMPTS.md entry, pytest and pycodestyle pass.

REPO RULES: ffmpeg only through services/ffmpeg_runner.py (never subprocess); no FastAPI imports in services/; every file ffmpeg reads or writes must be inside the request folder (DATA_DIR) or VIDEOS_DIR; limits on every parameter; no server paths in error messages; tests must check the output, not only the status code; one commit per exercise.

Review the diff: correctness (does it do what the issue says? edge cases: input without audio, 1 rung, segment boundaries), the repo rules, tests (what is not tested?), security (path traversal, unbounded work, disk filling). Answer in Markdown: first a verdict (APPROVE / REQUEST CHANGES), then a list of findings tagged [blocker] / [should fix] / [nit] with file and the fix. Be concrete, no praise.

DIFF:
```diff
diff --git a/README.md b/README.md
index 709e18e..0589f7d 100644
--- a/README.md
+++ b/README.md
@@ -28,6 +28,7 @@ progress bar -> play the result). The FFmpeg container is now a static ffmpeg bu
 | 3 | POST `/video/codec-wars` | `bitrate` (same for all), `codecs`, `duration` (<= 20 s) | JSON: time, size, real kbps, VMAF / PSNR-Y / SSIM per codec |
 | 4 | POST `/video/ladder` | `ladder` (`1080:4500k,720:2500k,...`), `codec` h264/h265/av1, `segment_s` | ZIP: one MP4 per rung + `ladder.json` |
 | 5 | POST `/video/hls` | same as ladder | JSON: `master` playlist URL (`/streams/<id>/master.m3u8`) + `player` URL |
+| 7 | POST `/video/dash` | same as ladder | JSON: `mpd` URL (`/streams/<id>/manifest.mpd`); built by the AI pipeline (issue #1) |
 | 6 | POST `/jobs/convert`, POST `/jobs/hls` | same as `/video/convert`, `/video/hls` | 202 + job id (background) |
 | 6 | GET `/jobs/{id}`, GET `/jobs/{id}/file` | - | status, %, stage / the output file |
 | 5-6 | GET `/ui/`, `/ui/player.html?src=...` | - | GUI and HLS player (hls.js) |
@@ -39,6 +40,7 @@ curl -X POST localhost:8000/video/convert -F source=$B -F duration=20 -F codec=v
 curl -X POST localhost:8000/video/codec-wars -F source=$B -F duration=5 -F bitrate=1M
 curl -X POST localhost:8000/video/ladder -F source=$B -F duration=20 -o ladder.zip
 curl -X POST localhost:8000/video/hls -F source=$B -F duration=60 -F segment_s=4     # -> open "player"
+curl -X POST localhost:8000/video/dash -F source=$B -F duration=60                    # -> "mpd"
 curl -X POST localhost:8000/jobs/convert -F source=$B -F codec=h265 -F duration=20   # -> {"id": ...}
 curl localhost:8000/jobs/<id>
 python scripts/codec_wars.py videos/$B --bitrates 500k 1M 2M 4M --out evidence/p2/ex3   # ex 3, full
diff --git a/app/routes/transcode.py b/app/routes/transcode.py
index a53e911..3c3c8a3 100644
--- a/app/routes/transcode.py
+++ b/app/routes/transcode.py
@@ -4,6 +4,7 @@
     POST /video/codec-wars    ex 3  the 4 codecs at the same bitrate (JSON)
     POST /video/ladder        ex 4  encoding ladder, as a ZIP of renditions + ladder.json
     POST /video/hls           ex 5  ladder packaged as HLS, played from /streams/<id>/
+    POST /video/dash          ex 7  the same ladder as MPEG-DASH (issue #1, AI pipeline)
     POST /jobs/{convert,hls}  ex 6  the same two as background jobs with progress (GUI)
     GET  /jobs/{id}[/file]    ex 6  job status / result file
 
@@ -160,23 +161,27 @@ def _public(files):
 
 
 # ------------------------------------------------------------------ ex 5
-def _make_stream(src, workdir, p: LadderParams, v: VideoIn, job=None):
-    """Ladder + HLS packaging into STREAMS_DIR/<id>/ (served at /streams/<id>/)."""
+def _make_stream(src, workdir, p: LadderParams, v: VideoIn, job=None, fmt="hls"):
+    """Ladder + HLS or DASH packaging into STREAMS_DIR/<id>/ (served at /streams/<id>/)."""
     def progress(i, n, rung):
         if job and rung is not None:
             job.set_stage(i, "encoding %s" % rung.name)
     files = transcode.encode_ladder(src, workdir, p.rungs, p.codec, 30, p.segment_s, v.start,
                                     v.duration, progress, job.progress_file if job else None)
     if job:
-        job.set_stage(len(p.rungs) - 1, "packaging HLS")
+        job.set_stage(len(p.rungs) - 1, "packaging %s" % fmt.upper())
     sid = workdir.name[:12]
-    transcode.package_hls(files, workdir / "hls", p.segment_s)
+    package = transcode.package_dash if fmt == "dash" else transcode.package_hls
+    manifest = package(files, workdir / "stream", p.segment_s).name
     cleanup_streams()
     STREAMS_DIR.mkdir(parents=True, exist_ok=True)
-    shutil.move(str(workdir / "hls"), str(STREAMS_DIR / sid))
-    return {"stream_id": sid, "master": "/streams/%s/master.m3u8" % sid,
-            "player": "/ui/player.html?src=/streams/%s/master.m3u8" % sid,
-            "renditions": _public(files)}
+    shutil.move(str(workdir / "stream"), str(STREAMS_DIR / sid))
+    url = "/streams/%s/%s" % (sid, manifest)
+    key = "mpd" if fmt == "dash" else "master"
+    result = {"stream_id": sid, key: url, "renditions": _public(files)}
+    if fmt == "hls":
+        result["player"] = "/ui/player.html?src=" + url
+    return result
 
 
 def cleanup_streams(now=None):
@@ -201,6 +206,14 @@ async def hls(v: VideoIn = Depends(video_in), p: LadderParams = Depends(ladder_p
         return await heavy(_make_stream, src, d, p, v)
 
 
+@router.post("/video/dash")
+async def dash(v: VideoIn = Depends(video_in), p: LadderParams = Depends(ladder_params)):
+    """Ex 7 (P2, issue #1): the ladder packaged as MPEG-DASH (one MPD, aligned segments),
+    for dash.js / Shaka / Android players. Same inputs as /video/hls; kept 1 hour."""
+    with job_dir() as d:
+        return await heavy(_make_stream, await v.path(d), d, p, v, None, "dash")
+
+
 # ------------------------------------------------------------------ ex 6: jobs for the GUI
 async def _new_job(kind, v: VideoIn, stages=1):
     d = new_job_dir()
diff --git a/services/transcode.py b/services/transcode.py
index 46fde68..de9db65 100644
--- a/services/transcode.py
+++ b/services/transcode.py
@@ -376,6 +376,31 @@ def package_hls(ladder_files, outdir, segment_s=4):
     return out / "master.m3u8"
 
 
+def package_dash(ladder_files, outdir, segment_s=4):
+    """Ex 7 (issue #1): the same renditions as MPEG-DASH: one MPD with a video
+    AdaptationSet (one Representation per rung) and, if the input has audio, an audio
+    AdaptationSet. `-c copy` again: the fixed GOP of the ladder gives aligned segments.
+    """
+    out = Path(outdir)
+    out.mkdir(parents=True, exist_ok=True)
+    inputs, maps = [], []
+    for i, f in enumerate(ladder_files):
+        inputs += ["-i", f["path"]]
+        maps += ["-map", "%d:v:0" % i]
+    has_audio = bool(video_info(probe(ladder_files[0]["path"]))["audio"])
+    sets = "id=0,streams=v"
+    if has_audio:
+        maps += ["-map", "0:a:0"]          # one audio track is enough: same in every rung
+        sets += " id=1,streams=a"
+    ffmpeg(inputs + maps + [
+        "-c", "copy", "-f", "dash", "-seg_duration", segment_s,
+        "-use_template", 1, "-use_timeline", 0, "-adaptation_sets", sets,
+        "-init_seg_name", "init_$RepresentationID$.m4s",
+        "-media_seg_name", "chunk_$RepresentationID$_$Number%03d$.m4s",
+        out / "manifest.mpd"], timeout=TIMEOUT)
+    return out / "manifest.mpd"
+
+
 # RFC 6381 codec strings for the master playlist (players use them to pick what they can
 # decode). H.264 High@4.0, HEVC Main, AV1 Main 8-bit; AAC-LC / Opus audio.
 HLS_CODECS = {"h264": "avc1.640028,mp4a.40.2", "h265": "hvc1.1.6.L120.90,mp4a.40.2",
diff --git a/tests/test_transcode.py b/tests/test_transcode.py
index 7e2d5a7..1faee7a 100644
--- a/tests/test_transcode.py
+++ b/tests/test_transcode.py
@@ -263,3 +263,35 @@ def test_gui_is_served():
     assert r.status_code == 200 and "Monster" in r.text
     assert "mountPlayer" in client.get("/ui/player.js").text
     assert client.get("/ui/player.html").status_code == 200
+
+
+# ---------------------------------------------------------------- ex 7 (issue #1): DASH
+def test_dash_mpd_has_one_representation_per_rung(lib):
+    import xml.etree.ElementTree as ET
+    r = client.post("/video/dash", data={"source": "clip.mp4", "ladder": "240:300k,144:150k",
+                                         "segment_s": 1})
+    assert r.status_code == 200, r.text
+    d = r.json()
+    assert d["mpd"].endswith("/manifest.mpd") and "player" not in d
+    mpd = client.get(d["mpd"])
+    assert mpd.status_code == 200
+    ns = {"m": "urn:mpeg:dash:schema:mpd:2011"}
+    root = ET.fromstring(mpd.text)
+    sets = root.findall(".//m:AdaptationSet", ns)
+    assert len(sets) == 2                                   # video + audio
+    video_reps = sets[0].findall("m:Representation", ns)
+    assert sorted((int(x.get("width")), int(x.get("height"))) for x in video_reps) == \
+        [(192, 144), (320, 240)]
+    assert all(int(x.get("bandwidth")) > 0 for x in video_reps)
+    # one segment template, same duration for every representation = aligned segments
+    tmpl = root.findall(".//m:SegmentTemplate", ns)
+    assert {t.get("duration") and int(t.get("duration")) / int(t.get("timescale"))
+            for t in sets[0].iter("{urn:mpeg:dash:schema:mpd:2011}SegmentTemplate")} == {1.0}
+    assert tmpl
+    init = tmpl[0].get("initialization").replace("$RepresentationID$", "0")
+    assert client.get(d["mpd"].replace("manifest.mpd", init)).status_code == 200
+
+
+def test_dash_bad_ladder_is_422(lib):
+    r = client.post("/video/dash", data={"source": "clip.mp4", "ladder": "720p"})
+    assert r.status_code == 422

```