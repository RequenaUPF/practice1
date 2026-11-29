"""Objective quality metrics."""
import re

import numpy as np

from services.ffmpeg_runner import ffmpeg


def psnr(a, b):
    """PSNR (dB) between two 8-bit images (numpy). Identical images -> inf."""
    mse = np.mean((a.astype(float) - b.astype(float)) ** 2)
    if mse == 0:
        return float("inf")
    return 10 * np.log10(255 ** 2 / mse)


def quality_report(orig, comp):
    """PSNR and SSIM computed by ffmpeg's filters. Both files must be RGB images (PNG):
    comparing different pixel formats depends on the ffmpeg version (S1, AI review #13)."""
    log = ffmpeg(["-i", orig, "-i", comp, "-lavfi", "[0:v][1:v]psnr", "-f", "null", "-"])
    p = re.search(r"average:([\d.]+|inf)", log).group(1)
    log = ffmpeg(["-i", orig, "-i", comp, "-lavfi", "[0:v][1:v]ssim", "-f", "null", "-"])
    s = float(re.search(r"All:([\d.]+)", log).group(1))
    return float(p), s
