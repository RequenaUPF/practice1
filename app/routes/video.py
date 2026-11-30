"""S2 - MPEG-4 lab: the /video endpoints (ex 2 to 9).

Every endpoint takes the input video the same way: an uploaded `file` OR the name of a video
of the server's video folder in `source` (see app/videos.py), and optionally `start` and
`duration` in seconds to work on a part of it. The ffmpeg work runs in the FFmpeg container
(volume mode) through services/video.py, always via `heavy()` (max 4 at once, see ex 10 of P1).
"""
from contextlib import contextmanager
from enum import Enum

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from app.concurrency import heavy
from app.routes.image import Algorithm
from app.videos import MAX_DURATION, get_video, list_videos, send_file
from services import video
from services.ffmpeg_runner import job_dir, new_job_dir, remove_job_dir

router = APIRouter(prefix="/video", tags=["video (S2)"])

DEFAULT_BBB = "bbb_sunflower_1080p_30fps_normal.mp4"
FILE_DOC = "a video file (max 200 MB); or use `source`"
SOURCE_DOC = "name of a video in the server's video folder (GET /video/library); or use `file`"
MP4 = {200: {"content": {"video/mp4": {}}}}


class Chroma(str, Enum):
    s444 = "4:4:4"
    s422 = "4:2:2"
    s420 = "4:2:0"


class HistogramLayout(str, Enum):
    side = "side"
    only = "only"


@contextmanager
def output_dir():
    """Request folder that survives a successful request (the file is sent from it and
    `send_file` deletes it afterwards) but is deleted at once if something fails."""
    d = new_job_dir()
    try:
        yield d
    except BaseException:
        remove_job_dir(d)
        raise


def _check_even(name, value):
    if value > 0 and value % 2:
        raise HTTPException(422, "%s must be even (H.264 4:2:0 needs even sizes)" % name)


# Shared parameters (FastAPI needs them repeated in each signature; these are the defaults)
def _file():
    return File(None, description=FILE_DOC)


def _source():
    return Form(None, description=SOURCE_DOC)


def _start():
    return Form(0.0, ge=0, le=MAX_DURATION, description="seconds to skip")


def _duration(default=None):
    return Form(default, gt=0, le=MAX_DURATION,
                description="seconds to process (empty = until the end)")


# ------------------------------------------------------------------ library
@router.get("/library")
def library():
    """Videos available in the server's video folder (use their names as `source`)."""
    return {"videos": list_videos()}


# ------------------------------------------------------------------ ex 2
@router.post("/resolution", response_class=Response, responses=MP4)
async def resolution(file: UploadFile | None = _file(), source: str | None = _source(),
                     width: int = Form(..., ge=16, le=3840),
                     height: int = Form(-1, ge=-1, le=2160,
                                        description="-1 keeps the aspect ratio"),
                     algorithm: Algorithm = Form(Algorithm.bicubic),
                     crf: int = Form(23, ge=0, le=51),
                     start: float = _start(), duration: float | None = _duration()):
    """Ex 2: change the resolution (ffmpeg `scale`). Returns an MP4 (H.264 + AAC)."""
    _check_even("width", width)
    _check_even("height", height)
    if height == 0:
        raise HTTPException(422, "height must be -1 or > 0")
    with output_dir() as d:
        src = await get_video(d, file, source)
        out = d / ("resized_%dx%s.mp4" % (width, height if height > 0 else "auto"))
        await heavy(video.change_resolution, src, out, width, height, algorithm.value, crf,
                    start, duration)
        info = video.video_info(await heavy(video.probe, out))["video"]
    size = "%dx%d" % (info["width"], info["height"])
    return send_file(out, d, headers={"X-Resolution": size})


# ------------------------------------------------------------------ ex 3
@router.post("/chroma", response_class=Response, responses=MP4)
async def chroma(file: UploadFile | None = _file(), source: str | None = _source(),
                 scheme: Chroma = Form(Chroma.s420), crf: int = Form(23, ge=0, le=51),
                 start: float = _start(), duration: float | None = _duration()):
    """Ex 3: re-encode the video (H.264) with another chroma subsampling. Video only.

    Header `X-Bytes`: size of the result."""
    with output_dir() as d:
        src = await get_video(d, file, source)
        out = d / ("chroma_%s.mp4" % scheme.value.replace(":", ""))
        await heavy(video.change_chroma, src, out, scheme.value, crf, start, duration)
    return send_file(out, d, headers={"X-Chroma-Scheme": scheme.value,
                                      "X-Bytes": str(out.stat().st_size)})


@router.post("/chroma/compare")
async def chroma_compare(file: UploadFile | None = _file(), source: str | None = _source(),
                         crf: int = Form(23, ge=0, le=51), start: float = _start(),
                         duration: float = Form(10.0, gt=0, le=60)):
    """Ex 3: encode the same clip at 4:4:4, 4:2:2 and 4:2:0 (same CRF) and compare sizes."""
    with job_dir() as d:
        src = await get_video(d, file, source)
        return await heavy(video.compare_chroma, src, d, crf, start, duration)


# ------------------------------------------------------------------ ex 4
@router.post("/info")
async def info(file: UploadFile | None = _file(), source: str | None = _source()):
    """Ex 4: relevant data of a video (ffprobe JSON): codec, profile/level, bitrate, fps,
    pix_fmt, duration, resolution, audio streams..."""
    with job_dir() as d:
        src = await get_video(d, file, source)
        return video.video_info(await heavy(video.probe, src))


# ------------------------------------------------------------------ ex 5
@router.post("/bbb-container", response_class=Response, responses=MP4)
async def bbb_container(file: UploadFile | None = _file(),
                        source: str | None = Form(None, description=SOURCE_DOC + ". If "
                                                  "neither is given: " + DEFAULT_BBB),
                        start: float = _start(),
                        duration: float = Form(20.0, gt=0, le=60),
                        aac_bitrate: str = Form("128k", pattern=r"^\d{2,3}k$"),
                        mp3_bitrate: str = Form("96k", pattern=r"^\d{2,3}k$"),
                        ac3_bitrate: str = Form("384k", pattern=r"^\d{2,3}k$")):
    """Ex 5: cut 20 s, export the audio as AAC mono, MP3 stereo (lower bitrate) and AC3,
    and pack the video + the 3 audio tracks in one MP4.

    Header `X-Tracks`: the tracks of the result, as ffprobe sees them."""
    if file is None and not source:
        source = DEFAULT_BBB
    with output_dir() as d:
        src = await get_video(d, file, source)
        files = await heavy(video.bbb_container, src, d, start, duration, aac_bitrate,
                            mp3_bitrate, ac3_bitrate)
        t = video.tracks(await heavy(video.probe, files["final"]))
    summary = ", ".join("%s/%s" % (x["type"], x["codec"]) for x in t["tracks"])
    return send_file(files["final"], d, headers={"X-Track-Count": str(t["track_count"]),
                                                 "X-Tracks": summary})


# ------------------------------------------------------------------ ex 6
@router.post("/tracks")
async def tracks(file: UploadFile | None = _file(), source: str | None = _source()):
    """Ex 6: how many tracks the file has, and the type and codec of each one."""
    with job_dir() as d:
        src = await get_video(d, file, source)
        return video.tracks(await heavy(video.probe, src))


# ------------------------------------------------------------------ ex 7
MV_CODECS = ("h264", "mpeg2video", "mpeg4")


@router.post("/motion-vectors", response_class=Response, responses=MP4)
async def motion_vectors(file: UploadFile | None = _file(), source: str | None = _source(),
                         show_blocks: bool = Form(True, description="draw the macroblocks"),
                         start: float = _start(), duration: float | None = _duration()):
    """Ex 7: video with the macroblocks and the motion vectors drawn on it (codecview).

    Arrows: forward MVs of P frames, forward and backward MVs of B frames. Grid: the
    16x16 macroblocks. The input must be H.264 (or MPEG-2 / MPEG-4 part 2)."""
    with output_dir() as d:
        src = await get_video(d, file, source)
        codec = video.video_info(await heavy(video.probe, src))["video"]["codec"]
        if codec not in MV_CODECS:
            raise HTTPException(422, "motion vectors are exported by the %s decoders only, "
                                     "this video is %s" % ("/".join(MV_CODECS), codec))
        out = d / "motion_vectors.mp4"
        await heavy(video.motion_vectors, src, out, show_blocks, start, duration)
    return send_file(out, d)


# ------------------------------------------------------------------ ex 8
@router.post("/yuv-histogram", response_class=Response, responses=MP4)
async def yuv_histogram(file: UploadFile | None = _file(), source: str | None = _source(),
                        layout: HistogramLayout = Form(HistogramLayout.side),
                        height: int = Form(480, ge=240, le=1080),
                        start: float = _start(), duration: float | None = _duration()):
    """Ex 8: video showing its YUV histogram (ffmpeg `histogram` filter: Y, U, V graphs).

    layout=side: video + histograms side by side; layout=only: just the histograms."""
    _check_even("height", height)
    with output_dir() as d:
        src = await get_video(d, file, source)
        out = d / "yuv_histogram.mp4"
        await heavy(video.yuv_histogram, src, out, layout.value, height, start, duration)
    return send_file(out, d)


# ------------------------------------------------------------------ ex 9
async def _gop(d, file, source, gop, bframes, scenecut, crf, start, duration, max_frames):
    src = await get_video(d, file, source)
    params = {"reencoded": gop is not None or bframes is not None}
    if params["reencoded"]:
        gop = 250 if gop is None else gop           # x264's defaults
        bframes = 3 if bframes is None else bframes
        enc = d / "gop.mp4"
        await heavy(video.encode_gop, src, enc, gop, bframes, scenecut, crf, start, duration)
        src = enc
        params.update(gop=gop, bframes=bframes, scenecut=scenecut, crf=crf,
                      file_bytes=enc.stat().st_size)
    elif start or duration:
        raise HTTPException(422, "start/duration need a re-encode: give `gop` or `bframes`")
    result = await heavy(video.frame_types, src, max_frames)
    return {"encode": params, **result}


@router.post("/gop")
async def gop(file: UploadFile | None = _file(), source: str | None = _source(),
              gop: int | None = Form(None, ge=1, le=600,
                                     description="-g: max frames between I frames. If gop or "
                                                 "bframes is given the video is re-encoded"),
              bframes: int | None = Form(None, ge=0, le=16,
                                         description="-bf: max consecutive B frames"),
              scenecut: bool = Form(True, description="let x264 add I frames at scene cuts"),
              crf: int = Form(23, ge=0, le=51), start: float = _start(),
              duration: float | None = _duration(),
              max_frames: int = Form(1000, ge=0, le=20000,
                                     description="frames listed one by one in `frames`")):
    """Ex 9: frame type sequence (I/P/B) and size of each frame, with per-type stats and
    GOP lengths. Without gop/bframes it analyses the video as it is."""
    with job_dir() as d:
        return await _gop(d, file, source, gop, bframes, scenecut, crf, start, duration,
                          max_frames)


@router.post("/gop/chart", response_class=Response,
             responses={200: {"content": {"image/png": {}}}})
async def gop_chart(file: UploadFile | None = _file(), source: str | None = _source(),
                    gop: int | None = Form(None, ge=1, le=600),
                    bframes: int | None = Form(None, ge=0, le=16),
                    scenecut: bool = Form(True), crf: int = Form(23, ge=0, le=51),
                    start: float = _start(), duration: float | None = _duration()):
    """Ex 9: the same as /video/gop, as a bar chart of the frame sizes (I red, P green,
    B blue)."""
    with job_dir() as d:
        res = await _gop(d, file, source, gop, bframes, scenecut, crf, start, duration, None)
        enc = res["encode"]
        title = "g=%s bf=%s" % (enc["gop"], enc["bframes"]) if enc["reencoded"] else "as is"
        png = video.gop_chart(res, d / "gop.png", title=title)
        return Response(png.read_bytes(), media_type="image/png")
