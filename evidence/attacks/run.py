"""Attack runner used for AI_ATTACKS.md (ex 10). Needs the attack files (bombs, huge.bin...) generated as in make_files.py. Usage: python run.py [names...]"""
import concurrent.futures as cf, sys, time, subprocess, threading, requests
A = "http://localhost:8000"; IMG = "../../images/test_image.png"

def mem():
    o = subprocess.run(["docker","stats","--no-stream","--format","{{.Name}} {{.MemUsage}}"],capture_output=True,text=True).stdout
    return " | ".join(l for l in o.splitlines() if "practice1" in l)

def post(path, files, data=None, timeout=120):
    t = time.time()
    try:
        r = requests.post(A + path, files=files, data=data, timeout=timeout)
        return r.status_code, r.text[:200] if not r.headers.get("content-type","").startswith("image") else "<png %d B>" % len(r.content), time.time()-t
    except Exception as e:
        return "EXC", repr(e)[:200], time.time()-t

def f(path, name=None): return {"file": (name or path.split("/")[-1], open(path,"rb"), "application/octet-stream")}

def peak_during(fn):
    peak = []; stop = threading.Event()
    def watch():
        while not stop.is_set(): peak.append(mem())
    th = threading.Thread(target=watch); th.start()
    try: res = fn()
    finally: stop.set(); th.join()
    return res, peak

ATTACKS = {
 "huge": lambda: peak_during(lambda: post("/jpeg/encode", f("huge.bin"))),
 "bomb12k": lambda: peak_during(lambda: post("/jpeg/encode", f("bomb12k.png"), timeout=90)),
 "bomb12k_resize": lambda: peak_during(lambda: post("/image/resize", f("bomb12k.png"), {"width": 10})),
 "bomb30k": lambda: post("/image/resize", f("bomb30k.png"), {"width": 10}),
 "truncated_resize": lambda: post("/image/resize", f("truncated.png"), {"width": 10}),
 "truncated_jpeg": lambda: post("/jpeg/encode", f("truncated.png")),
 "traversal": lambda: post("/image/resize", f(IMG, "../../../../etc/passwd"), {"width": 10}),
 "injection": lambda: post("/image/resize", f(IMG), {"width": 10, "algorithm": "bicubic,drawtext=text=x"}),
 "m3u8": lambda: post("/image/resize", f("playlist.m3u8"), {"width": 10}),
 "gif": lambda: post("/image/resize", f("anim.gif"), {"width": 10}),
 "bigjson": lambda: (lambda t: (requests.post(A+"/color/rgb-to-yuv", data=b'{"pixels":[' + b'{"r":1,"g":2,"b":3},'*3_000_000 + b'{"r":1,"g":2,"b":3}]}', headers={"Content-Type":"application/json"}, timeout=120).status_code, time.time()-t))(time.time()),
}

def blocked_health():
    """Start one /battle and measure /health latency while it runs."""
    with cf.ThreadPoolExecutor(2) as ex:
        b = ex.submit(post, "/battle", f(IMG), {"target_bytes": 12000})
        time.sleep(0.5); t = time.time()
        h = requests.get(A + "/health", timeout=120).status_code
        return {"health_status": h, "health_latency_s": round(time.time()-t, 2), "battle": b.result()[0::2]}

def flood(n=100, path="/image/resize", data={"width": 64}):
    t = time.time()
    with cf.ThreadPoolExecutor(n) as ex:
        res = list(ex.map(lambda _: post(path, f(IMG), data, timeout=300), range(n)))
    codes = {}
    for c, _, dt in res: codes[c] = codes.get(c, 0) + 1
    return {"codes": codes, "max_latency_s": round(max(r[2] for r in res), 1), "total_s": round(time.time()-t, 1)}

ATTACKS["block"] = blocked_health
ATTACKS["flood_resize"] = lambda: flood(100)
ATTACKS["flood_battle"] = lambda: flood(20, "/battle", {"target_bytes": 12000})

for name in sys.argv[1:] or ATTACKS:
    res = ATTACKS[name]()
    if isinstance(res, tuple) and len(res) == 2 and isinstance(res[1], list):
        (out, peak) = res
        mems = [p for p in peak if p]
        print(name, out, "| mem samples:", mems[0] if mems else "", "...", max(mems, key=lambda s: float(s.split()[1].rstrip("MiBGi").replace("Gi",""))) if mems else "")
    else:
        print(name, res)
    sys.stdout.flush()
