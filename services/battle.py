"""JPEG vs JPEG2000 at the same file size (S1 ex 9, now behind POST /battle).

S1 tried every parameter value (about 230 ffmpeg calls, 40 s through the FFmpeg container).
Here: binary search + a small neighbourhood check (about 20 calls). The neighbourhood check is
there because file size is *almost* but not strictly monotonic in the parameter (S1 AI review #6).
"""
import os

from services.ffmpeg_runner import ffmpeg
from services.metrics import quality_report

# name -> (parameter range, ffmpeg args for one value, extension, parameter name)
# For both codecs a bigger parameter means a smaller file.
CODECS = {
    "jpeg": ((2, 31), lambda q: ["-q:v", q], ".jpg", "q:v"),
    "jpeg2000": ((1, 1000),
                 lambda c: ["-c:v", "libopenjpeg", "-irreversible", 1, "-compression_level", c],
                 ".jp2", "compression_level"),
}
NEIGHBOURHOOD = 3


def _size(src, workdir, args, ext, p, cache):
    if p not in cache:
        tmp = os.path.join(workdir, "try" + ext)
        ffmpeg(["-i", src, "-frames:v", 1] + args(p) + [tmp])
        cache[p] = os.path.getsize(tmp)
    return cache[p]


def largest_under(src, workdir, target, codec):
    """Parameter value whose file is the biggest one <= target, as (value, bytes) or None."""
    (lo, hi), args, ext, _ = CODECS[codec]
    cache = {}
    # binary search: smallest parameter (= best quality) whose file fits
    a, b = lo, hi
    if _size(src, workdir, args, ext, hi, cache) > target:
        return None                                 # not even the strongest compression fits
    while a < b:
        m = (a + b) // 2
        if _size(src, workdir, args, ext, m, cache) <= target:
            b = m
        else:
            a = m + 1
    for p in range(max(lo, a - NEIGHBOURHOOD), min(hi, a + NEIGHBOURHOOD) + 1):
        _size(src, workdir, args, ext, p, cache)
    fits = [(p, s) for p, s in cache.items() if s <= target]
    return max(fits, key=lambda ps: ps[1])


def battle(src, target, workdir):
    """Encode `src` with JPEG and JPEG2000 as close as possible to `target` bytes (from below)
    and measure PSNR/SSIM of each one against the original."""
    results = {}
    for name, (_, args, ext, pname) in CODECS.items():
        best = largest_under(src, workdir, target, name)
        if best is None:
            results[name] = {"codec": name, "error": "target too small for this codec"}
            continue
        enc = os.path.join(workdir, name + ext)
        dec = os.path.join(workdir, name + "_decoded.png")
        ffmpeg(["-i", src, "-frames:v", 1] + args(best[0]) + [enc])
        ffmpeg(["-i", enc, "-pix_fmt", "rgb24", dec])
        p, s = quality_report(src, dec)
        results[name] = {"codec": name, pname: best[0], "bytes": os.path.getsize(enc),
                         "psnr_db": round(p, 2), "ssim": round(s, 4)}
    return results
