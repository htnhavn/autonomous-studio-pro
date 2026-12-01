"""Technical Quality Control reviewer delegating to real FFprobe/FFmpeg inspection."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Dict, List

from media.probe import probe_media
from render.qc import run_technical_qc


class VLMCriticReviewer:
    """Evaluates rendered video files using real technical QC metrics (no synthetic scores)."""

    async def evaluate_render(
        self,
        video_path: str | Path,
        expected_duration: float | None = None,
        expected_width: int | None = None,
        expected_height: int | None = None,
        quality_threshold: float = 9.0,
    ) -> Dict[str, Any]:
        """Delegate render verification to render.qc.run_technical_qc and derive honest metrics."""
        resolved = Path(video_path)
        if not resolved.is_file() or resolved.stat().st_size == 0:
            qc = await asyncio.to_thread(
                run_technical_qc,
                resolved,
                float(expected_duration or 0.0),
                int(expected_width or 0),
                int(expected_height or 0),
            )
            return {
                "verified": False,
                "overallScore": 0.0,
                "passedQualityGate": False,
                "qc": qc,
                "warnings": qc["warnings"],
                "issues": [
                    {
                        "id": "err_file_missing",
                        "severity": "fatal",
                        "category": "missing-media",
                        "message": f"Rendered video does not exist or is empty: {resolved}",
                    }
                ],
                "verdict": "FAILED_MISSING_VIDEO",
            }

        exp_dur = expected_duration
        exp_w = expected_width
        exp_h = expected_height
        if exp_dur is None or exp_w is None or exp_h is None:
            try:
                meta = await asyncio.to_thread(probe_media, resolved)
                if exp_dur is None:
                    exp_dur = float(meta.get("duration") or 0.0)
                if exp_w is None:
                    exp_w = int(meta.get("width") or 0)
                if exp_h is None:
                    exp_h = int(meta.get("height") or 0)
            except Exception:
                exp_dur = float(exp_dur or 0.0)
                exp_w = int(exp_w or 0)
                exp_h = int(exp_h or 0)

        qc = await asyncio.to_thread(
            run_technical_qc,
            resolved,
            float(exp_dur),
            int(exp_w),
            int(exp_h),
        )

        score = 10.0 if qc["verified"] else 4.0
        if qc.get("videoCodec") is None:
            score -= 4.0
        if qc.get("audioCodec") is None:
            score -= 2.0
        mean_db = qc.get("meanVolumeDb")
        max_db = qc.get("maxVolumeDb")
        if mean_db is not None and mean_db <= -90.0:
            score -= 1.5
        if max_db is not None and max_db >= -0.1:
            score -= 0.5
        score -= 0.5 * len(qc.get("warnings") or [])
        overall_score = round(max(0.0, min(10.0, score)), 2)

        issues: List[Dict[str, Any]] = [
            {
                "id": f"qc_warn_{idx}",
                "severity": "error" if not qc["verified"] else "warning",
                "category": "technical-qc",
                "message": msg,
            }
            for idx, msg in enumerate(qc.get("warnings") or [], start=1)
        ]

        passed = bool(qc["verified"]) and overall_score >= float(quality_threshold)
        return {
            "verified": bool(qc["verified"]),
            "overallScore": overall_score,
            "passedQualityGate": passed,
            "qc": qc,
            "warnings": qc.get("warnings") or [],
            "issues": issues,
            "fileMetrics": {
                "path": str(resolved),
                "sizeBytes": qc.get("fileSizeBytes", 0),
                "durationSec": qc.get("durationSec", 0.0),
                "width": qc.get("width", 0),
                "height": qc.get("height", 0),
                "fps": qc.get("fps", 0.0),
                "videoCodec": qc.get("videoCodec"),
                "audioCodec": qc.get("audioCodec"),
            },
            "verdict": "TECHNICAL_QC_PASSED" if passed else "TECHNICAL_QC_FAILED",
        }

    async def review_timeline_cut(
        self,
        preview_video_path: str,
        iteration: int = 1,
        quality_threshold: float = 9.0,
    ) -> Dict[str, Any]:
        """Backward-compatible wrapper around evaluate_render with iteration metadata."""
        report = await self.evaluate_render(
            preview_video_path,
            quality_threshold=quality_threshold,
        )
        report["iteration"] = iteration
        return report
