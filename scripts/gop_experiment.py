"""Ex 9: encode the same clip with different -g / -bf values and compare the frame types.

    python -m scripts.gop_experiment videos/bbb_20s.mp4 evidence/s2/ex9

Writes, in the output folder: gop_results.json (summary of every encode, without the frame
list), gop_table.md (the comparison table) and one bar chart per encode (gop_g<G>_bf<B>.png).
Uses the same functions as POST /video/gop, so the numbers are the endpoint's numbers.
"""
import json
import sys
import tempfile
from pathlib import Path

from services import video

# (gop, bframes, scenecut). The first one is x264's default; the rest change one thing at a time.
CONFIGS = [
    (250, 3, True),      # x264 defaults
    (250, 3, False),     # the same without scene-cut I frames
    (12, 2, False),      # classic broadcast GOP: I every 12 frames, IBBPBBP...
    (30, 0, False),      # no B frames: I P P P ...
    (30, 3, False),      # same GOP with up to 3 B frames
    (60, 8, False),      # long GOP, many B allowed
    (1, 0, False),       # all intra: every frame is an I frame
]


def run(src, outdir, duration=None):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for gop, bf, scenecut in CONFIGS:
            enc = Path(tmp) / "enc.mp4"
            video.encode_gop(src, enc, gop, bf, scenecut, duration=duration)
            s = video.frame_types(enc)
            name = "gop_g%d_bf%d%s" % (gop, bf, "_scenecut" if scenecut else "")
            video.gop_chart(s, outdir / (name + ".png"),
                            title="g=%d bf=%d scenecut=%s" % (gop, bf, scenecut))
            st = s["stats_by_type"]
            row = {"gop": gop, "bframes": bf, "scenecut": scenecut,
                   "file_bytes": enc.stat().st_size, "frames": s["frame_count"],
                   "I": st.get("I", {}).get("count", 0), "P": st.get("P", {}).get("count", 0),
                   "B": st.get("B", {}).get("count", 0),
                   "mean_I": st.get("I", {}).get("mean_bytes"),
                   "mean_P": st.get("P", {}).get("mean_bytes"),
                   "mean_B": st.get("B", {}).get("mean_bytes"),
                   "max_consecutive_b": s["max_consecutive_b"],
                   "gop_lengths": s["gop_lengths"], "first_60": s["sequence"][:60],
                   "chart": name + ".png"}
            rows.append(row)
            print("%-28s %8d B  I=%3d P=%3d B=%3d  %s"
                  % (name, row["file_bytes"], row["I"], row["P"], row["B"], row["first_60"]))
    (outdir / "gop_results.json").write_text(json.dumps(rows, indent=2))
    (outdir / "gop_table.md").write_text(table(rows))
    return rows


def table(rows):
    """Markdown comparison table (also usable on a saved gop_results.json)."""
    def dash(x):
        return "-" if x is None else x
    lines = ["| -g | -bf | scenecut | file (KB) | I | P | B | mean I (B) | mean P (B) | "
             "mean B (B) | max B in a row | GOP lengths | first 60 frames |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        gl = r["gop_lengths"]
        gl_txt = str(gl) if len(gl) <= 6 else "%s ... (%d GOPs)" % (gl[:5], len(gl))
        lines.append("| %d | %d | %s | %.0f | %d | %d | %d | %s | %s | %s | %d | %s | `%s` |" % (
            r["gop"], r["bframes"], "yes" if r["scenecut"] else "no", r["file_bytes"] / 1000,
            r["I"], r["P"], r["B"], dash(r["mean_I"]), dash(r["mean_P"]), dash(r["mean_B"]),
            r["max_consecutive_b"], gl_txt, r["first_60"]))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "evidence/s2/ex9")
