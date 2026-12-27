#!/usr/bin/env python3
"""Bounded, resumable production jobs for external studio agents."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np

from chapter_audio_engine import SR, _read_wav_stereo_float32, _write_wav_stereo_int16, find_ffmpeg, framework_narration
from core.genre_director import load_genre_preset
from studio_framework_cli import ROOT, render_project
from studio_quality_gates import validate_script_gates
from studio_sound_engine import build_framework_audio


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _file_digest(path: Path) -> str:
    with path.open('rb') as media:
        return hashlib.file_digest(media, 'sha256').hexdigest()


def _write_state(path: Path, state: dict) -> None:
    with TemporaryDirectory(dir=path.parent) as temp:
        pending = Path(temp) / path.name
        pending.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
        pending.replace(path)


@contextmanager
def _job_lock(path: Path):
    """Release the OS lock on exit or process death while preserving the request journal."""
    with path.open('a+b') as handle:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0)
            if not handle.read(1):
                handle.write(b'0')
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def _project_path(raw: str) -> Path:
    path = (ROOT / raw).resolve()
    if not path.is_relative_to((ROOT / 'projects').resolve()) or not (path / 'project.json').is_file():
        raise ValueError(f'Invalid batch project directory: {raw}')
    return path


def _audio_identity(project: dict) -> str:
    # Visual shot authoring is deliberately allowed after the narration has been frozen.
    return _digest({key: project.get(key) for key in (
        'episodeId', 'script', 'chapters', 'genreProfile', 'targetLanguage', 'projectMode', 'midrollPauseTimestampsSec',
    )})


def _audio_evidence(path: Path, radio: dict) -> dict:
    files = {}
    for key in ('voiceWavPath', 'masterWavPath'):
        media = (ROOT / radio[key]).resolve()
        if not media.is_relative_to(path) or not media.is_file() or media.stat().st_size <= 44:
            raise ValueError(f'Incomplete or unexpected audio file: {key}')
        files[key] = {'path': str(media.relative_to(ROOT)), 'sha256': _file_digest(media)}
    return {
        'durationSec': radio['totalDurationSec'], 'ttsProvidersUsed': radio['ttsProvidersUsed'],
        'wordTimingSource': radio.get('wordTimingSource'), 'radioSha256': _file_digest(path / 'radio_cut.json'),
        **files,
    }


def _master_dynamics(path: Path) -> dict[str, float]:
    probe = subprocess.run(
        [find_ffmpeg(), '-hide_banner', '-nostats', '-i', str(path), '-af', 'ebur128=peak=true', '-f', 'null', '-'],
        capture_output=True, text=True, timeout=180, check=True,
    )
    summary = probe.stderr.rsplit('Summary:', 1)[-1]
    metrics = {'integratedLufs': r'I:\s*(-?[\d.]+)\s*LUFS',
               'loudnessRangeLu': r'LRA:\s*([\d.]+)\s*LU',
               'truePeakDbtp': r'Peak:\s*(-?[\d.]+)\s*dBFS'}
    values = {}
    for name, pattern in metrics.items():
        match = re.search(pattern, summary)
        if not match:
            raise RuntimeError(f'Missing EBU R128 measurement: {name}')
        values[name] = float(match.group(1))
    return values


def _write_dynamic_master(source: Path, output: Path, radio: dict, script: dict, strength: float) -> None:
    """Apply smooth narrative-level gain to the stereo mix, preserving samples and all cue timing."""
    gains = {'hyped-hook': 2.5, 'urgent-escalation': 1.5, 'disbelief-escalation': 2.5,
             'curious-probe': -1.0, 'serious': -5.5, 'dramatic-whisper': -6.0, 'dry-wit': 0.0}
    modes = {line['id']: line.get('deliveryMode') for line in script['lines']}
    samples = _read_wav_stereo_float32(source)
    beats = radio['beats']
    targets = [gains.get(modes.get(beat['line_id']), 0.0) * strength for beat in beats]
    times, values = [0.0], [targets[0]]
    for index, beat in enumerate(beats[1:], 1):
        at = float(beat['voice_start_sec'])
        half_ramp = min(0.6, (at - times[-1]) / 3)
        times.extend((at - half_ramp, at + half_ramp))
        values.extend((targets[index - 1], targets[index]))
    times.append(len(samples) / SR)
    values.append(targets[-1])
    envelope = np.interp(np.arange(len(samples)) / SR, times, values).astype(np.float32)
    original_rms = np.sqrt(np.mean(samples ** 2))
    samples *= np.power(10.0, envelope / 20.0)[:, None]
    # Restore average energy while keeping enough sample-peak headroom for AAC encoding.
    gain = min(original_rms / max(np.sqrt(np.mean(samples ** 2)), 1e-9),
               (10.0 ** (-2.0 / 20.0)) / max(np.max(np.abs(samples)), 1e-9))
    _write_wav_stereo_int16(output, samples * gain)


class StudioBatch:
    def __init__(self, manifest: Path):
        self.manifest = manifest.resolve()
        if not self.manifest.is_relative_to((ROOT / 'projects').resolve()):
            raise ValueError('Batch manifests must live under projects/')
        self.spec = json.loads(self.manifest.read_text(encoding='utf-8'))
        self.projects = {str(item): _project_path(str(item)) for item in self.spec['projects']}
        if not self.projects or len(self.projects) != len(self.spec['projects']) or len(set(self.projects.values())) != len(self.projects):
            raise ValueError('Batch project directories must be nonempty and unique')
        self.sample = str(self.spec['sampleProject'])
        if self.sample not in self.projects:
            raise ValueError('Sample must be one of the declared projects')
        for field in ('maxTtsRequests', 'maxRenderAttempts'):
            if type(self.spec.get(field)) is not int or self.spec[field] < 1:
                raise ValueError(f'{field} must be a positive integer')
        self.state_path = self.manifest.with_suffix('.state.json')
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {
            'contractSha256': _digest(self.spec), 'scriptHashes': {}, 'ttsRequests': 0,
            'renderAttempts': 0, 'audio': {}, 'render': None,
        }
        if self.state['contractSha256'] != _digest(self.spec):
            raise ValueError('Batch contract changed after the job started')

    def save(self):
        _write_state(self.state_path, self.state)

    def preflight(self) -> dict[str, dict]:
        projects = {}
        identities = {}
        for name, path in self.projects.items():
            project = json.loads((path / 'project.json').read_text(encoding='utf-8'))
            script, chapters = framework_narration(project)
            if project.get('genreProfile'):
                load_genre_preset(project['genreProfile'])
                script.setdefault('genreProfile', project['genreProfile'])
            misplaced = [field for field in ('musicCues', 'sfxCues', 'ambienceCues', 'hardSilenceDrops')
                         if project.get(field)]
            if misplaced:
                raise ValueError(f'{name}: audio cues belong inside script: {misplaced}')
            voice = script.get('voice') or {}
            if (voice.get('provider') not in ('gemini-tts', 'gemini') or voice.get('requestMode') != 'single_request'
                    or not voice.get('modelId') or chapters):
                raise ValueError(f'{name}: requires explicit Gemini model, single_request narration and no chapters')
            ids = [str(line.get('id') or '') for line in script.get('lines') or []]
            if not ids or '' in ids or len(ids) != len(set(ids)):
                raise ValueError(f'{name}: narration line IDs must be unique')
            report = validate_script_gates(script)
            if not report['ok']:
                raise ValueError(f'{name}: {report["errors"]}')
            projects[name] = project
            identities[name] = _audio_identity(project)
        spent = self.state['ttsRequests'] or self.state['audio'] or self.state['renderAttempts']
        if spent and self.state['scriptHashes'] != identities:
            raise ValueError('Narration or audio plan changed after the batch was locked')
        self.state['scriptHashes'] = identities
        self.save()
        return projects

    def _reserve_tts_request(self):
        if self.state['ttsRequests'] >= self.spec['maxTtsRequests']:
            raise RuntimeError('TTS request budget exhausted')
        self.state['ttsRequests'] += 1
        self.save()

    def _verify_audio(self, name: str):
        path = self.projects[name]
        radio = json.loads((path / 'radio_cut.json').read_text(encoding='utf-8'))
        if _audio_evidence(path, radio) != self.state['audio'][name]:
            raise ValueError(f'{name}: frozen audio or radio cut changed')

    def _sample_master(self, project: dict) -> Path | None:
        path = self.projects[self.sample]
        radio = json.loads((path / 'radio_cut.json').read_text(encoding='utf-8'))
        source = ROOT / radio['masterWavPath']
        source_hash = self.state['audio'][self.sample]['masterWavPath']['sha256']
        previous = self.state.get('sampleMaster')
        if previous:
            derived = (ROOT / previous['path']).resolve()
            if (previous['sourceSha256'] != source_hash or not derived.is_relative_to(path)
                    or not derived.is_file() or _file_digest(derived) != previous['sha256']):
                raise ValueError('Previously approved sample render master changed')
            return derived
        if radio['totalDurationSec'] < 30 or not radio.get('beats'):
            return None
        before = _master_dynamics(source)
        if before['loudnessRangeLu'] >= 4.5:
            return None
        print(f'Sample master LRA {before["loudnessRangeLu"]:.1f} LU; deriving a dynamic mix without TTS', flush=True)
        derived = path / 'audio' / 'master_sample_render.wav'
        with TemporaryDirectory(dir=derived.parent) as temp:
            candidate = Path(temp) / derived.name
            for strength in (1.0, 1.5):
                _write_dynamic_master(source, candidate, radio, project['script'], strength)
                after = _master_dynamics(candidate)
                if after['loudnessRangeLu'] >= 4.5 and after['truePeakDbtp'] <= -1.0:
                    candidate.replace(derived)
                    self.state['sampleMaster'] = {
                        'path': str(derived.relative_to(ROOT)), 'sha256': _file_digest(derived),
                        'sourceSha256': source_hash, 'before': before, 'after': after,
                    }
                    self.save()
                    return derived
        raise RuntimeError('Sample master dynamics could not be repaired within the bounded mix pass')

    def build_audio(self):
        projects = self.preflight()
        for name, project in projects.items():
            if name in self.state['audio']:
                self._verify_audio(name)
                continue
            print(f'Audio {len(self.state["audio"]) + 1}/{len(projects)}: {name}', flush=True)
            radio = build_framework_audio(project, self.projects[name], before_tts_request=self._reserve_tts_request)
            if radio.get('ttsRequestMode') != 'single_request' or radio.get('ttsProvidersUsed') != ['gemini-tts']:
                raise RuntimeError(f'{name}: unexpected narration provider or request mode')
            self.state['audio'][name] = _audio_evidence(self.projects[name], radio)
            self.save()
        self.state.pop('audioLastError', None)
        return self.status()

    def render_sample(self):
        projects = self.preflight()
        if self.sample not in self.state['audio']:
            raise RuntimeError('The declared sample requires completed audio before rendering')
        if len(self.state['audio']) != len(self.projects):
            if self.state['ttsRequests'] < self.spec['maxTtsRequests']:
                raise RuntimeError('Finish the audio batch before rendering the sample')
            # A failed final provider request must not block the independent, approved sample.
            self.state.setdefault('audioLastError', self.state.get('lastError'))
            self.save()
        for name in self.state['audio']:
            self._verify_audio(name)
        if (self.state.get('render') or {}).get('ok'):
            return self.status()
        if self.state['renderAttempts'] >= self.spec['maxRenderAttempts']:
            raise RuntimeError('Sample render attempt budget exhausted')
        duration = float(self.state['audio'][self.sample]['durationSec'])
        if abs(duration - float(self.spec.get('targetDurationSec', 180))) > float(self.spec.get('durationToleranceSec', 30)):
            raise ValueError(f'Sample narration duration {duration:.1f}s is outside the declared tolerance')
        master = self._sample_master(projects[self.sample])
        self.state['renderAttempts'] += 1
        self.save()
        result = render_project(self.projects[self.sample], skip_audio=True, draft=True,
                                concurrency=min(3, max(1, int(self.spec.get('concurrency', 2)))),
                                master_wav_override=master)
        self.state['render'] = {
            'ok': result['ok'], 'artifactMp4': result.get('artifactMp4'),
            'watchbackProxyMp4': result.get('watchbackProxyMp4'), 'reviewHandoffJson': result.get('reviewHandoffJson'),
            'editCritic': result.get('editCritic'), 'postRenderGate': result.get('postRenderGate'),
        }
        self.save()
        return self.status()

    def status(self):
        return {
            'batchId': self.spec.get('batchId', self.manifest.stem), 'sampleProject': self.sample,
            'audioCompleted': len(self.state['audio']), 'audioExpected': len(self.projects),
            'ttsRequests': self.state['ttsRequests'], 'maxTtsRequests': self.spec['maxTtsRequests'],
            'renderAttempts': self.state['renderAttempts'], 'maxRenderAttempts': self.spec['maxRenderAttempts'],
            'audio': self.state['audio'], 'render': self.state['render'],
            'sampleMaster': self.state.get('sampleMaster'),
            'audioLastError': self.state.get('audioLastError'),
            'lastError': self.state.get('lastError'),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('preflight', 'audio', 'render-sample', 'status'))
    parser.add_argument('--manifest', type=Path, required=True)
    args = parser.parse_args()
    if not args.manifest.resolve().is_relative_to((ROOT / 'projects').resolve()):
        parser.error('Batch manifests must live under projects/')
    # Atomic journal writes allow readers to observe a consistent snapshot during long jobs.
    if args.command == 'status':
        print(json.dumps(StudioBatch(args.manifest).status(), ensure_ascii=False, indent=2))
        return 0
    lock = args.manifest.resolve().with_suffix('.lock')
    with _job_lock(lock):
        job = StudioBatch(args.manifest)
        try:
            if args.command == 'preflight':
                job.preflight()
            elif args.command == 'audio':
                job.build_audio()
            elif args.command == 'render-sample':
                job.render_sample()
            job.state.pop('lastError', None)
            job.save()
            result = job.status()
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 1 if args.command == 'render-sample' and not (result['render'] or {}).get('ok') else 0
        except (ValueError, RuntimeError, OSError) as exc:
            job.state['lastError'] = str(exc)
            if args.command == 'audio':
                job.state['audioLastError'] = str(exc)
            job.save()
            print(json.dumps({'ok': False, **job.status()}, ensure_ascii=False, indent=2))
            return 1


if __name__ == '__main__':
    raise SystemExit(main())
