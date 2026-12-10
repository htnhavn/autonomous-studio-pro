#!/usr/bin/env python3
"""
@file audio_asset_hunter.py
@description Engine v5.0 Real Online Audio & Foley Harvester.

HARD POLICY (Non-Negotiable):
  - ZERO synthetic wave/sine BGM generation.
  - ZERO synthetic noise/beep SFX generation.
  - ZERO OS default system sounds (/System/Library/Sounds, Windows Media, etc.).

Sources (100% real online CC0 / CC-BY / Public Domain broadcast audio):
  1. Freesound API v2 (optional Priority #1 if FREESOUND_API_KEY is set in .env)
  2. Wikimedia Commons MediaWiki API (real documentary composers like Scott Buckley,
     Alex-Productions, Kevin MacLeod, plus real mechanical/foley recordings)
  3. Internet Archive Audio API (CC0 / Public Domain electronic/ambient recordings)

Every downloaded asset is verified with `ffprobe` + `ffmpeg volumedetect`, trimmed
cleanly (leading silence removed for SFX), transcoded to 44.1kHz stereo WAV, and
recorded with license + attribution URL in `cache/audio_library/manifest.json` so
YouTube descriptions automatically carry exact music/audio credits.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import shutil

ROOT = Path(__file__).resolve().parent.parent


def find_ffmpeg() -> str:
    for cand in [
        shutil.which("ffmpeg"),
        str(Path.home() / ".local" / "bin" / "ffmpeg"),
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
    ]:
        if cand and Path(cand).exists():
            return str(cand)
    return "ffmpeg"

AUDIO_CACHE_DIR = ROOT / "cache" / "audio_library"
MUSIC_CACHE_DIR = AUDIO_CACHE_DIR / "music"
SFX_CACHE_DIR = AUDIO_CACHE_DIR / "sfx"
MANIFEST_PATH = AUDIO_CACHE_DIR / "manifest.json"

USER_AGENT = "AutonomousStudioPro/5.0 (https://github.com/htnhavn/autonomous-studio-pro; documentary-audio-harvester)"

# Curated online search profiles tailored to Track #1 (Tech, AI Architecture & B2B Software)
# and Track #2 (Systems Economics & Documentary)
MUSIC_MOOD_PROFILES: dict[str, dict[str, Any]] = {
    "dark-ambient-tech": {
        "wikimedia_titles": [
            "File:Alex-Productions - Deep (Dark Ambient Background music).oga",
            "File:Scott Buckley – The Long Dark (Ambient Neoclassical Piano).ogg",
        ],
        "wikimedia_queries": [
            "Alex-Productions Deep Dark Ambient",
            "Scott Buckley Long Dark",
            "dark ambient background music",
        ],
        "archive_queries": [
            'mediatype:audio AND collection:opensource_audio AND ("dark ambient" OR "ambient electronic") AND (licenseurl:*zero* OR licenseurl:*cc0*) NOT licenseurl:*nc*',
        ],
        "freesound_query": "dark ambient tech drone underscore loop",
        "min_sec": 35.0,
        "max_sec": 780.0,
    },
    "neoclassical-tension": {
        "wikimedia_titles": [
            "File:Scott Buckley – The Long Dark (Ambient Neoclassical Piano).ogg",
            "File:Alex-Productions - Deep (Dark Ambient Background music).oga",
        ],
        "wikimedia_queries": [
            "Scott Buckley Ambient Neoclassical",
            "ambient piano cinematic",
        ],
        "archive_queries": [
            'mediatype:audio AND collection:opensource_audio AND (ambient piano OR cinematic instrumental) AND (licenseurl:*zero* OR licenseurl:*cc0*) NOT licenseurl:*nc*',
        ],
        "freesound_query": "cinematic documentary ambient piano tension",
        "min_sec": 35.0,
        "max_sec": 780.0,
    },
    "analytical-minimal": {
        "wikimedia_titles": [
            "File:Alex-Productions - Deep (Dark Ambient Background music).oga",
            "File:Generative Digital Synthesizer Improv in a DAW 2.wav",
        ],
        "wikimedia_queries": [
            "Generative Digital Synthesizer Improv",
            "Alex-Productions Ambient",
        ],
        "archive_queries": [
            'mediatype:audio AND collection:opensource_audio AND (minimal electronic OR synth ambient) AND (licenseurl:*zero* OR licenseurl:*cc0*) NOT licenseurl:*nc*',
        ],
        "freesound_query": "minimal electronic pulse underscore",
        "min_sec": 30.0,
        "max_sec": 780.0,
    },
}

SFX_PROFILES: dict[str, dict[str, Any]] = {
    "ui-click": {
        "wikimedia_titles": [
            "File:Computer mouse single click.ogg",
            "File:Computer Mouse Click.wav",
        ],
        "wikimedia_queries": ["Computer mouse single click", "Computer Mouse Click"],
        "freesound_query": "clean ui click mechanical switch soft",
        "min_sec": 0.03,
        "max_source_sec": 30.0,
        "trim_sec": 0.35,
    },
    "keyboard-burst": {
        "wikimedia_titles": [
            "File:Typing on Keychron V1 Ultra (Red Linear Switch).wav",
            "File:WWS Typewriter.ogg",
        ],
        "wikimedia_queries": ["Typing on Keychron V1 Ultra", "mechanical keyboard typing"],
        "freesound_query": "mechanical keyboard typing burst clean",
        "min_sec": 0.25,
        "max_source_sec": 60.0,
        "trim_sec": 1.45,
    },
    "camera-shutter": {
        "wikimedia_titles": [
            "File:Canon T50 shutter noise.ogg",
            "File:Holga shutter.ogg",
        ],
        "wikimedia_queries": ["Canon T50 shutter noise", "camera shutter"],
        "freesound_query": "camera shutter click mechanical",
        "min_sec": 0.06,
        "max_source_sec": 20.0,
        "trim_sec": 0.55,
    },
    "paper-turn": {
        "wikimedia_titles": [
            "File:WWS Typewriter.ogg",
            "File:Wind rustling (Gravity Sound).mp3",
        ],
        "wikimedia_queries": ["WWS Typewriter", "paper rustle"],
        "freesound_query": "paper page turn rustle document foley",
        "min_sec": 0.12,
        "max_source_sec": 35.0,
        "trim_sec": 0.85,
    },
    "sub-impact": {
        "wikimedia_titles": [
            "File:Gong or bell vibrant (short).ogg",
            "File:Gong55.ogg",
        ],
        "wikimedia_queries": ["Gong or bell vibrant short", "timpani hit"],
        "freesound_query": "cinematic sub bass impact boom hit",
        "min_sec": 0.15,
        "max_source_sec": 30.0,
        "trim_sec": 1.6,
    },
    "whoosh-air": {
        "wikimedia_titles": [
            "File:Wind rustling (Gravity Sound).mp3",
            "File:Wind outside atmosphere (Gravity Sound).wav",
        ],
        "wikimedia_queries": ["Wind rustling Gravity Sound", "wind whoosh"],
        "freesound_query": "clean subtle whoosh transition air",
        "min_sec": 0.15,
        "max_source_sec": 45.0,
        "trim_sec": 0.85,
    },
    "server-hum": {
        "wikimedia_titles": [
            "File:Wind outside atmosphere (Gravity Sound).wav",
        ],
        "wikimedia_queries": ["server room hum", "computer fan noise"],
        "freesound_query": "server room ambient hum datacenter",
        "min_sec": 1.0,
        "max_source_sec": 180.0,
        "trim_sec": 8.0,
    },
}

# Reject speech/phonetics/pronunciation/podcast files that pollute generic queries
REJECT_TITLE_KEYWORDS = (
    "pronunciation",
    "alveolar",
    "palatoalveolar",
    "retrflx",
    "velar",
    "bilabial",
    "dental click",
    "en-us-",
    "en-uk-",
    "spoken",
    "podcast",
    "interview",
    "lecture",
    "audiobook",
    "speech",
    "full album",
)

ALLOWED_LICENSES = ("cc0", "public domain", "pd", "cc-by", "cc by", "attribution")


@dataclass
class HarvestedAudioAsset:
    slot: str
    kind: str  # "music" | "sfx"
    local_wav_path: str
    source_provider: str
    title: str
    author: str
    license_name: str
    source_url: str
    duration_sec: float
    mean_volume_db: float
    sample_rate: int = 44100


def _load_dotenv_key(key_name: str) -> str:
    val = os.environ.get(key_name, "").strip()
    if val:
        return val
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key_name:
                return v.strip().strip('"').strip("'")
    return ""


def _http_get_json(url: str, timeout: int = 15) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_download(url: str, dest: Path, timeout: int = 45) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as f:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)
    tmp.replace(dest)
    return dest


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def _probe_audio(path: Path) -> tuple[float, int, float]:
    """Return (duration_sec, sample_rate, mean_volume_db) via ffprobe + ffmpeg."""
    ffmpeg = find_ffmpeg()
    ffprobe = str(Path(ffmpeg).with_name("ffprobe"))
    if not Path(ffprobe).exists():
        ffprobe = "ffprobe"

    probe_cmd = [
        ffprobe,
        "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=sample_rate:format=duration",
        "-of", "json",
        str(path),
    ]
    proc = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=20, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {path}: {proc.stderr.strip()}")
    info = json.loads(proc.stdout)
    streams = info.get("streams") or []
    if not streams:
        raise RuntimeError(f"No audio stream found in {path}")
    sr = int(streams[0].get("sample_rate") or 44100)
    dur = float((info.get("format") or {}).get("duration") or 0.0)

    vol_cmd = [
        ffmpeg, "-hide_banner", "-nostats",
        "-i", str(path),
        "-t", str(min(dur if dur > 0 else 20.0, 30.0)),
        "-af", "volumedetect",
        "-f", "null", "-",
    ]
    vproc = subprocess.run(vol_cmd, capture_output=True, text=True, timeout=25, check=False)
    m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", vproc.stderr)
    mean_db = float(m.group(1)) if m else -99.0
    return dur, sr, mean_db


def _transcode_to_clean_wav(
    raw_path: Path,
    wav_path: Path,
    *,
    kind: str,
    trim_sec: float | None = None,
) -> tuple[float, float]:
    """Transcode real downloaded audio into broadcast-ready 44.1kHz stereo WAV."""
    ffmpeg = find_ffmpeg()
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    filters: list[str] = []
    if kind == "sfx":
        # Strip dead leading silence so foley triggers right on frame 0
        filters.append("silenceremove=start_periods=1:start_duration=0.01:start_threshold=-42dB")
        if trim_sec and trim_sec > 0.1:
            fade_out_start = max(0.05, trim_sec - 0.08)
            filters.append(f"atrim=0:{trim_sec:.3f}")
            filters.append("afade=t=in:st=0:d=0.008")
            filters.append(f"afade=t=out:st={fade_out_start:.3f}:d=0.08")
    else:
        # Clean gentle fade in/out for music bed loopability
        filters.append("afade=t=in:st=0:d=0.35")

    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(raw_path),
    ]
    if filters:
        cmd += ["-af", ",".join(filters)]
    cmd += [
        "-ar", "44100",
        "-ac", "2",
        "-c:a", "pcm_s16le",
        str(wav_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0 or not wav_path.exists():
        raise RuntimeError(f"FFmpeg transcode failed for {raw_path}: {proc.stderr.strip()}")
    dur, _sr, mean_db = _probe_audio(wav_path)
    return dur, mean_db


def _is_acceptable_license(license_str: str) -> bool:
    low = (license_str or "").lower()
    if not low:
        return False
    if "nc" in low and "cc" in low:
        # Avoid Non-Commercial licenses for monetized YouTube channels
        return False
    return any(tok in low for tok in ALLOWED_LICENSES)


def _search_freesound(query: str, *, kind: str, min_sec: float, max_sec: float) -> list[dict[str, Any]]:
    api_key = _load_dotenv_key("FREESOUND_API_KEY")
    if not api_key:
        return []
    params = urllib.parse.urlencode({
        "query": query,
        "filter": f'license:"Creative Commons 0" duration:[{min_sec:.1f} TO {max_sec:.1f}]',
        "fields": "id,name,username,license,duration,url,previews",
        "page_size": 8,
        "token": api_key,
    })
    url = f"https://freesound.org/apiv2/search/text/?{params}"
    try:
        data = _http_get_json(url, timeout=15)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for item in data.get("results") or []:
        previews = item.get("previews") or {}
        dl = previews.get("preview-hq-mp3") or previews.get("preview-hq-ogg")
        if not dl:
            continue
        out.append({
            "provider": "freesound",
            "title": str(item.get("name") or query),
            "author": str(item.get("username") or "Freesound Creator"),
            "license": "CC0",
            "source_url": str(item.get("url") or dl),
            "download_url": str(dl),
            "duration_sec": float(item.get("duration") or 0.0),
        })
    return out


def _fetch_wikimedia_titles(titles: list[str]) -> list[dict[str, Any]]:
    if not titles:
        return []
    params = urllib.parse.urlencode({
        "action": "query",
        "titles": "|".join(titles),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "format": "json",
    })
    url = f"https://commons.wikimedia.org/w/api.php?{params}"
    try:
        data = _http_get_json(url, timeout=15)
    except Exception:
        return []
    pages = (data.get("query") or {}).get("pages") or {}
    out: list[dict[str, Any]] = []
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        dl_url = str(info.get("url") or "")
        if not dl_url:
            continue
        meta = info.get("extmetadata") or {}
        lic = _strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
        if not _is_acceptable_license(lic):
            continue
        author = _strip_html((meta.get("Artist") or {}).get("value", "")) or "Wikimedia Commons Contributor"
        out.append({
            "provider": "wikimedia-commons",
            "title": str(page.get("title") or "").replace("File:", "").strip(),
            "author": author[:120],
            "license": lic,
            "source_url": str(info.get("descriptionurl") or dl_url),
            "download_url": dl_url,
            "duration_sec": 0.0,
        })
    return out


def _search_wikimedia_commons(
    query: str, *, min_sec: float, max_sec: float, limit: int = 8
) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "action": "query",
        "generator": "search",
        "gsrsearch": f"filetype:audio {query}",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "format": "json",
    })
    url = f"https://commons.wikimedia.org/w/api.php?{params}"
    try:
        data = _http_get_json(url, timeout=15)
    except Exception:
        return []
    pages = (data.get("query") or {}).get("pages") or {}
    candidates: list[dict[str, Any]] = []
    for page in pages.values():
        title = str(page.get("title") or "")
        low_title = title.lower()
        if any(bad in low_title for bad in REJECT_TITLE_KEYWORDS):
            continue
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        dl_url = str(info.get("url") or "")
        if not dl_url or not any(dl_url.lower().endswith(ext) for ext in (".ogg", ".oga", ".wav", ".mp3", ".flac", ".opus")):
            continue
        meta = info.get("extmetadata") or {}
        lic = _strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
        if not _is_acceptable_license(lic):
            continue
        author = _strip_html((meta.get("Artist") or {}).get("value", "")) or "Wikimedia Commons Contributor"
        desc_url = str(info.get("descriptionurl") or dl_url)
        candidates.append({
            "provider": "wikimedia-commons",
            "title": title.replace("File:", "").strip(),
            "author": author[:120],
            "license": lic,
            "source_url": desc_url,
            "download_url": dl_url,
            "duration_sec": 0.0,
        })
    return candidates


def _search_internet_archive(query: str, *, min_sec: float, max_sec: float, limit: int = 5) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "q": query,
        "fl[]": ["identifier", "title", "creator", "licenseurl"],
        "sort[]": "downloads desc",
        "rows": str(limit),
        "output": "json",
    }, doseq=True)
    url = f"https://archive.org/advancedsearch.php?{params}"
    try:
        data = _http_get_json(url, timeout=15)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for doc in (data.get("response") or {}).get("docs") or []:
        ident = str(doc.get("identifier") or "")
        title = str(doc.get("title") or ident)
        if not ident or any(bad in title.lower() for bad in REJECT_TITLE_KEYWORDS):
            continue
        lic_url = str(doc.get("licenseurl") or "").lower()
        if "nc" in lic_url or "noncommercial" in lic_url:
            continue
        lic_label = "CC0" if ("zero" in lic_url or "publicdomain" in lic_url) else "CC-BY"
        try:
            meta = _http_get_json(f"https://archive.org/metadata/{urllib.parse.quote(ident)}", timeout=12)
        except Exception:
            continue
        for f in meta.get("files") or []:
            fname = str(f.get("name") or "")
            if not fname.lower().endswith((".mp3", ".ogg", ".wav", ".flac")):
                continue
            try:
                dur = float(f.get("length") or 0.0)
            except Exception:
                dur = 0.0
            if dur > 0 and (dur < min_sec or dur > max_sec):
                continue
            dl_url = f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(fname)}"
            out.append({
                "provider": "internet-archive",
                "title": f"{title} — {Path(fname).stem}",
                "author": str(doc.get("creator") or "Internet Archive Contributor")[:120],
                "license": lic_label,
                "source_url": f"https://archive.org/details/{ident}",
                "download_url": dl_url,
                "duration_sec": dur,
            })
            break
    return out


def _load_manifest() -> dict[str, Any]:
    if MANIFEST_PATH.exists():
        try:
            return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"version": "5.0.0", "assets": {}}


def _save_manifest(manifest: dict[str, Any]) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def harvest_audio_slot(
    slot: str,
    *,
    kind: str,
    custom_query: str | None = None,
    force: bool = False,
) -> HarvestedAudioAsset:
    """Resolve and cache a REAL online CC0/CC-BY audio track or foley SFX.

    NEVER falls back to synthetic audio or OS defaults. Raises RuntimeError on failure.
    """
    manifest = _load_manifest()
    cache_key = f"{kind}:{slot}" if not custom_query else f"{kind}:{slot}:{hashlib.sha1(custom_query.encode()).hexdigest()[:8]}"

    if not force and cache_key in manifest.get("assets", {}):
        cached = manifest["assets"][cache_key]
        wav_path = ROOT / cached["local_wav_path"]
        if wav_path.exists() and wav_path.stat().st_size > 2048:
            return HarvestedAudioAsset(**cached)

    if kind == "music":
        profile = MUSIC_MOOD_PROFILES.get(slot, MUSIC_MOOD_PROFILES["dark-ambient-tech"])
        min_sec = float(profile["min_sec"])
        max_sec = float(profile["max_sec"])
        trim_sec = None
        target_dir = MUSIC_CACHE_DIR
    elif kind == "sfx":
        profile = SFX_PROFILES.get(slot, SFX_PROFILES["ui-click"])
        min_sec = float(profile["min_sec"])
        max_sec = float(profile["max_source_sec"])
        trim_sec = float(profile["trim_sec"])
        target_dir = SFX_CACHE_DIR
    else:
        raise ValueError(f"Unsupported audio kind: {kind}")

    candidates: list[dict[str, Any]] = []

    # Priority 1: Freesound API (if user configured FREESOUND_API_KEY)
    fs_q = custom_query or profile.get("freesound_query") or slot
    candidates.extend(_search_freesound(fs_q, kind=kind, min_sec=min_sec, max_sec=max_sec))

    # Priority 2A: Verified Commercial-Safe Wikimedia Commons Studio Titles (CC0 / CC-BY)
    if not custom_query and profile.get("wikimedia_titles"):
        candidates.extend(_fetch_wikimedia_titles(list(profile["wikimedia_titles"])))

    # Priority 2B: Dynamic Wikimedia Commons MediaWiki API search
    wm_queries = ([custom_query] if custom_query else []) + list(profile.get("wikimedia_queries") or [])
    for q in wm_queries:
        if len(candidates) >= 6:
            break
        found = _search_wikimedia_commons(q, min_sec=min_sec, max_sec=max_sec)
        candidates.extend(found)

    # Priority 3: Internet Archive Audio API (CC0 / CC-BY)
    if len(candidates) < 2 and kind == "music":
        for aq in profile.get("archive_queries") or []:
            candidates.extend(_search_internet_archive(aq, min_sec=min_sec, max_sec=max_sec))

    if not candidates:
        raise RuntimeError(
            f"[ZERO_SYNTH_POLICY] Could not find any verified online CC0/CC-BY audio for {kind}:{slot}. "
            "Synthetic fallback is strictly disabled in Engine v5.0."
        )

    errors: list[str] = []
    for cand in candidates:
        dl_url = cand["download_url"]
        ext = Path(urllib.parse.urlparse(dl_url).path).suffix or ".ogg"
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{slot}_{hashlib.sha1(dl_url.encode()).hexdigest()[:8]}")
        raw_path = target_dir / "raw" / f"{slug}{ext}"
        wav_path = target_dir / f"{slug}.wav"
        try:
            _http_download(dl_url, raw_path)
            raw_dur, _sr, raw_db = _probe_audio(raw_path)
            if raw_dur < min_sec:
                errors.append(f"{cand['title']}: too short ({raw_dur:.2f}s)")
                continue
            if raw_db < -60.0:
                errors.append(f"{cand['title']}: near-silent ({raw_db:.1f}dB)")
                continue
            clean_dur, clean_db = _transcode_to_clean_wav(
                raw_path, wav_path, kind=kind, trim_sec=trim_sec
            )
            if clean_dur < (0.04 if kind == "sfx" else 30.0) or clean_db < -55.0:
                errors.append(f"{cand['title']}: invalid after transcode ({clean_dur:.2f}s, {clean_db:.1f}dB)")
                continue

            asset = HarvestedAudioAsset(
                slot=slot,
                kind=kind,
                local_wav_path=str(wav_path.relative_to(ROOT)),
                source_provider=cand["provider"],
                title=cand["title"],
                author=cand["author"],
                license_name=cand["license"],
                source_url=cand["source_url"],
                duration_sec=round(clean_dur, 3),
                mean_volume_db=round(clean_db, 2),
                sample_rate=44100,
            )
            manifest.setdefault("assets", {})[cache_key] = asdict(asset)
            _save_manifest(manifest)
            return asset
        except Exception as exc:
            errors.append(f"{cand.get('title', dl_url)}: {exc}")
            continue

    raise RuntimeError(
        f"[ZERO_SYNTH_POLICY] All {len(candidates)} online audio candidates failed verification for {kind}:{slot}: "
        + "; ".join(errors[:5])
    )


def harvest_track1_audio_kit(force: bool = False) -> dict[str, Any]:
    """Ensure the complete Track #1 real broadcast music + foley SFX library is cached locally."""
    music_slots = ["dark-ambient-tech", "neoclassical-tension"]
    sfx_slots = ["ui-click", "keyboard-burst", "camera-shutter", "paper-turn", "sub-impact", "whoosh-air"]
    results: dict[str, Any] = {"music": {}, "sfx": {}}
    for m in music_slots:
        results["music"][m] = asdict(harvest_audio_slot(m, kind="music", force=force))
    for s in sfx_slots:
        results["sfx"][s] = asdict(harvest_audio_slot(s, kind="sfx", force=force))
    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Engine v5.0 Online CC0/CC-BY Audio & Foley Harvester")
    parser.add_argument("--kit", action="store_true", help="Harvest full Track #1 real music + foley SFX kit")
    parser.add_argument("--kind", choices=["music", "sfx"], default="music")
    parser.add_argument("--slot", default="dark-ambient-tech")
    parser.add_argument("--query", default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.kit:
        out = harvest_track1_audio_kit(force=args.force)
    else:
        out = asdict(harvest_audio_slot(args.slot, kind=args.kind, custom_query=args.query, force=args.force))
    print(json.dumps(out, ensure_ascii=False, indent=2))
