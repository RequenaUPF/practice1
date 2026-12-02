"""P2 - Codec Wars & the Monster API: the transcoding building blocks.

One `Codec` object per encoder knows its ffmpeg arguments and its container. Everything that
encodes in P2 is built on top of it (composition, no copy-paste):

    convert()          ex 2   any input -> VP8 / VP9 / H.265 / AV1 (or H.264)
    codec_wars()       ex 3   the 4 codecs at the same bitrate: time, size, VMAF/PSNR/SSIM
    encode_ladder()    ex 4   N renditions (resolution + bitrate) of one input
    package_hls()      ex 5   the ladder as HLS (master playlist + one media playlist each)

Same rules as services/video.py: no FastAPI here, ffmpeg only through ffmpeg_runner.
"""
import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from services.ffmpeg_runner import ffmpeg, ffmpeg_stdout, ffprobe
from services.video import TIMEOUT, input_args, probe, video_info


# ------------------------------------------------------------------ codecs
@dataclass(frozen=True)
class Codec:
    """An encoder and how we drive it.

    `speed` are the encoder's own speed/quality knobs. We use a "practical" setting for each
    one (not the slowest, not realtime) so that encoding time is comparable in Codec Wars.
    """
    name: str
    encoder: str
    container: str                      # file extension: webm or mp4
    speed: tuple = ()
    extra: tuple = ()                   # always added (pixel format, tags...)
    label: str = ""

    def args(self, bitrate=None, crf=None, maxrate=None, bufsize=None, gop=None):
        """Video encoder arguments. Give either `bitrate` ("2M", "1500k") or `crf`."""
        a = ["-c:v", self.encoder, *self.speed]
        if bitrate:
            a += ["-b:v", bitrate]
            if maxrate:
                a += ["-maxrate", maxrate, "-bufsize", bufsize or maxrate]
        elif crf is not None:
            # libvpx needs -b:v 0 for pure constant quality mode
            a += ["-crf", crf] + (["-b:v", 0] if self.encoder.startswith("libvpx") else [])
        if gop:
            # fixed GOP: segments of the ladder must start with a keyframe (ex 5)
            a += ["-g", gop, "-keyint_min", gop]
            if self.encoder == "libx264":
                a += ["-sc_threshold", 0]
            elif self.encoder == "libx265":
                a += ["-x265-params", "scenecut=0:open-gop=0"]
        return a + list(self.extra)

    def audio_args(self, bitrate=None):
        """Opus goes with WebM, AAC with MP4 (what browsers accept in each container)."""
        if self.container == "webm":
            return ["-c:a", "libopus", "-b:a", bitrate or "96k"]
        return ["-c:a", "aac", "-b:a", bitrate or "128k"]

    def mux_args(self):
        """MP4: index at the start, so browsers play it while downloading."""
        return ["-movflags", "+faststart"] if self.container == "mp4" else []


YUV420 = ("-pix_fmt", "yuv420p")
CODECS = {
    # VP8: libvpx "good" deadline, cpu-used 2 (0 = slowest)
    "vp8": Codec("vp8", "libvpx", "webm", ("-deadline", "good", "-cpu-used", 2),
                 YUV420, "VP8 (libvpx)"),
    # VP9: same knobs + row multithreading (without it libvpx-vp9 uses 1 core per tile)
    "vp9": Codec("vp9", "libvpx-vp9", "webm",
                 ("-deadline", "good", "-cpu-used", 2, "-row-mt", 1),
                 YUV420, "VP9 (libvpx-vp9)"),
    # H.265: x265 preset medium (its default). hvc1 tag: Safari/QuickTime refuse hev1 in MP4
    "h265": Codec("h265", "libx265", "mp4", ("-preset", "medium"),
                  YUV420 + ("-tag:v", "hvc1"), "H.265 (libx265)"),
    # AV1: SVT-AV1 preset 8. libaom-av1 at a similar speed is ~10x slower on 2 cores, and
    # SVT-AV1 is what production pipelines use for AV1 (Netflix, YouTube use their own forks)
    "av1": Codec("av1", "libsvtav1", "mp4", ("-preset", 8), YUV420, "AV1 (SVT-AV1)"),
    # H.264: not asked in ex 2, but it is the baseline of every comparison and the only codec
    # every browser plays in HLS, so the ladder (ex 4) uses it by default
    "h264": Codec("h264", "libx264", "mp4", ("-preset", "veryfast"), YUV420,
                  "H.264 (libx264)"),
}
CONVERT_CODECS = ("vp8", "vp9", "h265", "av1")


def output_name(stem, codec):
    return "%s_%s.%s" % (stem, codec.name, codec.container)


# ------------------------------------------------------------------ ex 2: converter
def convert(src, dst, codec_name, bitrate=None, crf=None, height=None, start=0.0,
            duration=None, audio=True, progress_file=None):
    """Ex 2: re-encode `src` with one of CODECS. Returns `dst`.

    `height`: optional downscale (keeps the aspect ratio, even width). Audio is re-encoded to
    the container's codec (Opus / AAC) if the input has audio and `audio` is True.
    `progress_file`: ffmpeg writes its progress there (`-progress`), read by app/jobs.py.
    """
    codec = CODECS[codec_name]
    if bitrate is None and crf is None:
        crf = DEFAULT_CRF[codec_name]
    vf = ["-vf", "scale=-2:%d" % height] if height else []
    a = codec.audio_args() if audio else ["-an"]
    ffmpeg(progress_args(progress_file) + input_args(src, start, duration) + [
        "-map", "0:v:0", "-map", "0:a:0?", *vf, *codec.args(bitrate, crf), *a,
        *codec.mux_args(), dst], timeout=TIMEOUT)
    return dst


def progress_args(path):
    """`-progress FILE`: ffmpeg rewrites key=value lines (out_time_us=...) every 0.5 s. The
    file is in the request folder, which the API also sees in volume mode (shared /data)."""
    return ["-progress", path, "-stats_period", "0.5"] if path else []


def read_progress(path):
    """Seconds of output encoded so far, from a `-progress` file (0 if not started)."""
    try:
        text = Path(path).read_text(errors="replace")
    except OSError:
        return 0.0
    values = re.findall(r"^out_time_us=(\d+)", text, re.M)
    return int(values[-1]) / 1e6 if values else 0.0


# CRF giving roughly the same visual quality as x264 crf 23 (each scale is different:
# libvpx 0-63, x265 0-51, SVT-AV1 0-63). Used when the client sends neither bitrate nor crf.
DEFAULT_CRF = {"vp8": 10, "vp9": 33, "h265": 28, "av1": 35, "h264": 23}


# ------------------------------------------------------------------ quality metrics
@lru_cache(maxsize=1)
def available_filters():
    """Names of the filters this ffmpeg has (libvmaf is NOT in Ubuntu's ffmpeg: see
    ffmpeg/Dockerfile). `ffmpeg -filters` prints the list on stdout."""
    return _filters_from_text(ffmpeg_stdout(["-filters"], timeout=30))


def _filters_from_text(text):
    return {m.group(1) for m in re.finditer(r"^\s*[TSC.]{3}\s+(\w+)\s", text, re.M)}


def has_vmaf():
    try:
        return "libvmaf" in available_filters()
    except RuntimeError:
        return False


def quality(reference, distorted, workdir, vmaf=None, subsample=1):
    """VMAF (if this ffmpeg has libvmaf), PSNR and SSIM of `distorted` against `reference`.

    The distorted video is scaled back to the reference size with bicubic (what VMAF's own
    docs recommend for ladders). libvmaf takes the DISTORTED video as first input and the
    reference as second. `subsample` = n_subsample of libvmaf (1 = every frame).
    Returns {"vmaf": mean or None, "psnr_y": dB, "ssim": 0-1}.
    """
    vmaf = has_vmaf() if vmaf is None else vmaf
    ref = video_info(probe(reference))["video"]
    log = Path(workdir) / ("vmaf_%d.json" % time.monotonic_ns()) if vmaf else None
    graph, n = _metrics_graph(ref["width"], ref["height"], log, subsample)
    outs = sum((["-map", "[o%d]" % i, "-f", "null", "-"] for i in range(n)), [])
    err = ffmpeg(["-i", distorted, "-i", reference, "-filter_complex", graph, *outs],
                 timeout=TIMEOUT)
    return {"vmaf": _read_vmaf(log), **_parse_psnr_ssim(err)}


def _metrics_graph(w, h, vmaf_log, subsample):
    """filter_complex: distorted [0] scaled to the reference size, then one comparison per
    metric (each one needs its own copy of both streams: split)."""
    metrics = ["psnr", "ssim"]
    if vmaf_log:
        metrics.append("libvmaf=log_fmt=json:log_path=%s:n_subsample=%d:n_threads=2"
                       % (vmaf_log, subsample))
    n = len(metrics)
    d = "".join("[d%d]" % i for i in range(n))
    r = "".join("[r%d]" % i for i in range(n))
    # setpts=N/FRAME_RATE/TB: pair frames by NUMBER, not by timestamp. The metric filters
    # sync their inputs by timestamp, and an MKV reference (1 ms time base: 0.033 s) never
    # matches an MP4 (exact 1/30 s): frames were paired with their neighbour and H.265/AV1
    # got ~31 dB at every bitrate (bug found in the first Codec Wars run, ex 3).
    pts = "setpts=N/FRAME_RATE/TB"
    graph = ["[0:v]scale=%d:%d:flags=bicubic,format=yuv420p,%s,split=%d%s" % (w, h, pts, n, d),
             "[1:v]format=yuv420p,%s,split=%d%s" % (pts, n, r)]
    graph += ["[d%d][r%d]%s[o%d]" % (i, i, m, i) for i, m in enumerate(metrics)]
    return ";".join(graph), n


def _parse_psnr_ssim(stderr):
    psnr = re.search(r"PSNR y:([\d.]+|inf)", stderr)
    ssim = re.search(r"SSIM .*?All:([\d.]+)", stderr)
    return {"psnr_y": round(float(psnr.group(1)), 2) if psnr else None,
            "ssim": round(float(ssim.group(1)), 4) if ssim else None}


def _read_vmaf(log):
    if not log or not log.exists():
        return None
    data = json.loads(log.read_text())
    log.unlink()
    return round(data["pooled_metrics"]["vmaf"]["mean"], 2)


def count_frames(path):
    """Real number of video frames (MKV has no nb_frames in its header, and duration x fps is
    only an estimate). Counts packets: no decoding needed."""
    data = ffprobe(["-select_streams", "v:0", "-count_packets",
                    "-show_entries", "stream=nb_read_packets", path], timeout=TIMEOUT)
    return int(data["streams"][0]["nb_read_packets"])


# ------------------------------------------------------------------ ex 3: codec wars
def codec_wars(src, workdir, bitrate="2M", codecs=CONVERT_CODECS, start=0.0,
               duration=20.0, vmaf=None, keep_files=False):
    """Ex 3: encode the same clip with each codec at the same target bitrate and measure
    encoding time (wall clock, same machine, same threads), file size, real bitrate and
    quality. The reference for the metrics is the source clip itself, cut exactly the same
    way (lossless FFV1, so the reference adds no extra loss)."""
    d = Path(workdir)
    ref = d / "reference.mkv"
    ffmpeg(input_args(src, start, duration) + ["-map", "0:v:0", "-c:v", "ffv1",
                                               "-pix_fmt", "yuv420p", ref], timeout=TIMEOUT)
    info = video_info(probe(ref))
    frames = count_frames(ref)
    rows = []
    for name in codecs:
        codec = CODECS[name]
        out = d / output_name("wars_" + bitrate, codec)
        t0 = time.perf_counter()
        convert(ref, out, name, bitrate=bitrate, audio=False)
        seconds = time.perf_counter() - t0
        size = out.stat().st_size
        dur = video_info(probe(out))["duration_s"] or info["duration_s"]
        row = {"codec": name, "encoder": codec.encoder, "label": codec.label,
               "target_bitrate": bitrate, "encode_s": round(seconds, 2),
               "fps": round(frames / seconds, 2),
               "bytes": size, "real_kbps": round(size * 8 / dur / 1000, 1)}
        row.update(quality(ref, out, d, vmaf))
        rows.append(row)
        if not keep_files:
            out.unlink()
    ref.unlink()
    return {"source": Path(src).name, "start_s": start, "duration_s": duration,
            "width": info["video"]["width"], "height": info["video"]["height"],
            "frames": frames, "vmaf_available": rows[0]["vmaf"] is not None
            if rows else False, "results": rows}


# ------------------------------------------------------------------ ex 4: encoding ladder
@dataclass(frozen=True)
class Rendition:
    height: int
    bitrate: str            # target video bitrate, e.g. "4500k"
    maxrate: str            # VBV peak: keeps each segment close to the target (streaming)
    audio: str = "128k"

    @property
    def name(self):
        return "%dp" % self.height

    def bandwidth(self):
        """Peak bits/s for the HLS BANDWIDTH attribute (video maxrate + audio)."""
        return _bps(self.maxrate) + _bps(self.audio)


def _bps(rate):
    rate = str(rate).lower()
    mult = {"k": 1000, "m": 1000000}.get(rate[-1], 1)
    return int(float(rate.rstrip("km")) * mult)


# Our ladder for Big Buck Bunny (1080p30 animation). Justified in docs/p2/ex4_ladder.md:
# animation with flat areas compresses well, so it needs less than the Apple HLS authoring
# spec's numbers for live action; the steps are ~1.6-2x in bitrate (each rung clearly
# better than the one below), and maxrate = 1.5x target (capped VBR, not CBR).
DEFAULT_LADDER = (
    Rendition(1080, "4500k", "6750k", "128k"),
    Rendition(720, "2500k", "3750k", "128k"),
    Rendition(480, "1200k", "1800k", "96k"),
    Rendition(360, "700k", "1050k", "64k"),
)


def encode_ladder(src, workdir, ladder=DEFAULT_LADDER, codec_name="h264", fps=30,
                  segment_s=4, start=0.0, duration=None, progress=None, progress_file=None):
    """Ex 4: one file per rendition, all with the same codec and the same fixed GOP
    (segment_s seconds) so they can later be cut into aligned HLS/DASH segments.

    Reuses `Codec.args` (ex 2) for the encoder and `convert`'s conventions; only the
    scaling, the VBV and the fixed GOP are specific to a ladder.
    `progress(i, n, rendition)` is called before each rendition (GUI, ex 6).
    """
    codec = CODECS[codec_name]
    d = Path(workdir)
    gop = fps * segment_s
    files = []
    for i, r in enumerate(ladder):
        if progress:
            progress(i, len(ladder), r)
        out = d / output_name("ladder_%s" % r.name, codec)
        ffmpeg(progress_args(progress_file) + input_args(src, start, duration) + [
            "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", "scale=-2:%d:flags=bicubic" % r.height, "-r", fps,
            *codec.args(r.bitrate, maxrate=r.maxrate, bufsize=_double(r.maxrate), gop=gop),
            *codec.audio_args(r.audio), "-ac", 2, *codec.mux_args(), out], timeout=TIMEOUT)
        v = video_info(probe(out))
        files.append({"rendition": r.name, "file": out.name, "path": str(out),
                      "width": v["video"]["width"], "height": v["video"]["height"],
                      "target_bitrate": r.bitrate, "maxrate": r.maxrate,
                      "real_kbps": round(v["total_bitrate_bps"] / 1000, 1)
                      if v["total_bitrate_bps"] else None,
                      "bytes": out.stat().st_size, "codec": codec.name})
    if progress:
        progress(len(ladder), len(ladder), None)
    return files


def _double(rate):
    return "%dk" % (2 * _bps(rate) // 1000)


def parse_ladder(text):
    """'1080:4500k,720:2500k' -> Renditions (maxrate 1.5x, audio by height). For the API."""
    rungs = []
    for part in text.split(","):
        m = re.fullmatch(r"\s*(\d{3,4})\s*:\s*(\d{2,5})k\s*", part)
        if not m:
            raise ValueError("bad rung %r, expected HEIGHT:BITRATEk like 720:2500k" % part)
        h, kbps = int(m.group(1)), int(m.group(2))
        if not 144 <= h <= 2160 or h % 2 or not 100 <= kbps <= 20000:
            raise ValueError("rung %r out of range (even height 144-2160, 100-20000k)" % part)
        audio = "128k" if h >= 720 else "96k" if h >= 480 else "64k"
        rungs.append(Rendition(h, "%dk" % kbps, "%dk" % (kbps * 3 // 2), audio))
    if not 1 <= len(rungs) <= 6:
        raise ValueError("1 to 6 rungs")
    return tuple(sorted(rungs, key=lambda r: -r.height))


# ------------------------------------------------------------------ ex 5: HLS packaging
def package_hls(ladder_files, outdir, segment_s=4):
    """Ex 5: cut every rendition of the ladder into HLS segments (fragmented MP4, which
    hls.js plays for H.264, H.265 and AV1; MPEG-TS would only take H.264) and write the
    master playlist that lists them.

    No re-encode: the renditions already have a keyframe every `segment_s` seconds, so
    `-c copy` cuts them exactly at the same instants (aligned segments = seamless switching).
    """
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    variants = []
    for f in ladder_files:
        name = f["rendition"]
        ffmpeg(["-i", f["path"], "-map", "0", "-c", "copy",
                "-f", "hls", "-hls_time", segment_s, "-hls_playlist_type", "vod",
                "-hls_segment_type", "fmp4",
                "-hls_fmp4_init_filename", "%s_init.mp4" % name,
                "-hls_segment_filename", str(out / ("%s_%%03d.m4s" % name)),
                out / ("%s.m3u8" % name)], timeout=TIMEOUT)
        variants.append(f)
    master = ["#EXTM3U", "#EXT-X-VERSION:7", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for f in variants:
        bandwidth = _bps(f["maxrate"]) + 128000
        avg = int((f["real_kbps"] or _bps(f["target_bitrate"]) / 1000) * 1000)
        master.append('#EXT-X-STREAM-INF:BANDWIDTH=%d,AVERAGE-BANDWIDTH=%d,RESOLUTION=%dx%d,'
                      'CODECS="%s",NAME="%s"'
                      % (bandwidth, avg, f["width"], f["height"],
                         HLS_CODECS[f["codec"]], f["rendition"]))
        master.append("%s.m3u8" % f["rendition"])
    (out / "master.m3u8").write_text("\n".join(master) + "\n")
    return out / "master.m3u8"


def package_dash(ladder_files, outdir, segment_s=4):
    """Ex 7 (issue #1): the same renditions as MPEG-DASH: one MPD with a video
    AdaptationSet (one Representation per rung) and, if the input has audio, an audio
    AdaptationSet. `-c copy` again: the fixed GOP of the ladder gives aligned segments.
    """
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    inputs, maps = [], []
    for i, f in enumerate(ladder_files):
        inputs += ["-i", f["path"]]
        maps += ["-map", "%d:v:0" % i]
    has_audio = bool(video_info(probe(ladder_files[0]["path"]))["audio"])
    sets = "id=0,streams=v"
    if has_audio:
        maps += ["-map", "0:a:0"]          # one audio track is enough: same in every rung
        sets += " id=1,streams=a"
    ffmpeg(inputs + maps + [
        "-c", "copy", "-f", "dash", "-seg_duration", segment_s,
        "-use_template", 1, "-use_timeline", 0, "-adaptation_sets", sets,
        "-init_seg_name", "init_$RepresentationID$.m4s",
        "-media_seg_name", "chunk_$RepresentationID$_$Number%03d$.m4s",
        out / "manifest.mpd"], timeout=TIMEOUT)
    return out / "manifest.mpd"


# RFC 6381 codec strings for the master playlist (players use them to pick what they can
# decode). H.264 High@4.0, HEVC Main, AV1 Main 8-bit; AAC-LC / Opus audio.
HLS_CODECS = {"h264": "avc1.640028,mp4a.40.2", "h265": "hvc1.1.6.L120.90,mp4a.40.2",
              "av1": "av01.0.08M.08,mp4a.40.2"}
