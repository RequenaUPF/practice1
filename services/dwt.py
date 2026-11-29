"""Discrete wavelet transform (S1 ex 9)."""
import numpy as np
import pywt
from PIL import Image


class DWTCodec:

    def __init__(self, wavelet="haar"):
        self.wavelet = wavelet

    def decompose(self, gray):
        return pywt.dwt2(gray.astype(float), self.wavelet)

    def reconstruct(self, coeffs):
        return pywt.idwt2(coeffs, self.wavelet)

    def subbands(self, gray):
        ll, (lh, hl, hh) = self.decompose(gray)   # pywt: cH, cV, cD
        return {"LL": ll, "LH": lh, "HL": hl, "HH": hh}

    def save_subbands(self, gray, path):
        s = self.subbands(gray)
        ll = np.clip(s["LL"] / 2, 0, 255)           # haar LL has gain 2
        det = [np.clip(128 + 4 * s[k], 0, 255) for k in ("LH", "HL", "HH")]
        top = np.hstack([ll, det[0]])
        bottom = np.hstack([det[1], det[2]])
        Image.fromarray(np.vstack([top, bottom]).astype(np.uint8)).save(path)
