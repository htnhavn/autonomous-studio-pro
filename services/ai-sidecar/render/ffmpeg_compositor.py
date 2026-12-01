"""Real FFmpeg multi-track video/audio compositor for Timeline Snapshot v2."""

from __future__ import annotations

import json
import math
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from render.ass_generator import generate_ass_file
from utils.binaries import TMP_DIR, find_binary

PRESET_RESOLUTIONS: dict[str, tuple[int, int]] = {
    "1080p_mp4_h264": (1920, 1080),
    "720p_mp4_h264": (1280, 720),
    "vertical_1080x1920": (1080, 1920),
}

_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
_IMAGE_CODECS = {"png", "mjpeg", "webp", "bmp", "tiff", "gif"}


@dataclass(frozen=True)
class ProbeInfo:
    has_video: bool
    has_audio: bool
    duration: float
    width: int
    height: int
    video_codec: str | None = None


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _num(val: Any, default: float) -> float:
    if isinstance(val, dict) and "staticValue" in val:
        val = val["staticValue"]
    if val is None:
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def resolve_preset_resolution(snapshot: dict[str, Any], preset: str) -> tuple[int, int]:
    """Resolve output width and height from preset or custom snapshot canvas."""
    if preset in PRESET_RESOLUTIONS:
        return PRESET_RESOLUTIONS[preset]
    if preset == "custom":
        canvas = snapshot.get("canvas") or {}
        w = max(2, (int(round(_num(canvas.get("width"), 1920))) // 2) * 2)
        h = max(2, (int(round(_num(canvas.get("height"), 1080))) // 2) * 2)
        return (w, h)
    raise ValueError(f"Unsupported render preset: {preset}")


def probe_media_file(path: Path, ffprobe_bin: str | None = None) -> ProbeInfo:
    """Run ffprobe on a media asset to inspect video/audio streams and duration."""
    ffprobe_exe = ffprobe_bin or find_binary("ffprobe")
    proc = subprocess.run(
        [
            ffprobe_exe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {proc.stderr.strip()}")

    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    has_video = len(video_streams) > 0
    has_audio = len(audio_streams) > 0

    duration = 0.0
    raw_fmt_dur = fmt.get("duration")
    if raw_fmt_dur not in (None, "N/A"):
        try:
            duration = max(0.0, float(raw_fmt_dur))
        except ValueError:
            duration = 0.0
    if duration <= 0.0:
        for stream in streams:
            raw_dur = stream.get("duration")
            if raw_dur not in (None, "N/A"):
                try:
                    duration = max(duration, float(raw_dur))
                except ValueError:
                    pass

    width = int(video_streams[0].get("width") or 0) if video_streams else 0
    height = int(video_streams[0].get("height") or 0) if video_streams else 0
    video_codec = video_streams[0].get("codec_name") if video_streams else None

    return ProbeInfo(
        has_video=has_video,
        has_audio=has_audio,
        duration=duration,
        width=width,
        height=height,
        video_codec=video_codec,
    )


def _normalize_tracks(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Return normalized tracks with attached clips from either nested or flat layout."""
    raw_tracks = [dict(t) for t in (snapshot.get("tracks") or [])]
    flat_clips = snapshot.get("clips") or []

    clips_by_track: dict[str, list[dict[str, Any]]] = {}
    for clip in flat_clips:
        tid = str(clip.get("trackId") or "")
        clips_by_track.setdefault(tid, []).append(clip)

    for track in raw_tracks:
        if "clips" not in track or track["clips"] is None:
            track["clips"] = clips_by_track.get(str(track.get("id") or ""), [])
    return raw_tracks


def _is_visual_track(track: dict[str, Any]) -> bool:
    kind = str(track.get("kind") or "").lower()
    if kind.startswith("audio") or kind == "caption":
        return False
    return True


def _is_visual_clip(clip: dict[str, Any], probe: ProbeInfo) -> bool:
    kind = str(clip.get("kind") or "").lower()
    if kind in {"audio", "voice", "music", "sfx", "caption"}:
        return False
    return probe.has_video


def _is_image_clip(clip: dict[str, Any], path: Path, probe: ProbeInfo) -> bool:
    kind = str(clip.get("kind") or "").lower()
    if kind == "image":
        return True
    if probe.has_audio:
        return False
    if path.suffix.lower() in _IMAGE_EXTENSIONS:
        return True
    if (probe.video_codec or "").lower() in _IMAGE_CODECS and probe.duration <= 0.1:
        return True
    return False


def _audio_gain(audio_cfg: dict[str, Any]) -> float:
    if "volume" in audio_cfg and audio_cfg["volume"] is not None:
        return max(0.0, _num(audio_cfg["volume"], 1.0))
    if "gain" in audio_cfg and audio_cfg["gain"] is not None:
        return max(0.0, _num(audio_cfg["gain"], 1.0))
    if "gainDb" in audio_cfg and audio_cfg["gainDb"] is not None:
        db = _num(audio_cfg["gainDb"], 0.0)
        return max(0.0, 10.0 ** (db / 20.0))
    return 1.0


def _build_atempo_chain(speed: float) -> list[str]:
    filters: list[str] = []
    s = speed
    while s > 2.0:
        filters.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        filters.append("atempo=0.5")
        s /= 0.5
    filters.append(f"atempo={s:.6f}")
    return filters


def compute_timeline_duration(snapshot: dict[str, Any]) -> float:
    """Compute total timeline duration across enabled active clips and captions (min 0.5s)."""
    tracks = _normalize_tracks(snapshot)
    max_end = 0.0

    for track in tracks:
        is_visual = _is_visual_track(track)
        if is_visual and track.get("visible", True) is False:
            continue
        for clip in track.get("clips") or []:
            if clip.get("enabled", True) is False:
                continue
            start_t = max(0.0, _num(clip.get("startTime"), 0.0))
            dur = max(0.0, _num(clip.get("duration"), 0.0))
            if dur > 0.0:
                max_end = max(max_end, start_t + dur)

    for cap in snapshot.get("captions") or []:
        if not str(cap.get("text") or "").strip():
            continue
        end_t = max(0.0, _num(cap.get("endTime"), 0.0))
        max_end = max(max_end, end_t)

    return max(0.5, max_end)


def compose_timeline(
    snapshot: dict[str, Any],
    asset_path_resolver: Callable[[str], Path | None],
    out_mp4: Path,
    preset: str = "1080p_mp4_h264",
    fps: int = 30,
    crf: int = 18,
    burn_captions: bool = True,
    work_dir: Path | None = None,
    on_progress: Callable[[float, float], None] | None = None,
    process_holder: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Composite a schemaVersion 2 timeline snapshot into an H.264/AAC MP4 using FFmpeg."""
    ffmpeg_bin = find_binary("ffmpeg")
    ffprobe_bin = find_binary("ffprobe")

    out_mp4 = Path(out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    owns_work_dir = work_dir is None
    if work_dir is None:
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        work_dir = Path(tempfile.mkdtemp(prefix="compose_", dir=str(TMP_DIR))).resolve()
    else:
        work_dir = Path(work_dir).resolve()
        work_dir.mkdir(parents=True, exist_ok=True)

    width, height = resolve_preset_resolution(snapshot, preset)
    safe_fps = max(1, int(fps))
    total_dur = compute_timeline_duration(snapshot)

    tracks = _normalize_tracks(snapshot)
    any_solo = any(bool(t.get("solo", False)) for t in tracks)

    probe_cache: dict[Path, ProbeInfo] = {}

    def _resolve_and_probe(asset_id: str) -> tuple[Path, ProbeInfo]:
        resolved = asset_path_resolver(asset_id)
        if resolved is None:
            raise FileNotFoundError(f"Asset '{asset_id}' could not be resolved")
        asset_path = Path(resolved).resolve()
        if not asset_path.is_file():
            raise FileNotFoundError(f"Asset file missing on disk: {asset_path}")
        if asset_path not in probe_cache:
            probe_cache[asset_path] = probe_media_file(asset_path, ffprobe_bin=ffprobe_bin)
        return asset_path, probe_cache[asset_path]

    # Collect visual tracks sorted bottom-to-top by order ascending
    visual_tracks = sorted(
        [t for t in tracks if _is_visual_track(t) and t.get("visible", True) is not False],
        key=lambda t: (_num(t.get("order"), 0.0), str(t.get("id") or "")),
    )

    # Deduplicate clip execution plan across visual & audio roles while giving
    # each timeline clip strictly ONE `-i` input index.
    input_args: list[str] = []
    clip_input_map: dict[tuple[str, str], tuple[int, dict[str, Any], dict[str, Any], Path, ProbeInfo, bool, float, float, float]] = {}

    def _register_clip_input(
        track: dict[str, Any],
        clip: dict[str, Any],
    ) -> tuple[int, Path, ProbeInfo, bool, float, float, float]:
        track_key = str(track.get("id") or id(track))
        clip_key = str(clip.get("id") or id(clip))
        map_key = (track_key, clip_key)
        if map_key in clip_input_map:
            idx, _, _, p, pr, is_img, s_time, t_dur, sp = clip_input_map[map_key]
            return idx, p, pr, is_img, s_time, t_dur, sp

        asset_id = str(clip.get("assetId") or "")
        if not asset_id:
            raise ValueError(f"Clip '{clip_key}' is missing assetId")
        asset_path, probe = _resolve_and_probe(asset_id)

        start_time = max(0.0, _num(clip.get("startTime"), 0.0))
        timeline_dur = max(0.05, _num(clip.get("duration"), 0.0))
        speed = _clamp(_num(clip.get("speed"), 1.0), 0.25, 4.0)
        src_start = max(
            0.0,
            _num(clip.get("sourceStart", clip.get("inPoint", clip.get("trimStart"))), 0.0),
        )
        is_image = _is_image_clip(clip, asset_path, probe)

        idx = len(input_args) // 6 if False else None  # computed from count below
        # Count existing -i entries
        idx = sum(1 for tok in input_args if tok == "-i")

        if is_image:
            src_span = timeline_dur
            input_args.extend(
                [
                    "-loop",
                    "1",
                    "-framerate",
                    str(safe_fps),
                    "-t",
                    f"{timeline_dur:.6f}",
                    "-i",
                    str(asset_path),
                ]
            )
        else:
            if probe.duration > 0.0:
                if src_start >= probe.duration:
                    src_start = max(0.0, probe.duration - 0.05)
                src_span = min(timeline_dur * speed, max(0.05, probe.duration - src_start))
            else:
                src_span = max(0.05, timeline_dur * speed)
            input_args.extend(
                [
                    "-ss",
                    f"{src_start:.6f}",
                    "-t",
                    f"{src_span:.6f}",
                    "-i",
                    str(asset_path),
                ]
            )

        clip_input_map[map_key] = (
            idx,
            track,
            clip,
            asset_path,
            probe,
            is_image,
            start_time,
            timeline_dur,
            speed,
        )
        return idx, asset_path, probe, is_image, start_time, timeline_dur, speed

    # Pre-register all visual clips in track/clip order
    visual_items: list[tuple[int, dict[str, Any], dict[str, Any], ProbeInfo, float, float, float]] = []
    for track in visual_tracks:
        clips = sorted(
            [c for c in (track.get("clips") or []) if c.get("enabled", True) is not False],
            key=lambda c: (_num(c.get("startTime"), 0.0), str(c.get("id") or "")),
        )
        for clip in clips:
            idx, path, probe, _, start_time, timeline_dur, speed = _register_clip_input(track, clip)
            if _is_visual_clip(clip, probe):
                visual_items.append((idx, track, clip, probe, start_time, timeline_dur, speed))

    # Pre-register all audio clips (including embedded audio on visual tracks)
    audio_items: list[tuple[int, dict[str, Any], dict[str, Any], ProbeInfo, bool, float, float, float]] = []
    for track in tracks:
        track_muted = bool(track.get("mute", track.get("muted", False)))
        track_solo = bool(track.get("solo", False))
        if track_muted:
            continue
        if any_solo and not track_solo:
            continue

        clips = sorted(
            [c for c in (track.get("clips") or []) if c.get("enabled", True) is not False],
            key=lambda c: (_num(c.get("startTime"), 0.0), str(c.get("id") or "")),
        )
        for clip in clips:
            audio_cfg = clip.get("audio") or {}
            if bool(audio_cfg.get("mute", audio_cfg.get("muted", False))):
                continue
            idx, path, probe, is_image, start_time, timeline_dur, speed = _register_clip_input(track, clip)
            if is_image or not probe.has_audio:
                continue
            audio_items.append((idx, track, clip, probe, is_image, start_time, timeline_dur, speed))

    filter_parts: list[str] = []

    # 1. Visual Graph
    filter_parts.append(f"color=c=black:s={width}x{height}:r={safe_fps}:d={total_dur:.6f}[base_0]")
    current_base = "base_0"

    for k, (idx, _track, clip, _probe, start_time, timeline_dur, speed) in enumerate(visual_items):
        transform = clip.get("transform") or {}
        fit = str(transform.get("fit", clip.get("fit", "contain")) or "contain").lower()
        sx = max(0.01, _num(transform.get("scaleX", clip.get("scaleX")), 1.0))
        sy = max(0.01, _num(transform.get("scaleY", clip.get("scaleY")), 1.0))
        dx = _num(
            transform.get("x", transform.get("offsetX", transform.get("translateX", clip.get("x", clip.get("offsetX", 0.0))))),
            0.0,
        )
        dy = _num(
            transform.get("y", transform.get("offsetY", transform.get("translateY", clip.get("y", clip.get("offsetY", 0.0))))),
            0.0,
        )
        opacity = _clamp(_num(transform.get("opacity", clip.get("opacity")), 1.0), 0.0, 1.0)
        rotation_deg = _num(transform.get("rotationDeg", transform.get("rotation", clip.get("rotationDeg", clip.get("rotation", 0.0)))), 0.0)

        chain: list[str] = ["setpts=PTS-STARTPTS"]
        if abs(speed - 1.0) > 1e-6:
            chain.append(f"setpts=(PTS-STARTPTS)/{speed:.6f}")
        chain.append(f"fps={safe_fps}")
        chain.append(f"trim=duration={timeline_dur:.6f}")
        chain.append("setpts=PTS-STARTPTS")

        if fit == "cover":
            chain.append(f"scale={width}:{height}:force_original_aspect_ratio=increase")
            chain.append(f"crop={width}:{height}")
            chain.append("setsar=1")
        else:
            chain.append(f"scale={width}:{height}:force_original_aspect_ratio=decrease")
            chain.append("setsar=1")

        if abs(sx - 1.0) > 1e-4 or abs(sy - 1.0) > 1e-4:
            chain.append(
                f"scale=w=max(2\\,trunc(iw*{sx:.6f}/2)*2):h=max(2\\,trunc(ih*{sy:.6f}/2)*2):flags=lanczos"
            )

        color_grade = clip.get("colorGrade") or {}
        if bool(color_grade.get("enabled", False)):
            brightness = _clamp(
                _num(color_grade.get("brightness", color_grade.get("exposure")), 0.0),
                -1.0,
                1.0,
            )
            contrast = _clamp(_num(color_grade.get("contrast"), 1.0), 0.0, 3.0)
            saturation = _clamp(_num(color_grade.get("saturation"), 1.0), 0.0, 3.0)
            gamma = _clamp(_num(color_grade.get("gamma"), 1.0), 0.1, 10.0)
            chain.append(
                f"eq=brightness={brightness:.4f}:contrast={contrast:.4f}:saturation={saturation:.4f}:gamma={gamma:.4f}"
            )
            temp = _clamp(_num(color_grade.get("temperature"), 0.0), -1.0, 1.0)
            tint = _clamp(_num(color_grade.get("tint"), 0.0), -1.0, 1.0)
            if abs(temp) > 1e-5 or abs(tint) > 1e-5:
                rs = _clamp(temp, -1.0, 1.0)
                bs = _clamp(-temp, -1.0, 1.0)
                gs = _clamp(tint, -1.0, 1.0)
                rm = _clamp(rs * 0.5, -1.0, 1.0)
                bm = _clamp(bs * 0.5, -1.0, 1.0)
                chain.append(
                    f"colorbalance=rs={rs:.4f}:gs={gs:.4f}:bs={bs:.4f}:rm={rm:.4f}:bm={bm:.4f}"
                )

        chain.append("format=rgba")
        chain.append(f"colorchannelmixer=aa={opacity:.4f}")

        if abs(rotation_deg) > 1e-5:
            rad = math.radians(rotation_deg)
            chain.append(f"rotate={rad:.6f}:c=none:ow=rotw({rad:.6f}):oh=roth({rad:.6f})")

        chain.append(f"setpts=PTS-STARTPTS+{start_time:.6f}/TB")

        v_label = f"v_{k}"
        next_base = f"base_{k + 1}"
        end_time = start_time + timeline_dur
        filter_parts.append(f"[{idx}:v]{','.join(chain)}[{v_label}]")
        filter_parts.append(
            f"[{current_base}][{v_label}]overlay=x=(W-w)/2+{dx:.2f}:y=(H-h)/2+{dy:.2f}"
            f":eof_action=pass:shortest=0:enable='between(t,{start_time:.6f},{end_time:.6f})'[{next_base}]"
        )
        current_base = next_base

    # ASS caption burn-in
    captions = [c for c in (snapshot.get("captions") or []) if str(c.get("text") or "").strip()]
    if burn_captions and captions:
        ass_path = work_dir / "subtitles.ass"
        generate_ass_file(captions=captions, width=width, height=height, out_path=ass_path)
        filter_parts.append(
            f"[{current_base}]format=yuv420p,ass=subtitles.ass:original_size={width}x{height},format=yuv420p[v_final]"
        )
    else:
        filter_parts.append(f"[{current_base}]format=yuv420p[v_final]")

    # 2. Audio Graph
    filter_parts.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={total_dur:.6f}[a_silence]")

    voice_stems: list[str] = []
    music_stems: list[str] = []
    other_stems: list[str] = []

    for j, (idx, track, clip, probe, _is_image, start_time, timeline_dur, speed) in enumerate(audio_items):
        audio_cfg = clip.get("audio") or {}
        src_start = max(
            0.0,
            _num(clip.get("sourceStart", clip.get("inPoint", clip.get("trimStart"))), 0.0),
        )
        if probe.duration > 0.0:
            if src_start >= probe.duration:
                src_start = max(0.0, probe.duration - 0.05)
            src_span = min(timeline_dur * speed, max(0.05, probe.duration - src_start))
        else:
            src_span = max(0.05, timeline_dur * speed)

        a_chain: list[str] = [
            f"atrim=duration={src_span:.6f}",
            "asetpts=PTS-STARTPTS",
        ]
        if abs(speed - 1.0) > 1e-6:
            a_chain.extend(_build_atempo_chain(speed))
        a_chain.extend(
            [
                "aresample=48000:async=1",
                "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo",
                f"atrim=duration={timeline_dur:.6f}",
                "asetpts=PTS-STARTPTS",
            ]
        )

        fade_in = max(0.0, _num(audio_cfg.get("fadeIn", audio_cfg.get("fadeInSec")), 0.0))
        fade_out = max(0.0, _num(audio_cfg.get("fadeOut", audio_cfg.get("fadeOutSec")), 0.0))
        if fade_in > 0.0:
            a_chain.append(f"afade=t=in:st=0:d={min(fade_in, timeline_dur):.4f}")
        if fade_out > 0.0:
            d_out = min(fade_out, timeline_dur)
            st_out = max(0.0, timeline_dur - d_out)
            a_chain.append(f"afade=t=out:st={st_out:.4f}:d={d_out:.4f}")

        gain = _audio_gain(audio_cfg)
        a_chain.append(f"volume={gain:.4f}")

        if start_time > 0.0:
            delay_ms = int(round(start_time * 1000.0))
            if delay_ms > 0:
                a_chain.append(f"adelay=delays={delay_ms}:all=1")

        stem_label = f"a_stem_{j}"
        filter_parts.append(f"[{idx}:a]{','.join(a_chain)}[{stem_label}]")

        track_kind = str(track.get("kind") or "").lower()
        duck_role = str(audio_cfg.get("duckingRole") or "").lower()
        if track_kind == "audio-voice" or duck_role == "voice-trigger":
            voice_stems.append(f"[{stem_label}]")
        elif track_kind == "audio-music" or duck_role == "music-ducked":
            music_stems.append(f"[{stem_label}]")
        else:
            other_stems.append(f"[{stem_label}]")

    active_buses: list[str] = []

    if voice_stems:
        filter_parts.append(
            f"{''.join(voice_stems)}amix=inputs={len(voice_stems)}:duration=longest:normalize=0,"
            f"apad=whole_dur={total_dur:.6f},atrim=duration={total_dur:.6f}[a_voice]"
        )
    if music_stems:
        filter_parts.append(
            f"{''.join(music_stems)}amix=inputs={len(music_stems)}:duration=longest:normalize=0,"
            f"apad=whole_dur={total_dur:.6f},atrim=duration={total_dur:.6f}[a_music]"
        )
    if other_stems:
        filter_parts.append(
            f"{''.join(other_stems)}amix=inputs={len(other_stems)}:duration=longest:normalize=0,"
            f"apad=whole_dur={total_dur:.6f},atrim=duration={total_dur:.6f}[a_other]"
        )
        active_buses.append("[a_other]")

    auto_ducking = bool((snapshot.get("audioMix") or {}).get("autoDucking", False))
    if voice_stems and music_stems and auto_ducking:
        filter_parts.append("[a_voice]asplit=2[a_v_sc][a_v_mix]")
        filter_parts.append(
            "[a_music][a_v_sc]sidechaincompress=threshold=0.03:ratio=6:attack=25:release=350:makeup=1[a_music_ducked]"
        )
        active_buses.append("[a_v_mix]")
        active_buses.append("[a_music_ducked]")
    else:
        if voice_stems:
            active_buses.append("[a_voice]")
        if music_stems:
            active_buses.append("[a_music]")

    if not active_buses:
        filter_parts.append("[a_silence]anull[a_final]")
    else:
        all_inputs = "[a_silence]" + "".join(active_buses)
        m_inputs = 1 + len(active_buses)
        filter_parts.append(
            f"{all_inputs}amix=inputs={m_inputs}:duration=first:dropout_transition=0:normalize=0,"
            f"alimiter=limit=0.95:attack=5:release=50[a_final]"
        )

    filter_complex_pretty = ";\n".join(filter_parts)
    filter_complex = ";".join(filter_parts)
    filter_script_path = work_dir / "filter_complex.txt"
    filter_script_path.write_text(filter_complex_pretty, encoding="utf-8")

    cmd: list[str] = [
        ffmpeg_bin,
        "-y",
        *input_args,
        "-filter_complex",
        filter_complex,
        "-map",
        "[v_final]",
        "-map",
        "[a_final]",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        str(int(crf)),
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(safe_fps),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        "-progress",
        "pipe:1",
        "-nostats",
        "-t",
        f"{total_dur:.6f}",
        str(out_mp4),
    ]

    stderr_lines: list[str] = []
    proc = subprocess.Popen(
        cmd,
        cwd=str(work_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    if process_holder is not None:
        process_holder["proc"] = proc

    def _drain_stderr() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr_lines.append(line)

    stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
    stderr_thread.start()

    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if line.startswith("out_time_us="):
                raw_us = line.split("=", 1)[1].strip()
                if raw_us and raw_us != "N/A":
                    try:
                        out_us = max(0, int(raw_us))
                        cur_sec = min(total_dur, out_us / 1_000_000.0)
                        prog = min(0.99, max(0.0, cur_sec / total_dur))
                        if on_progress is not None:
                            on_progress(prog, cur_sec)
                    except ValueError:
                        pass
        return_code = proc.wait()
        stderr_thread.join(timeout=5.0)
    finally:
        if process_holder is not None and process_holder.get("proc") is proc:
            process_holder.pop("proc", None)

    if return_code != 0:
        err_tail = "".join(stderr_lines[-40:]).strip()
        raise RuntimeError(f"FFmpeg exited with code {return_code}: {err_tail}")

    if on_progress is not None:
        on_progress(1.0, total_dur)

    return {
        "outputPath": str(out_mp4),
        "durationSec": total_dur,
        "width": width,
        "height": height,
        "fps": safe_fps,
        "filterScriptPath": str(filter_script_path) if not owns_work_dir else None,
    }
