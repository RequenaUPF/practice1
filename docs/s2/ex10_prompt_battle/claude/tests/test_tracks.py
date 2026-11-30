import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routes.tracks import router

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)


@pytest.fixture(scope="module")
def client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def _make_fixture(args: list[str]) -> None:
    # Test-only fixture generation. If services.ffmpeg_runner has an ffmpeg()
    # helper, call it here instead of using subprocess.
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, timeout=60)


@pytest.fixture(scope="module")
def four_track_mp4(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("media")
    srt = d / "subs.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:00,900\nhello\n", encoding="utf-8")
    out = d / "sample.mp4"
    _make_fixture([
        "-f", "lavfi", "-i", "testsrc=size=64x64:rate=10:duration=1",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
        "-f", "lavfi", "-i", "sine=frequency=880:duration=1",
        "-i", str(srt),
        "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:s",
        "-c:v", "mpeg4", "-c:a", "aac", "-c:s", "mov_text",
        str(out),
    ])
    return out


@pytest.fixture(scope="module")
def wav_file(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("media") / "tone.wav"
    _make_fixture([
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
        "-c:a", "pcm_s16le", str(out),
    ])
    return out


def _post(client: TestClient, name: str, data: bytes, ctype: str = "application/octet-stream"):
    return client.post("/tracks", files={"file": (name, data, ctype)})


def test_mp4_with_four_tracks(client, four_track_mp4):
    r = _post(client, "sample.mp4", four_track_mp4.read_bytes(), "video/mp4")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["track_count"] == 4
    assert body["tracks"] == [
        {"index": 0, "type": "video", "codec": "mpeg4"},
        {"index": 1, "type": "audio", "codec": "aac"},
        {"index": 2, "type": "audio", "codec": "aac"},
        {"index": 3, "type": "subtitle", "codec": "mov_text"},
    ]


def test_audio_only_file(client, wav_file):
    r = _post(client, "tone.wav", wav_file.read_bytes(), "audio/wav")
    assert r.status_code == 200, r.text
    assert r.json() == {
        "track_count": 1,
        "tracks": [{"index": 0, "type": "audio", "codec": "pcm_s16le"}],
    }


def test_client_filename_is_ignored(client, wav_file):
    r = _post(client, "../../../etc/evil -i.wav", wav_file.read_bytes())
    assert r.status_code == 200, r.text
    assert r.json()["track_count"] == 1


def test_empty_file(client):
    r = _post(client, "empty.mp4", b"", "video/mp4")
    assert r.status_code == 400


def test_text_file(client):
    r = _post(client, "notes.txt", b"this is definitely not a video\n" * 50, "text/plain")
    assert r.status_code == 400


def test_json_disguised_as_mp4(client):
    r = _post(client, "fake.mp4", b'{"hello": "world"}', "video/mp4")
    assert r.status_code == 400


def test_playlist_referencing_outside_file_is_rejected(client):
    playlist = (
        b"#EXTM3U\n#EXT-X-TARGETDURATION:1\n"
        b"#EXTINF:1,\n/etc/passwd\n#EXT-X-ENDLIST\n"
    )
    r = _post(client, "evil.m3u8", playlist, "application/vnd.apple.mpegurl")
    assert r.status_code == 400
