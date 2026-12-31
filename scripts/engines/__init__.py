"""Unified Multi-Engine 2D Animation Backend Registry (v30.0).

All 4 rendering lanes share one atomic shot contract:
  Input:  (shot_spec, timeline, output_mp4, fps, width, height, draft)
  Output: CFR yuv420p bt709 MP4 with exact frame count for lossless FFmpeg concat.

Lanes:
  - Lane A (`native-vector`): resvg-py (Rust) + PIL/NumPy + FFmpeg HW stdin pipe (0 Chromium!)
  - Lane B (`open-bone`):     UXCentury/open-bone headless CLI for weighted-mesh IK & state machines
  - Lane C (`godot-4`):       Godot 4 headless --write-movie for MultiMesh/GPUParticles/2D bloom/physics
  - Lane D (`remotion`):      Existing packages/video-v5 Chromium renderer for charts/docs/maps/code
"""
from __future__ import annotations

from .base import BackendRegistry, ShotRendererBackend, default_registry
from .godot_engine import GodotWorldBackend
from .lane_router import (
    STACK_CATALOG,
    LaneDecision,
    plan_project_lanes,
    recommend_stack_for_prompt,
    resolve_shot_lane,
)
from .native_vector_engine import NativeVectorBackend
from .openbone_engine import OpenBoneBackend

__all__ = [
    "BackendRegistry",
    "ShotRendererBackend",
    "NativeVectorBackend",
    "OpenBoneBackend",
    "GodotWorldBackend",
    "STACK_CATALOG",
    "LaneDecision",
    "recommend_stack_for_prompt",
    "resolve_shot_lane",
    "plan_project_lanes",
    "default_registry",
]
