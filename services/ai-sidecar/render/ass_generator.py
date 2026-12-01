"""ASS subtitle generation for FFmpeg libass burn-in."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_HEX_COLOR_RE = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def format_ass_timestamp(seconds: float) -> str:
    """Format seconds into ASS H:MM:SS.cc timestamp with centisecond rounding."""
    total_cs = max(0, int(round(float(seconds) * 100.0)))
    cs = total_cs % 100
    total_sec = total_cs // 100
    sec = total_sec % 60
    total_min = total_sec // 60
    minute = total_min % 60
    hour = total_min // 60
    return f"{hour}:{minute:02d}:{sec:02d}.{cs:02d}"


def css_color_to_ass(color: str | None, default: str = "&H00FFFFFF") -> str:
    """Convert CSS hex color (#RRGGBB or #RRGGBBAA) or ASS color to &HAABBGGRR."""
    if not color or not isinstance(color, str):
        return default
    raw = color.strip()
    if raw.upper().startswith("&H"):
        return raw
    match = _HEX_COLOR_RE.match(raw)
    if not match:
        return default
    hex_str = match.group(1)
    r = hex_str[0:2].upper()
    g = hex_str[2:4].upper()
    b = hex_str[4:6].upper()
    if len(hex_str) == 8:
        # CSS alpha FF=opaque -> ASS alpha 00=opaque
        alpha_val = 255 - int(hex_str[6:8], 16)
        aa = f"{alpha_val:02X}"
    else:
        aa = "00"
    return f"&H{aa}{b}{g}{r}"


def escape_ass_text(text: str) -> str:
    """Escape ASS special characters ({, }) and normalize line breaks to \\N."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    # Escape backslashes before escaping braces, then convert newlines to \N
    escaped = normalized.replace("{", r"\{").replace("}", r"\}")
    return escaped.replace("\n", r"\N")


def generate_ass_file(
    captions: list[dict[str, Any]],
    width: int,
    height: int,
    out_path: Path,
) -> Path:
    """Generate a valid ASS subtitle file from caption cues."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    safe_w = max(2, int(width))
    safe_h = max(2, int(height))
    base_font_size = max(24, int(round(min(safe_w, safe_h) * 0.052)))
    base_margin_v = max(36, int(round(safe_h * 0.07)))
    base_margin_lr = max(24, int(round(safe_w * 0.05)))
    outline_px = max(2, round(base_font_size * 0.075))
    shadow_px = max(1, round(base_font_size * 0.04))

    header = "\n".join(
        [
            "[Script Info]",
            "ScriptType: v4.00+",
            "WrapStyle: 0",
            "ScaledBorderAndShadow: yes",
            f"PlayResX: {safe_w}",
            f"PlayResY: {safe_h}",
            "",
            "[V4+ Styles]",
            (
                "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
                "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
                "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
                "Alignment, MarginL, MarginR, MarginV, Encoding"
            ),
            (
                f"Style: Default,Arial,{base_font_size},&H00FFFFFF,&H0000FFFF,"
                f"&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline_px},{shadow_px},"
                f"2,{base_margin_lr},{base_margin_lr},{base_margin_v},1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    for cue in captions or []:
        raw_text = str(cue.get("text", "")).strip()
        if not raw_text:
            continue
        start_sec = max(0.0, float(cue.get("startTime", 0.0)))
        end_sec = float(cue.get("endTime", start_sec + 1.0))
        if end_sec <= start_sec:
            end_sec = start_sec + 0.05

        style = cue.get("style") or {}
        override_tags: list[str] = []
        if style.get("fontSize") is not None:
            fs = max(10, int(round(float(style["fontSize"]))))
            override_tags.append(f"\\fs{fs}")
        if style.get("color"):
            c_ass = css_color_to_ass(str(style["color"]), "&H00FFFFFF")
            override_tags.append(f"\\c{c_ass}")
        if style.get("outlineColor"):
            oc_ass = css_color_to_ass(str(style["outlineColor"]), "&H00000000")
            override_tags.append(f"\\3c{oc_ass}")

        margin_v = int(round(float(style["yMargin"]))) if style.get("yMargin") is not None else 0
        prefix = f"{{{''.join(override_tags)}}}" if override_tags else ""
        dialogue_text = f"{prefix}{escape_ass_text(raw_text)}"

        start_ts = format_ass_timestamp(start_sec)
        end_ts = format_ass_timestamp(end_sec)
        events.append(f"Dialogue: 0,{start_ts},{end_ts},Default,,0,0,{margin_v},,{dialogue_text}")

    content = header + ("\n" + "\n".join(events) if events else "") + "\n"
    out_path.write_text(content, encoding="utf-8")
    return out_path
