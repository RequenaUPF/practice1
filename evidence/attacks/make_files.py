"""Generates the malicious inputs used by run.py (not versioned: some are huge)."""
import os

from PIL import Image

Image.new("L", (12000, 12000)).save("bomb12k.png", optimize=True)     # 140 KB, 144 MP
Image.new("1", (30000, 30000)).save("bomb30k.png")                     # 900 MP
d = open("../../images/test_image.png", "rb").read()
open("truncated.png", "wb").write(d[:len(d) // 2])
fr = [Image.new("RGB", (64, 64), c) for c in ("red", "green", "blue")]
fr[0].save("anim.gif", save_all=True, append_images=fr[1:])
open("playlist.m3u8", "w").write("#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:10.0,\n"
                                 "file:///etc/passwd\n#EXT-X-ENDLIST\n")
with open("huge.bin", "wb") as f:
    f.write(os.urandom(300_000_000))
