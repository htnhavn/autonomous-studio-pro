"""Async background render job queue and lifecycle manager."""

from __future__ import annotations

import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal

from render.ffmpeg_compositor import compose_timeline, resolve_preset_resolution
from render.qc import run_technical_qc
from utils.binaries import EXPORTS_DIR, TMP_DIR, ensure_data_dirs

JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


@dataclass
class RenderJob:
    id: str
    status: JobStatus = "queued"
    progress: float = 0.0
    currentTimeSec: float = 0.0
    preset: str = "1080p_mp4_h264"
    fps: int = 30
    crf: int = 18
    burnCaptions: bool = True
    outputPath: str | None = None
    downloadUrl: str | None = None
    qcReport: dict[str, Any] | None = None
    error: str | None = None
    createdAt: float = field(default_factory=time.time)
    updatedAt: float = field(default_factory=time.time)
    completedAt: float | None = None
    cancel_requested: bool = False
    process_holder: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "jobId": self.id,
            "status": self.status,
            "progress": round(self.progress, 4),
            "currentTimeSec": round(self.currentTimeSec, 3),
            "preset": self.preset,
            "fps": self.fps,
            "crf": self.crf,
            "burnCaptions": self.burnCaptions,
            "outputPath": self.outputPath,
            "downloadUrl": self.downloadUrl,
            "qcReport": self.qcReport,
            "error": self.error,
            "createdAt": self.createdAt,
            "updatedAt": self.updatedAt,
            "completedAt": self.completedAt,
        }


class RenderJobManager:
    """ThreadPoolExecutor-backed render job manager with cancellation and QC."""

    def __init__(
        self,
        exports_dir: Path = EXPORTS_DIR,
        tmp_dir: Path = TMP_DIR,
        max_workers: int = 2,
    ) -> None:
        ensure_data_dirs()
        self.exports_dir = Path(exports_dir)
        self.tmp_dir = Path(tmp_dir)
        self.exports_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="render-job")
        self._lock = threading.RLock()
        self._jobs: dict[str, RenderJob] = {}

    def submit_job(
        self,
        snapshot: dict[str, Any],
        asset_path_resolver: Callable[[str], Path | None],
        preset: str = "1080p_mp4_h264",
        fps: int = 30,
        crf: int = 18,
        burn_captions: bool = True,
        output_name: str | None = None,
    ) -> RenderJob:
        job_id = f"render_{uuid.uuid4().hex[:12]}"
        safe_stem = (
            "".join(ch for ch in Path(output_name).stem if ch.isalnum() or ch in {"-", "_"})
            if output_name
            else job_id
        ) or job_id
        out_mp4 = self.exports_dir / f"{safe_stem}_{job_id}.mp4" if output_name else self.exports_dir / f"{job_id}.mp4"
        work_dir = self.tmp_dir / f"job_{job_id}"

        job = RenderJob(
            id=job_id,
            status="queued",
            preset=preset,
            fps=fps,
            crf=crf,
            burnCaptions=burn_captions,
            outputPath=str(out_mp4),
        )
        with self._lock:
            self._jobs[job_id] = job

        self._executor.submit(
            self._execute_job,
            job,
            snapshot,
            asset_path_resolver,
            out_mp4,
            work_dir,
        )
        return job

    def _execute_job(
        self,
        job: RenderJob,
        snapshot: dict[str, Any],
        asset_path_resolver: Callable[[str], Path | None],
        out_mp4: Path,
        work_dir: Path,
    ) -> None:
        with self._lock:
            if job.cancel_requested:
                job.status = "cancelled"
                job.updatedAt = time.time()
                return
            job.status = "running"
            job.updatedAt = time.time()

        def _on_progress(progress: float, cur_sec: float) -> None:
            with self._lock:
                if not job.cancel_requested:
                    job.progress = min(0.95, max(job.progress, progress * 0.95))
                    job.currentTimeSec = cur_sec
                    job.updatedAt = time.time()

        try:
            work_dir.mkdir(parents=True, exist_ok=True)
            expected_w, expected_h = resolve_preset_resolution(snapshot, job.preset)
            compose_meta = compose_timeline(
                snapshot=snapshot,
                asset_path_resolver=asset_path_resolver,
                out_mp4=out_mp4,
                preset=job.preset,
                fps=job.fps,
                crf=job.crf,
                burn_captions=job.burnCaptions,
                work_dir=work_dir,
                on_progress=_on_progress,
                process_holder=job.process_holder,
            )

            with self._lock:
                if job.cancel_requested:
                    job.status = "cancelled"
                    job.updatedAt = time.time()
                    out_mp4.unlink(missing_ok=True)
                    return

            qc = run_technical_qc(
                mp4_path=out_mp4,
                expected_duration=float(compose_meta["durationSec"]),
                expected_width=expected_w,
                expected_height=expected_h,
            )

            now = time.time()
            with self._lock:
                if job.cancel_requested:
                    job.status = "cancelled"
                    job.updatedAt = now
                    out_mp4.unlink(missing_ok=True)
                    return
                job.status = "completed"
                job.progress = 1.0
                job.currentTimeSec = float(compose_meta["durationSec"])
                job.qcReport = qc
                job.downloadUrl = f"/api/render/jobs/{job.id}/download"
                job.updatedAt = now
                job.completedAt = now
        except Exception as exc:
            now = time.time()
            with self._lock:
                if job.cancel_requested:
                    job.status = "cancelled"
                    job.error = None
                else:
                    job.status = "failed"
                    job.error = str(exc)
                job.updatedAt = now
            out_mp4.unlink(missing_ok=True)
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    def get_job(self, job_id: str) -> RenderJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(self) -> list[RenderJob]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.createdAt, reverse=True)

    def cancel_job(self, job_id: str) -> RenderJob | None:
        proc = None
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.status in {"completed", "failed", "cancelled"}:
                return job
            job.cancel_requested = True
            job.status = "cancelled"
            job.updatedAt = time.time()
            proc = job.process_holder.get("proc")

        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        return job

    def shutdown(self, wait: bool = False) -> None:
        self._executor.shutdown(wait=wait)
