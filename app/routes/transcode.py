"""P2 - Codec Wars & the Monster API: transcoding endpoints (ex 2 to 6).

    POST /video/convert       ex 2  VP8 / VP9 / H.265 / AV1 (and H.264)
    POST /video/codec-wars    ex 3  the 4 codecs at the same bitrate (JSON)
    POST /video/ladder        ex 4  encoding ladder, as a ZIP of renditions + ladder.json
    POST /video/hls           ex 5  ladder packaged as HLS, played from /streams/<id>/
    POST /video/dash          ex 7  the same ladder as MPEG-DASH (issue #1, AI pipeline)
    POST /jobs/{convert,hls}  ex 6  the same two as background jobs with progress (GUI)
    GET  /jobs/{id}[/file]    ex 6  job status / result file

Input video: the same `file` or `source` (+ `start`, `duration`) as every S2 endpoint.
The parameters shared by several endpoints are FastAPI dependencies (ex 8 refactor), so the
synchronous endpoint and its background-job twin declare them once.
"""
import json
import re
import shutil
import time
import zipfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from app import jobs
from app.concurrency import heavy
from app.routes.video import VideoIn, _check_even, _file, _source, _start, output_dir, video_in
from app.videos import get_video, send_file
from services import transcode, video
from services.ffmpeg_runner import DATA_DIR, job_dir, new_job_dir, remove_job_dir

router = APIRouter(tags=["P2 transcoding"])

STREAMS_DIR = DATA_DIR / "streams"           # served as /streams (app/main.py)
STREAM_TTL = 3600                            # HLS outputs are kept 1 h
BITRATE = r"^\d{2,5}k$|^\d{1,2}(\.\d)?M$"
MEDIA = {"webm": "video/webm", "mp4": "video/mp4"}
# the enums follow transcode.CODECS: a new codec there appears here and in Swagger
CodecName = Enum("CodecName", {c: c for c in transcode.CODECS}, type=str)
# VP8/VP9 have no HLS mapping: only these go in fMP4 segments
LadderCodec = Enum("LadderCodec", {c: c for c in transcode.HLS_CODECS}, type=str)
DEFAULT_LADDER_TEXT = ",".join("%d:%s" % (r.height, r.bitrate)
                               for r in transcode.DEFAULT_LADDER)


# ------------------------------------------------------------------ shared parameters
@dataclass
class ConvertParams:
    codec: str
    bitrate: str | None
    crf: int | None
    height: int | None


def convert_params(codec: CodecName = Form(...),
                   bitrate: str | None = Form(None, pattern=BITRATE,
                                              description="target bitrate, e.g. 2M or 1500k "
                                                          "(empty = constant quality)"),
                   crf: int | None = Form(None, ge=0, le=63,
                                          description="constant quality (codec's own scale)"
                                                      "; ignored if bitrate is given"),
                   height: int | None = Form(None, ge=144, le=2160,
                                             description="optional downscale (keeps aspect)")):
    # x264/x265 stop at 51, libvpx/SVT-AV1 at 63
    if crf is not None and codec.value in ("h264", "h265") and crf > 51:
        raise HTTPException(422, "crf for %s must be 0-51" % codec.value)
    _check_even("height", height or 0)
    return ConvertParams(codec.value, bitrate, crf, height)


@dataclass
class LadderParams:
    rungs: tuple
    codec: str
    segment_s: int


def ladder_params(ladder: str = Form(DEFAULT_LADDER_TEXT,
                                     description="rungs HEIGHT:BITRATE, comma separated"),
                  codec: LadderCodec = Form(LadderCodec("h264")),
                  segment_s: int = Form(4, ge=1, le=10,
                                        description="keyframe every N s (= HLS segment)")):
    try:
        return LadderParams(transcode.parse_ladder(ladder), codec.value, segment_s)
    except ValueError as e:
        raise HTTPException(422, str(e))


def _convert(src, out, p: ConvertParams, v: VideoIn, progress_file=None):
    transcode.convert(src, out, p.codec, p.bitrate, p.crf, p.height, v.start, v.duration,
                      progress_file=progress_file)


# ------------------------------------------------------------------ ex 2
@router.post("/video/convert", response_class=Response,
             responses={200: {"content": {"video/webm": {}, "video/mp4": {}}}})
async def convert(v: VideoIn = Depends(video_in), p: ConvertParams = Depends(convert_params)):
    """Ex 2 (P2): convert any video to VP8 / VP9 (WebM + Opus) or H.265 / AV1 (MP4 + AAC).

    H.264 is also accepted as a baseline. Headers: `X-Codec`, `X-Bytes`, `X-Encode-Seconds`."""
    c = transcode.CODECS[p.codec]
    with output_dir() as d:
        src = await v.path(d)
        out = d / transcode.output_name("converted", c)
        t0 = time.perf_counter()
        await heavy(_convert, src, out, p, v)
        seconds = time.perf_counter() - t0
        got = video.video_info(await heavy(video.probe, out))["video"]["codec"]
    return send_file(out, d, media_type=MEDIA[c.container],
                     headers={"X-Codec": got, "X-Bytes": str(out.stat().st_size),
                              "X-Encode-Seconds": "%.2f" % seconds})


# ------------------------------------------------------------------ ex 3
@router.post("/video/codec-wars")
async def codec_wars(file: UploadFile | None = _file(), source: str | None = _source(),
                     bitrate: str = Form("1M", pattern=BITRATE),
                     codecs: str = Form(",".join(transcode.CONVERT_CODECS),
                                        description="comma separated: vp8,vp9,h265,av1,h264"),
                     start: float = _start(),
                     duration: float = Form(5.0, gt=0, le=20,
                                            description="seconds (BBB 20 s takes minutes)")):
    """Ex 3: encode the same clip with each codec at the same bitrate and measure encoding
    time, size, real bitrate and quality (VMAF if ffmpeg has libvmaf, PSNR-Y, SSIM).

    The full experiment (several bitrates, table + chart) is `scripts/codec_wars.py`."""
    names = [c.strip() for c in codecs.split(",") if c.strip()]
    bad = [c for c in names if c not in transcode.CODECS]
    if not names or bad:
        raise HTTPException(422, "unknown codec(s) %s; use %s" % (bad, ",".join(transcode.CODECS)))
    with job_dir() as d:
        src = await get_video(d, file, source)
        return await heavy(transcode.codec_wars, src, d, bitrate, names, start, duration)


# ------------------------------------------------------------------ ex 4
@router.post("/video/ladder", response_class=Response,
             responses={200: {"content": {"application/zip": {}}}})
async def ladder(v: VideoIn = Depends(video_in), p: LadderParams = Depends(ladder_params)):
    """Ex 4: encoding ladder (default 1080p 4.5M, 720p 2.5M, 480p 1.2M, 360p 700k; the
    justification is in docs/p2/ex4_ladder.md). Returns a ZIP: one MP4 per rendition +
    ladder.json (resolution, target and real bitrate, size of each)."""
    with output_dir() as d:
        src = await v.path(d)
        files = await heavy(transcode.encode_ladder, src, d, p.rungs, p.codec, 30,
                            p.segment_s, v.start, v.duration)
        zpath = d / "ladder.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:   # video: no gain deflating
            for f in files:
                z.write(f["path"], f["file"])
            z.writestr("ladder.json", json.dumps(_public(files), indent=2))
    return send_file(zpath, d, media_type="application/zip",
                     headers={"X-Renditions": ",".join(f["rendition"] for f in files)})


def _public(files):
    """Ladder info without the server paths."""
    return [{k: v for k, v in f.items() if k != "path"} for f in files]


# ------------------------------------------------------------------ ex 5
PACKAGERS = {"hls": transcode.package_hls, "dash": transcode.package_dash}


def _make_stream(src, workdir, p: LadderParams, v: VideoIn, job=None,
                 fmt: Literal["hls", "dash"] = "hls"):
    """Ladder + HLS or DASH packaging into STREAMS_DIR/<id>/ (served at /streams/<id>/).

    Only a complete package is moved to STREAMS_DIR: if ffmpeg fails, the request folder
    (with the partial output) is deleted by job_dir() and nothing is served."""
    package = PACKAGERS[fmt]                     # KeyError on anything else (PR #2 review)

    def progress(i, n, rung):
        if job and rung is not None:
            job.set_stage(i, "encoding %s" % rung.name)
    files = transcode.encode_ladder(src, workdir, p.rungs, p.codec, 30, p.segment_s, v.start,
                                    v.duration, progress, job.progress_file if job else None)
    if job:
        job.set_stage(len(p.rungs) - 1, "packaging %s" % fmt.upper())
    sid = workdir.name[:12]
    manifest = package(files, workdir / "stream", p.segment_s).name
    cleanup_streams()
    STREAMS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.move(str(workdir / "stream"), str(STREAMS_DIR / sid))
    url = "/streams/%s/%s" % (sid, manifest)
    key = "mpd" if fmt == "dash" else "master"
    result = {"stream_id": sid, key: url, "renditions": _public(files)}
    if fmt == "hls":
        result["player"] = "/ui/player.html?src=" + url
    return result


def cleanup_streams(now=None):
    """HLS folders are served after the request ends, so they are deleted by age."""
    now = now or time.time()
    if not STREAMS_DIR.is_dir():
        return 0
    old = [p for p in STREAMS_DIR.iterdir() if now - p.stat().st_mtime > STREAM_TTL]
    for p in old:
        shutil.rmtree(p, ignore_errors=True)
    return len(old)


@router.post("/video/hls")
async def hls(v: VideoIn = Depends(video_in), p: LadderParams = Depends(ladder_params)):
    """Ex 5: encode the ladder and package it as HLS (fMP4 segments + master playlist).

    Returns the URL of the master playlist and of a web player (hls.js) that shows the
    quality switching. Streams are kept for 1 hour."""
    with job_dir() as d:
        src = await v.path(d)
        return await heavy(_make_stream, src, d, p, v)


@router.post("/video/dash")
async def dash(v: VideoIn = Depends(video_in), p: LadderParams = Depends(ladder_params)):
    """Ex 7 (P2, issue #1): the ladder packaged as MPEG-DASH (one MPD, aligned segments),
    for dash.js / Shaka / Android players. Same inputs as /video/hls; kept 1 hour."""
    with job_dir() as d:
        return await heavy(_make_stream, await v.path(d), d, p, v, None, "dash")


# ------------------------------------------------------------------ ex 6: jobs for the GUI
async def _new_job(kind, v: VideoIn, stages=1):
    d = new_job_dir()
    try:
        src = await v.path(d)
        info = video.video_info(await heavy(video.probe, src))
    except BaseException:
        remove_job_dir(d)
        raise
    # seconds of output, for the progress bar: the clip or the rest of the input
    seconds = max((info["duration_s"] or 0) - v.start, 0)
    return jobs.Job(kind, d, min(seconds, v.duration or seconds), stages), src


@router.post("/jobs/convert", status_code=202)
async def job_convert(v: VideoIn = Depends(video_in),
                      p: ConvertParams = Depends(convert_params)):
    """Ex 6: /video/convert as a background job. Poll GET /jobs/{id}; then GET
    /jobs/{id}/file."""
    job, src = await _new_job("convert", v)
    c = transcode.CODECS[p.codec]

    def work(j):
        out = j.workdir / transcode.output_name("converted", c)
        j.stage_name = "encoding %s" % c.label
        _convert(src, out, p, v, j.progress_file)
        return {"file": out.name, "url": "/jobs/%s/file" % j.id, "bytes": out.stat().st_size,
                "media_type": MEDIA[c.container], "codec": p.codec}
    return jobs.submit(job, work).as_dict()


@router.post("/jobs/hls", status_code=202)
async def job_hls(v: VideoIn = Depends(video_in), p: LadderParams = Depends(ladder_params)):
    """Ex 6: /video/hls as a background job (one progress stage per rendition)."""
    job, src = await _new_job("hls", v, stages=len(p.rungs))
    return jobs.submit(job, lambda j: _make_stream(src, j.workdir, p, v, j)).as_dict()


def _job_or_404(job_id):
    job = jobs.get(job_id) if re.fullmatch(r"[0-9a-f]{12}", job_id) else None
    if job is None:
        raise HTTPException(404, "unknown job")
    return job


@router.get("/jobs/{job_id}")
def job_status(job_id: str):
    """Ex 6: status, percentage, current stage and (when done) the result of a job."""
    return _job_or_404(job_id).as_dict()


@router.get("/jobs/{job_id}/file")
def job_file(job_id: str):
    """Ex 6: the output file of a finished convert job (the browser plays it directly)."""
    job = _job_or_404(job_id)
    if job.status != "done" or "file" not in job.result:
        raise HTTPException(404, "no file for this job (not finished or not a convert job)")
    path = Path(job.workdir) / job.result["file"]
    return FileResponse(path, media_type=job.result["media_type"], filename=path.name)
