"""Base protocol and registry for unified multi-engine 2D shot rendering."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class ShotRendererBackend(Protocol):
    name: str
    supported_shot_kinds: tuple[str, ...]

    def is_available(self) -> tuple[bool, str]:
        """Return (available, detail_or_install_hint)."""
        ...

    def supports(self, shot_kind: str, payload: dict[str, Any] | None = None) -> bool:
        ...

    def revision_hash(self) -> str:
        """Deterministic code revision included in per-shot SHA-256 cache keys."""
        ...

    def render_shot(
        self,
        shot: dict[str, Any],
        timeline: dict[str, Any],
        output_mp4: Path,
        *,
        fps: int,
        width: int,
        height: int,
        draft: bool = False,
        animatic: bool = False,
    ) -> dict[str, Any]:
        ...


class BackendRegistry:
    """Routes each compiled shot to the fastest capable native backend (or None -> Remotion fallback)."""

    def __init__(self) -> None:
        self._backends: list[ShotRendererBackend] = []

    def register(self, backend: ShotRendererBackend) -> None:
        self._backends = [b for b in self._backends if b.name != backend.name]
        self._backends.append(backend)

    def all_backends(self) -> list[ShotRendererBackend]:
        return list(self._backends)

    def resolve(
        self,
        shot: dict[str, Any],
        *,
        force_remotion: bool = False,
    ) -> ShotRendererBackend | None:
        from .lane_router import resolve_shot_lane

        if force_remotion or os.environ.get("STUDIO_FORCE_REMOTION") == "1":
            return None
        return resolve_shot_lane(shot, self, force_remotion=False).backend

    def health_report(self) -> dict[str, Any]:
        report: dict[str, Any] = {}
        for b in self._backends:
            ok, detail = b.is_available()
            report[b.name] = {
                "available": ok,
                "detail": detail,
                "shotKinds": list(b.supported_shot_kinds),
                "revision": b.revision_hash()[:12],
            }
        report["remotion"] = {
            "available": True,
            "detail": "Default fallback lane for documentary charts, docs, maps, code diffs & all legacy stages",
            "shotKinds": ["*"],
        }
        return report


_DEFAULT_REGISTRY: BackendRegistry | None = None


def default_registry() -> BackendRegistry:
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        from .godot_engine import GodotWorldBackend
        from .native_vector_engine import NativeVectorBackend
        from .openbone_engine import OpenBoneBackend

        reg = BackendRegistry()
        reg.register(NativeVectorBackend())
        reg.register(OpenBoneBackend())
        reg.register(GodotWorldBackend())
        _DEFAULT_REGISTRY = reg
    return _DEFAULT_REGISTRY
