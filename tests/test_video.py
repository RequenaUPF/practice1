"""Tests of the S2 /video endpoints (ex 2 to 9) with a small synthetic video made with ffmpeg
(testsrc2 + a sine, 4 s, 320x240, H.264 with B frames, stereo AAC), so they run in seconds and
need no Big Buck Bunny. Inside docker compose they go through the FFmpeg container.
"""
import io
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import videos
from app.main import app
from services import video
from services.ffmpeg_runner import ffmpeg

client = TestClient(app)


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    """4 s, 25 fps, 320x240 H.264 (GOP 25, 2 B frames) + stereo AAC 48 kHz."""
    d = tmp_path_factory.mktemp("videos")
    path = d / "sample.mp4"
    ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=4",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=4:sample_rate=48000",
            "-ac", 2, "-c:v", "libx264", "-preset", "veryfast", "-g", 25, "-bf", 2,
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", path])
    return path


@pytest.fixture
def library(sample, monkeypatch):
    """The server's video folder, with the sample under two names (one is the BBB default)."""
    d = sample.parent
    bbb = d / "bbb_sunflower_1080p_30fps_normal.mp4"
    if not bbb.exists():
        bbb.write_bytes(sample.read_bytes())
    monkeypatch.setattr(videos, "VIDEOS_DIR", d)
    return d


def up(path):
    return {"file": ("v.mp4", Path(path).read_bytes(), "video/mp4")}


def probe_bytes(data, tmp_path, name="out.mp4"):
    p = tmp_path / name
    p.write_bytes(data)
    return video.probe(p)


# ---------------------------------------------------------------- infra
def test_library_lists_server_videos(library):
    assert "sample.mp4" in client.get("/video/library").json()["videos"]


def test_worker_only_runs_ffmpeg_and_ffprobe(tmp_path):
    """The job file's first line selects the program; anything else is refused (exit 127),
    so a job file can never run an arbitrary command in the FFmpeg container."""
    script = Path(__file__).resolve().parents[1] / "ffmpeg" / "worker.sh"
    if not script.exists():                 # the API image does not contain ffmpeg/
        pytest.skip("worker.sh not available in this image")
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    (jobs / "a.job").write_text("rm\n-rf\n/\n")
    (jobs / "b.job").write_text("ffprobe\n-version\n")
    proc = subprocess.Popen(["bash", str(script)], env={"JOBS_DIR": str(jobs),
                                                        "PATH": "/usr/bin:/bin:/usr/local/bin"},
                            stdout=subprocess.DEVNULL)
    try:
        import time
        for _ in range(100):
            if (jobs / "a.rc").exists() and (jobs / "b.rc").exists():
                break
            time.sleep(0.05)
    finally:
        proc.kill()
    assert (jobs / "a.rc").read_text().strip() == "127"
    assert (jobs / "b.rc").read_text().strip() == "0"
    assert "ffprobe version" in (jobs / "b.out").read_text()


# ---------------------------------------------------------------- ex 2 resolution
def test_resolution_keeps_aspect(sample, tmp_path):
    r = client.post("/video/resolution", files=up(sample), data={"width": 160})
    assert r.status_code == 200, r.text
    assert r.headers["x-resolution"] == "160x120"
    info = video.video_info(probe_bytes(r.content, tmp_path))
    assert (info["video"]["width"], info["video"]["height"]) == (160, 120)
    assert info["video"]["codec"] == "h264"
    assert info["audio"][0]["codec"] == "aac"
    assert abs(info["duration_s"] - 4) < 0.2


def test_resolution_trim(library, tmp_path):
    r = client.post("/video/resolution", data={"source": "sample.mp4", "width": 64,
                                               "height": 64, "start": 1, "duration": 2})
    info = video.video_info(probe_bytes(r.content, tmp_path))
    assert (info["video"]["width"], info["video"]["height"]) == (64, 64)
    assert abs(info["duration_s"] - 2) < 0.2


@pytest.mark.parametrize("data", [{"width": 161}, {"width": 160, "height": 121},
                                  {"width": 160, "height": 0}, {"width": 99999}])
def test_resolution_rejects_bad_sizes(library, data):
    r = client.post("/video/resolution", data={"source": "sample.mp4", **data})
    assert r.status_code == 422
