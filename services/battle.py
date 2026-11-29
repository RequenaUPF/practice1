"""JPEG vs JPEG2000 at the same file size (S1 ex 9)."""
import os

from services.ffmpeg_runner import ffmpeg
from services.metrics import quality_report


def _largest_under(src, workdir, target, params, encode_args, ext):
    """Try every value of `params`; keep the one whose file is the biggest that fits."""
    best = None
    tmp = os.path.join(workdir, "try" + ext)
    for p in params:
        ffmpeg(["-i", src] + encode_args(p) + [tmp])
        size = os.path.getsize(tmp)
        if size <= target and (best is None or size > best[1]):
            best = (p, size)
    return best


def battle(src, target, workdir):
    """Encode `src` with JPEG and JPEG2000 as close as possible to `target` bytes (from below)
    and measure PSNR/SSIM of each against the original."""
    codecs = {
        "jpeg": (range(31, 1, -1), lambda q: ["-q:v", q], ".jpg", "q:v"),
        "jpeg2000": (range(1, 200),
                     lambda c: ["-c:v", "libopenjpeg", "-irreversible", 1, "-compression_level", c],
                     ".jp2", "compression_level"),
    }
    results = {}
    for name, (params, args, ext, pname) in codecs.items():
        best = _largest_under(src, workdir, target, params, args, ext)
        if best is None:
            results[name] = {"codec": name, "error": "target too small for this codec"}
            continue
        enc = os.path.join(workdir, name + ext)
        dec = os.path.join(workdir, name + "_decoded.png")
        ffmpeg(["-i", src] + args(best[0]) + [enc])
        ffmpeg(["-i", enc, dec])
        p, s = quality_report(src, dec)
        results[name] = {"codec": name, pname: best[0], "bytes": os.path.getsize(enc),
                         "psnr_db": round(p, 2), "ssim": round(s, 4)}
    return results
