"""Colour space conversion, chroma tricks and resizing (S1 ex 2, 3, 4)."""
import numpy as np
from scipy.ndimage import gaussian_filter

from services.ffmpeg_runner import ffmpeg

# Chroma subsampling name -> ffmpeg pixel format
PIX_FMTS = {"4:4:4": "yuv444p", "4:2:2": "yuv422p", "4:2:0": "yuv420p", "4:1:1": "yuv411p"}


class ColorTranslator:

    def rgb_to_yuv(self, rgb):
        """BT.601 full range, U and V centred on 128. uint8 in, uint8 out."""
        rgb = np.asarray(rgb).astype(float)
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        y = 0.299 * r + 0.587 * g + 0.114 * b
        u = -0.168736 * r - 0.331264 * g + 0.5 * b + 128
        v = 0.5 * r - 0.418688 * g - 0.081312 * b + 128
        yuv = np.stack([y, u, v], axis=-1)
        return np.clip(np.rint(yuv), 0, 255).astype(np.uint8)

    def yuv_to_rgb(self, yuv):
        yuv = np.asarray(yuv).astype(float)
        y, u, v = yuv[..., 0], yuv[..., 1] - 128, yuv[..., 2] - 128
        r = y + 1.402 * v
        g = y - 0.344136 * u - 0.714136 * v
        b = y + 1.772 * u
        rgb = np.stack([r, g, b], axis=-1)
        return np.clip(np.rint(rgb), 0, 255).astype(np.uint8)

    # lossless codec (ffv1) so the file size shows only the subsampling
    def export_pix_fmt(self, src, dst, pix_fmt):
        ffmpeg(["-i", src, "-frames:v", 1, "-pix_fmt", pix_fmt, "-c:v", "ffv1", dst])

    def subsample(self, src, dst, scheme):
        """Round trip RGB -> YUV `scheme` -> RGB, so the chroma loss is visible in a PNG."""
        if scheme not in PIX_FMTS:
            raise ValueError("scheme must be one of " + ", ".join(PIX_FMTS))
        ffmpeg(["-i", src, "-frames:v", 1, "-vf", "format=%s,format=rgb24" % PIX_FMTS[scheme],
                dst])

    def blur_chroma(self, rgb, sigma):
        yuv = self.rgb_to_yuv(rgb).astype(float)
        yuv[..., 1] = gaussian_filter(yuv[..., 1], sigma)
        yuv[..., 2] = gaussian_filter(yuv[..., 2], sigma)
        return self.yuv_to_rgb(yuv)

    def blur_luma(self, rgb, sigma):
        yuv = self.rgb_to_yuv(rgb).astype(float)
        yuv[..., 0] = gaussian_filter(yuv[..., 0], sigma)
        return self.yuv_to_rgb(yuv)

    def resize(self, src, dst, factor, sws_flags=None):
        vf = "scale=iw/%d:ih/%d" % (factor, factor)
        if sws_flags:
            vf += ":flags=" + sws_flags
        ffmpeg(["-i", src, "-frames:v", 1, "-vf", vf, dst])
