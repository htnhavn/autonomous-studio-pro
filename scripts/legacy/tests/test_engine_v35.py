"""Comprehensive tests for Autonomous Studio Pro Engine v3.5 upgrades.

Covers cross-platform fonts, portable paths, clause-aware captions, subpixel Ken Burns,
semantic asset ranking, strict 3D model matching, watertight 3D SSAA + declarative geometry,
continuous audioGroup beat-sync, video B-roll frame playback, cinema transitions,
quality audit linter, and E2E probe/MP4 render verification.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
SIDECAR_DIR = REPO_ROOT / "services" / "ai-sidecar"

for p in (str(SCRIPTS_DIR), str(SIDECAR_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from pipelines.asset_hunter import score_candidate_relevance
from pipelines.model3d_hunter import Free3DModelHunter
from studio_common import (
    animate_numeric_label,
    build_caption_chunks,
    ken_burns_affine,
    load_studio_font,
    load_video_broll_frame,
    measure_styled_words,
    resolve_portable_path,
    select_caption_chunk,
    to_portable_path,
)
from model3d_renderer import _cluster_simplify_mesh, render_3d_turntable_rgba
from editorial_doc_renderer import render_editorial_doc_frame
from sketch_essay_renderer import render_sketch_essay_frame
import studio_render_engine as engine


@dataclass
class _Word:
    word: str
    start_sec: float
    end_sec: float
    is_keyword: bool = False


def test_cross_platform_fonts_and_vietnamese_rendering() -> None:
    for style in ("regular", "bold", "serif", "mono", "display"):
        font = load_studio_font(style, 26)
        # Ensure we loaded a real FreeType font (not tiny bitmap default)
        assert hasattr(font, "path") or getattr(font, "size", 0) >= 20
        img = Image.new("RGB", (400, 80), (20, 20, 24))
        d = ImageDraw.Draw(img)
        w = d.textlength("Tiếng Việt có dấu chuẩn 100%", font=font)
        assert w > 120


def test_portable_path_normalization_and_cross_os_salvage(tmp_path: Path) -> None:
    cache_file = REPO_ROOT / "cache" / "_test_portable_check.tmp"
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text("ok", encoding="utf-8")
    try:
        rel = to_portable_path(cache_file, REPO_ROOT)
        assert rel == "cache/_test_portable_check.tmp"
        assert resolve_portable_path(rel, REPO_ROOT) == cache_file
        # Salvage foreign Windows absolute path pointing inside cache/
        win_legacy = r"E:\Codes\autonomous-studio-pro\cache\_test_portable_check.tmp"
        assert resolve_portable_path(win_legacy, REPO_ROOT) == cache_file
    finally:
        cache_file.unlink(missing_ok=True)


def test_clause_aware_caption_chunking_and_exact_width() -> None:
    words = [
        _Word("Nếu", 0.0, 0.2),
        _Word("nhà", 0.2, 0.4),
        _Word("máy", 0.4, 0.6),
        _Word("ngừng,", 0.6, 0.9),
        _Word("mọi", 0.95, 1.15),
        _Word("thứ", 1.15, 1.35),
        _Word("đóng", 1.35, 1.6),
        _Word("băng.", 1.6, 1.9),
    ]
    chunks = build_caption_chunks(words, max_words=6, max_chars=36)
    assert chunks == [(0, 4), (4, 8)]

    chunk, active = select_caption_chunk(words, 1.2)
    assert [w.word for w in chunk] == ["mọi", "thứ", "đóng", "băng."]
    assert active == 1

    img = Image.new("RGB", (600, 100), (0, 0, 0))
    d = ImageDraw.Draw(img)
    reg_f = load_studio_font("regular", 24)
    bold_f = load_studio_font("bold", 24)
    total_w, measured = measure_styled_words(d, chunk, active, reg_f, bold_f)
    assert len(measured) == 4
    assert total_w >= d.textlength(" ".join(w.word for w in chunk), font=reg_f) - 1.0


def test_numeric_countup_and_subpixel_ken_burns() -> None:
    assert animate_numeric_label("180 Tấn", 0.5) == "90 Tấn"
    assert animate_numeric_label("100.000", 0.5) == "50.000"
    assert animate_numeric_label("99.9%", 1.0) == "99.9%"
    # Calendar years should not count up from 0
    assert animate_numeric_label("1984", 0.5) == "1984"

    src = Image.new("RGB", (640, 360), (40, 100, 180))
    out = ken_burns_affine(src, 320, 180, 0.45, motion="zoom-in", tone="sepia")
    assert out.size == (320, 180)
    assert out.mode == "RGB"


def test_semantic_asset_ranking_penalizes_plaques_and_mismatches() -> None:
    good = score_candidate_relevance(
        "cleanroom semiconductor fabrication laboratory",
        "Semiconductor cleanroom fabrication facility",
        "Engineers working inside cleanroom",
        width=1600,
        height=900,
        prefer_landscape=True,
        provider="wikimedia-commons",
    )
    plaque = score_candidate_relevance(
        "cleanroom semiconductor fabrication laboratory",
        "Elliott Brothers Ltd 1854 historical plaque sign",
        "Close up text inscription on metal plaque",
        width=1600,
        height=900,
        prefer_landscape=True,
        provider="wikipedia",
    )
    portrait_wrong = score_candidate_relevance(
        "cleanroom semiconductor fabrication laboratory",
        "Modern glass university building exterior",
        "London architecture",
        width=600,
        height=1200,
        prefer_landscape=True,
        provider="wikipedia",
    )
    assert good > plaque + 6.0
    assert good > portrait_wrong + 6.0


def test_3d_hunter_never_forces_offtopic_models(tmp_path: Path) -> None:
    hunter = Free3DModelHunter(cache_dir=str(tmp_path))
    hunter._polyhaven_index = {}  # offline deterministic check
    assert hunter._search_khronos("semiconductor mirror optics laser")[0] is None
    assert hunter._search_khronos("global supply chain precision mechanics")[0] is None
    # Literal match still succeeds
    match_cam, score_cam = hunter._search_khronos("vintage antique camera photography")
    assert match_cam is not None and match_cam["id"] == "AntiqueCamera" and score_cam >= 4


def test_watertight_3d_simplification_and_declarative_geometry() -> None:
    import trimesh

    sphere = trimesh.creation.icosphere(subdivisions=4, radius=1.0)
    verts = np.asarray(sphere.vertices, dtype=np.float32)
    faces = np.asarray(sphere.faces, dtype=np.int32)
    colors = np.full((len(faces), 3), [120, 180, 220], dtype=np.float32)
    assert len(faces) > 3000

    sv, sf, sc = _cluster_simplify_mesh(verts, faces, colors, max_faces=1200)
    assert 60 <= len(sf) <= 1800
    assert len(sc) == len(sf)
    # Zero degenerate faces
    assert np.all((sf[:, 0] != sf[:, 1]) & (sf[:, 1] != sf[:, 2]) & (sf[:, 2] != sf[:, 0]))

    # Render declarative geometry primitives with 2x SSAA
    geom = [
        {"shape": "cylinder", "radius": 0.75, "height": 0.14, "pos": [0, 0, -0.2], "color": "#38BDF8"},
        {"shape": "cone", "radius": 0.3, "height": 0.5, "pos": [0, 0, 0.25], "color": "#F59E0B"},
    ]
    rgba = render_3d_turntable_rgba("procedural:globe", width=320, height=240, geometry=geom, ssaa=2)
    assert rgba.size == (320, 240)
    assert rgba.mode == "RGBA"
    # Non-empty rendered alpha pixels
    assert np.asarray(rgba)[..., 3].max() > 200


def test_continuous_audio_group_splitting_and_quality_audit() -> None:
    brief = {
        "schemaVersion": "2.0.0",
        "meta": {
            "title": "Test Doc",
            "genreKit": "editorial-documentary",
            "language": "vi",
            "widthPx": 640,
            "heightPx": 360,
            "fps": 15,
            "targetDurationSec": 10,
        },
        "scenes": [
            {
                "id": "s1",
                "audioGroup": "beat-1",
                "narration": "Một câu mở đầu liên mạch",
                "docScene": {"layout": "hero-hook", "theme": "obsidian", "title": "Tiêu Đề Một"},
            },
            {
                "id": "s2",
                "audioGroup": "beat-1",
                "narration": "được cắt hình chính xác theo từng từ.",
                "docScene": {
                    "layout": "data-chart",
                    "theme": "navy",
                    "chartType": "stacked",
                    "title": "Biểu Đồ Không Đơn Vị",
                    "series": [{"name": "A", "color": "cyan"}],
                    "columns": [{"label": "2025", "values": [10]}],
                },
            },
        ],
    }
    assert engine.validate_brief(brief) == []
    warnings = engine.audit_brief_quality(brief)
    assert any("missing explicit `unit`" in w for w in warnings)

    compiled = engine.compile_brief(brief)
    groups = engine._group_audio_beats(compiled.scenes)
    assert len(groups) == 1 and len(groups[0]) == 2

    # Simulate exact TTS word timings across the 2-scene group
    fake_words = [
        {"word": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
        for i, w in enumerate("Một câu mở đầu liên mạch được cắt hình chính xác theo từng từ.".split())
    ]
    sliced = engine._split_group_timings(groups[0], spoken_sec=4.5, raw_words=fake_words, group_start_sec=0.0, lead_in_sec=0.05, end_pause_sec=0.20)
    assert len(sliced) == 2
    # Zero gap between s1 end and s2 start inside the audioGroup!
    assert abs(sliced[1].start_sec - sliced[0].end_sec) < 0.01
    assert len(sliced[0].words) == 6
    assert len(sliced[1].words) == 8


def test_video_broll_playback_and_transitions_e2e(tmp_path: Path) -> None:
    ffmpeg = engine.find_ffmpeg()
    if not ffmpeg:
        pytest.skip("ffmpeg not installed")

    # Generate a real 1.5s synthetic MP4 B-roll clip
    broll_mp4 = tmp_path / "broll_sample.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=duration=1.5:size=320x180:rate=15",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(broll_mp4),
        ],
        check=True,
    )
    vf = load_video_broll_frame(str(broll_mp4), t_scene=0.5, extract_fps=10)
    assert vf is not None and vf.size[0] >= 320

    brief = {
        "schemaVersion": "2.0.0",
        "meta": {
            "title": "Smoke E2E",
            "genreKit": "editorial-documentary",
            "language": "vi",
            "widthPx": 640,
            "heightPx": 360,
            "fps": 12,
            "targetDurationSec": 4,
        },
        "audio": {"voice": {"provider": "none"}, "music": {"gainDb": -18, "duckAmountDb": -14}, "autoSfx": "restrained"},
        "scenes": [
            {
                "id": "s1",
                "durationSec": 1.6,
                "narration": "Cảnh mở đầu chạy video B-Roll thật mượt mà.",
                "docScene": {
                    "layout": "hero-hook",
                    "theme": "obsidian",
                    "chapter": "CHƯƠNG 01",
                    "title": "KIỂM THỬ VIDEO B-ROLL",
                    "statBadge": "100%",
                    "asset": {"source": "video", "path": str(broll_mp4), "citation": "Video: Test"},
                },
            },
            {
                "id": "s2",
                "durationSec": 1.6,
                "narration": "Chuyển cảnh mượt sang giao diện nền sáng.",
                "transitionIn": {"type": "dip-to-black", "durationSec": 0.3},
                "docScene": {
                    "layout": "story-flow",
                    "theme": "paper",
                    "eyebrow": "TIẾN TRÌNH",
                    "title": "BA BƯỚC XỬ LÝ",
                    "steps": [
                        {"year": "01", "label": "Săn tư liệu", "detail": "Ảnh và video thật"},
                        {"year": "02", "label": "Dựng khung", "detail": "Chuyển động mượt"},
                        {"year": "03", "label": "Xuất bản", "detail": "Chuẩn H.264 AAC"},
                    ],
                    "takeaway": "Hoàn thiện quy trình tự động.",
                },
            },
        ],
    }
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")

    # Probe contact sheet
    probe_dir = tmp_path / "probe"
    probe_res = engine.render_probe_frames(brief_path, probe_dir, frames_per_scene=1)
    assert probe_res["ok"] is True
    assert Path(probe_res["contactSheetPath"]).exists()

    # Render actual MP4 (with procedural music bed + restrained SFX)
    out_mp4 = tmp_path / "master.mp4"
    res = engine.render_brief(brief_path, out_mp4, with_audio=True, workers=1)
    assert res["ok"] is True
    assert out_mp4.exists() and out_mp4.stat().st_size > 15_000
    assert res["scenes"] == 2

    # Verify sketch renderer also renders cleanly on macOS/Linux/Windows
    sketch_scene = {
        "id": "sk1",
        "narration": "Kiểm tra nét vẽ tay và phụ đề chuẩn tiếng Việt.",
        "sketchScene": {
            "template": "bar-compare",
            "mood": "cream",
            "title": "So Sánh Hai Kịch Bản",
            "bars": [
                {"label": "Phương án A", "total": 90, "segments": [{"value": 50, "color": "green"}, {"value": 40, "color": "red"}]},
                {"label": "Phương án B", "total": 40, "segments": [{"value": 40, "color": "green"}]},
            ],
            "thresholdValue": 45,
            "thresholdLabel": "ngang ngửa",
        },
    }
    sk_frame = render_sketch_essay_frame(sketch_scene, [], 1.0, 1.0, 0.75, 640, 360)
    assert sk_frame.size == (640, 360)


def test_character_rig_auto_cut_and_voice_reactive_animation(tmp_path: Path) -> None:
    """Verify zero-hardcode AI character background removal, 5-part limb segmentation, and 30fps animation."""
    from character_rig_engine import (
        auto_segment_character_rig,
        extract_foreground_rgba,
        render_rigged_character_rgba,
    )

    # Synthesize a clean front-facing character sprite on a solid chroma green (#00FF66) backdrop
    # with clearly separated head, torso, left arm, right arm, and legs.
    char_img = Image.new("RGB", (320, 480), (0, 255, 102))
    d = ImageDraw.Draw(char_img)
    # Head
    d.ellipse([115, 36, 205, 130], fill=(242, 204, 174), outline=(30, 34, 42), width=4)
    # Neck
    d.rectangle([148, 128, 172, 152], fill=(242, 204, 174))
    # Torso (lab coat)
    d.rounded_rectangle([108, 150, 212, 315], radius=16, fill=(236, 240, 248), outline=(36, 48, 68), width=4)
    # Left arm (separated clearly to viewer left)
    d.polygon([(104, 162), (76, 172), (52, 292), (82, 298), (104, 215)], fill=(224, 232, 244), outline=(36, 48, 68))
    # Right arm (separated clearly to viewer right)
    d.polygon([(216, 162), (244, 172), (268, 292), (238, 298), (216, 215)], fill=(224, 232, 244), outline=(36, 48, 68))
    # Legs
    d.rectangle([118, 312, 152, 446], fill=(38, 48, 72))
    d.rectangle([168, 312, 202, 446], fill=(38, 48, 72))

    sprite_path = tmp_path / "ai_scientist.png"
    char_img.save(sprite_path, format="PNG")

    fg = extract_foreground_rgba(char_img)
    fg_arr = np.asarray(fg)
    # Corners must be cleanly keyed transparent while center torso stays solid opaque
    assert fg_arr[2, 2, 3] == 0
    assert fg_arr[220, 160, 3] > 240

    rig = auto_segment_character_rig(sprite_path, cache_root=tmp_path / "rigs", force=True)
    assert {"head", "torso", "left_arm", "right_arm", "legs"}.issubset(set(rig.parts.keys()))
    assert rig.neck_pivot[1] < rig.hip_pivot[1]
    assert rig.left_shoulder[0] < rig.right_shoulder[0]

    # Render animated frames with different moveSets & voice amplitudes — frames must differ (real limb animation!)
    f_quiet = render_rigged_character_rgba(rig, target_height=320, t_scene=0.2, move_set="talk-explain-gestures", voice_amp=0.1)
    f_loud = render_rigged_character_rgba(rig, target_height=320, t_scene=0.65, move_set="point-at-chart-high", voice_amp=0.95)
    assert f_quiet.mode == "RGBA" and f_loud.mode == "RGBA"
    assert np.asarray(f_loud)[..., 3].max() > 220
    # Ensure animation visibly moves pixels across time/moveSet
    min_w = min(f_quiet.width, f_loud.width)
    min_h = min(f_quiet.height, f_loud.height)
    diff = np.abs(np.asarray(f_quiet)[:min_h, :min_w, :3].astype(np.float32) - np.asarray(f_loud)[:min_h, :min_w, :3].astype(np.float32)).mean()
    assert diff > 1.0

    # Render new Engine v4.0 layouts (`chapter-rehook` + `narrator-stage`) with rigged narrator & openLoop
    nar_default = {"imagePath": str(sprite_path), "show": False, "scale": 0.42}
    rehook_scene = {
        "id": "rh1",
        "pacingMode": "hook-punch",
        "openLoop": "TẠI SAO 99% BỎ QUA?",
        "narrator": {"show": True, "side": "right", "moveSet": "excited-hook"},
        "docScene": {
            "layout": "chapter-rehook",
            "theme": "obsidian",
            "chapter": "CHƯƠNG 01 · CÚ LẬT",
            "title": "ĐIỀU KHÔNG AI NÓI CHO BẠN BIẾT?",
            "subtitle": "Bí mật ẩn dưới lớp bề mặt tưởng chừng quen thuộc",
        },
    }
    fr1 = render_editorial_doc_frame(rehook_scene, [], 0.15, 0.15, 0.25, 640, 360, voice_amp=0.85, default_narrator=nar_default)
    assert fr1.size == (640, 360)

    stage_scene = {
        "id": "ns1",
        "pacingMode": "twist-drop",
        "musicDrop": True,
        "docScene": {
            "layout": "narrator-stage",
            "theme": "navy",
            "narratorSide": "left",
            "eyebrow": "CÚ LẬT ĐỊA CHÍNH TRỊ",
            "title": "TỬ HUYỆT CHÍ MẠNG",
            "stat": "72 Giờ",
            "bullets": ["Một sự cố nhỏ có thể lan toàn hệ thống", "Tốc độ phục hồi cực kỳ giới hạn"],
        },
    }
    fr2 = render_editorial_doc_frame(stage_scene, [], 1.0, 0.5, 0.5, 640, 360, voice_amp=0.72, default_narrator=nar_default)
    assert fr2.size == (640, 360)

    # Verify new retention SFX (`riser` and `boom`) synthesize non-silent waveforms
    for kind in ("riser", "boom"):
        sfx = engine.synthesize_sfx(kind, sr=44100)
        assert sfx.size > 4000 and float(np.max(np.abs(sfx))) > 0.1


def test_character_multipose_decisive_beats_and_zero_armpit_slivers(tmp_path: Path) -> None:
    """Verify multi-pose sprite state machine, squash-stretch beat pop, 2-joint clean cut (zero jacket slivers), and zero arm-flapping."""
    from character_rig_engine import (
        _evaluate_narrator_motion,
        auto_segment_character_rig,
        evaluate_pose_state_machine,
        render_narrator_character_rgba,
    )

    # 1. Build a synthetic character with flared jacket hem & separated legs (catches old armpit-sliver bug!)
    coat_img = Image.new("RGB", (320, 480), (0, 255, 102))
    cd = ImageDraw.Draw(coat_img)
    cd.ellipse([120, 34, 200, 124], fill=(242, 204, 174), outline=(25, 30, 38), width=3)
    cd.rectangle([150, 122, 170, 146], fill=(242, 204, 174))
    # Flared jacket hem wider at bottom (x=96..224 at y=280) than armpit waist (x=116..204 at y=195)
    cd.polygon([(112, 146), (208, 146), (204, 205), (224, 308), (96, 308), (116, 205)], fill=(28, 54, 96), outline=(18, 28, 44))
    # Separated arms angled out from shoulder
    cd.polygon([(110, 154), (82, 166), (48, 282), (76, 290), (108, 198)], fill=(28, 54, 96), outline=(18, 28, 44))
    cd.polygon([(210, 154), (238, 166), (272, 282), (244, 290), (212, 198)], fill=(28, 54, 96), outline=(18, 28, 44))
    # Separated trouser legs
    cd.rectangle([118, 306, 152, 446], fill=(35, 42, 58))
    cd.rectangle([168, 306, 202, 446], fill=(35, 42, 58))

    coat_path = tmp_path / "jacket_host.png"
    coat_img.save(coat_path, format="PNG")
    rig = auto_segment_character_rig(coat_path, cache_root=tmp_path / "rigs", force=True)
    assert {"head", "torso", "left_arm", "right_arm", "legs", "left_upper_arm", "left_forearm", "right_upper_arm", "right_forearm"}.issubset(set(rig.parts.keys()))

    # Left arm must NOT steal pixels from the flared jacket hem / inner trouser column!
    l_arm_arr = np.asarray(rig.parts["left_arm"].image)
    l_arm_x0 = int(round(rig.left_shoulder[0] - rig.parts["left_arm"].pivot_local[0]))
    l_arm_y0 = int(round(rig.left_shoulder[1] - rig.parts["left_arm"].pivot_local[1]))
    # Check lower-right corner of left_arm bbox at jacket hem level: must remain transparent
    hem_y_local = int(rig.hip_pivot[1] - l_arm_y0 - 10)
    inner_x_local = int(rig.width * 0.36 - l_arm_x0)
    if 0 <= hem_y_local < l_arm_arr.shape[0] and 0 <= inner_x_local < l_arm_arr.shape[1]:
        assert int(l_arm_arr[hem_y_local, inner_x_local:, 3].max()) < 20

    # Verify zero continuous 30fps arm-flapping during steady hold phase (t=1.2s vs t=1.9s)
    hold_a = _evaluate_narrator_motion("point-at-chart-high", 1.2, 0.7)
    hold_b = _evaluate_narrator_motion("point-at-chart-high", 1.9, 0.7)
    assert abs(float(hold_a["right_upper_deg"]) - float(hold_b["right_upper_deg"])) < 3.0
    assert abs(float(hold_a["left_upper_deg"]) - float(hold_b["left_upper_deg"])) < 3.0

    # 2. Multi-pose sprite dictionary + decisive poseBeats + 2x2 poseGrid
    poses_dir = tmp_path / "poses"
    poses_dir.mkdir()
    pose_colors = {"idle": (56, 189, 248), "think": (245, 158, 11), "point": (16, 185, 129), "shock": (239, 68, 68)}
    pose_paths: dict[str, str] = {}
    for pname, col in pose_colors.items():
        pimg = Image.new("RGB", (240, 360), (0, 255, 102))
        pd = ImageDraw.Draw(pimg)
        pd.ellipse([85, 28, 155, 98], fill=(240, 200, 170))
        pd.rounded_rectangle([72, 106, 168, 250], radius=12, fill=col)
        if pname == "point":
            pd.rectangle([168, 118, 224, 146], fill=col)
        elif pname == "shock":
            pd.rectangle([28, 86, 72, 126], fill=col)
            pd.rectangle([168, 86, 212, 126], fill=col)
        pd.rectangle([82, 248, 114, 340], fill=(32, 38, 52))
        pd.rectangle([126, 248, 158, 340], fill=(32, 38, 52))
        pp = poses_dir / f"{pname}.png"
        pimg.save(pp, format="PNG")
        pose_paths[pname] = str(pp)

    beats = [{"atProgress": 0.0, "pose": "think"}, {"atProgress": 0.42, "pose": "point"}]
    sm_before = evaluate_pose_state_machine(0.8, 0.25, 3.2, "talk-explain-gestures", beats, list(pose_paths.keys()))
    sm_switch = evaluate_pose_state_machine(1.42, 0.44, 3.2, "talk-explain-gestures", beats, list(pose_paths.keys()))
    sm_settled = evaluate_pose_state_machine(2.6, 0.80, 3.2, "talk-explain-gestures", beats, list(pose_paths.keys()))
    assert sm_before["cur_pose"] == "think" and sm_before["blend"] == 1.0
    assert sm_switch["cur_pose"] == "point" and sm_switch["prev_pose"] == "think"
    assert 0.0 < sm_switch["blend"] < 1.0
    assert sm_switch["pop_sy"] > 1.01
    assert sm_settled["cur_pose"] == "point" and abs(sm_settled["pop_sy"] - 1.0) < 0.005

    nar_multi = {"poses": pose_paths, "poseBeats": beats, "cartoonFps": 12, "show": True}
    fr_think = render_narrator_character_rgba(nar_multi, 240, 0.6, scene_p=0.20, scene_duration=3.2, voice_amp=0.6)
    fr_point = render_narrator_character_rgba(nar_multi, 240, 2.2, scene_p=0.72, scene_duration=3.2, voice_amp=0.6)
    assert fr_think is not None and fr_point is not None
    mw, mh = min(fr_think.width, fr_point.width), min(fr_think.height, fr_point.height)
    diff_pose = np.abs(np.asarray(fr_think)[:mh, :mw, :3].astype(np.float32) - np.asarray(fr_point)[:mh, :mw, :3].astype(np.float32)).mean()
    assert diff_pose > 4.0

    # Verify poseGrid slicing works cleanly too
    sheet = Image.new("RGB", (480, 720), (0, 255, 102))
    for idx, pname in enumerate(("idle", "explain", "point", "shock")):
        tile = Image.open(pose_paths[pname] if pname in pose_paths else pose_paths["think"])
        r, c = divmod(idx, 2)
        sheet.paste(tile, (c * 240, r * 360))
    sheet_path = tmp_path / "sheet.png"
    sheet.save(sheet_path, format="PNG")
    fr_grid = render_narrator_character_rgba(
        {"poseGrid": {"path": str(sheet_path), "cols": 2, "rows": 2, "names": ["idle", "explain", "point", "shock"]}},
        220,
        1.5,
        scene_p=0.6,
        scene_duration=3.0,
        move_set="point-at-chart-high",
    )
    assert fr_grid is not None and np.asarray(fr_grid)[..., 3].max() > 200


def test_hook_montage_and_layered_annotations(tmp_path: Path) -> None:
    """Verify `hook-montage` multi-asset cuts, `annotations` (`circle`, `arrow`, `callout`, `crossout`), and dynamic layouts."""
    a_paths: list[str] = []
    for idx, col in enumerate(((190, 42, 42), (38, 120, 210), (218, 148, 28))):
        im = Image.new("RGB", (640, 360), col)
        d = ImageDraw.Draw(im)
        d.ellipse([180 + idx * 40, 80, 340 + idx * 40, 240], fill=(245, 248, 252))
        p = tmp_path / f"montage_{idx}.jpg"
        im.save(p, quality=92)
        a_paths.append(str(p))

    montage_scene = {
        "id": "hm1",
        "durationSec": 3.0,
        "pacingMode": "hook-punch",
        "narration": "Ba cú cắt nhanh liên tiếp tạo hook thị giác mạnh mẽ.",
        "docScene": {
            "layout": "hook-montage",
            "theme": "obsidian",
            "chapter": "MỞ ĐẦU",
            "title": "SỰ THẬT BỊ CHE GIẤU: CON SỐ GÂY SỐC?",
            "subtitle": "Cắt chớp đa tư liệu kết hợp kinetic headline slam",
            "statBadge": "99%",
            "cutDurationSec": 0.95,
            "montageAssets": [
                {"source": "web", "path": a_paths[0], "citation": "Clip 1"},
                {"source": "web", "path": a_paths[1], "citation": "Clip 2"},
                {"source": "web", "path": a_paths[2], "citation": "Clip 3"},
            ],
        },
    }
    f_cut0 = render_editorial_doc_frame(montage_scene, [], 0.25, 0.25, 0.08, 640, 360, scene_duration=3.0)
    f_cut1 = render_editorial_doc_frame(montage_scene, [], 1.25, 1.25, 0.42, 640, 360, scene_duration=3.0)
    f_cut2 = render_editorial_doc_frame(montage_scene, [], 2.25, 2.25, 0.75, 640, 360, scene_duration=3.0)
    assert f_cut0.size == (640, 360)
    diff_01 = np.abs(np.asarray(f_cut0, dtype=np.float32) - np.asarray(f_cut1, dtype=np.float32)).mean()
    diff_12 = np.abs(np.asarray(f_cut1, dtype=np.float32) - np.asarray(f_cut2, dtype=np.float32)).mean()
    assert diff_01 > 10.0 and diff_12 > 10.0

    # Verify layered `annotations` (circle, arrow, callout, crossout) animate on at their scheduled progress
    base_scene = {
        "id": "ann1",
        "durationSec": 4.0,
        "narration": "Vòng khoanh, mũi tên, chú thích và gạch chéo bác bỏ.",
        "docScene": {
            "layout": "photo-cutin",
            "theme": "paper",
            "eyebrow": "KIỂM CHỨNG",
            "title": "PHÂN TÍCH CHI TIẾT",
            "asset": {"source": "web", "path": a_paths[1], "citation": "Source"},
            "bullets": ["Điểm dữ liệu quan trọng nhất"],
            "annotations": [
                {"type": "circle", "x": 0.30, "y": 0.48, "rx": 0.12, "ry": 0.14, "label": "Tâm điểm", "atProgress": 0.25},
                {"type": "arrow", "from": [0.22, 0.74], "to": [0.36, 0.50], "label": "Xem ở đây", "atProgress": 0.30},
                {"type": "callout", "x": 0.65, "y": 0.32, "text": "Chú thích nổi", "atProgress": 0.38},
                {"type": "crossout", "x": 0.72, "y": 0.62, "w": 0.18, "label": "Sai lầm", "atProgress": 0.45},
            ],
        },
    }
    fr_pre = render_editorial_doc_frame(base_scene, [], 0.40, 0.40, 0.10, 640, 360, scene_duration=4.0)
    # Remove annotations from copy to isolate pure annotation delta at p=0.72
    no_ann_scene = json.loads(json.dumps(base_scene))
    no_ann_scene["docScene"]["annotations"] = []
    fr_plain = render_editorial_doc_frame(no_ann_scene, [], 2.88, 2.88, 0.72, 640, 360, scene_duration=4.0)
    fr_ann = render_editorial_doc_frame(base_scene, [], 2.88, 2.88, 0.72, 640, 360, scene_duration=4.0)
    assert fr_pre.size == (640, 360)
    ann_delta = np.abs(np.asarray(fr_ann, dtype=np.float32) - np.asarray(fr_plain, dtype=np.float32)).mean()
    assert ann_delta > 2.0

    # Verify upgraded split-evidence & story-flow render cleanly
    split_scene = {
        "id": "sp1",
        "docScene": {
            "layout": "split-evidence",
            "theme": "obsidian",
            "title": "ĐỐI CHIẾU HAI NGUỒN",
            "left": {"title": "Bên A", "stat": "12%", "asset": {"path": a_paths[0]}},
            "right": {"title": "Bên B", "stat": "88%", "asset": {"path": a_paths[2]}},
        },
    }
    assert render_editorial_doc_frame(split_scene, [], 1.0, 1.0, 0.55, 640, 360).size == (640, 360)


def test_cinematic_transitions_and_smart_variety_scheduler() -> None:
    """Verify all new motion-blur/geometric transitions and non-repeating Smart Variety Scheduler."""
    prev = Image.new("RGB", (320, 180), (24, 36, 62))
    ImageDraw.Draw(prev).rectangle([30, 30, 140, 140], fill=(235, 90, 70))
    cur = Image.new("RGB", (320, 180), (242, 236, 224))
    ImageDraw.Draw(cur).ellipse([160, 40, 280, 150], fill=(16, 160, 140))

    p_arr = np.asarray(prev, dtype=np.float32)
    c_arr = np.asarray(cur, dtype=np.float32)
    for tt in ("whip-pan-left", "whip-pan-right", "whip-pan-up", "iris-circle", "split-shutter", "zoom-punch-cut", "glitch-flash"):
        mid = engine.apply_scene_transition(prev, cur, tt, 0.5)
        assert mid.size == (320, 180) and mid.mode == "RGB"
        m_arr = np.asarray(mid, dtype=np.float32)
        assert np.abs(m_arr - p_arr).mean() > 3.0
        assert np.abs(m_arr - c_arr).mean() > 3.0

    scenes = [
        {"id": "s1", "docScene": {"layout": "hook-montage", "theme": "obsidian"}},
        {"id": "s2", "audioGroup": "g1", "docScene": {"layout": "photo-cutin", "theme": "obsidian"}},
        {"id": "s3", "audioGroup": "g1", "docScene": {"layout": "split-evidence", "theme": "obsidian"}},
        {"id": "s4", "docScene": {"layout": "data-chart", "theme": "paper"}},
        {"id": "s5", "docScene": {"layout": "story-flow", "theme": "obsidian"}},
        {"id": "s6", "pacingMode": "twist-drop", "docScene": {"layout": "quote-thesis", "theme": "obsidian"}},
        {"id": "s7", "docScene": {"layout": "full-broll-overlay", "theme": "navy"}},
    ]
    resolved = [engine.resolve_scene_transition(scenes, i, genre="editorial-documentary")[0] for i in range(len(scenes))]
    assert resolved[0] == "cut"
    # Never repeat two transitions back-to-back!
    for i in range(1, len(resolved)):
        assert resolved[i] != resolved[i - 1], f"Repeated transition {resolved[i]} at index {i}: {resolved}"
    # Should use rich variety across 6 transitions
    assert len(set(resolved[1:])) >= 4
