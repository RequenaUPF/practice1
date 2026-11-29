"""Single entry point to run ffmpeg, so the rest of the code does not care *where* it runs.

FFMPEG_MODE=local   (default) ffmpeg is a subprocess of this process (needs ffmpeg in PATH).
FFMPEG_MODE=volume  ffmpeg runs in the FFmpeg container: we drop a job file in the shared
                    volume and wait for the answer (see ffmpeg/worker.sh). Used by docker-compose.
"""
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


def ffmpeg(args, timeout=60):
    """Run ffmpeg with `args` and return its stderr (psnr/ssim filters print there).

    Raises RuntimeError with ffmpeg's message if it fails, TimeoutError if it takes too long.
    """
    args = [str(a) for a in args]
    if MODE == "volume":
        return _ffmpeg_volume(args, timeout)
    try:
        r = subprocess.run(["ffmpeg", "-nostdin", "-y", "-hide_banner"] + args,
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise TimeoutError("ffmpeg took more than %d s" % timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return r.stderr


def _ffmpeg_volume(args, timeout):
    jobs = DATA_DIR / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    jid = jobs / uuid.uuid4().hex
    tmp = jid.with_suffix(".tmp")
    tmp.write_text("\n".join(args) + "\n")
    tmp.rename(jid.with_suffix(".job"))         # atomic: the worker never sees half a file
    rc_file, log_file = jid.with_suffix(".rc"), jid.with_suffix(".log")
    deadline = time.monotonic() + timeout
    while not rc_file.exists():
        if time.monotonic() > deadline:
            raise TimeoutError("no answer from the ffmpeg container in %d s" % timeout)
        time.sleep(POLL)
    rc = int(rc_file.read_text())
    log = log_file.read_text(errors="replace")
    rc_file.unlink()
    log_file.unlink()
    if rc != 0:
        raise RuntimeError(log)
    return log


@contextmanager
def job_dir():
    """Fresh folder for one request, deleted afterwards (even on errors)."""
    d = DATA_DIR / "work" / uuid.uuid4().hex
    d.mkdir(parents=True)
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)
