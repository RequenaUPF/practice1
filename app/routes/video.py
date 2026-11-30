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
