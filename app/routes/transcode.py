"""P2 - Codec Wars & the Monster API: transcoding endpoints (ex 2 to 6).

    POST /video/convert       ex 2  VP8 / VP9 / H.265 / AV1 (and H.264)
    POST /video/codec-wars    ex 3  the 4 codecs at the same bitrate (JSON)
    POST /video/ladder        ex 4  encoding ladder, as a ZIP of renditions + ladder.json
    POST /video/hls           ex 5  ladder packaged as HLS, played from /streams/<id>/
    POST /jobs/{convert,hls}  ex 6  the same two as background jobs with progress (GUI)
    GET  /jobs/{id}[/file]    ex 6  job status / result file

Input video: the same `file` or `source` (+ `start`, `duration`) as every S2 endpoint.
"""
import json
import re
import shutil
import time
import zipfile
from enum import Enum
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from app import jobs
from app.concurrency import heavy
from app.routes.video import _duration, _file, _source, _start, output_dir
from app.videos import get_video, send_file
from services import transcode, video
from services.ffmpeg_runner import DATA_DIR, job_dir, new_job_dir, remove_job_dir

router = APIRouter(tags=["P2 transcoding"])

STREAMS_DIR = DATA_DIR / "streams"           # served as /streams (app/main.py)
STREAM_TTL = 3600                            # HLS outputs are kept 1 h
BITRATE = r"^\d{2,5}k$|^\d{1,2}(\.\d)?M$"
MEDIA = {"webm": "video/webm", "mp4": "video/mp4"}


class CodecName(str, Enum):
    vp8 = "vp8"
    vp9 = "vp9"
    h265 = "h265"
    av1 = "av1"
    h264 = "h264"


class LadderCodec(str, Enum):
    """Codecs we can put in HLS with fMP4 segments (VP8/VP9 have no HLS mapping)."""
    h264 = "h264"
    h265 = "h265"
    av1 = "av1"


DEFAULT_LADDER_TEXT = ",".join("%d:%s" % (r.height, r.bitrate)
                               for r in transcode.DEFAULT_LADDER)


def _bitrate():
    return Form(None, pattern=BITRATE, description="target bitrate, e.g. 2M or 1500k "
                                                   "(empty = constant quality)")


def _crf():
    return Form(None, ge=0, le=63, description="constant quality (codec's own scale); "
                                               "ignored if bitrate is given")


def _ladder():
    return Form(DEFAULT_LADDER_TEXT, description="rungs HEIGHT:BITRATE, comma separated")


def _parse_ladder(text):
    try:
        return transcode.parse_ladder(text)
    except ValueError as e:
        raise HTTPException(422, str(e))


def _check_crf(codec, crf):
    # x264/x265 stop at 51, libvpx/SVT-AV1 at 63
    if crf is not None and codec in ("h264", "h265") and crf > 51:
        raise HTTPException(422, "crf for %s must be 0-51" % codec)


async def _seconds(src, start, duration):
    """Duration of the output (for progress bars): the clip or the rest of the input."""
    info = video.video_info(await heavy(video.probe, src))
    total = max((info["duration_s"] or 0) - start, 0)
    return min(total, duration) if duration else total


# ------------------------------------------------------------------ ex 2
@router.post("/video/convert", response_class=Response,
             responses={200: {"content": {"video/webm": {}, "video/mp4": {}}}})
async def convert(file: UploadFile | None = _file(), source: str | None = _source(),
                  codec: CodecName = Form(...), bitrate: str | None = _bitrate(),
                  crf: int | None = _crf(),
                  height: int | None = Form(None, ge=144, le=2160,
                                            description="optional downscale (keeps aspect)"),
                  start: float = _start(), duration: float | None = _duration()):
    """Ex 2 (P2): convert any video to VP8 / VP9 (WebM + Opus) or H.265 / AV1 (MP4 + AAC).

    H.264 is also accepted as a baseline. Headers: `X-Codec`, `X-Bytes`, `X-Encode-Seconds`."""
    _check_crf(codec.value, crf)
    if height and height % 2:
        raise HTTPException(422, "height must be even (4:2:0)")
    c = transcode.CODECS[codec.value]
    with output_dir() as d:
        src = await get_video(d, file, source)
        out = d / transcode.output_name("converted", c)
        t0 = time.perf_counter()
        await heavy(transcode.convert, src, out, codec.value, bitrate, crf, height, start,
                    duration)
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
async def ladder(file: UploadFile | None = _file(), source: str | None = _source(),
                 ladder: str = _ladder(), codec: LadderCodec = Form(LadderCodec.h264),
                 segment_s: int = Form(4, ge=1, le=10,
                                       description="keyframe every N s (= HLS segment)"),
                 start: float = _start(), duration: float | None = _duration()):
    """Ex 4: encoding ladder (default 1080p 4.5M, 720p 2.5M, 480p 1.2M, 360p 700k; the
    justification is in docs/p2/ex4_ladder.md). Returns a ZIP: one MP4 per rendition +
    ladder.json (resolution, target and real bitrate, size of each)."""
    rungs = _parse_ladder(ladder)
    with output_dir() as d:
        src = await get_video(d, file, source)
        files = await heavy(transcode.encode_ladder, src, d, rungs, codec.value, 30,
                            segment_s, start, duration)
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
def _make_stream(src, workdir, rungs, codec, segment_s, start, duration, job=None):
    """Ladder + HLS packaging into STREAMS_DIR/<id>/ (served at /streams/<id>/)."""
    def progress(i, n, rung):
        if job and rung is not None:
            job.set_stage(i, "encoding %s" % rung.name)
    files = transcode.encode_ladder(src, workdir, rungs, codec, 30, segment_s, start, duration,
                                    progress, job.progress_file if job else None)
    if job:
        job.set_stage(len(rungs) - 1, "packaging HLS")
    sid = workdir.name[:12]
    dest = STREAMS_DIR / sid
    transcode.package_hls(files, workdir / "hls", segment_s)
    cleanup_streams()
    STREAMS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.move(str(workdir / "hls"), str(dest))
    return {"stream_id": sid, "master": "/streams/%s/master.m3u8" % sid,
            "player": "/ui/player.html?src=/streams/%s/master.m3u8" % sid,
            "renditions": _public(files)}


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
async def hls(file: UploadFile | None = _file(), source: str | None = _source(),
              ladder: str = _ladder(), codec: LadderCodec = Form(LadderCodec.h264),
              segment_s: int = Form(4, ge=1, le=10), start: float = _start(),
              duration: float | None = _duration()):
    """Ex 5: encode the ladder and package it as HLS (fMP4 segments + master playlist).

    Returns the URL of the master playlist and of a web player (hls.js) that shows the
    quality switching. Streams are kept for 1 hour."""
    rungs = _parse_ladder(ladder)
    with job_dir() as d:
        src = await get_video(d, file, source)
        return await heavy(_make_stream, src, d, rungs, codec.value, segment_s, start,
                           duration)


# ------------------------------------------------------------------ ex 6: jobs for the GUI
async def _new_job(kind, file, source, start, duration, stages=1):
    d = new_job_dir()
    try:
        src = await get_video(d, file, source)
        seconds = await _seconds(src, start, duration)
    except BaseException:
        remove_job_dir(d)
        raise
    return jobs.Job(kind, d, seconds, stages), src


@router.post("/jobs/convert", status_code=202)
async def job_convert(file: UploadFile | None = _file(), source: str | None = _source(),
                      codec: CodecName = Form(...), bitrate: str | None = _bitrate(),
                      crf: int | None = _crf(),
                      height: int | None = Form(None, ge=144, le=2160),
                      start: float = _start(), duration: float | None = _duration()):
    """Ex 6: /video/convert as a background job. Poll GET /jobs/{id}; then GET
    /jobs/{id}/file."""
    _check_crf(codec.value, crf)
    if height and height % 2:
        raise HTTPException(422, "height must be even (4:2:0)")
    job, src = await _new_job("convert", file, source, start, duration)
    c = transcode.CODECS[codec.value]

    def work(j):
        out = j.workdir / transcode.output_name("converted", c)
        j.stage_name = "encoding %s" % c.label
        transcode.convert(src, out, codec.value, bitrate, crf, height, start, duration,
                          progress_file=j.progress_file)
        return {"file": out.name, "url": "/jobs/%s/file" % j.id, "bytes": out.stat().st_size,
                "media_type": MEDIA[c.container], "codec": codec.value}
    return jobs.submit(job, work).as_dict()


@router.post("/jobs/hls", status_code=202)
async def job_hls(file: UploadFile | None = _file(), source: str | None = _source(),
                  ladder: str = _ladder(), codec: LadderCodec = Form(LadderCodec.h264),
                  segment_s: int = Form(4, ge=1, le=10), start: float = _start(),
                  duration: float | None = _duration()):
    """Ex 6: /video/hls as a background job (one progress stage per rendition)."""
    rungs = _parse_ladder(ladder)
    job, src = await _new_job("hls", file, source, start, duration, stages=len(rungs))
    return jobs.submit(job, lambda j: _make_stream(src, j.workdir, rungs, codec.value,
                                                   segment_s, start, duration, j)).as_dict()


@router.get("/jobs/{job_id}")
def job_status(job_id: str):
    """Ex 6: status, percentage, current stage and (when done) the result of a job."""
    job = jobs.get(job_id) if re.fullmatch(r"[0-9a-f]{12}", job_id) else None
    if job is None:
        raise HTTPException(404, "unknown job")
    return job.as_dict()


@router.get("/jobs/{job_id}/file")
def job_file(job_id: str):
    """Ex 6: the output file of a finished convert job (the browser plays it directly)."""
    job = jobs.get(job_id) if re.fullmatch(r"[0-9a-f]{12}", job_id) else None
    if job is None or job.status != "done" or "file" not in job.result:
        raise HTTPException(404, "no file for this job (unknown, not finished or not a "
                                 "convert job)")
    path = Path(job.workdir) / job.result["file"]
    return FileResponse(path, media_type=job.result["media_type"], filename=path.name)
