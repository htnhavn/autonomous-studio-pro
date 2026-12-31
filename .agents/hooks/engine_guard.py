#!/usr/bin/env python3
"""
@file engine_guard.py
@description Antigravity `PreToolUse` workspace guard hook.

Authorized Engine Engineers (`Neon`, `Carbon`) may unlock & edit engine code when explicitly
instructed by the user (via interactive `force_ask` on `scripts/engine_lock.py unlock`, then
re-sealing with `scripts/engine_lock.py lock`).

Mechanically blocks unauthorized edits or shell mutations against protected engine code
(`scripts/`, `packages/`, `engines/`, `presets/`, `.agents/hooks*`, `.agents/rules*`)
whenever:
  1. Engine Production Lock Mode (`scripts/.engine_lock_mode`) is active, OR
  2. The active model is a cheap/production model (`flash`, `flash-lite`, `hydrogen`,
     `helium`, `deepseek`, `gpt-4o-mini`, `haiku`, `lite`).

Outputs strict camelCase protojson per Antigravity Hooks Contract:
  {"decision": "allow" | "deny" | "force_ask", "reason": "..."}
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK_FLAG = ROOT / "scripts" / ".engine_lock_mode"

PROTECTED_PREFIXES = (
    "scripts/",
    "packages/",
    "engines/",
    "presets/",
    ".agents/hooks",
    ".agents/rules",
)

CHEAP_MODEL_TOKENS = (
    "flash",
    "hydrogen",
    "helium",
    "deepseek",
    "gpt-4o-mini",
    "haiku",
    "lite",
)

MUTATING_CMD_PATTERNS = (
    r"\bengine_lock\.py\s+(?:unlock|seal)\b",
    r"\bchmod\b.*(?:scripts|packages|engines|presets|\.agents)",
    r"\bchflags\b.*(?:scripts|packages|engines|presets|\.agents)",
    r"\b(?:rm|mv|cp|sed\s+-i|perl\s+-i|tee)\b.*(?:scripts/|packages/|engines/|presets/|\.agents/hooks|\.agents/rules)",
    r"(?:>>?)\s*['\"]?(?:\.?/)?(?:scripts/|packages/|engines/|presets/|\.agents/hooks|\.agents/rules)",
    r"python3?\s+-c\b.*(?:scripts/|packages/|engines/|presets/|\.agents/hooks|\.agents/rules).*(?:write_text|write_bytes|open\([^)]*['\"][wa]|unlink|replace)",
)


def _is_protected_path(raw_path: str) -> str | None:
    if not raw_path:
        return None
    try:
        p = Path(raw_path)
        rel = p.resolve().relative_to(ROOT.resolve()).as_posix() if p.is_absolute() else p.as_posix().lstrip("./")
    except Exception:
        rel = str(raw_path).replace("\\", "/")
    for pref in PROTECTED_PREFIXES:
        if rel == pref.rstrip("/") or rel.startswith(pref):
            return rel
    return None


def _is_cheap_model(model_name: str) -> bool:
    low = (model_name or "").lower()
    return any(tok in low for tok in CHEAP_MODEL_TOKENS)


def evaluate(payload: dict) -> dict:
    model_name = str(payload.get("modelName") or "")
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}

    if "flash-lite" in model_name.lower() or "flash_lite" in model_name.lower():
        return {
            "decision": "deny",
            "reason": f"MODEL_BANNED: `{model_name}` is strictly banned in this workspace. Use Hydrogen (`flash`) or Helium instead.",
        }

    locked = LOCK_FLAG.is_file()
    cheap = _is_cheap_model(model_name)
    if not locked and not cheap:
        return {"decision": "allow"}

    if tool_name in ("edit_file", "write_file", "replace_file_content", "multi_replace_file_content", "write_to_file"):
        target = str(args.get("Path") or args.get("TargetFile") or args.get("path") or "")
        prot = _is_protected_path(target)
        if prot:
            who = f"cheap/producer model `{model_name}`" if cheap else "Production Lock Mode (`scripts/.engine_lock_mode`)"
            return {
                "decision": "deny",
                "reason": (
                    f"ENGINE_LOCKED: Blocked `{tool_name}` on protected engine file `{prot}` ({who}). "
                    "Production agents may ONLY edit files inside `projects/` (and Helium inside `assets/puppets/`). "
                    "To edit engine code, a human engineer must explicitly unlock with `python3 scripts/engine_lock.py unlock`."
                ),
            }

    if tool_name == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        for pat in MUTATING_CMD_PATTERNS:
            if re.search(pat, cmd, flags=re.IGNORECASE | re.DOTALL):
                # Allow a human engineer on a non-cheap model to get an interactive confirmation when unlocking;
                # hard-deny cheap models unconditionally!
                if not cheap and re.search(r"\bengine_lock\.py\s+unlock\b", cmd):
                    return {
                        "decision": "force_ask",
                        "reason": "Unlocking the engine requires explicit user confirmation.",
                    }
                return {
                    "decision": "deny",
                    "reason": (
                        "ENGINE_LOCKED: Shell command attempted to modify or unlock protected engine files "
                        "(`scripts/`, `packages/`, `engines/`, `presets/`, `.agents/`). Blocked mechanically."
                    ),
                }

    return {"decision": "allow"}


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        print(json.dumps({"decision": "allow"}))
        return 0
    print(json.dumps(evaluate(payload)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
