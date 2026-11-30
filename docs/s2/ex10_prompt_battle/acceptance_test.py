"""Ex 10: the SAME acceptance tests for both AIs' `app/routes/tracks.py`.

Written before reading either answer, from the prompt only (docs/s2/ex10_prompt_battle/
prompt.md). Run from a copy of the repo where the AI's file was pasted as app/routes/tracks.py:

    python3 -m pytest -q --no-cov acceptance_test.py

It also runs in FFMPEG_MODE=volume (through ffmpeg/worker.sh), like the real API.
"""
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routes.tracks import router
from services import video
from services.ffmpeg_runner import ffmpeg

app = FastAPI()
app.include_router(router)
client = TestClient(app)


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("acc")
    two = d / "two.mp4"
    ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=160x120:rate=25:duration=2",
            "-f", "lavfi", "-i", "sine=duration=2:sample_rate=48000", "-ac", 2,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", two])
    four = video.bbb_container(two, d, duration=1)["final"]     # the ex 5 MP4: 4 tracks
    wav = d / "a.wav"
    ffmpeg(["-f", "lavfi", "-i", "sine=duration=1", wav])
    return {"two": two, "four": four, "wav": wav}


def post(data, name="x.mp4"):
    return client.post("/tracks", files={"file": (name, data, "application/octet-stream")})


def test_two_tracks(media):
    r = post(media["two"].read_bytes())
    assert r.status_code == 200, r.text
    assert r.json() == {"track_count": 2, "tracks": [
        {"index": 0, "type": "video", "codec": "h264"},
        {"index": 1, "type": "audio", "codec": "aac"}]}


def test_the_4_track_mp4_of_ex5(media):
    r = post(media["four"].read_bytes())
    assert r.status_code == 200, r.text
    assert r.json()["track_count"] == 4
    assert [(t["type"], t["codec"]) for t in r.json()["tracks"]] == [
        ("video", "h264"), ("audio", "aac"), ("audio", "mp3"), ("audio", "ac3")]


def test_audio_only(media):
    r = post(media["wav"].read_bytes(), "a.wav")
    assert r.status_code == 200 and r.json()["track_count"] == 1


def test_empty_is_400():
    assert post(b"").status_code == 400


def test_garbage_is_400():
    assert post(b"not a video at all\n" * 100).status_code == 400


def test_client_file_name_is_not_used(media):
    r = post(media["two"].read_bytes(), "../../evil -i x.mp4")
    assert r.status_code == 200


def test_missing_file_field_is_422():
    assert client.post("/tracks").status_code == 422
