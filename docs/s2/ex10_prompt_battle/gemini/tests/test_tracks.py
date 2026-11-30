import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routes.tracks import router

app = FastAPI()
app.include_router(router)
client = TestClient(app)


@pytest.fixture(scope="session")
def sample_mp4(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg binary not installed in test environment")

    media_dir = tmp_path_factory.mktemp("media")
    output_path = media_dir / "sample.mp4"

    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=1:size=64x64:rate=10",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(output_path),
    ]
    subprocess.run(cmd, check=True)
    return output_path


def test_tracks_valid_mp4(sample_mp4: Path) -> None:
    with sample_mp4.open("rb") as f:
        response = client.post(
            "/tracks",
            files={"file": ("sample.mp4", f, "video/mp4")},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "track_count": 2,
        "tracks": [
            {"index": 0, "type": "video", "codec": "h264"},
            {"index": 1, "type": "audio", "codec": "aac"},
        ],
    }


def test_tracks_empty_file() -> None:
    response = client.post(
        "/tracks",
        files={"file": ("empty.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400


def test_tracks_invalid_media_file() -> None:
    response = client.post(
        "/tracks",
        files={"file": ("not_a_video.txt", b"definitely not valid media bytes", "text/plain")},
    )

    assert response.status_code == 400
