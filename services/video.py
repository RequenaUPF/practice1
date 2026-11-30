"""S2 - MPEG-4 lab: everything the /video endpoints do with ffmpeg and ffprobe.

No FastAPI in here (same rule as the rest of services/): functions take paths and numbers,
build the ffmpeg/ffprobe arguments, run them through services/ffmpeg_runner.py (locally or
in the FFmpeg container) and return paths or plain dicts. That way they can be tested and
reused by scripts/ (scripts/gop_experiment.py) without a server.
"""
import re
from fractions import Fraction
from pathlib import Path

from services.ffmpeg_runner import ffmpeg, ffprobe

# A video job can be long (1080p re-encode); the FFmpeg container uses the same limit
# (JOB_TIMEOUT in compose.yaml).
TIMEOUT = 600

# H.264 settings used for every re-encode. veryfast: the lab server has 2 cores; crf 23 is
# x264's default quality.
X264 = ["-c:v", "libx264", "-preset", "veryfast"]

CHROMA_PIX_FMTS = {"4:4:4": "yuv444p", "4:2:2": "yuv422p", "4:2:0": "yuv420p"}
# chroma samples per pixel, relative to luma (Y=1): 4:4:4 -> 3, 4:2:2 -> 2, 4:2:0 -> 1.5
SAMPLES_PER_PIXEL = {"4:4:4": 3.0, "4:2:2": 2.0, "4:2:0": 1.5}


def trim_args(start=0.0, duration=None):
    """Input options to read only [start, start + duration). `-ss` before `-i` seeks fast and,
    because we re-encode, the cut is still frame-accurate."""
    args = []
    if start:
        args += ["-ss", "%.3f" % start]
    if duration:
        args += ["-t", "%.3f" % duration]
    return args


# ------------------------------------------------------------------ ffprobe: info and tracks
def probe(src):
    """Streams + container info of a video, as ffprobe JSON."""
    return ffprobe(["-show_format", "-show_streams", src], timeout=60)


def _fps(rate):
    """ffprobe gives frame rates as fractions ("30000/1001"). None if unknown ("0/0")."""
    try:
        f = Fraction(rate)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return round(float(f), 3) if f else None


def _num(x, cast=float):
    try:
        return cast(x)
    except (TypeError, ValueError):
        return None


def _h264_level(stream):
    """ffprobe reports H.264 level 4.0 as 40 and 3.1 as 31."""
    level = stream.get("level")
    if level is None or level < 0:
        return None
    if stream.get("codec_name") in ("h264", "hevc"):
        div = 30 if stream["codec_name"] == "hevc" else 10   # HEVC: level 4.0 -> 120
        return "%g" % (level / div)
    return str(level)


def video_info(data):
    """Ex 4: the relevant data of a video from ffprobe's JSON (`probe`)."""
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    if v is None:
        raise ValueError("no video stream")
    duration = _num(v.get("duration")) or _num(fmt.get("duration"))
    nb_frames = _num(v.get("nb_frames"), int)
    return {
        "container": fmt.get("format_name"),
        "size_bytes": _num(fmt.get("size"), int),
        "duration_s": round(duration, 3) if duration else None,
        "total_bitrate_bps": _num(fmt.get("bit_rate"), int),
        "video": {
            "codec": v.get("codec_name"),
            "codec_long_name": v.get("codec_long_name"),
            "profile": v.get("profile"),
            "level": _h264_level(v),
            "width": v.get("width"),
            "height": v.get("height"),
            "display_aspect_ratio": v.get("display_aspect_ratio"),
            "pix_fmt": v.get("pix_fmt"),
            "chroma_subsampling": _subsampling(v.get("pix_fmt")),
            "fps": _fps(v.get("avg_frame_rate")),
            "bitrate_bps": _num(v.get("bit_rate"), int),
            "nb_frames": nb_frames,
            "has_b_frames": v.get("has_b_frames"),
            "color_range": v.get("color_range"),
            "color_space": v.get("color_space"),
        },
        "audio": [{"codec": s.get("codec_name"),
                   "channels": s.get("channels"),
                   "channel_layout": s.get("channel_layout"),
                   "sample_rate_hz": _num(s.get("sample_rate"), int),
                   "bitrate_bps": _num(s.get("bit_rate"), int)}
                  for s in streams if s.get("codec_type") == "audio"],
    }


def _subsampling(pix_fmt):
    if not pix_fmt:
        return None
    for scheme, fmt in CHROMA_PIX_FMTS.items():
        if pix_fmt.startswith(fmt) or pix_fmt.startswith(fmt.replace("yuv", "yuvj")):
            return scheme
    return None


def tracks(data):
    """Ex 6: how many tracks a file has, and the type and codec of each one.

    In MP4 every stream is a track (`trak` box), so ffprobe's streams are the tracks.
    """
    out = []
    for s in data.get("streams", []):
        kind = s.get("codec_type", "unknown")
        t = {"index": s.get("index"), "type": kind, "codec": s.get("codec_name"),
             "codec_long_name": s.get("codec_long_name"),
             "bitrate_bps": _num(s.get("bit_rate"), int),
             "language": s.get("tags", {}).get("language"),
             "title": s.get("tags", {}).get("title") or s.get("tags", {}).get("handler_name"),
             "default": bool(s.get("disposition", {}).get("default"))}
        if kind == "video":
            t.update(width=s.get("width"), height=s.get("height"), pix_fmt=s.get("pix_fmt"),
                     profile=s.get("profile"))
        elif kind == "audio":
            t.update(channels=s.get("channels"), channel_layout=s.get("channel_layout"),
                     sample_rate_hz=_num(s.get("sample_rate"), int))
        out.append(t)
    counts = {}
    for t in out:
        counts[t["type"]] = counts.get(t["type"], 0) + 1
    return {"container": data.get("format", {}).get("format_name"),
            "track_count": len(out), "by_type": counts, "tracks": out}


# ------------------------------------------------------------------ ex 2: resolution
def change_resolution(src, dst, width, height=-1, algorithm="bicubic", crf=23,
                      start=0.0, duration=None):
    """Scale the video with ffmpeg's `scale` filter, H.264 + AAC in an MP4.

    height=-1 keeps the aspect ratio; we pass -2 to ffmpeg so the computed height is even
    (4:2:0 H.264 needs even dimensions).
    """
    h = -2 if height in (-1, None) else height
    ffmpeg(trim_args(start, duration) + [
        "-i", src, "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", "scale=%d:%d:flags=%s" % (width, h, algorithm),
        *X264, "-crf", crf, "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", dst], timeout=TIMEOUT)
    return dst
