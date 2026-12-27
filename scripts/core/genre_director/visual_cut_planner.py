"""Plan visual cuts from timed narration and editorial retention beats."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from math import ceil, floor, isfinite
from typing import Any

MIN_CUT_SEC = 1.5
MAX_CUT_SEC = 3.5
TARGET_CUT_SEC = 2.5
THESIS_PIVOT_SEC = 30.0
REHOOK_WINDOW_SEC = (75.0, 135.0)
REHOOK_DROP_SEC = 0.5
_CLAUSE_JOINERS = {"although", "because", "but", "however", "since", "so", "therefore", "when", "while", "yet"}


class VisualCutPlanner:
    """Return continuous timing windows for separately authored visual payloads."""

    def plan(self, radio_cut: dict[str, Any]) -> dict[str, Any]:
        duration = float(radio_cut["totalDurationSec"])
        if not isfinite(duration) or duration <= 0:
            raise ValueError("Visual cut planning requires a positive radio cut duration")
        beats = radio_cut.get("beats") or []
        words = sorted(
            (word for beat in beats for word in beat.get("words", [])),
            key=lambda word: word["start_sec"],
        )
        word_starts = [float(word["start_sec"]) for word in words]
        clause_starts: set[float] = set()
        for beat in beats:
            clause_starts.add(float(beat["voice_start_sec"]))
            previous = ""
            for word in beat.get("words", []):
                token = str(word["word"])
                if previous and (
                    previous.rstrip('”"’)').endswith((".", ",", ";", ":", "?", "!", "—", "–"))
                    or token.lower().strip('“"(') in _CLAUSE_JOINERS
                ):
                    clause_starts.add(float(word["start_sec"]))
                previous = token
        clauses = sorted(time for time in clause_starts if 0 < time < duration)

        chapter_edges = {0.0, duration}
        chapter_edges.update(float(ch["start_sec"]) for ch in radio_cut.get("chapters", []))
        landmarks: dict[float, str] = {}
        if duration >= THESIS_PIVOT_SEC + MIN_CUT_SEC:
            pivot = min(chapter_edges, key=lambda edge: (abs(edge - THESIS_PIVOT_SEC), edge))
            if abs(pivot - THESIS_PIVOT_SEC) >= MIN_CUT_SEC or pivot == duration:
                pivot = THESIS_PIVOT_SEC
            landmarks[pivot] = "thesis_pivot"

        hard_drops = []
        rehook_min, rehook_max = REHOOK_WINDOW_SEC
        if duration >= rehook_min + MIN_CUT_SEC:
            rehook_max = min(rehook_max, duration - MIN_CUT_SEC)
            target = min(rehook_max, max(rehook_min, duration * 2 / 3))
            fixed = chapter_edges | landmarks.keys()

            def fits(time: float) -> bool:
                return rehook_min <= time <= rehook_max and all(
                    time == edge or abs(time - edge) >= MIN_CUT_SEC for edge in fixed
                )

            gaps = [
                float(left["voice_end_sec"])
                for left, right in zip(beats, beats[1:])
                if float(right["voice_start_sec"]) - float(left["voice_end_sec"]) >= REHOOK_DROP_SEC
            ]
            candidates = (
                [time for time in gaps if fits(time)]
                or [time for time in clauses if fits(time) and abs(time - target) <= TARGET_CUT_SEC]
                or [time for time in [target, rehook_min, rehook_max, *fixed] if fits(time)]
            )
            if candidates:
                rehook = min(candidates, key=lambda time: (abs(time - target), time))
                landmarks[rehook] = "retention_rehook"
                hard_drops.append({"start": round(rehook, 3), "durationSec": REHOOK_DROP_SEC})

        fixed_edges = sorted(chapter_edges | landmarks.keys())
        cuts = []
        for start, end in zip(fixed_edges, fixed_edges[1:]):
            if end - start < MIN_CUT_SEC and len(fixed_edges) > 2:
                raise ValueError(f"Visual cut boundaries at {start:.3f}s and {end:.3f}s are too close")
            cursor = start
            while end - cursor > MAX_CUT_SEC:
                remaining = end - cursor
                count = max(ceil(remaining / MAX_CUT_SEC), round(remaining / TARGET_CUT_SEC))
                count = min(count, floor(remaining / MIN_CUT_SEC))
                ideal = cursor + remaining / count
                low = max(cursor + MIN_CUT_SEC, end - (count - 1) * MAX_CUT_SEC, ideal - 0.55)
                high = min(cursor + MAX_CUT_SEC, end - (count - 1) * MIN_CUT_SEC, ideal + 0.55)
                nearby = clauses[bisect_left(clauses, low):bisect_right(clauses, high)]
                next_cut = min(nearby, key=lambda time: abs(time - ideal)) if nearby else ideal
                cuts.append(self._cut(cursor, next_cut, landmarks, words, word_starts))
                cursor = next_cut
            cuts.append(self._cut(cursor, end, landmarks, words, word_starts))

        # Build v11 Two-Clock Macro Scenes (5.0-9.0s locked spatial canvases grouping 2-4 micro beats!)
        macro_scenes: list[dict[str, Any]] = []
        cur_group: list[dict[str, Any]] = []
        for cut in cuts:
            cur_dur = (cur_group[-1]["endAnchor"] - cur_group[0]["startAnchor"]) if cur_group else 0.0
            next_dur = cut["endAnchor"] - (cur_group[0]["startAnchor"] if cur_group else cut["startAnchor"])
            breaks_macro = bool(
                cur_group
                and (
                    cut.get("retentionBeat") in ("thesis_pivot", "retention_rehook")
                    or (cur_group[-1]["endAnchor"] in chapter_edges)
                    or (next_dur > 9.0 and cur_dur >= 4.5)
                    or len(cur_group) >= 3
                )
            )
            if breaks_macro:
                macro_scenes.append({
                    "macroId": f"macro_{len(macro_scenes) + 1:03d}",
                    "startAnchor": cur_group[0]["startAnchor"],
                    "endAnchor": cur_group[-1]["endAnchor"],
                    "durationSec": round(cur_group[-1]["endAnchor"] - cur_group[0]["startAnchor"], 3),
                    "microBeats": cur_group,
                })
                cur_group = []
            cur_group.append(cut)
        if cur_group:
            macro_scenes.append({
                "macroId": f"macro_{len(macro_scenes) + 1:03d}",
                "startAnchor": cur_group[0]["startAnchor"],
                "endAnchor": cur_group[-1]["endAnchor"],
                "durationSec": round(cur_group[-1]["endAnchor"] - cur_group[0]["startAnchor"], 3),
                "microBeats": cur_group,
            })

        return {"cuts": cuts, "macroScenes": macro_scenes, "hardSilenceDrops": hard_drops}

    @staticmethod
    def _cut(
        start: float,
        end: float,
        landmarks: dict[float, str],
        words: list[dict[str, Any]],
        word_starts: list[float],
    ) -> dict[str, Any]:
        first = bisect_left(word_starts, start)
        last = bisect_left(word_starts, end)
        return {
            "shotId": f"cut_{round(start * 1000):07d}",
            "startAnchor": round(start, 3),
            "endAnchor": round(end, 3),
            "transitionIn": "cut",
            "narration": " ".join(str(word["word"]) for word in words[first:last]),
            **({"retentionBeat": landmarks[start]} if start in landmarks else {}),
        }
