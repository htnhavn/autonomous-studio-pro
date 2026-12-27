"""Narrative Beat Director & Retention Structure Gate (v13.0).

Replaces Wikipedia-style summary checklists ('three-step plan') with curiosity-driven
editorial beats: ANOMALY -> QUESTION -> CONTEXT -> DISCOVERY -> COMPLICATION -> REVERSAL -> CONSEQUENCE -> CALLBACK.
"""
from __future__ import annotations

import re
from typing import Any

CANONICAL_BEAT_ROLES = (
    "ANOMALY",
    "QUESTION",
    "CONTEXT",
    "DISCOVERY",
    "COMPLICATION",
    "REVERSAL",
    "CONSEQUENCE",
    "CALLBACK",
    "CLIFFHANGER",
)

CHECKLIST_KILLERS = (
    r"\bthree[- ]step plan\b",
    r"\b3[- ]step plan\b",
    r"\bfive[- ]step\b",
    r"\bhere are (?:three|3|five|5) (?:reasons|steps|ways)\b",
)

AI_GIMMICK_PHRASES = (
    r"\bstay (?:until|for) part\b",
    r"\bwait until part\b",
    r"\bto unlock\b",
    r"\bwait until the end\b",
    r"\blittle did they know\b",
    r"\bin a world where\b",
    r"\blet'?s dive (?:right )?in\b",
)

CLICHE_HOOK_STARTERS = (
    "imagine waking up to",
    "imagine a world where",
    "have you ever wondered",
    "what if i told you",
    "in today's video",
)


def validate_narrative_beats(project: dict[str, Any], *, strict: bool = False) -> dict[str, Any]:
    """Audit narrative beat graph, human anchor presence, curiosity preservation, and callback payoff."""
    errors: list[str] = []
    warnings: list[str] = []

    script = project.get("script") or {}
    lines = script.get("lines") or []
    first_vo = str(lines[0].get("text") or "").strip().lower() if lines else ""
    full_vo_low = " ".join(str(line.get("text") or "") for line in lines).lower()

    for starter in CLICHE_HOOK_STARTERS:
        if first_vo.startswith(starter):
            msg = f"GATE_CLICHE_HOOK: Opening line uses formulaic starter '{starter}' instead of a concrete anomaly/human moment"
            (errors if strict else warnings).append(msg)

    for pat in CHECKLIST_KILLERS:
        if re.search(pat, full_vo_low):
            msg = f"GATE_CHECKLIST_SPOILER: VO uses checklist structure matching `{pat}` which collapses curiosity into a predictable presentation"
            (errors if strict else warnings).append(msg)

    for pat in AI_GIMMICK_PHRASES:
        if re.search(pat, full_vo_low):
            msg = f"GATE_CHEAP_AI_GIMMICK: VO contains gimmicky/AI-cliche phrase matching `{pat}` — use natural documentary tension instead"
            (errors if strict else warnings).append(msg)

    # Proportional Time-Slice Law: never cram >=2 full chapters into a <=3-minute vertical slice/sample!
    word_count = len(re.findall(r"\b[\w'-]+\b", full_vo_low))
    est_sec = word_count / 2.4 if word_count else 0.0
    shot_specs = project.get("shotSpecs") or []
    stinger_count = sum(
        1
        for s in shot_specs
        if str(s.get("shotKind") or "") == "mystery_tease_stage"
        and str((s.get("payload") or {}).get("mode") or "") == "chapter-stinger"
    )
    spoken_parts = set(re.findall(r"\b(?:part|chapter)\s+(?:one|two|three|1|2|3)\b", full_vo_low))
    if est_sec > 0 and est_sec < 180.0 and (stinger_count >= 2 or len(spoken_parts) >= 2):
        msg = (
            f"GATE_CHAPTER_PROPORTION: ~{est_sec:.0f}s script crams {max(stinger_count, len(spoken_parts))} chapters "
            f"(stingers={stinger_count}, spoken={sorted(spoken_parts)}). A ~2-minute sample must play as minutes 0:00-2:00 "
            f"of a 10-minute video (max 1 chapter + Act-1 cliffhanger), NEVER 3 mini-chapters crammed together."
        )
        (errors if strict else warnings).append(msg)

    for s in shot_specs:
        payload = s.get("payload") or {}
        if str(s.get("shotKind") or "") == "mystery_tease_stage":
            unlock_txt = str(payload.get("unlockTag") or "").lower()
            for pat in AI_GIMMICK_PHRASES:
                if re.search(pat, unlock_txt):
                    msg = f"GATE_CHEAP_AI_GIMMICK: Shot `{s.get('shotId')}` unlockTag `{payload.get('unlockTag')}` uses mobile-game unlock cliché"
                    (errors if strict else warnings).append(msg)

    beats = project.get("narrativeBeats") or project.get("narrative_beats") or []
    if not beats:
        msg = "GATE_NARRATIVE_BEATS_MISSING: project has no `narrativeBeats` editorial graph"
        (errors if strict else warnings).append(msg)
        return {
            "ok": len(errors) == 0,
            "beatCount": 0,
            "hasHumanAnchor": False,
            "hasCallback": False,
            "errors": errors,
            "warnings": warnings,
        }

    first_role = str(beats[0].get("role") or beats[0].get("beat") or "").upper()
    if first_role not in ("ANOMALY", "QUESTION"):
        errors.append(
            f"GATE_HOOK_ANOMALY: First narrative beat role is `{first_role}` (must be ANOMALY or QUESTION to hook within 0-5s)"
        )

    human_anchors: set[str] = set()
    callback_objects: set[str] = set()
    has_callback_beat = False

    for idx, b in enumerate(beats):
        bid = str(b.get("id") or f"B{idx + 1}")
        role = str(b.get("role") or b.get("beat") or "").upper()
        if role not in CANONICAL_BEAT_ROLES:
            errors.append(f"GATE_UNKNOWN_BEAT_ROLE: `{bid}` has invalid role `{role}`")
        if not str(b.get("newInformation") or b.get("new_information") or "").strip():
            errors.append(f"GATE_EMPTY_BEAT_DELTA: `{bid}` must state concrete `newInformation` justifying its screen time")
        anchor = str(b.get("humanAnchor") or b.get("human_anchor") or "").strip()
        if anchor:
            human_anchors.add(anchor)
        cb = str(b.get("callbackObject") or b.get("callback_object") or "").strip()
        if cb:
            callback_objects.add(cb)
        if role in ("CALLBACK", "CLIFFHANGER"):
            has_callback_beat = True

    if not human_anchors:
        errors.append("GATE_NO_HUMAN_ANCHOR: documentary has no named human protagonist or human-scale anchor in `narrativeBeats`")
    if not has_callback_beat:
        warnings.append("GATE_NO_CALLBACK_PAYOFF: add a `CALLBACK` or `CLIFFHANGER` beat to close or hand off the narrative arc cleanly")

    return {
        "ok": len(errors) == 0,
        "beatCount": len(beats),
        "hasHumanAnchor": bool(human_anchors),
        "hasCallback": has_callback_beat and bool(callback_objects),
        "errors": errors,
        "warnings": warnings,
    }
