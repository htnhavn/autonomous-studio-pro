"""Regression contracts for autonomous renders and release handoffs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

import chapter_audio_engine as audio
import studio_agent_cli as agent
import studio_framework_cli as studio
from studio_quality_gates import _transition_values


def test_cache_identity_tracks_revision_resolution_and_referenced_assets(tmp_path):
    asset = tmp_path / "chart.png"
    asset.write_bytes(b"chart")
    unused = tmp_path / "unused.png"
    unused.write_bytes(b"other")
    shot = {"shotId": "one", "payload": {"mediaKey": "chart"}}
    paths = {"chart": str(asset), "unused": str(unused), "art": str(unused)}
    assert studio._referenced_assets(shot, paths) == {"chart": str(asset)}
    initial = studio._shot_cache_hash({}, shot, paths, renderer_revision="one")
    assert initial != studio._shot_cache_hash({}, shot, paths, renderer_revision="two")
    assert initial != studio._shot_cache_hash({}, shot, paths, width=1080, height=1920, renderer_revision="one")
    unused.write_bytes(b"unrelated replacement")
    assert initial == studio._shot_cache_hash({}, shot, paths, renderer_revision="one")
    replacement = tmp_path / "replacement.png"
    replacement.write_bytes(b"chart")
    paths["chart"] = str(replacement)
    assert initial != studio._shot_cache_hash({}, shot, paths, renderer_revision="one")


@pytest.mark.parametrize("shot,expected", [
    ({"captionWords": [{"word": "Hello"}]}, True),
    ({"showKineticCaptions": False, "captionWords": [{"word": "Hello"}]}, False),
    ({"transitionIn": "film-burn-flash"}, True),
    ({"transitionIn": "fade", "transitionDurSec": 0.4}, False),
    ({"payload": {"impactFx": {"kind": "drop-slam"}}}, True),
    ({"payload": {"transitionFx": "card-whip-slide"}}, True),
])
def test_hybrid_footage_overlay_contract(shot, expected):
    assert studio._needs_footage_overlay(shot) is expected


def test_transition_gate_only_counts_renderable_transitions():
    assert _transition_values({"transitionIn": "fade"}) == set()
    assert _transition_values({"transitionIn": "whipleft", "transitionDurSec": 0.3}) == {"smoothleft"}
    assert _transition_values({"transitionIn": "film-burn-flash", "payload": {"transitionFx": "cut"}}) == set()
    assert _transition_values({"transitionIn": "solid-matte-wipe"}) == {"solid-matte-wipe"}
    assert _transition_values({"transitionFx": "breath-cutout-slam"}, include_splice=False) == {"breath-cutout-slam"}


@pytest.mark.parametrize("provider,recording,error", [
    ("human_wav", None, FileNotFoundError),
    ("human_wav", "missing.wav", FileNotFoundError),
    ("misspelled-elevenlabs", None, ValueError),
])
def test_narration_provider_never_falls_back_to_a_paid_service(tmp_path, monkeypatch, provider, recording, error):
    def reject_key(*args):
        pytest.fail("Unexpected external provider fallback")
    monkeypatch.setattr(audio, "_load_env_key", reject_key)
    with pytest.raises(error):
        audio._synthesize_utterance("A real narration.", provider=provider,
                                     human_wav_path=tmp_path / recording if recording else None)


def test_release_handoff_requires_validated_master_and_preserves_existing_handoff(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "_extract_thumbnail_candidates", lambda *_: [])
    project = {"episodeId": "episode", "schemaVersion": "17.0.0"}
    radio = {"totalDurationSec": 4.0, "ttsProvidersUsed": ["gemini-tts"]}
    gate = {"ok": True, "actualDurationSec": 4.0}
    critic = {"ok": True, "errors": [], "warnings": []}
    master = tmp_path / "master.mp4"
    master.write_bytes(b"verified media")
    approved = studio._emit_marketing_handoff(project, radio, master, gate, edit_critic=critic)
    metadata = json.loads(approved.read_text())
    assert approved.name == "marketing_handoff.json"
    assert metadata["quality_status"] == "master_validated"
    assert metadata["engine_version"] == "17.0.0"
    assert metadata["sha256"] == hashlib.sha256(master.read_bytes()).hexdigest()
    assert metadata["zero_synthetic_audio_verified"] is False
    assert metadata["commercial_license_compliant"] is False
    assert metadata["publish_ready"] is False
    old = approved.read_bytes()

    draft = tmp_path / "draft.mp4"
    draft.write_bytes(b"review media")
    preview = studio._emit_marketing_handoff(project, radio, draft, gate, edit_critic=critic, render_mode="draft")
    preview_metadata = json.loads(preview.read_text())
    assert preview.name == "review_handoff.draft.json"
    assert preview_metadata["master_mp4_path"] is None
    assert preview_metadata["artifact_mp4_path"] == str(draft)
    assert approved.read_bytes() == old

    failed = studio._emit_marketing_handoff(project, radio, draft, gate, edit_critic={"ok": False})
    assert failed.name == "review_handoff.master.json"
    assert json.loads(failed.read_text())["master_mp4_path"] is None
    assert approved.read_bytes() == old


def test_hard_critic_failure_stops_master_before_rendering(tmp_path, monkeypatch):
    (tmp_path / "radio_cut.json").write_text(json.dumps({"totalDurationSec": 40.0}))
    monkeypatch.setattr(studio, "_load_project", lambda _: {"episodeId": "blocked"})
    monkeypatch.setattr(studio, "compile_timeline", lambda *args, **kwargs: {"episodeId": "blocked"})
    monkeypatch.setattr(studio, "run_v13_edit_critic", lambda *args, **kwargs: {"ok": False, "errors": ["GATE_TEST"]})
    monkeypatch.setattr(studio, "_renderer_revision", lambda: pytest.fail("Render started after a hard critic failure"))
    result = studio.render_project(tmp_path, skip_audio=True)
    assert result["ok"] is False
    assert result["phase"] == "edit_critic"
    assert result["marketingHandoffJson"] is None
    assert not (tmp_path / "shots_cache").exists()


def test_agent_cli_reports_framework_rejection_for_visual_cut_specs(tmp_path, monkeypatch):
    brief = tmp_path / "project.json"
    brief.write_text(json.dumps({"schemaVersion": "17.0.0", "episodeId": "episode", "script": {}, "visualCutSpecs": []}))
    assert agent._is_framework_project(json.loads(brief.read_text()))
    monkeypatch.setattr(studio, "render_project", lambda *args, **kwargs: {"ok": False})
    monkeypatch.delenv("STUDIO_BATCH_RUNNER", raising=False)
    with pytest.raises(SystemExit) as exc:
        agent.cmd_probe_brief(argparse.Namespace(brief=str(brief)))
    assert exc.value.code == 2
    monkeypatch.setenv("STUDIO_BATCH_RUNNER", "1")
    assert agent.cmd_probe_brief(argparse.Namespace(brief=str(brief))) == 1
    assert agent.cmd_render_brief(argparse.Namespace(brief=str(brief), output=None)) == 1


def test_nonchapter_timeline_uses_shared_frame_boundaries(tmp_path, monkeypatch):
    project = {"artDirection": {}, "fps": 24, "shotSpecs": [
        {"shotId": "one", "shotKind": "graded_footage", "startAnchor": 0, "endAnchor": 1.02},
        {"shotId": "two", "shotKind": "graded_footage", "startAnchor": 1.02, "endAnchor": 2.04},
        {"shotId": "three", "shotKind": "graded_footage", "startAnchor": 2.04, "endAnchor": "end"},
    ]}
    (tmp_path / "radio_cut.json").write_text(json.dumps({"totalDurationSec": 3.06}))
    monkeypatch.setattr(studio, "_load_project", lambda _: project)
    monkeypatch.setattr(studio, "_hydrate_all_assets", lambda *args: ({}, {}, {}, {}))
    monkeypatch.setattr(studio, "validate_timeline_pre_render", lambda *args: {"ok": True})
    shots = studio.compile_timeline(tmp_path)["shots"]
    assert all(a["endSec"] == b["startSec"] for a, b in zip(shots, shots[1:]))
    assert sum(round(s["durationSec"] * 24) for s in shots) == round(3.06 * 24)
    project["shotSpecs"][1]["startAnchor"] = 1.1
    with pytest.raises(ValueError, match="frame gap"):
        studio.compile_timeline(tmp_path)


def test_post_render_failure_preserves_previous_master(tmp_path, monkeypatch):
    radio = {"totalDurationSec": 4, "masterWavPath": "master.wav", "voiceWavPath": "voice.wav"}
    (tmp_path / "radio_cut.json").write_text(json.dumps(radio))
    shot = {"shotId": "one", "shotKind": "data_story_chart", "durationSec": 4, "renderDurationSec": 4, "payload": {}}
    timeline = {"episodeId": "one", "shots": [shot], "artDirection": {}, "mediaPaths": {}, "width": 1920, "height": 1080}
    monkeypatch.setattr(studio, "_load_project", lambda _: {"episodeId": "one"})
    monkeypatch.setattr(studio, "compile_timeline", lambda *args, **kwargs: timeline)
    monkeypatch.setattr(studio, "run_v13_edit_critic", lambda *args, **kwargs: {"ok": True})
    monkeypatch.setattr(studio, "_renderer_revision", lambda: "test")
    monkeypatch.setattr(studio, "_shot_cache_hash", lambda *args, **kwargs: "test")
    cached = tmp_path / "shots_cache" / "one_test.mp4"
    cached.parent.mkdir()
    cached.write_bytes(b"x" * 11000)
    monkeypatch.setattr(studio, "_splice_shots_and_mux", lambda *args, **kwargs: args[3].write_bytes(b"bad candidate"))
    monkeypatch.setattr(studio, "validate_master_mp4_post_render", lambda *args, **kwargs: {"ok": False, "errors": ["GATE_TEST"]})
    master = tmp_path / "master.mp4"
    master.write_bytes(b"previous valid master")
    with pytest.raises(RuntimeError, match="POST_RENDER_GATE_FAILED"):
        studio.render_project(tmp_path, output_mp4=master, skip_audio=True)
    assert master.read_bytes() == b"previous valid master"
    assert not (tmp_path / "marketing_handoff.json").exists()
