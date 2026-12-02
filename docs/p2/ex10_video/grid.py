import sys
sys.path.insert(0, "/home/claude/p2")
from services import transcode
src = "/home/claude/p2/videos/bbb_20s_src.mp4"
for c in ["vp8", "vp9", "h265", "av1"]:
    o = transcode.convert(src, f"/home/claude/vid/g_{c}.{transcode.CODECS[c].container}", c, bitrate="500k", start=8, duration=10, audio=False)
    print(c, o)
