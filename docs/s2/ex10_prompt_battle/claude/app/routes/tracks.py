"""POST /tracks: report the tracks (streams) contained in an uploaded media file."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from pydantic import BaseModel

from services.ffmpeg_runner import ffprobe, job_dir

router = APIRouter()

MAX_UPLOAD_BYTES = 2 * 1024**3  # 2 GiB; adjust to your deployment
CHUNK_SIZE = 1024 * 1024
FFPROBE_TIMEOUT = 60

# Demuxers allowed to open the upload. Playlist/reference formats (hls, concat,
# image2, dash, etc.) are excluded on purpose: they make ffprobe open other files
# or URLs, which breaks the rule that ffprobe only reads inside job_dir().
ALLOWED_DEMUXERS = (
    "mov", "matroska", "avi", "mpegts", "flv", "asf", "ivf",
    "mp3", "aac", "wav", "w64", "flac", "ogg", "aiff", "caf",
    "h264", "hevc", "m4v",
)


class Track(BaseModel):
    index: int
    type: str
    codec: str


class TracksResponse(BaseModel):
    track_count: int
    tracks: list[Track]


def _save_upload(upload: UploadFile, dest: Path) -> int:
    """Stream the upload to disk in chunks. Returns the number of bytes written."""
    written = 0
    with dest.open("wb") as out:
        while chunk := upload.file.read(CHUNK_SIZE):
            written += len(chunk)
            if written > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="File too large",
                )
            out.write(chunk)
    return written


def _probe_streams(src: Path) -> list[dict]:
    args = [
        "-protocol_whitelist", "file",
        "-format_whitelist", ",".join(ALLOWED_DEMUXERS),
        "-show_entries", "stream=index,codec_type,codec_name",
        f"file:{src}",
    ]
    try:
        result = ffprobe(args, timeout=FFPROBE_TIMEOUT)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Not a media file ffprobe can read",
        ) from exc
    return result.get("streams") or []


@router.post("/tracks", response_model=TracksResponse)
def list_tracks(file: UploadFile = File(...)) -> TracksResponse:
    # Sync endpoint: FastAPI runs it in the threadpool, so blocking I/O and
    # the ffprobe subprocess do not stall the event loop.
    with job_dir() as workdir:
        # Fixed name: never use the client filename (path traversal, leading '-', ':').
        src = workdir / "input"
        if _save_upload(file, src) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty file")
        streams = _probe_streams(src)

    if not streams:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Not a media file ffprobe can read",
        )

    tracks = [
        Track(
            index=int(s["index"]),
            type=s.get("codec_type") or "unknown",
            codec=s.get("codec_name") or "unknown",
        )
        for s in sorted(streams, key=lambda s: int(s["index"]))
    ]
    return TracksResponse(track_count=len(tracks), tracks=tracks)
