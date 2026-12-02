"""Single entry point to run ffmpeg, so the rest of the code does not care *where* it runs.

FFMPEG_MODE=local   (default) ffmpeg is a subprocess of this process (needs ffmpeg in PATH).
FFMPEG_MODE=volume  ffmpeg runs in the FFmpeg container: we drop a job file in the shared
                    volume and wait for the answer (see ffmpeg/worker.sh). Used by docker-compose.

S2: the same two modes also run `ffprobe` (video info, tracks, GOP), whose answer is the
JSON it prints on stdout. Job file format: first line = program (ffmpeg or ffprobe), then one
argument per line.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

# Folder for temporary files. In docker-compose it is the shared volume /data.
DATA_DIR = Path(os.environ.get("DATA_DIR", tempfile.gettempdir()))
MODE = os.environ.get("FFMPEG_MODE", "local")
POLL = 0.02     # seconds between checks for the worker's answer


PROGRAMS = ("ffmpeg", "ffprobe")


def ffmpeg(args, timeout=60):
    """Run ffmpeg with `args` and return its stderr (psnr/ssim filters print there).

    Raises RuntimeError with ffmpeg's message if it fails, TimeoutError if it takes too long.
    """
    return _run("ffmpeg", args, timeout)[1]


def ffmpeg_stdout(args, timeout=60):
    """Run ffmpeg and return what it prints on stdout (e.g. `-filters`, `-encoders`)."""
    return _run("ffmpeg", args, timeout)[0]


def ffprobe(args, timeout=60):
    """Run ffprobe with `args` (add `-of json`) and return the parsed JSON it prints."""
    out = _run("ffprobe", ["-v", "error", "-of", "json"] + list(args), timeout)[0]
    return json.loads(out)


def _run(program, args, timeout):
    """Run `program` locally or in the FFmpeg container. Returns (stdout, stderr)."""
    args = [str(a) for a in args]
    if MODE == "volume":
        return _run_volume(program, args, timeout)
    cmd = [program, "-nostdin", "-y", "-hide_banner"] if program == "ffmpeg" else [program]
    try:
        r = subprocess.run(cmd + args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise TimeoutError("%s took more than %d s" % (program, timeout))
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return r.stdout, r.stderr


def _run_volume(program, args, timeout):
    jobs = DATA_DIR / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    jid = jobs / uuid.uuid4().hex
    tmp = jid.with_suffix(".tmp")
    tmp.write_text("\n".join([program] + args) + "\n")
    tmp.rename(jid.with_suffix(".job"))         # atomic: the worker never sees half a file
    rc_file, log_file, out_file = (jid.with_suffix(e) for e in (".rc", ".log", ".out"))
    deadline = time.monotonic() + timeout
    while not rc_file.exists():
        if time.monotonic() > deadline:
            raise TimeoutError("no answer from the ffmpeg container in %d s" % timeout)
        time.sleep(POLL)
    rc = int(rc_file.read_text())
    log = log_file.read_text(errors="replace")
    out = out_file.read_text(errors="replace") if out_file.exists() else ""
    for f in (rc_file, log_file, out_file):
        f.unlink(missing_ok=True)
    if rc != 0:
        raise RuntimeError(log)
    return out, log


def new_job_dir():
    """Fresh folder for one request. The caller deletes it (see `job_dir` and
    `remove_job_dir`): video endpoints delete it only after the response file is sent."""
    d = DATA_DIR / "work" / uuid.uuid4().hex
    d.mkdir(parents=True)
    return d


def remove_job_dir(d):
    shutil.rmtree(d, ignore_errors=True)


@contextmanager
def job_dir():
    """Fresh folder for one request, deleted afterwards (even on errors)."""
    d = new_job_dir()
    try:
        yield d
    finally:
        remove_job_dir(d)
