"""Mini-JPEG pipeline (S1 ex 5-8): DCT + quantization -> zigzag -> RLE."""
import numpy as np
from scipy.fft import dctn, idctn

# Standard JPEG zigzag order, as flat indices of the 8x8 matrix.
ZIGZAG = [0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5,
          12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28,
          35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51,
          58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63]

# Standard JPEG luminance quantization table (ITU-T T.81, annex K).
QTABLE = np.array([
    [16, 11, 10, 16, 24, 40, 51, 61],
    [12, 12, 14, 19, 26, 58, 60, 55],
    [14, 13, 16, 24, 40, 57, 69, 56],
    [14, 17, 22, 29, 51, 87, 80, 62],
    [18, 22, 37, 56, 68, 109, 103, 77],
    [24, 35, 55, 64, 81, 104, 113, 92],
    [49, 64, 78, 87, 103, 121, 120, 101],
    [72, 92, 95, 98, 112, 100, 103, 99]], dtype=float)


# ---------------------------------------------------------------- zigzag + RLE
def zigzag(block):
    """8x8 -> list of 64 values, low to high frequency."""
    flat = np.asarray(block).flatten()
    return [flat[i] for i in ZIGZAG]


def inverse_zigzag(seq):
    flat = np.zeros(64, dtype=np.asarray(seq).dtype)
    flat[ZIGZAG] = seq
    return flat.reshape(8, 8)


def rle_encode(seq):
    """List -> list of (value, run length)."""
    pairs = []
    for v in seq:
        if pairs and pairs[-1][0] == v:
            pairs[-1][1] += 1
        else:
            pairs.append([v, 1])
    return [(v, n) for v, n in pairs]


def rle_decode(pairs):
    seq = []
    for v, n in pairs:
        seq += [v] * n
    return seq


# ---------------------------------------------------------------- DCT
class DCTCodec:

    def __init__(self, quality=50):
        self.quality = quality
        self.qtable = self.quant_table(quality)

    def quant_table(self, quality):
        """libjpeg scaling of the standard table. quality must be 1..100."""
        if not 1 <= quality <= 100:
            raise ValueError("quality must be between 1 and 100")
        if quality < 50:
            scale = 5000 / quality
        else:
            scale = 200 - 2 * quality
        return np.clip(np.floor((QTABLE * scale + 50) / 100), 1, 255)

    def encode_block(self, block):
        """uint8 8x8 -> quantized int 8x8 (level shift of -128 included)."""
        coeffs = dctn(block.astype(float) - 128, type=2, norm="ortho")
        return np.rint(coeffs / self.qtable).astype(int)

    def decode_block(self, q):
        coeffs = q * self.qtable
        block = idctn(coeffs, type=2, norm="ortho") + 128
        return np.clip(np.rint(block), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- full image
class MiniJPEG:
    """Grayscale only. 'Size' = number of RLE pairs (there is no entropy coder)."""

    BYTES_PER_PAIR = 3      # rough estimate: 2 B value + 1 B run

    def __init__(self, quality=50):
        self.dct = DCTCodec(quality)

    def encode(self, gray):
        h, w = gray.shape
        padded = np.pad(gray, ((0, (-h) % 8), (0, (-w) % 8)), mode="edge")
        payload = []
        for i in range(0, padded.shape[0], 8):
            for j in range(0, padded.shape[1], 8):
                q = self.dct.encode_block(padded[i:i + 8, j:j + 8])
                payload.append(rle_encode(zigzag(q)))
        return payload, (h, w)

    def decode(self, payload, shape):
        h, w = shape
        img = np.zeros((h + (-h) % 8, w + (-w) % 8), dtype=np.uint8)
        k = 0
        for i in range(0, img.shape[0], 8):
            for j in range(0, img.shape[1], 8):
                q = inverse_zigzag(rle_decode(payload[k]))
                img[i:i + 8, j:j + 8] = self.dct.decode_block(q)
                k += 1
        return img[:h, :w]

    def n_pairs(self, payload):
        return sum(len(block) for block in payload)
