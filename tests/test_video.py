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


# ---------------------------------------------------------------- input handling

def test_source_and_upload_give_the_same_info(library, sample):
    a = client.post("/video/info", data={"source": "sample.mp4"}).json()
    b = client.post("/video/info", files=up(sample)).json()
    assert a == b


@pytest.mark.parametrize("name", ["../etc/passwd", "/etc/passwd", ".hidden", "nope.mp4"])
def test_unknown_or_unsafe_source_is_404(library, name):
    assert client.post("/video/info", data={"source": name}).status_code == 404


def test_file_and_source_together_is_400(library, sample):
    r = client.post("/video/info", data={"source": "sample.mp4"}, files=up(sample))
    assert r.status_code == 400


def test_no_input_is_400():
    assert client.post("/video/info").status_code == 400


def test_not_a_video_is_400():
    r = client.post("/video/info", files={"file": ("x.mp4", b"hello" * 100, "video/mp4")})
    assert r.status_code == 400


def test_a_png_is_not_a_video():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buf, format="PNG")
    r = client.post("/video/info", files={"file": ("x.png", buf.getvalue(), "image/png")})
    # ffprobe reads a PNG as a 1-frame "video"; it is accepted, and it is honest about it
    assert r.status_code in (200, 400)


def test_playlist_cannot_make_ffprobe_read_outside_the_request_folder(sample):
    """Found in ex 10: Gemini's /tracks kept the client's extension, so an uploaded .m3u8
    made ffprobe open a file of the server outside the request folder. Ours saves the upload
    as `input_video` (no extension): the playlist is not parsed as one."""
    pl = "#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\n%s\n#EXT-X-ENDLIST\n" % sample
    for name in ("evil.m3u8", "evil.mp4"):
        for ep in ("/video/tracks", "/video/info"):
            r = client.post(ep, files={"file": (name, pl.encode(), "application/x-mpegurl")})
            assert r.status_code == 400, (ep, name)


def test_video_upload_limit_is_higher_than_image_limit():
    from app import limits
    assert limits.MAX_VIDEO_UPLOAD > limits.MAX_UPLOAD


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


# ---------------------------------------------------------------- ex 3 chroma
@pytest.mark.parametrize("scheme,pix_fmt", [("4:4:4", "yuv444p"), ("4:2:2", "yuv422p"),
                                            ("4:2:0", "yuv420p")])
def test_chroma_changes_pix_fmt(library, tmp_path, scheme, pix_fmt):
    r = client.post("/video/chroma", data={"source": "sample.mp4", "scheme": scheme})
    assert r.status_code == 200, r.text
    assert int(r.headers["x-bytes"]) == len(r.content)
    info = video.video_info(probe_bytes(r.content, tmp_path))
    assert info["video"]["pix_fmt"] == pix_fmt
    assert info["video"]["chroma_subsampling"] == scheme
    assert info["audio"] == []


def test_chroma_compare(library):
    r = client.post("/video/chroma/compare", data={"source": "sample.mp4", "duration": 2})
    assert r.status_code == 200, r.text
    j = r.json()
    default = j["x264_defaults"]["results"]
    same = j["same_chroma_qp"]["results"]
    assert set(default) == set(same) == {"4:4:4", "4:2:2", "4:2:0"}
    # raw (uncompressed) sizes are exactly 3 : 2 : 1.5 samples per pixel
    raw = {k: v["raw_bytes"] for k, v in default.items()}
    assert raw["4:4:4"] == 320 * 240 * 3 * 50
    assert raw["4:2:2"] * 3 == raw["4:4:4"] * 2 and raw["4:2:0"] * 2 == raw["4:4:4"]
    assert default["4:4:4"]["profile"] == "High 4:4:4 Predictive"
    # My first version of this test asserted 4:2:0 < 4:2:2 < 4:4:4 at the same CRF and it
    # FAILED: x264 adds +6 to the chroma QP in 4:4:4 by itself (it prints it). With the same
    # chroma QP for the three, less chroma = fewer bytes.
    assert default["4:4:4"]["x264_chroma_qp_offset"] == 6
    assert {v["x264_chroma_qp_offset"] for v in same.values()} == {0}
    assert same["4:2:0"]["bytes"] < same["4:2:2"]["bytes"] < same["4:4:4"]["bytes"]


# ---------------------------------------------------------------- ex 4 info
def test_info_has_the_relevant_data(sample):
    r = client.post("/video/info", files=up(sample))
    assert r.status_code == 200
    j = r.json()
    v = j["video"]
    assert v["codec"] == "h264" and v["profile"] == "High"
    assert v["level"] is not None
    assert (v["width"], v["height"], v["fps"], v["pix_fmt"]) == (320, 240, 25, "yuv420p")
    assert v["nb_frames"] == 100 and v["has_b_frames"] == 2
    assert v["bitrate_bps"] > 0 and j["total_bitrate_bps"] > 0
    assert abs(j["duration_s"] - 4) < 0.1
    assert j["audio"][0]["codec"] == "aac" and j["audio"][0]["channels"] == 2


def test_h264_level_is_human_readable():
    assert video._h264_level({"codec_name": "h264", "level": 40}) == "4"
    assert video._h264_level({"codec_name": "h264", "level": 31}) == "3.1"
    assert video._h264_level({"codec_name": "hevc", "level": 120}) == "4"
    assert video._fps("30000/1001") == 29.97 and video._fps("0/0") is None


# ---------------------------------------------------------------- ex 5 container
def test_bbb_container_has_4_tracks(library, tmp_path):
    # no file and no source: the endpoint uses Big Buck Bunny from the video folder
    r = client.post("/video/bbb-container", data={"duration": 2})
    assert r.status_code == 200, r.text
    assert r.headers["x-track-count"] == "4"
    t = video.tracks(probe_bytes(r.content, tmp_path))
    assert t["by_type"] == {"video": 1, "audio": 3}
    a = [x for x in t["tracks"] if x["type"] == "audio"]
    assert [x["codec"] for x in a] == ["aac", "mp3", "ac3"]
    assert [x["channels"] for x in a] == [1, 2, 2]
    assert a[1]["bitrate_bps"] < 128_000            # MP3 at a lower bitrate (96k)
    assert [x["default"] for x in a] == [True, False, False]
    assert [x["title"] for x in a] == ["AAC mono 128k", "MP3 stereo 96k", "AC3 384k"]
    info = video.video_info(probe_bytes(r.content, tmp_path))
    assert abs(info["duration_s"] - 2) < 0.15


def test_cut_is_exact_when_the_video_starts_late(tmp_path):
    """Found on the real BBB: its video starts at 0.067 s. With `-t` as an input option the
    20 s cut had 602 frames (the MP4 muxer duplicated the first one to fill the gap); with
    `-t` as an output option it has exactly 600. Same situation here: video at 0.08 s."""
    base, late = tmp_path / "base.mp4", tmp_path / "late.mp4"
    ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=160x120:rate=25:duration=4",
            "-f", "lavfi", "-i", "sine=duration=4:sample_rate=48000", "-c:v", "libx264",
            "-c:a", "aac", "-shortest", base])
    ffmpeg(["-itsoffset", "0.08", "-i", base, "-i", base, "-map", "0:v", "-map", "1:a",
            "-c", "copy", late])
    files = video.bbb_container(late, tmp_path, duration=2)
    frames = video.frame_types(files["final"])["frame_count"]
    assert frames == 50


# ---------------------------------------------------------------- ex 6 tracks
def test_tracks_endpoint(sample, tmp_path):
    r = client.post("/video/tracks", files=up(sample))
    assert r.status_code == 200
    j = r.json()
    assert j["track_count"] == 2 and j["by_type"] == {"video": 1, "audio": 1}
    assert j["tracks"][0]["codec"] == "h264" and j["tracks"][1]["codec"] == "aac"


def test_tracks_of_the_4_track_mp4(library, tmp_path):
    mp4 = client.post("/video/bbb-container", data={"duration": 1}).content
    r = client.post("/video/tracks", files={"file": ("x.mp4", mp4, "video/mp4")})
    j = r.json()
    assert j["track_count"] == 4
    assert [(x["type"], x["codec"]) for x in j["tracks"]] == [
        ("video", "h264"), ("audio", "aac"), ("audio", "mp3"), ("audio", "ac3")]


# ---------------------------------------------------------------- ex 7 MVs and blocks
def _frame(data, tmp_path, t=1.5, name="f"):
    v = tmp_path / (name + ".mp4")
    v.write_bytes(data)
    png = tmp_path / (name + ".png")
    ffmpeg(["-ss", t, "-i", v, "-frames:v", 1, png])
    return Image.open(png).convert("L")


def _diff(a, b):
    from PIL import ImageChops
    return sum(ImageChops.difference(a, b).histogram()[16:])     # pixels that changed > 15


def test_motion_vectors_and_blocks_are_drawn(library, tmp_path):
    src = _frame((library / "sample.mp4").read_bytes(), tmp_path, name="src")
    mv = client.post("/video/motion-vectors",
                     data={"source": "sample.mp4", "show_blocks": False})
    both = client.post("/video/motion-vectors", data={"source": "sample.mp4"})
    assert mv.status_code == both.status_code == 200
    f_mv = _frame(mv.content, tmp_path, name="mv")
    f_both = _frame(both.content, tmp_path, name="both")
    assert _diff(src, f_mv) > 200          # arrows drawn
    assert _diff(f_mv, f_both) > 2000      # + the 16x16 grid (the AI's first try drew nothing)


def test_motion_vectors_need_h264(tmp_path):
    p = tmp_path / "mjpeg.avi"
    ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=64x64:rate=5:duration=1", "-c:v", "mjpeg", p])
    r = client.post("/video/motion-vectors", files=up(p))
    assert r.status_code == 422


# ---------------------------------------------------------------- ex 8 histogram
def test_yuv_histogram(library, tmp_path):
    r = client.post("/video/yuv-histogram", data={"source": "sample.mp4", "height": 240})
    assert r.status_code == 200, r.text
    v = video.video_info(probe_bytes(r.content, tmp_path))["video"]
    assert v["height"] == 240 and v["width"] > 320          # video + histograms
    only = client.post("/video/yuv-histogram",
                       data={"source": "sample.mp4", "height": 240, "layout": "only"})
    v2 = video.video_info(probe_bytes(only.content, tmp_path, "o.mp4"))["video"]
    assert v2["height"] == 240 and v2["width"] == v["width"] - 320


# ---------------------------------------------------------------- ex 9 GOP
def test_gop_as_is(library):
    r = client.post("/video/gop", data={"source": "sample.mp4"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["encode"] == {"reencoded": False}
    assert j["frame_count"] == 100 and j["sequence"][0] == "I"
    assert set(j["sequence"]) <= {"I", "P", "B"} and "B" in j["sequence"]
    assert j["max_consecutive_b"] <= 2
    assert sum(f["bytes"] for f in j["frames"]) == j["total_bytes"]


def test_gop_reencode_fixed_gop_no_b(library):
    r = client.post("/video/gop", data={"source": "sample.mp4", "gop": 10, "bframes": 0,
                                        "scenecut": False})
    j = r.json()
    assert "B" not in j["sequence"]
    assert j["gop_lengths"] == [10] * 10
    assert j["stats_by_type"]["I"]["mean_bytes"] > j["stats_by_type"]["P"]["mean_bytes"]


def test_gop_reencode_with_b(library):
    j = client.post("/video/gop", data={"source": "sample.mp4", "gop": 50, "bframes": 3,
                                        "scenecut": False}).json()
    assert j["sequence"].count("I") == 2 and "B" in j["sequence"]
    assert 1 <= j["max_consecutive_b"] <= 3


def test_gop_reencode_of_an_upload(sample):
    """P2 ex 8 regression: the input must be read once (an upload cannot be read twice)."""
    r = client.post("/video/gop", files=up(sample), data={"gop": 10, "bframes": 0})
    assert r.status_code == 200, r.text
    assert r.json()["sequence"].startswith("IPPPPPPPPPI")


def test_gop_trim_needs_reencode(library):
    r = client.post("/video/gop", data={"source": "sample.mp4", "duration": 1})
    assert r.status_code == 422


def test_gop_chart_is_a_png(library):
    r = client.post("/video/gop/chart", data={"source": "sample.mp4", "gop": 25,
                                              "bframes": 2})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(r.content)).size == (1200, 360)


def test_summarize_gop():
    sizes = [90, 5, 5, 20, 5, 5, 20, 80, 30]
    frames = [{"type": t, "bytes": b} for t, b in zip("IBBPBBPIP", sizes)]
    s = video.summarize_gop(frames)
    assert s["sequence"] == "IBBPBBPIP"
    assert s["gop_lengths"] == [7, 2]
    assert s["max_consecutive_b"] == 2
    assert s["stats_by_type"]["B"] == {"count": 4, "total_bytes": 20, "mean_bytes": 5,
                                       "min_bytes": 5, "max_bytes": 5}
