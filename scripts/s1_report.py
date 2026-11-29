"""S1 report: reproduces every number of the S1 README using the new `services` package.

Run from the repo root:  python -m scripts.s1_report      (outputs in output/)
"""
import os
import tempfile

import numpy as np
from PIL import Image

from services.color import ColorTranslator
from services.dwt import DWTCodec
from services.ffmpeg_runner import ffmpeg
from services.jpeg import DCTCodec, MiniJPEG
from services.battle import battle
from services.metrics import psnr

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(BASE, "images", "test_image.png")
OUT = os.path.join(BASE, "output")


def out(name):
    return os.path.join(OUT, name)


def main():
    os.makedirs(OUT, exist_ok=True)
    rgb = np.asarray(Image.open(IMG).convert("RGB"))
    gray = np.asarray(Image.open(IMG).convert("L"))
    Image.fromarray(gray).save(out("gray.png"))
    ct = ColorTranslator()

    print("== ex 2: RGB -> YUV -> RGB")
    back = ct.yuv_to_rgb(ct.rgb_to_yuv(rgb))
    diff = np.abs(back.astype(int) - rgb.astype(int))
    print("max error:", diff.max(), "| pixels with error:", np.mean(diff.max(axis=-1) > 0))

    print("== ex 3: pix_fmt sizes (ffv1) and blur")
    for pf in ("yuv444p", "yuv422p", "yuv420p", "yuv411p"):
        ct.export_pix_fmt(IMG, out(pf + ".mkv"), pf)
        print(pf, os.path.getsize(out(pf + ".mkv")), "bytes")
    bc = ct.blur_chroma(rgb, 8)
    bl = ct.blur_luma(rgb, 8)
    Image.fromarray(bc).save(out("blur_chroma.png"))
    Image.fromarray(bl).save(out("blur_luma.png"))
    print("PSNR blur chroma: %.2f dB | blur luma: %.2f dB" % (psnr(rgb, bc), psnr(rgb, bl)))

    print("== ex 4: resize")
    for f in (2, 4, 8):
        ct.resize(IMG, out("resize_1_%d.png" % f), f)
    ct.resize(IMG, out("resize_1_4_neighbor.png"), 4, "neighbor")
    ct.resize(IMG, out("resize_1_4_lanczos.png"), 4, "lanczos")
    for n in ("resize_1_2", "resize_1_4", "resize_1_8",
              "resize_1_4_neighbor", "resize_1_4_lanczos"):
        print(n, Image.open(out(n + ".png")).size, os.path.getsize(out(n + ".png")), "bytes")

    print("== ex 6: non-zero coefficients of one block vs quality")
    block = gray[304:312, 48:56]
    for q in (95, 50, 10):
        coefs = DCTCodec(q).encode_block(block)
        print("quality", q, "non-zero:", np.count_nonzero(coefs), "of 64")

    print("== ex 8: mini-JPEG vs ffmpeg (gray %dx%d, raw %d bytes)"
          % (gray.shape[1], gray.shape[0], gray.size))
    for q in (10, 50, 90):
        mj = MiniJPEG(q)
        payload, shape = mj.encode(gray)
        dec = mj.decode(payload, shape)
        pairs = mj.n_pairs(payload)
        print("mini q=%d: %d RLE pairs, PSNR %.2f dB" % (q, pairs, psnr(gray, dec)))
    for n in (3, 10, 25):
        ffmpeg(["-i", out("gray.png"), "-q:v", n, out("ff_q%d.jpg" % n)])
        dec = np.asarray(Image.open(out("ff_q%d.jpg" % n)).convert("L"))
        print("ffmpeg -q:v %d: %d bytes, PSNR %.2f dB"
              % (n, os.path.getsize(out("ff_q%d.jpg" % n)), psnr(gray, dec)))

    print("== ex 9: DWT and JPEG vs JPEG2000 (target 12000 B)")
    d = DWTCodec()
    print("DWT reconstruction max error:", np.abs(d.reconstruct(d.decompose(gray)) - gray).max())
    d.save_subbands(gray, out("dwt_subbands.png"))
    for r in battle(IMG, 12000, tempfile.gettempdir()).values():
        print(r)


if __name__ == "__main__":
    main()
