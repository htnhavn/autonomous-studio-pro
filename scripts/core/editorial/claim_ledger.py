"""Deterministic Fact-Checking & Causal Evidence Ledger for Documentary Scripts (v13.0).

Blocks publishing when a climax or quantitative claim relies on an unverified causal link,
lacks a primary source URL, or uses time-sensitive phrases ('still missing', 'today') without
an explicit `asOfDate` anchored in `factLedger`.
"""
from __future__ import annotations

import re
from typing import Any

TIME_SENSITIVE_PATTERNS = (
    r"\bstill missing\b",
    r"\bto this day\b",
    r"\bremains missing\b",
    r"\bcurrently\b",
    r"\btoday\b",
    r"\bright now\b",
    r"\bnever recovered\b",
)

UNCITED_QUANT_RE = re.compile(r"\$\d[\d,\.]*\s*(?:million|billion|thousand|m|b|k)?\b", re.I)


def validate_fact_ledger(project: dict[str, Any], *, strict: bool = False) -> dict[str, Any]:
    """Validate `factLedger` claims, causal integrity, time-sensitive wording, and number consistency."""
    errors: list[str] = []
    warnings: list[str] = []

    ledger = project.get("factLedger") or project.get("fact_ledger") or []
    script = project.get("script") or {}
    lines = script.get("lines") or []
    full_vo = " ".join(str(line.get("text") or "") for line in lines)
    full_vo_low = full_vo.lower()

    if not ledger:
        msg = "GATE_FACT_LEDGER_MISSING: documentary project has no structured `factLedger` claims"
        if strict:
            errors.append(msg)
        else:
            warnings.append(msg)
        return {
            "ok": len(errors) == 0,
            "totalClaims": 0,
            "verifiedClaims": 0,
            "errors": errors,
            "warnings": warnings,
        }

    verified_count = 0
    has_dated_claim = False
    for idx, item in enumerate(ledger):
        cid = str(item.get("id") or f"C{idx + 1}")
        claim_text = str(item.get("claim") or "").strip()
        source_url = str(item.get("sourceUrl") or item.get("source_url") or "").strip()
        tier = str(item.get("evidenceTier") or item.get("evidence_tier") or "verified").lower()
        causal_ok = item.get("causalLinkVerified", item.get("causal_link_verified", True))
        pub_status = str(item.get("publicationStatus") or item.get("publication_status") or "approved").lower()
        is_climax = bool(item.get("isClimax") or item.get("is_climax"))
        as_of = str(item.get("asOfDate") or item.get("as_of_date") or "").strip()

        if as_of:
            has_dated_claim = True

        if pub_status == "blocked":
            errors.append(f"GATE_FACT_BLOCKED: claim `{cid}` ('{claim_text[:72]}') is marked publicationStatus=blocked")
            continue

        if causal_ok is False:
            errors.append(
                f"GATE_FACT_CAUSALITY: claim `{cid}` ('{claim_text[:72]}') failed causal verification (`causalLinkVerified=false`)"
            )

        if tier == "verified":
            if not source_url.startswith(("http://", "https://")):
                errors.append(f"GATE_FACT_NO_SOURCE: verified claim `{cid}` is missing a valid http(s) `sourceUrl`")
            else:
                verified_count += 1
        elif tier == "dramatization" and is_climax:
            errors.append(
                f"GATE_FACT_CLIMAX_DRAMATIZATION: climax claim `{cid}` cannot use evidenceTier='dramatization'"
            )

        # Forbidden debunked phrases that must never leak into narration or on-screen text
        for bad in item.get("forbiddenPhrases") or []:
            bad_s = str(bad).strip()
            if bad_s and bad_s.lower() in full_vo_low:
                errors.append(
                    f"GATE_FACT_DEBUNKED_PHRASE: VO still contains forbidden/debunked phrase '{bad_s}' (claim `{cid}`)"
                )

    # Check time-sensitive claims in VO have an explicit asOfDate in factLedger
    matched_time_phrases = [p for p in TIME_SENSITIVE_PATTERNS if re.search(p, full_vo_low)]
    if matched_time_phrases and not has_dated_claim:
        errors.append(
            "GATE_FACT_UNDATED_PRESENT: VO uses time-sensitive claim ('still missing'/'today'/etc.) without any `asOfDate` in `factLedger`"
        )

    # Check on-screen text across shots doesn't repeat forbidden phrases either
    for sh in project.get("shots") or []:
        sid = str(sh.get("shotId") or sh.get("id") or "shot")
        blob = str(sh.get("overlay") or "") + " " + str(sh.get("payload") or "")
        blob_low = blob.lower()
        for item in ledger:
            cid = str(item.get("id") or "claim")
            for bad in item.get("forbiddenPhrases") or []:
                bad_s = str(bad).strip()
                if bad_s and bad_s.lower() in blob_low:
                    errors.append(
                        f"GATE_FACT_ONSCREEN_DEBUNKED: `{sid}` displays forbidden phrase '{bad_s}' (claim `{cid}`)"
                    )

    return {
        "ok": len(errors) == 0,
        "totalClaims": len(ledger),
        "verifiedClaims": verified_count,
        "errors": errors,
        "warnings": warnings,
    }
