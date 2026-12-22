"""Background scan jobs with progress reporting."""
import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from .. import db
from ..netguard import TargetError
from . import engine

log = logging.getLogger("cyberguardx")
_pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="scan")
_jobs: dict[str, dict] = {}
_lock = threading.Lock()
MAX_JOBS = 200
MAX_ACTIVE = 12


class Busy(RuntimeError):
    pass


class _Cancelled(Exception):
    pass


def _update(job_id: str, **changes) -> None:
    with _lock:
        _jobs[job_id].update(changes)


def get(job_id: str) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def cancel(job_id: str) -> bool:
    with _lock:
        job = _jobs.get(job_id)
        if not job or job["status"] not in ("queued", "running"):
            return False
        job["status"] = "cancelled"
        return True


def _run(job_id: str, url: str) -> None:
    def progress(percent: int, step: str) -> None:
        with _lock:
            job = _jobs[job_id]
            if job["status"] == "cancelled":
                raise _Cancelled
            job.update(status="running", progress=percent, step=step)

    try:
        result = engine.scan(url, progress)
        if get(job_id)["status"] == "cancelled":
            return
        # Never persist query strings: they often carry tokens.
        target = result["url"].split("?")[0]
        scan_id = db.save("website", target, result["score"], result["grade"], _redact(result))
        _update(job_id, status="done", scan_id=scan_id)
    except _Cancelled:
        pass
    except TargetError as exc:
        _update(job_id, status="error", error=str(exc))
    except Exception:
        log.exception("Scan failed")
        _update(job_id, status="error", error="The scan failed unexpectedly. See the server log.")


def _redact(result: dict) -> dict:
    strip = lambda u: u.split("?")[0]
    return {**result, "url": strip(result["url"]), "final_url": strip(result["final_url"]),
            "redirect_chain": [strip(u) for u in result["redirect_chain"]],
            "headers": {k: v for k, v in result["headers"].items() if k != "location"}}


def start(url: str) -> str:
    job_id = uuid.uuid4().hex
    with _lock:
        if sum(j["status"] in ("queued", "running") for j in _jobs.values()) >= MAX_ACTIVE:
            raise Busy("Too many scans are already waiting. Try again shortly.")
        while len(_jobs) >= MAX_JOBS:
            _jobs.pop(next(iter(_jobs)))
        _jobs[job_id] = {"id": job_id, "status": "queued", "progress": 0, "step": "Waiting",
                         "scan_id": None, "error": None}
    _pool.submit(_run, job_id, url)
    return job_id
