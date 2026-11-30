from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from services.ffmpeg_runner import ffprobe, job_dir

router = APIRouter()


class TrackInfo(BaseModel):
    index: int
    type: str
    codec: str


class TracksResponse(BaseModel):
    track_count: int
    tracks: list[TrackInfo]


@router.post("/tracks", response_model=TracksResponse)
async def inspect_tracks(file: UploadFile = File(...)) -> TracksResponse:
    suffix = Path(file.filename).suffix if file.filename else ""
    safe_suffix = suffix if suffix and len(suffix) <= 16 and suffix.startswith(".") else ""

    with job_dir() as work_dir:
        input_path = work_dir / f"input{safe_suffix}"
        total_bytes = 0

        with input_path.open("wb") as out_file:
            while chunk := await file.read(1024 * 1024):
                total_bytes += len(chunk)
                out_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        try:
            probe_data: dict[str, Any] = ffprobe(["-show_streams", str(input_path)])
        except RuntimeError as exc:
            raise HTTPException(
                status_code=400,
                detail="File is not a valid or readable media file.",
            ) from exc

    raw_streams = probe_data.get("streams")
    if not isinstance(raw_streams, list) or not raw_streams:
        raise HTTPException(
            status_code=400,
            detail="No media tracks found in file.",
        )

    tracks = [
        TrackInfo(
            index=stream.get("index", idx),
            type=stream.get("codec_type") or "unknown",
            codec=stream.get("codec_name") or "unknown",
        )
        for idx, stream in enumerate(raw_streams)
    ]

    return TracksResponse(track_count=len(tracks), tracks=tracks)
