"""Helpers shared by the /video endpoints (S2): where the input video comes from, and how
the output file is sent back.

Input: either an uploaded file (`file`, up to 200 MB, see app/limits.py) or the name of a
video in the server's video folder (`source`). The folder is `videos/` in the repo, mounted
read-only at /videos in both containers (compose.yaml). That is how the full Big Buck Bunny
(~350 MB, not in git) is used without uploading it on every request.
"""
import os
import re
from pathlib import Path

from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from services import video
from services.ffmpeg_runner import remove_job_dir

VIDEOS_DIR = Path(os.environ.get("VIDEOS_DIR",
                                 Path(__file__).resolve().parents[1] / "videos"))
# a bare file name: letters, digits, _ - . (no slashes, so no path traversal), not hidden
SAFE_NAME = re.compile(r"^[\w][\w.\-]{0,200}$")
NOT_VIDEOS = (".md", ".txt")             # videos/README.md is not listed
MAX_WIDTH, MAX_HEIGHT = 3840, 2160      # 4K: enough for BBB, stops absurd inputs
MAX_DURATION = 15 * 60                  # the full BBB is 10:34


def list_videos():
    if not VIDEOS_DIR.is_dir():
        return []
    return sorted(p.name for p in VIDEOS_DIR.iterdir()
                  if p.is_file() and SAFE_NAME.match(p.name)
                  and p.suffix.lower() not in NOT_VIDEOS)


async def get_video(workdir: Path, file: UploadFile | None, source: str | None) -> Path:
    """Return the path of the input video and check with ffprobe that it is a video.

    Exactly one of `file` and `source` must be given.
    """
    if (file is None) == (not source):
        raise HTTPException(400, "send either a video file (`file`) or the name of a "
                                 "server video (`source`), not both")
    path = _server_video(source) if source else await _save_upload(file, workdir)
    try:
        # ffprobe blocks: run it in a worker thread, not in the event loop (attack A6)
        info = video.video_info(await run_in_threadpool(video.probe, path))
    except (RuntimeError, ValueError):
        raise HTTPException(400, "the file is not a video ffmpeg can read")
    _check_limits(info)
    return path


def _server_video(source):
    if not SAFE_NAME.match(source) or not (VIDEOS_DIR / source).is_file():
        raise HTTPException(404, "unknown video %r; available: %s"
                            % (source, ", ".join(list_videos()) or "none"))
    return VIDEOS_DIR / source


async def _save_upload(file, workdir):
    path = workdir / "input_video"      # the client's file name is never used as a path
    size = 0
    with open(path, "wb") as out:       # copy in 1 MB chunks: never 200 MB in memory
        while chunk := await file.read(1 << 20):
            out.write(chunk)
            size += len(chunk)
    if not size:
        raise HTTPException(400, "empty file")
    return path


def _check_limits(info):
    v = info["video"]
    w, h = v["width"] or 0, v["height"] or 0
    if not 0 < w <= MAX_WIDTH or not 0 < h <= MAX_HEIGHT:
        raise HTTPException(413, "video too large: %sx%s, the limit is %dx%d"
                            % (v["width"], v["height"], MAX_WIDTH, MAX_HEIGHT))
    if (info["duration_s"] or 0) > MAX_DURATION:
        raise HTTPException(413, "video too long: %.0f s, the limit is %d s"
                            % (info["duration_s"], MAX_DURATION))


def send_file(path: Path, workdir: Path, media_type="video/mp4", headers=None):
    """Send `path` and delete the request folder once the file has been sent."""
    return FileResponse(path, media_type=media_type, filename=path.name, headers=headers,
                        background=BackgroundTask(remove_job_dir, workdir))
