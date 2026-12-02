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


def h264(crf, pix_fmt="yuv420p"):
    """The H.264 re-encode used by every S2 endpoint: x264 veryfast + CRF + pixel format."""
    return [*X264, "-crf", crf, "-pix_fmt", pix_fmt]


CHROMA_PIX_FMTS = {"4:4:4": "yuv444p", "4:2:2": "yuv422p", "4:2:0": "yuv420p"}
# chroma samples per pixel, relative to luma (Y=1): 4:4:4 -> 3, 4:2:2 -> 2, 4:2:0 -> 1.5
SAMPLES_PER_PIXEL = {"4:4:4": 3.0, "4:2:2": 2.0, "4:2:0": 1.5}


def input_args(src, start=0.0, duration=None):
    """`-ss start -i src -t duration`: work on [start, start + duration) of the input.

    `-ss` before `-i` seeks fast and, because we re-encode, the cut is still frame-accurate.
    `-t` goes AFTER `-i` (output option): BBB's video starts at 0.067 s, and with `-t` as an
    input option the MP4 muxer (constant frame rate) filled that gap by duplicating the
    first frame: 602 frames for "20 s" instead of 600. As an output option it is exact.
    """
    args = ["-ss", "%.3f" % start] if start else []
    args += ["-i", src]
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
    ffmpeg(input_args(src, start, duration) + [
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", "scale=%d:%d:flags=%s" % (width, h, algorithm),
        *h264(crf), "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", dst], timeout=TIMEOUT)
    return dst


# ------------------------------------------------------------------ ex 3: chroma subsampling
def change_chroma(src, dst, scheme, crf=23, start=0.0, duration=None, x264_params=None):
    """Re-encode with libx264 at another chroma subsampling (4:4:4 needs the High 4:4:4
    profile, 4:2:2 High 4:2:2; x264 picks them from the pixel format). Video only.

    Returns the chroma QP offset x264 really used (it prints it in its settings line).
    """
    extra = ["-x264-params", x264_params] if x264_params else []
    log = ffmpeg(input_args(src, start, duration) + [
        "-map", "0:v:0", *h264(crf, CHROMA_PIX_FMTS[scheme]), *extra,
        "-an", "-movflags", "+faststart", dst],
        timeout=TIMEOUT)
    m = re.search(r"chroma_qp_offset=(-?\d+)", log)
    return int(m.group(1)) if m else None


# Found while testing ex 3: at the same CRF the 4:4:4 file was SMALLER than the 4:2:2 one.
# x264 prints chroma_qp_offset=6 for 4:4:4 and 0 for the others: in 4:4:4 it quantizes the
# chroma 6 QP steps harder by itself, so "same CRF" is not "same chroma quality". With psy
# optimizations off (psy=0) the offset is 0 for all three and the sizes follow the amount of
# chroma. Both runs are reported.
CHROMA_MODES = {"x264_defaults": None, "same_chroma_qp": "psy=0"}


def compare_chroma(src, workdir, crf=23, start=0.0, duration=10.0):
    """Ex 3: encode the same clip at 4:4:4, 4:2:2 and 4:2:0 with the same CRF and compare.

    Also gives the size the clip would have uncompressed (8 bits per sample), which is what
    the subsampling saves before any compression: 3, 2 and 1.5 samples per pixel.
    """
    info = video_info(probe(src))
    w, h = info["video"]["width"], info["video"]["height"]
    out = {"width": w, "height": h, "crf": crf, "start_s": start, "duration_s": duration}
    for mode, params in CHROMA_MODES.items():
        results = {}
        for scheme in CHROMA_PIX_FMTS:
            f = Path(workdir) / ("chroma_%s_%s.mp4" % (mode, scheme.replace(":", "")))
            offset = change_chroma(src, f, scheme, crf, start, duration, params)
            encoded = video_info(probe(f))["video"]
            results[scheme] = {"pix_fmt": encoded["pix_fmt"], "profile": encoded["profile"],
                               "x264_chroma_qp_offset": offset,
                               "frames": encoded["nb_frames"], "bytes": f.stat().st_size,
                               "raw_bytes": int(w * h * SAMPLES_PER_PIXEL[scheme]
                                                * (encoded["nb_frames"] or 0))}
            f.unlink()
        ref = results["4:4:4"]["bytes"]
        for r in results.values():
            r["vs_444"] = round(r["bytes"] / ref, 3)
        out[mode] = {"x264_params": params, "results": results}
    return out


# ------------------------------------------------------------------ ex 5: BBB container
def bbb_container(src, workdir, start=0.0, duration=20.0, aac_bitrate="128k",
                  mp3_bitrate="96k", ac3_bitrate="384k", crf=20):
    """Ex 5: cut 20 s of BBB, export the audio 3 ways, and pack 1 video + 3 audio in one MP4.

    Returns the dict of intermediate files and the final MP4 path.
    1. cut:    bbb_20s.mp4  (H.264 re-encoded so the cut is exact, original audio copied)
    2. audio:  AAC mono, MP3 stereo at a lower bitrate than the source, AC3
    3. pack:   stream copy of the 4 tracks into bbb_20s_4tracks.mp4 (no re-encode)
    """
    d = Path(workdir)
    files = {"cut": d / "bbb_20s.mp4", "aac": d / "audio_aac_mono.m4a",
             "mp3": d / "audio_mp3_stereo.mp3", "ac3": d / "audio_ac3.ac3",
             "final": d / "bbb_20s_4tracks.mp4"}
    # 1. cut (first video and first audio stream of the source)
    ffmpeg(input_args(src, start, duration) + [
        "-map", "0:v:0", "-map", "0:a:0", *h264(crf), "-c:a", "copy",
        "-movflags", "+faststart", files["cut"]],
        timeout=TIMEOUT)
    # 2. the three audio exports, all from the cut, in one ffmpeg call
    ffmpeg(["-i", files["cut"],
            "-map", "0:a:0", "-ac", 1, "-c:a", "aac", "-b:a", aac_bitrate, files["aac"],
            "-map", "0:a:0", "-ac", 2, "-c:a", "libmp3lame", "-b:a", mp3_bitrate, files["mp3"],
            "-map", "0:a:0", "-c:a", "ac3", "-b:a", ac3_bitrate, files["ac3"]],
           timeout=TIMEOUT)
    # 3. pack: copy, no re-encode. Only the AAC track is "default" (players start with it).
    # Track names: the MP4 muxer drops `title`; the name players show is the track's
    # handler name (hdlr box), so that is what we set (found by reading ffprobe's output).
    ffmpeg(["-i", files["cut"], "-i", files["aac"], "-i", files["mp3"], "-i", files["ac3"],
            "-map", "0:v:0", "-map", "1:a:0", "-map", "2:a:0", "-map", "3:a:0", "-c", "copy",
            "-metadata:s:v:0", "handler_name=H.264 video",
            "-metadata:s:a:0", "handler_name=AAC mono %s" % aac_bitrate,
            "-metadata:s:a:1", "handler_name=MP3 stereo %s" % mp3_bitrate,
            "-metadata:s:a:2", "handler_name=AC3 %s" % ac3_bitrate,
            "-disposition:a:0", "default", "-disposition:a:1", "0", "-disposition:a:2", "0",
            "-movflags", "+faststart", files["final"]], timeout=TIMEOUT)
    return files


# ------------------------------------------------------------------ ex 7: MBs and MVs
def motion_vectors(src, dst, show_blocks=True, start=0.0, duration=None, crf=18):
    """Draw the motion vectors (and the macroblock grid) on top of the video.

    Decoder options, so they go BEFORE -i:
      -flags2 +export_mvs                the H.264 decoder exports the MVs as side data
      -export_side_data +venc_params     ... and the per-macroblock QP (video_enc_params);
                                         codecview's block=1 draws the blocks from it and
                                         silently draws nothing without it.
    codecview mv=pf+bf+bb: forward MVs of P frames, forward and backward MVs of B frames.
    Only works if the input is H.264 (or MPEG-2/4 part 2): the MVs come from the decoder.
    """
    vf = "codecview=mv=pf+bf+bb" + (":block=1" if show_blocks else "")
    ffmpeg(["-flags2", "+export_mvs", "-export_side_data", "+venc_params"]
           + input_args(src, start, duration)
           + ["-map", "0:v:0", "-vf", vf, *h264(crf), "-an", "-movflags", "+faststart", dst],
           timeout=TIMEOUT)
    return dst


# ------------------------------------------------------------------ ex 8: YUV histogram
HISTOGRAM_LAYOUTS = ("side", "only")


def yuv_histogram(src, dst, layout="side", height=480, start=0.0, duration=None):
    """Video with its YUV histogram (ffmpeg's `histogram` filter, one graph per Y, U, V).

    layout=side: the video (scaled to `height`) and the histograms next to it.
    layout=only: just the histograms.
    The input is converted to yuv420p first, so the graphs are always Y, U, V (an RGB input
    would give R, G, B).
    """
    hist = ("histogram=display_mode=stack:levels_mode=linear:components=7:level_height=200,"
            "scale=-2:%d,format=yuv420p" % height)
    if layout == "side":
        graph = ("[0:v]format=yuv420p,scale=-2:%d,split=2[v][h];[h]%s[hh];"
                 "[v][hh]hstack=inputs=2,format=yuv420p[out]" % (height, hist))
    else:
        graph = "[0:v]format=yuv420p,%s[out]" % hist
    ffmpeg(input_args(src, start, duration) + [
        "-filter_complex", graph, "-map", "[out]", *h264(20), "-an",
        "-movflags", "+faststart", dst], timeout=TIMEOUT)
    return dst


# ------------------------------------------------------------------ ex 9: GOP explorer
def encode_gop(src, dst, gop, bframes, scenecut=True, crf=23, start=0.0, duration=None):
    """Re-encode with a given GOP length (-g) and max consecutive B frames (-bf).

    x264 may still decide differently: with scenecut it adds an I frame at scene changes, and
    its adaptive B decision (b-adapt) can use fewer B frames than -bf. scenecut=False makes
    the I frames appear exactly every `gop` frames.
    """
    extra = [] if scenecut else ["-sc_threshold", 0]
    ffmpeg(input_args(src, start, duration) + [
        "-map", "0:v:0", *h264(crf), "-g", gop, "-bf", bframes, *extra, "-an", dst],
        timeout=TIMEOUT)
    return dst


def frame_types(src, max_frames=None):
    """Ex 9: type (I/P/B) and size of every frame, in display order, plus a summary."""
    entries = "frame=pict_type,pkt_size,key_frame,best_effort_timestamp_time"
    data = ffprobe(["-select_streams", "v:0", "-show_entries", entries, src],
                   timeout=TIMEOUT)
    frames = [{"n": i, "type": f.get("pict_type", "?"), "bytes": int(f.get("pkt_size", 0)),
               "key": bool(f.get("key_frame")),
               "time_s": _num(f.get("best_effort_timestamp_time"))}
              for i, f in enumerate(data.get("frames", []))]
    return summarize_gop(frames, max_frames)


def summarize_gop(frames, max_frames=None):
    """Sequence string, stats per frame type and the length of each GOP (I to next I)."""
    seq = "".join(f["type"] for f in frames)
    stats = {t: _size_stats([f["bytes"] for f in frames if f["type"] == t])
             for t in sorted(set(seq))}
    # GOP = from one I frame to the next (the last one: up to the end)
    i_pos = [k for k, t in enumerate(seq) if t == "I"] + [len(frames)]
    gops = [b - a for a, b in zip(i_pos, i_pos[1:])]
    total = sum(f["bytes"] for f in frames)
    return {"frame_count": len(frames), "total_bytes": total, "sequence": seq,
            "stats_by_type": stats, "gop_lengths": gops,
            "max_consecutive_b": max((len(run) for run in re.findall("B+", seq)), default=0),
            "frames": frames if max_frames is None else frames[:max_frames]}


def _size_stats(sizes):
    return {"count": len(sizes), "total_bytes": sum(sizes),
            "mean_bytes": round(sum(sizes) / len(sizes)),
            "min_bytes": min(sizes), "max_bytes": max(sizes)}


def gop_chart(summary, dst, title="", width=1200, height=360):
    """Bar chart of the frame sizes (I red, P green, B blue), drawn with Pillow (no
    matplotlib in the image). Returns the PNG path."""
    from PIL import Image, ImageDraw

    colors = {"I": (220, 50, 47), "P": (40, 160, 60), "B": (38, 110, 210)}
    frames = summary["frames"]
    im = Image.new("RGB", (width, height), "white")
    dr = ImageDraw.Draw(im)
    top, bottom, left = 30, height - 25, 50
    if frames:
        peak = max(f["bytes"] for f in frames) or 1
        bar = (width - left - 10) / len(frames)
        for k, f in enumerate(frames):
            x0 = left + k * bar
            y0 = bottom - (bottom - top) * f["bytes"] / peak
            dr.rectangle([x0, y0, max(x0, x0 + bar - 1), bottom],
                         fill=colors.get(f["type"], (128, 128, 128)))
        dr.text((5, top - 5), "%d B" % peak, fill="black")
    dr.line([left, bottom, width - 10, bottom], fill="black")
    dr.text((5, bottom - 5), "0", fill="black")
    legend = "  ".join("%s: %d frames, mean %d B" % (t, s["count"], s["mean_bytes"])
                       for t, s in summary["stats_by_type"].items())
    dr.text((left, 5), (title + "   " if title else "") + legend, fill="black")
    dr.text((left, bottom + 8), "frame number (display order) ->", fill="black")
    im.save(dst)
    return dst
