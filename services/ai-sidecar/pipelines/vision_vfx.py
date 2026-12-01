"""Neural Vision VFX pipeline (honest capability reporting when GPU models are absent)."""

from __future__ import annotations

from typing import Any, Dict


class VfxModelNotInstalledError(NotImplementedError):
    """Raised when optional GPU computer-vision models (SAM2/Depth/YOLO/RIFE) are not installed."""


def _unsupported_response(feature: str, detail: str) -> Dict[str, Any]:
    return {
        "supported": False,
        "error": "vfx_model_not_installed",
        "feature": feature,
        "detail": detail,
    }


class NeuralVisionVFXPipeline:
    """Honest stub for heavy GPU CV tasks until local inference weights are installed."""

    async def segment_subject_sam2(
        self,
        video_clip_path: str,
        feather_px: float = 2.0,
    ) -> Dict[str, Any]:
        return _unsupported_response(
            "sam2_rotoscope",
            "SAM 2.1 subject segmentation model weights are not installed in this environment.",
        )

    async def generate_3d_depth_parallax(
        self,
        image_path: str,
        camera_move: str = "slow-push-in-dof",
        duration_sec: float = 4.0,
    ) -> Dict[str, Any]:
        return _unsupported_response(
            "depth_3d_parallax",
            "Video-Depth-Anything model weights are not installed in this environment.",
        )

    async def auto_reframe_aspect_ratio(
        self,
        video_path: str,
        target_aspect: str = "9:16",
    ) -> Dict[str, Any]:
        return _unsupported_response(
            "auto_reframe",
            "YOLO11/MediaPipe face-tracking model is not installed in this environment.",
        )

    async def interpolate_slowmo_rife(
        self,
        video_path: str,
        multiplier: int = 4,
    ) -> Dict[str, Any]:
        return _unsupported_response(
            "rife_slowmo",
            "Practical-RIFE optical flow weights are not installed in this environment.",
        )
