"""P2 bonus challenges (optional).

1. AV1 speedrun: the fastest AV1 encode of BBB (20 s) with VMAF >= 90.
   Search: SVT-AV1 presets from fastest (12) to slowest (4); for each preset, the highest CRF
   (smallest file, fastest) that still gives VMAF >= target, by bisection. Winner = the
   lowest encoding time among the passing encodes.
2. Ladder leaderboard: the best average VMAF of a ladder with a fixed TOTAL bitrate budget.
   Candidates: splits of the budget over 4 rungs (resolutions fixed or free), scored by the
   mean VMAF of the rungs (each scaled back to 1080p).

VMAF needs ffmpeg with libvmaf (the FFmpeg container of ffmpeg/Dockerfile):
    docker compose run --rm api python scripts/bonus.py speedrun /videos/bbb_20s_src.mp4
    docker compose run --rm api python scripts/bonus.py ladder /videos/bbb_20s_src.mp4 --budget 6000
Without libvmaf, `--metric psnr` runs the same search on PSNR-Y (target in dB), only to test it.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services import transcode                       # noqa: E402
from services.ffmpeg_runner import ffmpeg, job_dir   # noqa: E402
from services.video import TIMEOUT, input_args       # noqa: E402


def score(ref, dist, d, metric):
    q = transcode.quality(ref, dist, d, vmaf=metric == "vmaf")
    return q["vmaf"] if metric == "vmaf" else q["psnr_y"]


def reference(src, d, duration):
    ref = d / "ref.mkv"
    ffmpeg(input_args(src, 0, duration) + ["-map", "0:v:0", "-c:v", "ffv1", "-pix_fmt",
                                           "yuv420p", ref], timeout=TIMEOUT)
    return ref


def av1(ref, out, preset, crf):
    t0 = time.perf_counter()
    ffmpeg(["-i", ref, "-c:v", "libsvtav1", "-preset", preset, "-crf", crf,
            "-pix_fmt", "yuv420p", out], timeout=TIMEOUT)
    return time.perf_counter() - t0


def speedrun(args):
    rows = []
    with job_dir() as d:
        ref = reference(args.src, d, args.duration)
        for preset in args.presets:
            lo, hi, best = 10, 63, None              # bisection on CRF: quality falls with CRF
            while lo <= hi:
                crf = (lo + hi) // 2
                out = d / ("p%d_c%d.mp4" % (preset, crf))
                secs = av1(ref, out, preset, crf)
                s = score(ref, out, d, args.metric)
                row = {"preset": preset, "crf": crf, "encode_s": round(secs, 2),
                       "kbps": round(out.stat().st_size * 8 / args.duration / 1000, 1),
                       args.metric: s, "pass": s >= args.target}
                rows.append(row)
                print(json.dumps(row), flush=True)
                if row["pass"]:
                    best, lo = row, crf + 1
                else:
                    hi = crf - 1
                out.unlink()
            if best:
                print("preset %d: best %s" % (preset, json.dumps(best)), flush=True)
    passing = [r for r in rows if r["pass"]]
    winner = min(passing, key=lambda r: r["encode_s"]) if passing else None
    return {"metric": args.metric, "target": args.target, "winner": winner, "runs": rows}


def ladder(args):
    heights = [1080, 720, 480, 360]
    # budget shares to try: from "all on top" to "flat" (they always add up to 1)
    shares = [(.50, .27, .14, .09), (.45, .28, .16, .11), (.40, .28, .18, .14),
              (.35, .28, .21, .16), (.55, .25, .12, .08)]
    results = []
    with job_dir() as d:
        ref = reference(args.src, d, args.duration)
        for share in shares:
            text = ",".join("%d:%dk" % (h, max(100, round(args.budget * s)))
                            for h, s in zip(heights, share))
            files = transcode.encode_ladder(ref, d, transcode.parse_ladder(text))
            scores = [score(ref, f["path"], d, args.metric) for f in files]
            row = {"ladder": text, "real_total_kbps": round(sum(f["real_kbps"] for f in files)),
                   "per_rung": scores, "mean": round(sum(scores) / len(scores), 2)}
            results.append(row)
            print(json.dumps(row), flush=True)
            for f in files:
                Path(f["path"]).unlink()
    best = max(results, key=lambda r: r["mean"])
    return {"metric": args.metric, "budget_kbps": args.budget, "best": best,
            "candidates": results}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("challenge", choices=["speedrun", "ladder"])
    ap.add_argument("src")
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--metric", choices=["vmaf", "psnr"], default="vmaf")
    ap.add_argument("--target", type=float, default=90.0, help="speedrun: min VMAF (or dB)")
    ap.add_argument("--presets", type=int, nargs="+", default=[12, 10, 8, 6])
    ap.add_argument("--budget", type=int, default=6000, help="ladder: total kbps")
    ap.add_argument("--out", default="evidence/p2/bonus")
    args = ap.parse_args()
    if args.metric == "vmaf" and not transcode.has_vmaf():
        sys.exit("this ffmpeg has no libvmaf: run it in the FFmpeg container (see docstring) "
                 "or use --metric psnr to test")
    result = speedrun(args) if args.challenge == "speedrun" else ladder(args)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    name = "%s_%s.json" % (args.challenge, args.metric)
    (out / name).write_text(json.dumps(result, indent=2))
    print("->", out / name)


if __name__ == "__main__":
    main()
