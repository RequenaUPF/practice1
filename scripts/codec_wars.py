"""P2 ex 3 - Codec Wars: VP8 vs VP9 vs H.265 vs AV1 on Big Buck Bunny (20 s).

Same clip, same target bitrate, same machine: encoding time, file size and quality
(VMAF if this ffmpeg has libvmaf, plus PSNR-Y and SSIM always). Several bitrates give one
rate-quality curve per codec, which is what the analysis needs ("when is AV1 worth it?").

    python scripts/codec_wars.py videos/bbb_sunflower_1080p_30fps_normal.mp4 \
        --bitrates 500k 1M 2M --out evidence/p2/ex3

Inside docker compose (FFmpeg container with libvmaf):
    docker compose run --rm api python scripts/codec_wars.py /videos/<bbb>.mp4 --out ...

Writes results.json, table.md, and the charts (needs matplotlib: requirements-dev.txt).
"""
import argparse
import json
import os
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services import transcode                     # noqa: E402
from services.ffmpeg_runner import job_dir         # noqa: E402

METRIC = {"vmaf": "VMAF", "psnr_y": "PSNR-Y (dB)", "ssim": "SSIM"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src")
    ap.add_argument("--bitrates", nargs="+", default=["2M"])
    ap.add_argument("--codecs", nargs="+", default=list(transcode.CONVERT_CODECS))
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--out", default="evidence/p2/ex3")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    runs = []
    for br in args.bitrates:
        print("bitrate", br, flush=True)
        with job_dir() as d:
            r = transcode.codec_wars(args.src, d, br, args.codecs, args.start, args.duration)
        for row in r["results"]:
            print("  ", json.dumps(row), flush=True)
        runs.append(r)
        save(out, runs)
    save(out, runs)


def save(out, runs):
    rows = [row for r in runs for row in r["results"]]
    meta = {k: v for k, v in runs[0].items() if k != "results"}
    meta.update(machine=platform.machine(), cpus=os.cpu_count(),
                encoders={c.name: c.encoder for c in transcode.CODECS.values()})
    (out / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2))
    (out / "table.md").write_text(table(meta, rows))
    try:
        chart(out, rows, meta)
    except ImportError:
        print("matplotlib not installed: no charts", file=sys.stderr)


def table(meta, rows):
    lines = ["# Codec Wars - %s, %.0f s from %.0f s, %dx%d, %d frames"
             % (meta["source"], meta["duration_s"], meta["start_s"], meta["width"],
                meta["height"], meta["frames"]), "",
             "Machine: %s, %d CPUs. VMAF: %s." % (
                 meta["machine"], meta["cpus"],
                 "libvmaf" if meta["vmaf_available"] else "not available in this ffmpeg"),
             "",
             "| Target | Codec | Encoder | Encode time (s) | Speed (fps) | Size (KB) "
             "| Real kbps | VMAF | PSNR-Y (dB) | SSIM |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| %s | %s | %s | %.1f | %.1f | %.0f | %.0f | %s | %s | %s |"
                     % (r["target_bitrate"], r["codec"].upper(), r["encoder"], r["encode_s"],
                        r["fps"], r["bytes"] / 1024, r["real_kbps"],
                        "-" if r["vmaf"] is None else "%.2f" % r["vmaf"],
                        r["psnr_y"], r["ssim"]))
    return "\n".join(lines) + "\n"


def chart(out, rows, meta):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    metric = "vmaf" if meta["vmaf_available"] else "psnr_y"
    codecs = list(dict.fromkeys(r["codec"] for r in rows))
    colors = dict(zip(codecs, ["#e45756", "#f58518", "#4c78a8", "#54a24b", "#9d755d"]))
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    rate_quality(axes[0], rows, codecs, colors, metric)
    encode_times(axes[1], rows, codecs, colors, meta)
    quality_vs_cost(axes[2], rows, codecs, colors, metric)
    fig.suptitle("Codec Wars - Big Buck Bunny %.0f s, %dx%d"
                 % (meta["duration_s"], meta["width"], meta["height"]))
    fig.tight_layout()
    fig.savefig(out / "codec_wars.png", dpi=110)
    plt.close(fig)


def of(rows, codec):
    return [r for r in rows if r["codec"] == codec]


def rate_quality(ax, rows, codecs, colors, metric):
    for c in codecs:
        pts = sorted((r["real_kbps"], r[metric]) for r in of(rows, c))
        ax.plot(*zip(*pts), "o-", color=colors[c], label=c.upper())
    ax.set(xlabel="real bitrate (kbps)", ylabel=METRIC[metric], title="Quality vs bitrate")
    ax.grid(alpha=.3)
    ax.legend()


def encode_times(ax, rows, codecs, colors, meta):
    targets = list(dict.fromkeys(r["target_bitrate"] for r in rows))
    width = .8 / len(codecs)
    for k, c in enumerate(codecs):
        times = {r["target_bitrate"]: r["encode_s"] for r in of(rows, c)}
        ax.bar([i + k * width for i in range(len(targets))],
               [times.get(t, 0) for t in targets], width, color=colors[c], label=c.upper())
    ax.set_xticks([i + width * (len(codecs) - 1) / 2 for i in range(len(targets))], targets)
    ax.set(xlabel="target bitrate", ylabel="encoding time (s)",
           title="Encoding time (%.0f s clip, %d CPUs)" % (meta["duration_s"], meta["cpus"]))
    ax.grid(axis="y", alpha=.3)


def quality_vs_cost(ax, rows, codecs, colors, metric):
    for c in codecs:
        mine = of(rows, c)
        ax.scatter([r["encode_s"] for r in mine], [r[metric] for r in mine],
                   color=colors[c], label=c.upper(), s=50)
        for r in mine:
            ax.annotate(r["target_bitrate"], (r["encode_s"], r[metric]), fontsize=7,
                        xytext=(4, 2), textcoords="offset points")
    ax.set(xlabel="encoding time (s)", ylabel=METRIC[metric], title="Quality vs cost")
    ax.set_xscale("log")
    ax.grid(alpha=.3)


if __name__ == "__main__":
    main()
