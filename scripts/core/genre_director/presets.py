"""Load and validate the Framework v10 genre presets."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

GENRE_PRESET_DIR = Path(__file__).resolve().parents[3] / "presets" / "genres"
V10_SHOT_KINDS = frozenset({
    "graded_footage",
    "alpha_overlay_stage",
    "smooth_still_stage",
    "two_clock_card_stage",
    "corkboard_canvas_stage",
    "kinetic_beat_montage",
    "clean_device_3d",
    "animated_svg_stage",
    "tilted_document_spotlight",
    "animated_map_stage",
    "data_story_chart",
    "hero_video_slot",
    "progressive_architecture_stage",
    "shiki_code_diff_stage",
    "benchmark_matrix_stage",
    "visual_explainer_stage",
    "paper_cutout_puppet_stage",
    "torn_paper_collage_stage",
    "cutting_mat_evidence_stage",
    "editorial_line_chart_stage",
    "paper_diorama_stage",
    "svg_puppet_stage",
    "kurz_vector_stage",
    "openbone_rig_stage",
    "godot_world_stage",
})


def validate_genre_preset(preset: dict[str, Any], *, expected_id: str | None = None) -> None:
    if not isinstance(preset, dict):
        raise ValueError("A genre preset must be a JSON object")
    genre_id = preset.get("genreId")
    if not isinstance(genre_id, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", genre_id):
        raise ValueError("genreId must be a lowercase, hyphen-separated identifier")
    if expected_id is not None and genre_id != expected_id:
        raise ValueError(f"genreId {genre_id!r} does not match preset filename {expected_id!r}")
    if not isinstance(preset.get("displayName"), str) or not preset["displayName"].strip():
        raise ValueError(f"{genre_id}: displayName must be a non-empty string")

    for field in ("artDirection", "mindset"):
        settings = preset.get(field)
        if not isinstance(settings, dict) or not all(
            isinstance(value, str) and value.strip() for value in settings.values()
        ):
            raise ValueError(f"{genre_id}: {field} must map settings to non-empty strings")

    lists = {}
    for field in ("allowedShotKinds", "forbiddenShotKinds", "forbidOverlayOnShotKinds"):
        values = preset.get(field, [])
        if not isinstance(values, list) or any(not isinstance(value, str) or not value for value in values):
            raise ValueError(f"{genre_id}: {field} must be a list of shot kinds")
        if len(values) != len(set(values)):
            raise ValueError(f"{genre_id}: {field} contains duplicate shot kinds")
        lists[field] = set(values)

    allowed = lists["allowedShotKinds"]
    if not allowed or allowed - V10_SHOT_KINDS:
        raise ValueError(f"{genre_id}: allowedShotKinds must contain only v10 cinema primitives")
    if allowed & lists["forbiddenShotKinds"]:
        raise ValueError(f"{genre_id}: allowedShotKinds and forbiddenShotKinds overlap")
    if lists["forbidOverlayOnShotKinds"] - allowed:
        raise ValueError(f"{genre_id}: overlay restrictions must reference allowed shot kinds")

    themes = preset.get("requiredStageThemes", {})
    if not isinstance(themes, dict) or set(themes) - allowed or any(
        not isinstance(theme, str) or not theme.strip() for theme in themes.values()
    ):
        raise ValueError(f"{genre_id}: requiredStageThemes must map allowed shot kinds to themes")


def load_genre_preset(genre_id: str, *, preset_dir: Path = GENRE_PRESET_DIR) -> dict[str, Any]:
    if not isinstance(genre_id, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", genre_id):
        raise ValueError(f"Invalid genre preset ID {genre_id!r}")
    preset = json.loads((preset_dir / f"{genre_id}.json").read_text(encoding="utf-8"))
    validate_genre_preset(preset, expected_id=genre_id)
    return preset
