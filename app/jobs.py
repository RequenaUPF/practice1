"""P2 ex 6: background jobs with progress, for the GUI.

A transcode of BBB takes minutes, longer than a browser wants to wait on one HTTP request.
So the GUI posts a job, gets an id at once, and polls GET /jobs/{id} for the progress.

- The work runs in a thread (max MAX_JOBS at the same time; the rest wait as "queued").
- Progress = how many seconds of output ffmpeg has written (its `-progress` file, see
  services/transcode.py) / seconds expected, per stage (a ladder has one stage per rung).
- Jobs live in memory: one uvicorn process (as in compose). A restart forgets them, and
  their folders are removed by `cleanup()` after JOB_TTL seconds.
"""
import os
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from services.ffmpeg_runner import remove_job_dir
from services.transcode import read_progress

MAX_JOBS = int(os.environ.get("MAX_JOBS", "2"))     # 2 ffmpeg workers in compose
JOB_TTL = int(os.environ.get("JOB_TTL", "3600"))    # results are kept 1 h
_slots = threading.BoundedSemaphore(MAX_JOBS)
_lock = threading.Lock()
JOBS = {}


@dataclass
class Job:
    kind: str
    workdir: Path
    seconds: float                       # duration of the output, for the percentage
    stages: int = 1
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "queued"               # queued -> running -> done | error
    stage: int = 0
    stage_name: str = ""
    error: str | None = None
    result: dict = field(default_factory=dict)
    created: float = field(default_factory=time.time)
    finished: float | None = None

    @property
    def progress_file(self):
        return self.workdir / "progress.txt"

    def set_stage(self, i, name=""):
        self.stage, self.stage_name = i, name
        self.progress_file.unlink(missing_ok=True)      # the next ffmpeg starts at 0

    def percent(self):
        if self.status == "done":
            return 100.0
        if self.status != "running":
            return 0.0
        done = min(read_progress(self.progress_file) / self.seconds, 1.0) if self.seconds else 0
        return round(100 * (self.stage + done) / self.stages, 1)

    def as_dict(self):
        return {"id": self.id, "kind": self.kind, "status": self.status,
                "percent": self.percent(), "stage": self.stage + 1, "stages": self.stages,
                "stage_name": self.stage_name, "error": self.error, "result": self.result,
                "elapsed_s": round((self.finished or time.time()) - self.created, 1)}


def submit(job, fn):
    """Run `fn(job)` in a thread. `fn` returns the result dict (or raises)."""
    cleanup()
    with _lock:
        JOBS[job.id] = job
    threading.Thread(target=_run, args=(job, fn), daemon=True).start()
    return job


def _run(job, fn):
    with _slots:
        job.status = "running"
        try:
            job.result = fn(job) or {}
            job.status = "done"
        except Exception as exc:                         # noqa: BLE001 (reported to client)
            job.status = "error"
            # ffmpeg's message has internal paths: keep only its last line for the client
            job.error = (str(exc).strip().splitlines() or [type(exc).__name__])[-1][:300]
            traceback.print_exc()
        finally:
            job.finished = time.time()


def get(job_id):
    return JOBS.get(job_id)


def cleanup(now=None):
    """Forget finished jobs older than JOB_TTL and delete their folders."""
    now = now or time.time()
    with _lock:
        old = [j for j in JOBS.values() if j.finished and now - j.finished > JOB_TTL]
        for j in old:
            del JOBS[j.id]
    for j in old:
        remove_job_dir(j.workdir)
    return len(old)
