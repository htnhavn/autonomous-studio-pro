"""Bounded production jobs and continuous Gemini narration regression tests."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))

import studio_batch_cli as batch
import studio_sound_engine as sound
import studio_framework_cli as studio
from chapter_audio_engine import WordTiming
from studio_quality_gates import _word_tokens, validate_script_gates


def make_job(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, 'ROOT', tmp_path)
    job_dir = tmp_path / 'projects' / 'batch'
    job_dir.mkdir(parents=True)
    names = []
    for idx in range(2):
        path = job_dir / f'episode_{idx}'
        path.mkdir()
        name = str(path.relative_to(tmp_path))
        names.append(name)
        project = {'episodeId': path.name, 'script': {
            'voice': {'provider': 'gemini-tts', 'requestMode': 'single_request', 'modelId': 'gemini-2.5-flash-preview-tts'},
            'lines': [{'id': 'L1', 'text': f'Costs changed in case {idx}.'}],
        }}
        (path / 'project.json').write_text(json.dumps(project))
    manifest = job_dir / 'batch.json'
    manifest.write_text(json.dumps({'projects': names, 'sampleProject': names[0], 'maxTtsRequests': 2,
                                    'maxRenderAttempts': 1, 'targetDurationSec': 180}))
    return manifest, names


def test_budget_reservations_survive_process_restart_and_script_changes(tmp_path, monkeypatch):
    manifest, names = make_job(tmp_path, monkeypatch)
    job = batch.StudioBatch(manifest)
    job.preflight()
    job._reserve_tts_request()
    job._reserve_tts_request()
    with pytest.raises(RuntimeError, match='budget exhausted'):
        batch.StudioBatch(manifest)._reserve_tts_request()
    path = tmp_path / names[0] / 'project.json'
    project = json.loads(path.read_text())
    project['script']['lines'][0]['text'] = 'Different narration.'
    path.write_text(json.dumps(project))
    with pytest.raises(ValueError, match='audio plan changed'):
        batch.StudioBatch(manifest).preflight()


def test_status_reads_atomic_snapshot_while_audio_job_holds_lock(tmp_path, monkeypatch, capsys):
    manifest, _ = make_job(tmp_path, monkeypatch)
    job = batch.StudioBatch(manifest)
    job.preflight()
    with batch._job_lock(manifest.with_suffix('.lock')):
        job._reserve_tts_request()
        monkeypatch.setattr(sys, 'argv', ['studio_batch_cli.py', 'status', '--manifest', str(manifest)])
        assert batch.main() == 0
    assert json.loads(capsys.readouterr().out)['ttsRequests'] == 1


def test_sample_remaster_keeps_frozen_audio_and_reuses_derived_checksum(tmp_path, monkeypatch):
    manifest, names = make_job(tmp_path, monkeypatch)
    job = batch.StudioBatch(manifest)
    projects = job.preflight()
    path = tmp_path / names[0]
    (path / 'audio').mkdir()
    voice = path / 'audio/voice.wav'
    source = path / 'audio/master.wav'
    voice.write_bytes(b'v' * 50)
    source.write_bytes(b'm' * 50)
    radio = {'totalDurationSec': 180, 'ttsProvidersUsed': ['gemini-tts'],
             'voiceWavPath': str(voice.relative_to(tmp_path)), 'masterWavPath': str(source.relative_to(tmp_path)),
             'beats': [{'line_id': 'L1', 'voice_start_sec': 0.1}]}
    (path / 'radio_cut.json').write_text(json.dumps(radio))
    job.state['audio'][names[0]] = batch._audio_evidence(path, radio)
    monkeypatch.setattr(batch, '_master_dynamics', lambda p: {
        'loudnessRangeLu': 2.6 if p == source else 5.2, 'truePeakDbtp': -2.0})
    monkeypatch.setattr(batch, '_write_dynamic_master', lambda _, dest, *args: dest.write_bytes(b'd' * 50))
    derived = job._sample_master(projects[names[0]])
    assert derived != source and source.read_bytes() == b'm' * 50
    assert job.state['sampleMaster']['after']['loudnessRangeLu'] == 5.2
    resumed = batch.StudioBatch(manifest)
    resumed._verify_audio(names[0])
    assert resumed._sample_master(projects[names[0]]) == derived
    assert resumed.state['ttsRequests'] == resumed.state['renderAttempts'] == 0
    derived.write_bytes(b'tampered')
    with pytest.raises(ValueError, match='render master changed'):
        resumed._sample_master(projects[names[0]])


def test_completed_audio_skips_tts_and_only_selected_sample_renders(tmp_path, monkeypatch):
    manifest, names = make_job(tmp_path, monkeypatch)
    calls = []
    def build(project, path, before_tts_request):
        before_tts_request()
        calls.append(path.name)
        (path / 'voice.wav').write_bytes(b'a' * 50)
        (path / 'master.wav').write_bytes(b'b' * 50)
        radio = {'totalDurationSec': 180, 'ttsProvidersUsed': ['gemini-tts'], 'ttsRequestMode': 'single_request',
                 'voiceWavPath': str((path / 'voice.wav').relative_to(tmp_path)),
                 'masterWavPath': str((path / 'master.wav').relative_to(tmp_path))}
        (path / 'radio_cut.json').write_text(json.dumps(radio))
        return radio
    monkeypatch.setattr(batch, 'build_framework_audio', build)
    job = batch.StudioBatch(manifest)
    assert job.build_audio()['audioCompleted'] == 2
    assert batch.StudioBatch(manifest).build_audio()['ttsRequests'] == 2
    assert calls == ['episode_0', 'episode_1']
    rendered = []
    def render(path, **kwargs):
        rendered.append((path, kwargs))
        return {'ok': True, 'artifactMp4': 'draft.mp4'}
    monkeypatch.setattr(batch, 'render_project', render)
    assert batch.StudioBatch(manifest).render_sample()['render']['ok']
    assert batch.StudioBatch(manifest).render_sample()['renderAttempts'] == 1
    assert len(rendered) == 1
    assert rendered[0][0] == tmp_path / names[0]
    assert rendered[0][1]['skip_audio'] is True
    assert rendered[0][1]['draft'] is True
    (tmp_path / names[0] / 'master.wav').write_bytes(b'c' * 50)
    with pytest.raises(ValueError, match='frozen audio'):
        batch.StudioBatch(manifest).render_sample()


def test_exhausted_tts_budget_allows_only_completed_sample(tmp_path, monkeypatch):
    manifest, names = make_job(tmp_path, monkeypatch)
    job = batch.StudioBatch(manifest)
    job.preflight()
    path = tmp_path / names[0]
    (path / 'voice.wav').write_bytes(b'a' * 50)
    (path / 'master.wav').write_bytes(b'b' * 50)
    radio = {'totalDurationSec': 180, 'ttsProvidersUsed': ['gemini-tts'],
             'voiceWavPath': str((path / 'voice.wav').relative_to(tmp_path)),
             'masterWavPath': str((path / 'master.wav').relative_to(tmp_path))}
    (path / 'radio_cut.json').write_text(json.dumps(radio))
    job.state['audio'][names[0]] = batch._audio_evidence(path, radio)
    monkeypatch.setattr(batch, 'build_framework_audio', lambda *a, **k: pytest.fail('Unexpected TTS'))
    monkeypatch.setattr(batch, 'render_project', lambda *a, **k: {'ok': True})
    with pytest.raises(RuntimeError, match='Finish the audio batch'):
        job.render_sample()
    job._reserve_tts_request()
    job._reserve_tts_request()
    job.state['lastError'] = 'Gemini provider failure'
    status = job.render_sample()
    assert status['render']['ok'] and status['ttsRequests'] == 2
    assert status['audioCompleted'] == 1 and status['audioExpected'] == 2
    assert status['audioLastError'] == 'Gemini provider failure'


def test_continuous_voice_keeps_paragraph_anchors_with_one_call(monkeypatch):
    calls = []
    def synth(text, **kwargs):
        calls.append(text)
        kwargs['before_request']()
        return (np.zeros((sound.SR * 4, 2), dtype=np.float32), [
            WordTiming('One', 0.0, 0.5), WordTiming('fact.', 0.5, 1.5),
            WordTiming('Another', 2.0, 2.5), WordTiming('fact.', 2.5, 3.6),
        ], 'gemini-tts')
    requests = []
    monkeypatch.setattr(sound, '_synthesize_utterance', synth)
    pcm, beats, words, provider = sound._continuous_gemini_voice(
        [{'id': 'A', 'text': 'One fact.'}, {'id': 'B', 'text': 'Another fact.'}],
        {'provider': 'gemini-tts'}, {}, 0.25, before_tts_request=lambda: requests.append(1),
    )
    assert calls == ['One fact.\n\nAnother fact.'] and requests == [1]
    assert len(pcm) == sound.SR * 4 and provider == 'gemini-tts'
    assert beats[0]['segment_end_sec'] == beats[1]['voice_start_sec'] == 2.25
    assert beats[1]['segment_end_sec'] == 4.25
    assert [w['line_id'] for w in words] == ['A', 'A', 'B', 'B']


def test_skip_audio_is_a_hard_no_synthesis_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, '_load_project', lambda _: {})
    monkeypatch.setattr(studio, 'build_framework_audio', lambda *args, **kwargs: pytest.fail('Unexpected TTS'))
    with pytest.raises(FileNotFoundError, match='skip-audio'):
        studio.render_project(tmp_path, skip_audio=True)


def test_vietnamese_word_counts_and_causal_pivots():
    assert _word_tokens('Những người kỹ thuật') == ['những', 'người', 'kỹ', 'thuật']
    report = validate_script_gates({'lines': [{'text': 'Một vấn đề. Nhưng đây mới là điều khiến tôi tò mò. Vì thế họ thử một cách hoàn toàn khác, dựa trên bằng chứng mà trước đó mọi người bỏ qua. Kết quả ra sao? Tất cả thay đổi. Rất nhanh.'}]})
    assert not any('GATE_DANCE_PIVOTS' in error for error in report['errors'])


@pytest.mark.parametrize("cmd", ["build-audio", "render"])
def test_framework_cli_refuses_direct_tts_and_render(cmd, monkeypatch):
    monkeypatch.delenv("STUDIO_BATCH_RUNNER", raising=False)
    with pytest.raises(SystemExit) as exc:
        studio._guard_direct_invocation(cmd, False)
    assert exc.value.code == 2


def test_framework_cli_guard_allows_safe_and_opt_in(monkeypatch):
    monkeypatch.delenv("STUDIO_BATCH_RUNNER", raising=False)
    studio._guard_direct_invocation("validate", False)
    studio._guard_direct_invocation("render", True)
    monkeypatch.setenv("STUDIO_BATCH_RUNNER", "1")
    studio._guard_direct_invocation("build-audio", False)


def test_allegory_word_boundary_and_shot_duration_safety():
    from studio_quality_gates import _shot_duration

    assert _shot_duration({"startSec": None, "durationSec": 4.2}) == pytest.approx(4.2)
    clean = validate_script_gates({
        "allegoryEndLineId": "L2",
        "lines": [
            {"id": "L1", "text": "The pirates and vagabonds celebrated loudly in the grand palace."},
            {"id": "L2", "text": "But then the Federal Reserve hiked interest rates and bonds fell."},
        ],
    })
    assert not any("GATE_ALLEGORY_PURE_OPEN" in e for e in clean["errors"])

    leaked = validate_script_gates({
        "allegoryEndLineId": "L2",
        "lines": [
            {"id": "L1", "text": "The tailor talked about interest rates and bonds early."},
            {"id": "L2", "text": "But the crowd kept cheering."},
        ],
    })
    assert any("GATE_ALLEGORY_PURE_OPEN" in e for e in leaked["errors"])

    bad_pivot = validate_script_gates({
        "allegoryEndLineId": "MISSING_ID",
        "lines": [{"id": "L1", "text": "A simple fable."}],
    })
    assert any("GATE_ALLEGORY_UNKNOWN_PIVOT" in e for e in bad_pivot["errors"])


def test_post_render_gate_ffprobe_failure_does_not_crash(tmp_path, monkeypatch):
    import subprocess
    import studio_quality_gates as gates

    mp4 = tmp_path / "broken.mp4"
    mp4.write_bytes(bytes(120_000))
    monkeypatch.setattr(gates, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(
        gates.subprocess,
        "run",
        lambda cmd, **_: subprocess.CompletedProcess(cmd, 1, "", "corrupt moov atom"),
    )
    report = gates.validate_master_mp4_post_render(mp4, 10.0)
    assert report["ok"] is False
    assert any("GATE_PROBE_FAILED" in e for e in report["errors"])


def test_v29_2_engine_fixes_and_speed_contracts():
    root = Path(__file__).resolve().parents[3]
    mjs = (root / "packages" / "video-v5" / "scripts" / "render_framework_shot.mjs").read_text(encoding="utf-8")
    assert "imageFormat: 'png'" in mjs
    assert "sharedBrowser = await openBrowser('chrome'" in mjs
    assert "h264_videotoolbox" in mjs
    assert "/Users/will/" not in mjs

    sound_src = (root / "scripts" / "studio_sound_engine.py").read_text(encoding="utf-8")
    assert "FFMPEG_BIN" not in sound_src
    assert "DEFAULT_GEMINI_TTS_MODEL" in sound_src

    puppet_tsx = (root / "packages" / "video-v5" / "src" / "framework" / "SvgPuppetStage.tsx").read_text(encoding="utf-8")
    assert "PUPPET_TEMPLATE_CACHE" in puppet_tsx
    assert "rewriteUrls" in puppet_tsx
    assert "<TransitionOverlay" not in puppet_tsx

    parallel_src = (root / "scripts" / "parallel_batch_render.py").read_text(encoding="utf-8")
    assert '"STUDIO_BATCH_RUNNER": "1"' in parallel_src
    assert '"--mode", "bundle"' in parallel_src


def test_v31_preflight_rejects_broken_shot_specs_before_tts(tmp_path, monkeypatch):
    manifest, names = make_job(tmp_path, monkeypatch)
    proj_path = tmp_path / names[0] / "project.json"
    project = json.loads(proj_path.read_text())
    project["genreProfile"] = "kurzgesagt-vector"
    project["shotSpecs"] = [
        {"shotId": "S01", "stage": "kurz_vector_stage", "duration": 5.0, "payload": {"actor": "royal_tailor"}},
    ]
    proj_path.write_text(json.dumps(project))
    with pytest.raises(ValueError, match="GATE_SHOT_SCHEMA"):
        batch.StudioBatch(manifest).preflight()


def test_v31_all_energetic_short_script_dynamic_master_contrast(tmp_path, monkeypatch):
    import wave

    sr = batch.SR
    dur_sec = 4.0
    n = int(sr * dur_sec)
    t = np.arange(n, dtype=np.float32) / sr
    tone = 0.25 * np.sin(2.0 * np.pi * 220.0 * t)
    stereo = np.stack([tone, tone], axis=1)
    src = tmp_path / "src.wav"
    dst = tmp_path / "dst.wav"
    batch._write_wav_stereo_int16(src, stereo)
    radio = {
        "beats": [
            {"line_id": "L1", "voice_start_sec": 0.0},
            {"line_id": "L2", "voice_start_sec": 1.0},
            {"line_id": "L3", "voice_start_sec": 2.0},
            {"line_id": "L4", "voice_start_sec": 3.0},
        ]
    }
    script = {
        "lines": [
            {"id": "L1", "deliveryMode": "hyped-hook"},
            {"id": "L2", "deliveryMode": "sarcastic-punch"},
            {"id": "L3", "deliveryMode": "urgent-escalation"},
            {"id": "L4", "deliveryMode": "disbelief-escalation"},
        ]
    }
    batch._write_dynamic_master(src, dst, radio, script, 1.0)
    with wave.open(str(dst), "rb") as wf:
        assert wf.getnframes() == n
    out = batch._read_wav_stereo_float32(dst)
    rms_l1 = float(np.sqrt(np.mean(out[: sr // 2] ** 2)))
    rms_l2 = float(np.sqrt(np.mean(out[int(1.2 * sr) : int(1.8 * sr)] ** 2)))
    contrast_db = 20.0 * np.log10(max(rms_l1, 1e-9) / max(rms_l2, 1e-9))
    assert contrast_db >= 5.0


def test_v31_renderer_tags_and_batch_never_forces_remotion():
    from studio_quality_gates import validate_timeline_pre_render

    tl = {
        "schemaVersion": "30.0.0",
        "mediaPaths": {},
        "shots": [
            {
                "shotId": "S01",
                "shotKind": "kurz_vector_stage",
                "renderer": "remotion-v30",
                "startSec": 0.0,
                "endSec": 3.5,
                "durationSec": 3.5,
                "cameraMove": "static",
                "payload": {"emphasisText": {"text": "TEST HOOK", "atSec": 0.2}, "particlePreset": "stardust"},
            }
        ],
    }
    res = validate_timeline_pre_render(tl, {"totalDurationSec": 3.5})
    assert not any("GATE_NO_PIL_UI_RENDER" in e for e in res["errors"])

    batch_src = (ROOT / "scripts" / "studio_batch_cli.py").read_text(encoding="utf-8")
    assert "force_remotion=True" not in batch_src


def test_v31_all_direct_render_backdoors_blocked():
    import subprocess

    py = sys.executable
    doors = [
        [py, str(ROOT / "scripts" / "studio_framework_cli.py"), "render", "--project", "projects/v29_gate3_emperor"],
        [py, str(ROOT / "scripts" / "studio_framework_cli.py"), "build-audio", "--project", "projects/v29_gate3_emperor"],
        [py, str(ROOT / "scripts" / "parallel_batch_render.py"), "--projects", "projects/v29_gate3_emperor", "--draft"],
        ["node", str(ROOT / "scripts" / "engines" / "skia_cinematic_compositor.mjs"), "--job", "/tmp/nonexistent.json"],
        ["node", str(ROOT / "packages" / "video-v5" / "scripts" / "render_framework_shot.mjs"), "--props", "/tmp/nonexistent.json"],
    ]
    env = {k: v for k, v in __import__("os").environ.items() if k not in ("STUDIO_BATCH_RUNNER", "PYTEST_CURRENT_TEST")}
    for cmd in doors:
        p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=30)
        assert p.returncode == 2, f"Expected exit 2 for {cmd}, got {p.returncode}: {p.stderr}"
        assert "unsafe-direct" not in p.stderr
