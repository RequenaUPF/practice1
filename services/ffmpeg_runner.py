"""Single entry point to run ffmpeg, so the rest of the code does not care *where* it runs."""
import shutil
import subprocess
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
import os

# Folder for temporary files. In docker-compose it is the shared volume /data.
DATA_DIR = Path(os.environ.get("DATA_DIR", tempfile.gettempdir()))


def ffmpeg(args, timeout=60):
    """Run ffmpeg with `args` and return its stderr (psnr/ssim filters print there).

    Raises RuntimeError with ffmpeg's message if it fails.
    """
    cmd = ["ffmpeg", "-y", "-hide_banner"] + [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return r.stderr


@contextmanager
def job_dir():
    """Fresh folder for one request, deleted afterwards (even on errors)."""
    d = DATA_DIR / "work" / uuid.uuid4().hex
    d.mkdir(parents=True)
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)
