"""Shared resolver for absolute radio-cut anchors used by compilation and validation."""

from __future__ import annotations

from typing import Any


def make_anchor_resolver(radio_cut: dict[str, Any]):
    beats = {b["line_id"]: b for b in radio_cut.get("beats") or []}
    chapters = {ch["chapter_id"]: ch for ch in radio_cut.get("chapters", [])}
    all_words = radio_cut.get("allWords") or []
    total_sec = float(radio_cut.get("totalDurationSec") or 0.0)

    def resolve(val: Any, offset_sec: float = 0.0) -> float:
        if isinstance(val, (int, float)):
            base = float(val)
        else:
            s = str(val or "0").strip()
            if s == "end":
                base = total_sec
            elif s.startswith(("chapter_start:", "chapter_end:")):
                anchor, chapter_id = s.split(":", 1)
                field = "start_sec" if anchor == "chapter_start" else "end_sec"
                base = float(chapters[chapter_id][field])
            elif s.startswith("line_start:"):
                base = float(beats[s.split(":", 1)[1]]["voice_start_sec"])
            elif s.startswith("line_end:"):
                base = float(beats[s.split(":", 1)[1]]["voice_end_sec"])
            elif s.startswith("segment_end:"):
                base = float(beats[s.split(":", 1)[1]]["segment_end_sec"])
            elif s.startswith("line_word:"):
                _, lid, needle = s.split(":", 2)
                needle_low = needle.lower().strip()
                base = float(beats[lid]["voice_start_sec"])
                for w in beats[lid].get("words") or []:
                    if needle_low in str(w.get("word") or "").lower():
                        base = float(w["start_sec"])
                        break
            elif s.startswith("word:"):
                needle = s.split(":", 1)[1].lower().strip()
                base = 0.0
                for w in all_words:
                    if needle in str(w.get("word") or "").lower():
                        base = float(w["start_sec"])
                        break
            else:
                base = float(s)
        return max(0.0, min(total_sec, base + float(offset_sec or 0.0)))

    return resolve
