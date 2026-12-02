"""Tests of P2 (ex 2-6): converter, codec wars, ladder, HLS, jobs and GUI files.

A 2 s 320x240 synthetic clip keeps them fast (AV1 and VP9 are slow encoders). Results are
checked by probing the outputs, not only the status codes.
"""
import io
import json
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import jobs, videos
from app.main import app
from app.routes import transcode as routes
from services import transcode, video
from services.ffmpeg_runner import ffmpeg

client = TestClient(app)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    """2 s, 30 fps, 320x240 H.264 + stereo AAC."""
    d = tmp_path_factory.mktemp("p2videos")
    path = d / "clip.mp4"
    ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=48000",
            "-ac", 2, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", path])
    return path


@pytest.fixture
def lib(clip, monkeypatch):
    monkeypatch.setattr(videos, "VIDEOS_DIR", clip.parent)
    return clip.parent


def probe_bytes(data, tmp_path, name):
    p = tmp_path / name
    p.write_bytes(data)
    return video.video_info(video.probe(p))


# ---------------------------------------------------------------- ex 2: converter
@pytest.mark.parametrize("codec,expected,container", [
    ("vp8", "vp8", "webm"), ("vp9", "vp9", "webm"), ("h265", "hevc", "mp4"),
    ("av1", "av1", "mp4")])
def test_convert_gives_the_codec(lib, tmp_path, codec, expected, container):
    r = client.post("/video/convert", data={"source": "clip.mp4", "codec": codec,
                                            "bitrate": "300k"})
    assert r.status_code == 200, r.text
    assert r.headers["x-codec"] == expected
    assert r.headers["content-type"] == "video/" + container
    info = probe_bytes(r.content, tmp_path, "out." + container)
    assert info["video"]["codec"] == expected
    assert info["video"]["pix_fmt"] == "yuv420p"
    # audio follows the container: Opus in WebM, AAC in MP4
    assert info["audio"][0]["codec"] == ("opus" if container == "webm" else "aac")


def test_convert_crf_and_downscale(lib, tmp_path):
    r = client.post("/video/convert", data={"source": "clip.mp4", "codec": "vp9",
                                            "crf": 40, "height": 144})
    assert r.status_code == 200
    v = probe_bytes(r.content, tmp_path, "o.webm")["video"]
    assert (v["width"], v["height"]) == (192, 144)


def test_hevc_is_tagged_hvc1_for_safari(clip, tmp_path):
    out = transcode.convert(clip, tmp_path / "x.mp4", "h265", bitrate="200k", audio=False)
    tag = video.probe(out)["streams"][0]["codec_tag_string"]
    assert tag == "hvc1"


@pytest.mark.parametrize("data", [
    {"codec": "mpeg1"}, {"codec": "vp9", "bitrate": "fast"}, {"codec": "h264", "crf": 60},
    {"codec": "vp9", "height": 121}])
def test_convert_rejects_bad_params(lib, data):
    r = client.post("/video/convert", data={"source": "clip.mp4", **data})
    assert r.status_code == 422


def test_codec_args_bitrate_vs_crf():
    vp9 = transcode.CODECS["vp9"]
    assert vp9.args(crf=30)[-6:] == ["-crf", 30, "-b:v", 0, "-pix_fmt", "yuv420p"]
    a = transcode.CODECS["h264"].args("1M", maxrate="1500k", gop=60)
    assert a[a.index("-b:v") + 1] == "1M" and "-maxrate" in a and "-sc_threshold" in a


# ---------------------------------------------------------------- ex 3: codec wars
def test_codec_wars_endpoint(lib):
    r = client.post("/video/codec-wars", data={"source": "clip.mp4", "bitrate": "200k",
                                               "codecs": "vp8,h265", "duration": 1})
    assert r.status_code == 200, r.text
    d = r.json()
    assert [x["codec"] for x in d["results"]] == ["vp8", "h265"]
    for x in d["results"]:
        assert x["bytes"] > 0 and x["encode_s"] > 0
        assert 20 < x["psnr_y"] < 100 and 0.5 < x["ssim"] <= 1
    assert d["frames"] == 30


def test_codec_wars_unknown_codec(lib):
    r = client.post("/video/codec-wars", data={"source": "clip.mp4", "codecs": "vp8,divx"})
    assert r.status_code == 422


def test_quality_of_identical_videos_is_perfect(clip, tmp_path):
    q = transcode.quality(clip, clip, tmp_path, vmaf=False)
    assert q["ssim"] == 1.0 and q["psnr_y"] > 60       # ffmpeg prints inf (or very high)


def test_quality_pairs_frames_by_number_not_timestamp(clip, tmp_path):
    """Regression (ex 3, first Codec Wars run): an MP4 compared with an MKV reference got
    ~31 dB at any bitrate because frames were paired by (rounded) timestamps."""
    ref = tmp_path / "ref.mkv"
    ffmpeg(["-i", clip, "-map", "0:v", "-c:v", "ffv1", "-pix_fmt", "yuv420p", ref])
    good = transcode.convert(ref, tmp_path / "g.mp4", "h265", bitrate="3M", audio=False)
    bad = transcode.convert(ref, tmp_path / "b.mp4", "h265", bitrate="60k", audio=False)
    q_good = transcode.quality(ref, good, tmp_path, vmaf=False)
    q_bad = transcode.quality(ref, bad, tmp_path, vmaf=False)
    assert q_good["psnr_y"] > 40 and q_good["psnr_y"] > q_bad["psnr_y"] + 5
    assert transcode.count_frames(ref) == 60


def test_filter_list_parser():
    text = " ... libvmaf          VV->V      Calculate the VMAF\n T.C psnr  VV->V  x\n"
    assert transcode._filters_from_text(text) == {"libvmaf", "psnr"}


# ---------------------------------------------------------------- ex 4: ladder
def test_parse_ladder():
    rungs = transcode.parse_ladder("360:700k, 1080:4500k")
    assert [r.height for r in rungs] == [1080, 360]          # sorted high to low
    assert rungs[0].maxrate == "6750k" and rungs[1].audio == "64k"


@pytest.mark.parametrize("bad", ["", "720", "721:1000k", "720:5M", "100:300k",
                                 ",".join(["360:500k"] * 7)])
def test_parse_ladder_rejects(bad):
    with pytest.raises(ValueError):
        transcode.parse_ladder(bad)


def test_ladder_zip(lib):
    r = client.post("/video/ladder", data={"source": "clip.mp4", "ladder": "240:400k,144:150k",
                                           "segment_s": 1})
    assert r.status_code == 200, r.text
    z = zipfile.ZipFile(io.BytesIO(r.content))
    meta = json.loads(z.read("ladder.json"))
    assert [m["height"] for m in meta] == [240, 144]
    assert all("path" not in m for m in meta)                # no server paths leak
    assert set(z.namelist()) == {"ladder.json", "ladder_240p_h264.mp4", "ladder_144p_h264.mp4"}


def test_ladder_keyframes_are_aligned(clip, tmp_path):
    """Every rendition has a keyframe exactly every segment: aligned segments (ex 5)."""
    files = transcode.encode_ladder(clip, tmp_path, transcode.parse_ladder("240:300k,144:150k"),
                                    segment_s=1)
    for f in files:
        types = video.frame_types(f["path"])["sequence"]
        assert [i for i, t in enumerate(types) if t == "I"] == [0, 30]


def test_ladder_bad_text_is_422(lib):
    r = client.post("/video/ladder", data={"source": "clip.mp4", "ladder": "big:fast"})
    assert r.status_code == 422


# ---------------------------------------------------------------- ex 5: HLS
def test_hls_master_playlist_and_segments(lib):
    r = client.post("/video/hls", data={"source": "clip.mp4", "ladder": "240:300k,144:150k",
                                        "segment_s": 1})
    assert r.status_code == 200, r.text
    d = r.json()
    master = client.get(d["master"])
    assert master.status_code == 200
    text = master.text
    assert text.count("#EXT-X-STREAM-INF") == 2 and "RESOLUTION=320x240" in text
    assert 'CODECS="avc1.640028,mp4a.40.2"' in text
    media = client.get(d["master"].replace("master", "240p")).text
    assert media.count("#EXTINF") == 2 and "#EXT-X-MAP" in media      # fMP4, 2 segments
    seg = [ln for ln in media.splitlines() if ln.endswith(".m4s")][0]
    assert client.get(d["master"].replace("master.m3u8", seg)).status_code == 200


def test_old_streams_are_deleted(tmp_path, monkeypatch):
    monkeypatch.setattr(routes, "STREAMS_DIR", tmp_path)
    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    assert routes.cleanup_streams(now=time.time() + routes.STREAM_TTL + 5) == 2
    assert routes.cleanup_streams() == 0


# ---------------------------------------------------------------- ex 6: jobs + GUI
def wait(job_id, timeout=120):
    for _ in range(int(timeout / 0.2)):
        j = client.get("/jobs/" + job_id).json()
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.2)
    raise AssertionError("job did not finish")


def test_job_convert_progress_and_file(lib, tmp_path):
    r = client.post("/jobs/convert", data={"source": "clip.mp4", "codec": "vp8"})
    assert r.status_code == 202
    j = wait(r.json()["id"])
    assert j["status"] == "done" and j["percent"] == 100
    f = client.get(j["result"]["url"])
    assert f.status_code == 200 and f.headers["content-type"] == "video/webm"
    assert probe_bytes(f.content, tmp_path, "j.webm")["video"]["codec"] == "vp8"


def test_job_hls(lib):
    r = client.post("/jobs/hls", data={"source": "clip.mp4", "ladder": "240:300k,144:150k",
                                       "segment_s": 1})
    j = wait(r.json()["id"])
    assert j["status"] == "done" and j["stages"] == 2
    assert client.get(j["result"]["master"]).status_code == 200


def test_job_error_is_reported(lib, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("/data/work/secret/path\nffmpeg: Invalid argument")
    monkeypatch.setattr(transcode, "convert", boom)
    j = wait(client.post("/jobs/convert", data={"source": "clip.mp4",
                                                "codec": "vp8"}).json()["id"])
    assert j["status"] == "error" and j["error"] == "ffmpeg: Invalid argument"


@pytest.mark.parametrize("path", ["/jobs/0123456789ab", "/jobs/../etc", "/jobs/x/file",
                                  "/jobs/0123456789ab/file"])
def test_unknown_job_is_404(path):
    assert client.get(path).status_code == 404


def test_progress_reader(tmp_path):
    p = tmp_path / "progress.txt"
    assert transcode.read_progress(p) == 0
    p.write_text("frame=10\nout_time_us=500000\nprogress=continue\nout_time_us=1500000\n")
    assert transcode.read_progress(p) == 1.5
    job = jobs.Job("convert", tmp_path, seconds=3.0, stages=2)
    job.status = "running"
    assert job.percent() == 25.0                    # stage 0 of 2, half of it done


def test_finished_jobs_are_cleaned(tmp_path):
    d = tmp_path / "w"
    d.mkdir()
    job = jobs.Job("convert", d, 1.0)
    job.status, job.finished = "done", time.time() - jobs.JOB_TTL - 1
    jobs.JOBS[job.id] = job
    assert jobs.cleanup() >= 1 and not d.exists() and jobs.get(job.id) is None


def test_gui_is_served():
    r = client.get("/", follow_redirects=True)
    assert r.status_code == 200 and "Monster" in r.text
    assert "mountPlayer" in client.get("/ui/player.js").text
    assert client.get("/ui/player.html").status_code == 200


# ---------------------------------------------------------------- ex 7 (issue #1): DASH
MPD_NS = "{urn:mpeg:dash:schema:mpd:2011}"


def make_dash(ladder, segment_s=1, source="clip.mp4"):
    import xml.etree.ElementTree as ET
    r = client.post("/video/dash", data={"source": source, "ladder": ladder,
                                         "segment_s": segment_s})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["mpd"].endswith("/manifest.mpd") and "player" not in d
    mpd = client.get(d["mpd"])
    assert mpd.status_code == 200
    root = ET.fromstring(mpd.text)
    sets = {s.get("contentType"): s for s in root.iter(MPD_NS + "AdaptationSet")}
    return d, root, sets


def segment_files(d, rep):
    """Init + media segment URLs of one Representation (SegmentTemplate, $Number%03d$)."""
    t = rep.find(MPD_NS + "SegmentTemplate")
    base = d["mpd"].rsplit("/", 1)[0] + "/"
    rid = rep.get("id")
    init = base + t.get("initialization").replace("$RepresentationID$", rid)
    media, n, out = t.get("media").replace("$RepresentationID$", rid), int(t.get("startNumber")), []
    while True:
        url = base + media.replace("$Number%03d$", "%03d" % n)
        if client.get(url).status_code != 200:
            return init, out
        out.append(url)
        n += 1


def test_dash_mpd_has_one_representation_per_rung(lib):
    d, root, sets = make_dash("240:300k,144:150k")
    assert set(sets) == {"video", "audio"}
    video_reps = sets["video"].findall(MPD_NS + "Representation")
    assert sorted((int(x.get("width")), int(x.get("height"))) for x in video_reps) == \
        [(192, 144), (320, 240)]
    assert all(int(x.get("bandwidth")) > 0 for x in video_reps)
    # PR #2 review: the audio set must really hold ONE audio representation (AAC)
    audio_reps = sets["audio"].findall(MPD_NS + "Representation")
    assert len(audio_reps) == 1 and audio_reps[0].get("codecs").startswith("mp4a")


def test_dash_segments_are_aligned_across_rungs(lib, tmp_path):
    """PR #2 review: alignment proven on the files, not only read from the MPD: every
    representation has the same number of segments and each segment starts with an I frame."""
    d, root, sets = make_dash("240:300k,144:150k")
    counts = []
    for rep in sets["video"].findall(MPD_NS + "Representation"):
        init, media = segment_files(d, rep)
        assert client.get(init).status_code == 200            # each init is served
        counts.append(len(media))
        for k, url in enumerate(media):
            p = tmp_path / ("r%s_%d.mp4" % (rep.get("id"), k))
            p.write_bytes(client.get(init).content + client.get(url).content)
            assert video.frame_types(p)["sequence"][0] == "I"
    assert counts[0] == counts[1] == 2                          # 2 s clip, 1 s segments


def test_dash_single_rung_without_audio(lib, tmp_path):
    """PR #2 review: one rung + an input with no audio -> one AdaptationSet only."""
    silent = lib / "silent.mp4"
    ffmpeg(["-i", lib / "clip.mp4", "-an", "-c:v", "copy", silent])
    d, root, sets = make_dash("240:300k", source="silent.mp4")
    assert set(sets) == {"video"}
    assert len(sets["video"].findall(MPD_NS + "Representation")) == 1


@pytest.mark.parametrize("data", [{"ladder": "720p"}, {"segment_s": 0}, {"segment_s": 11}])
def test_dash_bad_params_are_422(lib, data):
    r = client.post("/video/dash", data={"source": "clip.mp4", **data})
    assert r.status_code == 422


def test_dash_ffmpeg_error_hides_server_paths(lib, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("/data/work/abc/manifest.mpd: Invalid argument")
    monkeypatch.setitem(routes.PACKAGERS, "dash", boom)
    r = client.post("/video/dash", data={"source": "clip.mp4", "ladder": "144:150k"})
    assert r.status_code == 422 and "/data" not in r.text
