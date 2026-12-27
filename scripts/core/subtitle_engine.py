"""3-Layer Subtitle & Text-Echo-VO Engine (v13.0).

Separates:
  Layer 1 — Accessible Closed Captions (.srt / .vtt sidecars generated from ElevenLabs word timestamps)
  Layer 2 — Distilled Editorial Emphasis (<= 5-6 words, NEVER echoing full VO sentences)
  Layer 3 — Evidence / Document / Data Text
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of", "by",
    "with", "from", "as", "is", "was", "were", "be", "been", "are", "had", "has", "have",
    "that", "this", "it", "its", "their", "his", "her", "into", "past", "one", "then",
}


def _fmt_srt_ts(sec: float) -> str:
    ms = max(0, int(round(sec * 1000.0)))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, frac = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{frac:03d}"


def _fmt_vtt_ts(sec: float) -> str:
    return _fmt_srt_ts(sec).replace(",", ".")


def _wrap_caption_lines(text: str, max_chars: int = 42, max_lines: int = 2) -> str:
    words = text.split()
    if not words:
        return ""
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        trial = " ".join([*cur, w])
        if cur and len(trial) > max_chars and len(lines) < max_lines - 1:
            lines.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    return "\n".join(lines[:max_lines])


def build_caption_cues(
    all_words: list[dict[str, Any]],
    *,
    max_chars_per_cue: int = 76,
    max_dur_sec: float = 4.2,
    pause_split_sec: float = 0.50,
) -> list[dict[str, Any]]:
    """Group word-level timings into readable broadcast captions (<= 42 chars/line, max 2 lines)."""
    cues: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []

    def _flush() -> None:
        if not buf:
            return
        st = float(buf[0].get("startSec", 0.0))
        en = max(st + 0.35, float(buf[-1].get("endSec", st + 0.4)))
        raw = " ".join(str(w.get("word") or "").strip() for w in buf if str(w.get("word") or "").strip())
        if raw:
            cues.append({
                "index": len(cues) + 1,
                "startSec": round(st, 3),
                "endSec": round(en, 3),
                "text": _wrap_caption_lines(raw, max_chars=42, max_lines=2),
            })
        buf.clear()

    for w in all_words:
        tok = str(w.get("word") or "").strip()
        if not tok:
            continue
        st = float(w.get("startSec", 0.0))
        en = float(w.get("endSec", st + 0.15))
        if buf:
            prev_en = float(buf[-1].get("endSec", st))
            cur_st = float(buf[0].get("startSec", st))
            cur_len = sum(len(str(x.get("word") or "")) + 1 for x in buf)
            ends_sentence = str(buf[-1].get("word") or "").endswith((".", "!", "?"))
            if (
                ends_sentence
                or (st - prev_en) >= pause_split_sec
                or (en - cur_st) >= max_dur_sec
                or (cur_len + len(tok)) > max_chars_per_cue
            ):
                _flush()
        buf.append({"word": tok, "startSec": st, "endSec": en})
    _flush()

    # Anti-orphan pass: never leave a 1-word orphan cue dangling when mergeable into previous cue
    merged: list[dict[str, Any]] = []
    for cue in cues:
        toks = cue["text"].replace("\n", " ").split()
        if (
            merged
            and len(toks) == 1
            and (cue["startSec"] - merged[-1]["endSec"]) <= 0.45
            and (cue["endSec"] - merged[-1]["startSec"]) <= max_dur_sec + 1.1
        ):
            combined_raw = merged[-1]["text"].replace("\n", " ") + " " + toks[0]
            if len(combined_raw) <= max_chars_per_cue + 12:
                merged[-1]["endSec"] = cue["endSec"]
                merged[-1]["text"] = _wrap_caption_lines(combined_raw, max_chars=42, max_lines=2)
                continue
        merged.append(cue)

    for idx, cue in enumerate(merged, 1):
        cue["index"] = idx

    # Clamp overlapping cue boundaries cleanly
    for i in range(len(merged) - 1):
        if merged[i]["endSec"] > merged[i + 1]["startSec"]:
            merged[i]["endSec"] = round(max(merged[i]["startSec"] + 0.25, merged[i + 1]["startSec"] - 0.02), 3)
    return merged


def generate_srt_from_words(all_words: list[dict[str, Any]]) -> str:
    cues = build_caption_cues(all_words)
    blocks = [
        f"{c['index']}\n{_fmt_srt_ts(c['startSec'])} --> {_fmt_srt_ts(c['endSec'])}\n{c['text']}"
        for c in cues
    ]
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def generate_vtt_from_words(all_words: list[dict[str, Any]]) -> str:
    cues = build_caption_cues(all_words)
    blocks = [
        f"{_fmt_vtt_ts(c['startSec'])} --> {_fmt_vtt_ts(c['endSec'])}\n{c['text']}"
        for c in cues
    ]
    return "WEBVTT\n\n" + "\n\n".join(blocks) + ("\n" if blocks else "")


def write_subtitle_sidecars(radio_cut: dict[str, Any], out_dir: Path, stem: str) -> dict[str, str]:
    """Emit `.srt` and `.vtt` sidecar files directly from `radio_cut['allWords']`."""
    words = radio_cut.get("allWords") or []
    out_dir.mkdir(parents=True, exist_ok=True)
    srt_path = out_dir / f"{stem}.srt"
    vtt_path = out_dir / f"{stem}.vtt"
    srt_path.write_text(generate_srt_from_words(words), encoding="utf-8")
    vtt_path.write_text(generate_vtt_from_words(words), encoding="utf-8")
    return {"srtPath": str(srt_path), "vttPath": str(vtt_path)}


def extract_text_echo_ratio(on_screen_text: str, vo_text: str) -> float:
    """Return fraction of meaningful on-screen words that merely duplicate the spoken VO."""
    screen_toks = [t for t in re.findall(r"[a-z0-9]+", (on_screen_text or "").lower()) if t not in _STOPWORDS and len(t) > 1]
    if not screen_toks:
        return 0.0
    vo_set = {t for t in re.findall(r"[a-z0-9]+", (vo_text or "").lower()) if t not in _STOPWORDS and len(t) > 1}
    if not vo_set:
        return 0.0
    hits = sum(1 for t in screen_toks if t in vo_set)
    return hits / float(len(screen_toks))
