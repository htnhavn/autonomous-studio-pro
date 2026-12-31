#!/usr/bin/env python3
"""
@file character_forge.py
@description StudioAnimCore v33.0 — True Kurzgesagt Silhouette & Multi-Anatomy Character Forge.

Replaces single-box cloned templates with 6 genuinely distinct flat-vector anatomies
while remaining 100% compliant with `svg-puppet-rig.v1` (25 required articulated groups,
seamless ball-joint welds with ZERO exposed black shoulder cut-lines, 4 expressions +
2 mouth states, and soft crescent rim-light depth):

  1. `kurz-duck`      — Iconic teardrop Kurzgesagt bird (round plumed body, real feathered wings,
                        wide curved orange beak, tuft crest, bird legs & webbed feet — NO human suit!)
  2. `kurz-astronaut` — Pill-bodied Kurzgesagt space explorer (oversized white dome helmet,
                        curved cyan/magenta reflective visor, chest life-support module, moon boots)
  3. `kurz-robot`     — Sleek rounded AI capsule droid (OLED glowing face visor, floating antenna,
                        tapered metallic chassis, articulated pill limbs)
  4. `kurz-human`     — Graceful tapered modern editorial human (sloped seamless shoulders,
                        tapered tunic/sweater, expressive soft eyes, crescent rim-light, varied hair)
  5. `kurz-scientist` — Sleek tapered white lab coat over vibrant knitwear, safety goggles, ID badge
  6. `kurz-banker`    — Tailored executive V-cut blazer, crisp shirt + silk tie, pocket square, loafers
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

SKIN_TONES = (
    ("#F7D9BC", "#E3BA94", "#FFF0DF"),
    ("#EEBE92", "#D49B6B", "#FCE0C2"),
    ("#D59B6C", "#B87D4E", "#E8B68C"),
    ("#AC7248", "#8B5632", "#C78E64"),
    ("#74462C", "#56311D", "#925E40"),
    ("#FBE3CC", "#E5C1A0", "#FFF4E8"),
)

OUTFIT_PALETTES = (
    # (primary, shadow, highlight, accent, pants, pants_shadow, shoe)
    ("#2563EB", "#1D4ED8", "#60A5FA", "#38D9F5", "#1E293B", "#0F172A", "#141416"),
    ("#E11D48", "#BE123C", "#FB7185", "#FFB830", "#1E293B", "#0F172A", "#141416"),
    ("#059669", "#047857", "#34D399", "#FDE047", "#132A2E", "#0B1B1E", "#18181B"),
    ("#7C3AED", "#6D28D9", "#A78BFA", "#F472B6", "#1E1B4B", "#110F2E", "#141416"),
    ("#EA580C", "#C2410C", "#FB923C", "#FEF08A", "#292524", "#1C1917", "#141416"),
    ("#0284C7", "#0369A1", "#38BDF8", "#F59E0B", "#1E293B", "#0F172A", "#141416"),
    ("#0D9488", "#0F766E", "#2DD4BF", "#FB7185", "#1E293B", "#0F172A", "#141416"),
    ("#4F46E5", "#4338CA", "#818CF8", "#34D399", "#1E1B4B", "#110F2E", "#141416"),
    ("#DB2777", "#BE185D", "#F472B6", "#38BDF8", "#1F2937", "#111827", "#141416"),
    ("#D97706", "#B45309", "#FBBF24", "#38D9F5", "#27272A", "#18181B", "#141416"),
)

DUCK_PLUMAGE = (
    # (body, shadow, highlight, belly, beak, beak_shadow)
    ("#38BDF8", "#0284C7", "#7DD3FC", "#BAE6FD", "#F59E0B", "#D97706"),
    ("#FB7185", "#E11D48", "#FDA4AF", "#FFE4E6", "#FBBF24", "#D97706"),
    ("#A78BFA", "#7C3AED", "#C4B5FD", "#EDE9FE", "#FB923C", "#EA580C"),
    ("#34D399", "#059669", "#6EE7B7", "#D1FAE5", "#F59E0B", "#D97706"),
    ("#FBBF24", "#D97706", "#FDE047", "#FEF9C3", "#EA580C", "#C2410C"),
    ("#60A5FA", "#2563EB", "#93C5FD", "#DBEAFE", "#FB923C", "#EA580C"),
)

HAIR_COLORS = (
    ("#1E2028", "#3A3E4E"),
    ("#4A2C1D", "#6F4530"),
    ("#B97428", "#DC9642"),
    ("#942A2A", "#BC4242"),
    ("#CFD5E0", "#EFF2F8"),
    ("#1E3A5F", "#345E91"),
)

ARCHETYPES = ("kurz-human", "kurz-duck", "kurz-astronaut", "kurz-robot", "kurz-scientist", "kurz-banker")
HEADGEARS = ("parted", "spiky", "bob", "afro", "beanie", "hardhat", "beret", "headband", "slick")
EYEWEARS = ("none", "glasses", "round-glasses", "goggles", "sunglasses", "monocle")
CHEST_DETAILS = ("collar", "tie", "bowtie", "badge", "scarf", "pocket", "star")


def _seed_int(seed_text: str) -> int:
    return int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:12], 16)


def _hair_svg(headgear: str, hair_c: str, hair_hi: str, accent: str) -> str:
    if headgear == "spiky":
        return (
            f'<path d="M 152,96 C 146,72 154,48 168,45 L 164,33 L 184,40 L 198,27 L 210,39 L 226,31 L 230,45 '
            f'C 246,50 253,70 248,96 L 239,92 C 240,73 228,58 200,58 C 172,58 160,73 161,92 Z" '
            f'fill="{hair_c}" stroke="#141416" stroke-width="4.5" stroke-linejoin="round"/>'
            f'<path d="M 178,46 C 192,38 208,38 220,46 C 208,50 192,50 178,46 Z" fill="{hair_hi}" stroke="none"/>'
        )
    if headgear == "bob":
        return (
            f'<path d="M 146,124 C 142,84 148,44 200,40 C 252,44 258,84 254,124 L 241,118 C 243,86 236,62 200,60 '
            f'C 164,62 157,86 159,118 Z" fill="{hair_c}" stroke="#141416" stroke-width="4.5" stroke-linejoin="round"/>'
            f'<path d="M 164,54 C 182,45 218,45 234,54 C 216,58 182,58 164,54 Z" fill="{hair_hi}" stroke="none"/>'
        )
    if headgear == "afro":
        return (
            f'<path d="M 145,98 C 130,84 132,54 154,42 C 166,24 192,18 212,26 C 236,22 258,38 256,62 '
            f'C 268,74 262,96 247,100 L 239,90 C 241,70 227,56 200,56 C 173,56 159,70 161,90 Z" '
            f'fill="{hair_c}" stroke="#141416" stroke-width="4.5" stroke-linejoin="round"/>'
        )
    if headgear == "beanie":
        return (
            f'<path d="M 150,78 C 152,40 248,40 250,78 Z" fill="{accent}" stroke="#141416" stroke-width="4.5" stroke-linejoin="round"/>'
            f'<rect x="147" y="70" width="106" height="15" rx="7.5" fill="{hair_c}" stroke="#141416" stroke-width="4.2"/>'
        )
    if headgear == "hardhat":
        return (
            '<path d="M 150,76 C 150,36 250,36 250,76 Z" fill="#FBBF24" stroke="#141416" stroke-width="4.5" stroke-linejoin="round"/>'
            '<path d="M 140,76 L 260,76 C 262,84 252,86 244,86 L 156,86 C 148,86 138,84 140,76 Z" fill="#F59E0B" stroke="#141416" stroke-width="4.2"/>'
        )
    if headgear == "beret":
        return (
            f'<path d="M 146,72 C 138,44 186,28 232,38 C 258,44 260,64 248,76 Z" fill="{accent}" stroke="#141416" stroke-width="4.5" stroke-linejoin="round"/>'
        )
    if headgear == "headband":
        return (
            f'<path d="M 152,92 C 150,52 174,36 200,36 C 226,36 250,52 248,92 L 240,88 C 239,62 224,52 200,52 '
            f'C 176,52 161,62 160,88 Z" fill="{hair_c}" stroke="#141416" stroke-width="4.5"/>'
            f'<rect x="151" y="64" width="98" height="11" rx="5" fill="{accent}" stroke="#141416" stroke-width="3.2"/>'
        )
    return (
        f'<path d="M 152,98 C 148,68 158,40 186,34 C 214,28 242,40 249,68 C 251,78 250,90 247,98 '
        f'L 240,93 C 239,72 225,55 200,56 C 176,57 161,69 160,93 Z" '
        f'fill="{hair_c}" stroke="#141416" stroke-width="4.5" stroke-linejoin="round"/>'
        f'<path d="M 168,46 C 184,37 212,36 228,45 C 212,49 184,49 168,46 Z" fill="{hair_hi}" stroke="none"/>'
    )


def _eyewear_svg(eyewear: str, accent: str) -> str:
    if eyewear == "glasses":
        return (
            '<rect x="162" y="82" width="34" height="28" rx="7" fill="rgba(255,255,255,0.12)" stroke="#141416" stroke-width="3.2"/>'
            '<rect x="204" y="82" width="34" height="28" rx="7" fill="rgba(255,255,255,0.12)" stroke="#141416" stroke-width="3.2"/>'
            '<path d="M 196,95 L 204,95" stroke="#141416" stroke-width="3.2"/>'
        )
    if eyewear == "round-glasses":
        return (
            '<circle cx="179" cy="96" r="17.0" fill="rgba(255,255,255,0.12)" stroke="#141416" stroke-width="3.2"/>'
            '<circle cx="221" cy="96" r="17.0" fill="rgba(255,255,255,0.12)" stroke="#141416" stroke-width="3.2"/>'
            '<path d="M 196,96 L 204,96" stroke="#141416" stroke-width="3.2"/>'
        )
    if eyewear == "goggles":
        return (
            f'<circle cx="179" cy="96" r="17.2" fill="rgba(56,217,245,0.18)" stroke="{accent}" stroke-width="4.2"/>'
            f'<circle cx="221" cy="96" r="17.2" fill="rgba(56,217,245,0.18)" stroke="{accent}" stroke-width="4.2"/>'
            '<path d="M 196,96 L 204,96" stroke="#141416" stroke-width="3.8"/>'
        )
    if eyewear == "sunglasses":
        return (
            '<rect x="161" y="84" width="34" height="22" rx="6" fill="#0F172A" stroke="#141416" stroke-width="3.2"/>'
            '<rect x="205" y="84" width="34" height="22" rx="6" fill="#0F172A" stroke="#141416" stroke-width="3.2"/>'
            '<path d="M 167,90 L 179,90 M 211,90 L 223,90" stroke="#38D9F5" stroke-width="2.4" stroke-linecap="round"/>'
            '<path d="M 195,94 L 205,94" stroke="#141416" stroke-width="3.4"/>'
        )
    if eyewear == "monocle":
        return (
            '<circle cx="221" cy="96" r="17.5" fill="rgba(255,255,255,0.10)" stroke="#F59E0B" stroke-width="3.4"/>'
            '<path d="M 237,104 C 243,120 241,140 232,154" fill="none" stroke="#F59E0B" stroke-width="2.2"/>'
        )
    return ""


def _build_kurz_duck_svg(cid: str, h: int, spec: dict[str, Any]) -> str:
    """Authentic Kurzgesagt geometric bird: round teardrop body, feathered wings, wide curved beak, webbed feet."""
    body, body_sh, body_hi, belly, beak, beak_sh = DUCK_PLUMAGE[(h >> 4) % len(DUCK_PLUMAGE)]
    if spec.get("outfitColor"):
        body = str(spec["outfitColor"])
    accent = str(spec.get("accentColor") or beak)
    wears_scarf = (h >> 9) % 3 == 0
    scarf_svg = (
        f'<path d="M 164,186 C 184,198 216,198 236,186 C 238,200 228,210 200,210 C 172,210 162,200 164,186 Z" fill="{accent}" stroke="#141416" stroke-width="4"/>'
        f'<path d="M 212,204 L 228,204 L 234,252 L 214,246 Z" fill="{accent}" stroke="#141416" stroke-width="4" stroke-linejoin="round"/>'
    ) if wears_scarf else ""

    return f'''<svg xmlns="http://www.w3.org/2000/svg"
     viewBox="0 0 400 520" width="400" height="520"
     data-puppet-id="{cid}" data-archetype="kurz-duck" data-contract="svg-puppet-rig.v1"
     data-face-family="kurz-duck" data-lid-color="{body}" data-ink-color="#141416" data-accent-color="{accent}" data-eyewear="none"
     shape-rendering="geometricPrecision">
  <g id="puppet-root" data-pivot="200,485">

    <g id="coat-lining-back">
      <path d="M 168,312 L 154,358 L 182,344 L 200,368 L 218,344 L 246,358 L 232,312 Z"
            fill="{body_sh}" stroke="#141416" stroke-width="4.5" stroke-linejoin="round"/>
    </g>

    <g id="leg-l" data-pivot="180,330">
      <g id="thigh-l">
        <path d="M 173,316 L 187,316 L 184,404 L 170,404 Z" fill="{beak}" stroke="none"/>
        <path d="M 173,318 L 170,404 M 187,318 L 184,404" fill="none" stroke="#141416" stroke-width="4.2" stroke-linecap="round"/>
        <circle cx="177" cy="404" r="8" fill="{beak}" stroke="none"/>
      </g>
      <g id="shin-l" data-pivot="177,404">
        <circle cx="177" cy="404" r="8" fill="{beak}" stroke="none"/>
        <path d="M 170,404 L 169,466 L 183,466 L 184,404 Z" fill="{beak}" stroke="none"/>
        <path d="M 170,404 L 169,466 M 184,404 L 183,466" fill="none" stroke="#141416" stroke-width="4.2" stroke-linecap="round"/>
        <path d="M 169,464 L 128,478 C 122,482 126,488 136,487 L 154,484 L 166,488 L 186,485 C 190,482 189,472 183,464 Z"
              fill="{beak}" stroke="#141416" stroke-width="4.2" stroke-linejoin="round"/>
      </g>
    </g>

    <g id="leg-r" data-pivot="220,330">
      <g id="thigh-r">
        <path d="M 213,316 L 227,316 L 230,404 L 216,404 Z" fill="{beak}" stroke="none"/>
        <path d="M 213,318 L 216,404 M 227,318 L 230,404" fill="none" stroke="#141416" stroke-width="4.2" stroke-linecap="round"/>
        <circle cx="223" cy="404" r="8" fill="{beak}" stroke="none"/>
      </g>
      <g id="shin-r" data-pivot="223,404">
        <circle cx="223" cy="404" r="8" fill="{beak}" stroke="none"/>
        <path d="M 216,404 L 217,466 L 231,466 L 230,404 Z" fill="{beak}" stroke="none"/>
        <path d="M 216,404 L 217,466 M 230,404 L 231,466" fill="none" stroke="#141416" stroke-width="4.2" stroke-linecap="round"/>
        <path d="M 231,464 L 272,478 C 278,482 274,488 264,487 L 246,484 L 234,488 L 214,485 C 210,482 211,472 217,464 Z"
              fill="{beak}" stroke="#141416" stroke-width="4.2" stroke-linejoin="round"/>
      </g>
    </g>

    <g id="upper-body" data-pivot="200,320">
      <g id="head" data-pivot="200,180">
        <g id="head-base">
          <path d="M 176,162 L 224,162 L 224,200 C 224,212 176,212 176,200 Z" fill="{body}" stroke="none"/>
          <path d="M 186,62 C 180,38 202,34 202,54 C 212,38 228,46 214,64 Z" fill="{body}" stroke="#141416" stroke-width="4.2" stroke-linejoin="round"/>
          <circle cx="200" cy="118" r="56" fill="{body}" stroke="#141416" stroke-width="4.8"/>
          <path d="M 164,82 C 176,68 204,64 222,74 C 202,74 180,82 168,104 C 162,96 160,88 164,82 Z" fill="{body_hi}" stroke="none"/>
          <path d="M 236,78 C 258,100 256,144 226,166 C 242,140 245,104 236,78 Z" fill="{body_sh}" stroke="none"/>
          <path d="M 176,128 C 190,118 210,118 224,128 C 232,135 222,150 200,150 C 178,150 168,135 176,128 Z"
                fill="{beak}" stroke="#141416" stroke-width="4.2" stroke-linejoin="round"/>
          <path d="M 184,136 C 194,142 206,142 216,136 C 212,146 188,146 184,136 Z" fill="{beak_sh}" stroke="none"/>
        </g>

        <g id="face-calm">
          <circle cx="176" cy="108" r="11.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="177" cy="108" r="5.2" fill="#141416"/>
          <circle cx="179" cy="106" r="2" fill="#FFFFFF"/>
          <circle cx="224" cy="108" r="11.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="223" cy="108" r="5.2" fill="#141416"/>
          <circle cx="225" cy="106" r="2" fill="#FFFFFF"/>
        </g>

        <g id="face-smug" style="display:none">
          <circle cx="176" cy="109" r="11.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="178" cy="110" r="5" fill="#141416"/>
          <path d="M 163,106 C 167,96 185,96 189,106 Z" fill="{body}" stroke="none"/>
          <path d="M 163,105 L 189,105" stroke="#141416" stroke-width="3.6" stroke-linecap="round"/>
          <circle cx="224" cy="109" r="11.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="222" cy="110" r="5" fill="#141416"/>
          <path d="M 211,106 C 215,96 233,96 237,106 Z" fill="{body}" stroke="none"/>
          <path d="M 211,105 L 237,105" stroke="#141416" stroke-width="3.6" stroke-linecap="round"/>
        </g>

        <g id="face-shock" style="display:none">
          <circle cx="176" cy="108" r="14" fill="#FFFFFF" stroke="#141416" stroke-width="3.4"/>
          <circle cx="176" cy="108" r="3.4" fill="#141416"/>
          <circle cx="224" cy="108" r="14" fill="#FFFFFF" stroke="#141416" stroke-width="3.4"/>
          <circle cx="224" cy="108" r="3.4" fill="#141416"/>
          <path d="M 164,88 C 172,81 182,82 188,88 M 212,88 C 218,82 228,81 236,88" fill="none" stroke="#141416" stroke-width="3.8" stroke-linecap="round"/>
        </g>

        <g id="face-angry" style="display:none">
          <circle cx="176" cy="109" r="11.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="179" cy="110" r="5.2" fill="#141416"/>
          <circle cx="224" cy="109" r="11.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="221" cy="110" r="5.2" fill="#141416"/>
          <path d="M 163,92 L 190,101 M 237,92 L 210,101" stroke="#141416" stroke-width="4.4" stroke-linecap="round"/>
        </g>

        <g id="mouth-closed">
          <path d="M 184,136 C 194,140 206,140 216,136" fill="none" stroke="#141416" stroke-width="3" stroke-linecap="round"/>
        </g>

        <g id="mouth-open" style="display:none">
          <ellipse cx="200" cy="142" rx="15" ry="9" fill="#59121B" stroke="#141416" stroke-width="3.4"/>
          <ellipse cx="200" cy="146" rx="8" ry="3.5" fill="#FB7185" stroke="none"/>
        </g>
      </g>

      <g id="torso">
        <path d="M 152,196 C 148,176 172,170 200,170 C 228,170 252,176 248,196 C 266,246 270,318 242,344 C 224,358 176,358 158,344 C 130,318 134,246 152,196 Z"
              fill="{body}" stroke="#141416" stroke-width="4.8" stroke-linejoin="round"/>
        <ellipse cx="200" cy="276" rx="40" ry="56" fill="{belly}" stroke="none"/>
        <path d="M 234,196 C 254,238 258,308 232,338 C 244,306 244,246 234,196 Z" fill="{body_sh}" stroke="none"/>
        {scarf_svg}
      </g>

      <g id="arm-l" data-pivot="146,218">
        <g id="upper-arm-l">
          <circle cx="146" cy="218" r="16" fill="{body}" stroke="none"/>
          <path d="M 142,202 C 118,214 96,246 92,276 C 106,282 126,274 140,256 Z" fill="{body_sh}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
        </g>
        <g id="forearm-l" data-pivot="102,268">
          <path d="M 114,258 C 94,274 74,304 72,326 C 88,328 106,314 118,292 Z" fill="{body}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
          <g id="prop-socket-l" data-pivot="78,318"/>
        </g>
      </g>

      <g id="arm-r" data-pivot="254,218">
        <g id="upper-arm-r">
          <circle cx="254" cy="218" r="16" fill="{body}" stroke="none"/>
          <path d="M 258,202 C 282,214 304,246 308,276 C 294,282 274,274 260,256 Z" fill="{body_sh}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
        </g>
        <g id="forearm-r" data-pivot="298,268">
          <path d="M 286,258 C 306,274 326,304 328,326 C 312,328 294,314 282,292 Z" fill="{body}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
          <g id="prop-socket-r" data-pivot="322,318"/>
        </g>
      </g>
    </g>

  </g>
</svg>
'''


def _build_kurz_robot_svg(cid: str, h: int, spec: dict[str, Any]) -> str:
    """Sleek rounded capsule Kurzgesagt AI droid with glowing OLED eyes and tapered chassis."""
    _, _, _, accent, _, _, _ = OUTFIT_PALETTES[(h >> 6) % len(OUTFIT_PALETTES)]
    if spec.get("accentColor"):
        accent = str(spec["accentColor"])
    body = str(spec.get("outfitColor") or "#E2E8F0")
    body_sh = "#94A3B8"
    dark = "#1E293B"
    return f'''<svg xmlns="http://www.w3.org/2000/svg"
     viewBox="0 0 400 520" width="400" height="520"
     data-puppet-id="{cid}" data-archetype="kurz-robot" data-contract="svg-puppet-rig.v1"
     data-face-family="kurz-robot" data-lid-color="#0B1120" data-ink-color="{accent}" data-accent-color="{accent}" data-eyewear="none"
     shape-rendering="geometricPrecision">
  <g id="puppet-root" data-pivot="200,485">

    <g id="coat-lining-back">
      <rect x="164" y="302" width="72" height="36" rx="14" fill="{dark}" stroke="#141416" stroke-width="4.4"/>
    </g>

    <g id="leg-l" data-pivot="180,316">
      <g id="thigh-l">
        <rect x="166" y="292" width="28" height="106" rx="14" fill="{dark}" stroke="#141416" stroke-width="4.4"/>
        <circle cx="180" cy="392" r="13" fill="{body_sh}" stroke="#141416" stroke-width="3.6"/>
      </g>
      <g id="shin-l" data-pivot="180,392">
        <rect x="168" y="392" width="24" height="72" rx="10" fill="{body}" stroke="#141416" stroke-width="4.4"/>
        <path d="M 164,460 L 136,472 C 130,476 132,485 142,485 L 194,485 C 198,485 198,468 192,460 Z"
              fill="{dark}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
      </g>
    </g>

    <g id="leg-r" data-pivot="220,316">
      <g id="thigh-r">
        <rect x="206" y="292" width="28" height="106" rx="14" fill="{dark}" stroke="#141416" stroke-width="4.4"/>
        <circle cx="220" cy="392" r="13" fill="{body_sh}" stroke="#141416" stroke-width="3.6"/>
      </g>
      <g id="shin-r" data-pivot="220,392">
        <rect x="208" y="392" width="24" height="72" rx="10" fill="{body}" stroke="#141416" stroke-width="4.4"/>
        <path d="M 236,460 L 264,472 C 270,476 268,485 258,485 L 206,485 C 202,485 202,468 208,460 Z"
              fill="{dark}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
      </g>
    </g>

    <g id="upper-body" data-pivot="200,312">
      <g id="head" data-pivot="200,174">
        <g id="head-base">
          <rect x="184" y="152" width="32" height="36" rx="10" fill="{dark}" stroke="#141416" stroke-width="4.2"/>
          <path d="M 200,48 L 200,26" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="200" cy="22" r="9" fill="{accent}" stroke="#141416" stroke-width="3.8"/>
          <rect x="142" y="48" width="116" height="112" rx="44" fill="{body}" stroke="#141416" stroke-width="4.8"/>
          <path d="M 234,62 C 248,78 248,130 232,148 C 240,126 240,84 234,62 Z" fill="{body_sh}" stroke="none"/>
          <rect x="156" y="68" width="88" height="72" rx="26" fill="#0B1120" stroke="#141416" stroke-width="4"/>
        </g>

        <g id="face-calm">
          <circle cx="180" cy="100" r="10.5" fill="{accent}"/>
          <circle cx="220" cy="100" r="10.5" fill="{accent}"/>
          <circle cx="183" cy="97" r="3" fill="#FFFFFF"/>
          <circle cx="223" cy="97" r="3" fill="#FFFFFF"/>
        </g>

        <g id="face-smug" style="display:none">
          <path d="M 168,100 C 174,92 186,92 192,100" fill="none" stroke="{accent}" stroke-width="5.5" stroke-linecap="round"/>
          <path d="M 208,100 C 214,92 226,92 232,100" fill="none" stroke="{accent}" stroke-width="5.5" stroke-linecap="round"/>
        </g>

        <g id="face-shock" style="display:none">
          <circle cx="180" cy="100" r="13" fill="none" stroke="#F43F5E" stroke-width="5"/>
          <circle cx="220" cy="100" r="13" fill="none" stroke="#F43F5E" stroke-width="5"/>
        </g>

        <g id="face-angry" style="display:none">
          <path d="M 168,92 L 192,102 L 168,108 Z" fill="#F43F5E"/>
          <path d="M 232,92 L 208,102 L 232,108 Z" fill="#F43F5E"/>
        </g>

        <g id="mouth-closed">
          <path d="M 186,124 C 194,129 206,129 214,124" fill="none" stroke="{accent}" stroke-width="4" stroke-linecap="round"/>
        </g>

        <g id="mouth-open" style="display:none">
          <rect x="184" y="120" width="32" height="12" rx="6" fill="{accent}"/>
        </g>
      </g>

      <g id="torso">
        <path d="M 150,196 C 150,176 250,176 250,196 L 238,318 C 234,334 166,334 162,318 Z"
              fill="{body}" stroke="#141416" stroke-width="4.8" stroke-linejoin="round"/>
        <path d="M 228,186 L 244,196 L 234,316 L 218,324 Z" fill="{body_sh}" stroke="none"/>
        <rect x="176" y="218" width="48" height="32" rx="10" fill="#0F172A" stroke="#141416" stroke-width="3.6"/>
        <circle cx="192" cy="234" r="6" fill="{accent}"/>
        <rect x="204" y="230" width="14" height="8" rx="4" fill="#34D399"/>
      </g>

      <g id="arm-l" data-pivot="148,202">
        <g id="upper-arm-l">
          <circle cx="148" cy="202" r="14" fill="{dark}" stroke="none"/>
          <path d="M 138,198 L 158,208 L 116,268 L 96,256 Z" fill="{body}" stroke="none"/>
          <path d="M 138,198 L 96,256 M 158,208 L 116,268" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="106" cy="262" r="13" fill="{dark}" stroke="none"/>
        </g>
        <g id="forearm-l" data-pivot="106,262">
          <circle cx="106" cy="262" r="13" fill="{dark}" stroke="none"/>
          <path d="M 96,258 L 116,268 L 92,320 L 72,310 Z" fill="{body}" stroke="none"/>
          <path d="M 96,258 L 72,310 M 116,268 L 92,320" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="80" cy="322" r="13" fill="{accent}" stroke="#141416" stroke-width="4.2"/>
          <g id="prop-socket-l" data-pivot="80,322"/>
        </g>
      </g>

      <g id="arm-r" data-pivot="252,202">
        <g id="upper-arm-r">
          <circle cx="252" cy="202" r="14" fill="{dark}" stroke="none"/>
          <path d="M 262,198 L 242,208 L 284,268 L 304,256 Z" fill="{body}" stroke="none"/>
          <path d="M 262,198 L 304,256 M 242,208 L 284,268" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="294" cy="262" r="13" fill="{dark}" stroke="none"/>
        </g>
        <g id="forearm-r" data-pivot="294,262">
          <circle cx="294" cy="262" r="13" fill="{dark}" stroke="none"/>
          <path d="M 304,258 L 284,268 L 308,320 L 328,310 Z" fill="{body}" stroke="none"/>
          <path d="M 304,258 L 328,310 M 284,268 L 308,320" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="320" cy="322" r="13" fill="{accent}" stroke="#141416" stroke-width="4.2"/>
          <g id="prop-socket-r" data-pivot="320,322"/>
        </g>
      </g>
    </g>

  </g>
</svg>
'''


def _chest_detail_svg(detail: str, accent: str, suit_sh: str, archetype: str) -> str:
    if archetype == "kurz-astronaut":
        return (
            '<rect x="174" y="212" width="52" height="36" rx="8" fill="#E2E8F0" stroke="#141416" stroke-width="3.4"/>'
            f'<rect x="182" y="220" width="16" height="10" rx="3" fill="{accent}"/>'
            '<circle cx="212" cy="225" r="5" fill="#F43F5E"/>'
            '<path d="M 182,238 L 218,238" stroke="#475569" stroke-width="3.4" stroke-linecap="round"/>'
        )
    if archetype == "kurz-scientist":
        return (
            f'<path d="M 184,180 L 200,224 L 216,180 Z" fill="{accent}" stroke="#141416" stroke-width="3.2" stroke-linejoin="round"/>'
            '<path d="M 200,224 L 200,326" stroke="#CBD5E1" stroke-width="3.4"/>'
            '<rect x="212" y="220" width="22" height="26" rx="4" fill="#FFFFFF" stroke="#141416" stroke-width="3"/>'
            f'<rect x="216" y="225" width="14" height="7" rx="2" fill="{accent}"/>'
        )
    if archetype == "kurz-banker" or detail == "tie":
        return (
            '<path d="M 184,180 L 200,214 L 216,180 Z" fill="#F8FAFC" stroke="#141416" stroke-width="3.2" stroke-linejoin="round"/>'
            f'<path d="M 195,196 L 205,196 L 209,268 L 200,282 L 191,268 Z" fill="{accent}" stroke="#141416" stroke-width="3.2" stroke-linejoin="round"/>'
        )
    if detail == "bowtie":
        return (
            f'<path d="M 182,190 L 200,198 L 182,206 Z M 218,190 L 200,198 L 218,206 Z" fill="{accent}" stroke="#141416" stroke-width="3" stroke-linejoin="round"/>'
        )
    if detail == "scarf":
        return (
            f'<rect x="168" y="178" width="64" height="19" rx="9" fill="{accent}" stroke="#141416" stroke-width="3.6"/>'
            f'<path d="M 212,194 L 228,194 L 234,244 L 214,240 Z" fill="{accent}" stroke="#141416" stroke-width="3.6" stroke-linejoin="round"/>'
        )
    if detail == "badge":
        return (
            '<rect x="212" y="218" width="22" height="25" rx="4" fill="#F8FAFC" stroke="#141416" stroke-width="3"/>'
            f'<rect x="216" y="223" width="14" height="7" rx="2" fill="{accent}"/>'
        )
    if detail == "pocket":
        return (
            f'<rect x="210" y="220" width="22" height="18" rx="3" fill="{suit_sh}" stroke="#141416" stroke-width="2.8"/>'
            f'<polygon points="214,220 221,210 228,220" fill="{accent}" stroke="#141416" stroke-width="2.4" stroke-linejoin="round"/>'
        )
    return f'<path d="M 182,182 Q 200,204 218,182" fill="none" stroke="{accent}" stroke-width="4.5" stroke-linecap="round"/>'


def build_character_svg(spec: dict[str, Any]) -> str:
    """Build a complete, contract-valid `svg-puppet-rig.v1` full-body SVG string with distinct anatomy."""
    cid = str(spec.get("id") or spec.get("svgKey") or "cast_01")
    h = _seed_int(f"{cid}:{spec.get('seed', '')}:{spec.get('archetype', '')}")

    archetype = str(spec.get("archetype") or ARCHETYPES[h % len(ARCHETYPES)]).lower()
    if archetype not in ARCHETYPES:
        archetype = ARCHETYPES[h % len(ARCHETYPES)]

    if archetype == "kurz-duck":
        return _build_kurz_duck_svg(cid, h, spec)
    if archetype == "kurz-robot":
        return _build_kurz_robot_svg(cid, h, spec)

    skin, skin_sh, skin_hi = SKIN_TONES[(h >> 3) % len(SKIN_TONES)]
    suit, suit_sh, suit_hi, accent, pants, pants_sh, shoe = OUTFIT_PALETTES[(h >> 6) % len(OUTFIT_PALETTES)]
    hair_c, hair_hi = HAIR_COLORS[(h >> 10) % len(HAIR_COLORS)]
    headgear = str(spec.get("headgear") or HEADGEARS[(h >> 13) % len(HEADGEARS)])
    eyewear = str(spec.get("eyewear") or EYEWEARS[(h >> 17) % len(EYEWEARS)])
    chest_detail = str(spec.get("chestDetail") or CHEST_DETAILS[(h >> 20) % len(CHEST_DETAILS)])

    if spec.get("outfitColor"):
        suit = str(spec["outfitColor"])
    if spec.get("accentColor"):
        accent = str(spec["accentColor"])
    if spec.get("skinColor"):
        skin = str(spec["skinColor"])

    is_astro = archetype == "kurz-astronaut"
    if archetype == "kurz-scientist":
        suit, suit_sh, suit_hi = "#F8FAFC", "#E2E8F0", "#FFFFFF"
        if eyewear == "none":
            eyewear = "goggles"
    elif archetype == "kurz-banker":
        suit, suit_sh, suit_hi = "#1E293B", "#0F172A", "#334155"
    elif is_astro:
        suit, suit_sh, suit_hi = "#F1F5F9", "#CBD5E1", "#FFFFFF"
        pants, pants_sh, shoe = "#E2E8F0", "#94A3B8", "#334155"

    hand_fill = "#F8FAFC" if is_astro else skin
    coat_back = suit_sh
    torso_path = (
        "M 154,202 C 154,182 174,176 200,176 C 226,176 246,182 246,202 "
        "C 249,244 252,292 248,320 C 244,334 224,338 200,338 C 176,338 156,334 152,320 "
        "C 148,292 151,244 154,202 Z"
    )
    if is_astro:
        torso_path = (
            "M 146,200 C 146,176 172,170 200,170 C 228,170 254,176 254,200 "
            "C 260,248 258,296 250,326 C 242,340 222,342 200,342 C 178,342 158,340 150,326 "
            "C 142,296 140,248 146,200 Z"
        )

    if is_astro:
        head_extra = (
            '<circle cx="200" cy="102" r="64" fill="#F8FAFC" stroke="#141416" stroke-width="4.8"/>'
            '<ellipse cx="200" cy="104" rx="49" ry="43" fill="#0F172A" stroke="#141416" stroke-width="4"/>'
            '<ellipse cx="200" cy="105" rx="42" ry="36" fill="#1E293B" stroke="none"/>'
            f'<path d="M 168,84 C 178,70 198,66 218,72" fill="none" stroke="{accent}" stroke-width="5" stroke-linecap="round"/>'
        )
        face_tint_skin = "#1E293B"
        brow_col = "#F8FAFC"
        eyewear_markup = ""
    else:
        head_extra = (
            f'<circle cx="152" cy="106" r="10.5" fill="{skin}" stroke="#141416" stroke-width="4.2"/>'
            f'<circle cx="248" cy="106" r="10.5" fill="{skin}" stroke="#141416" stroke-width="4.2"/>'
            f'<path d="M 155,76 C 155,46 245,46 245,76 C 248,98 245,122 238,140 C 230,158 216,166 200,166 '
            f'C 184,166 170,158 162,140 C 155,122 152,98 155,76 Z" fill="{skin}" stroke="#141416" stroke-width="4.8" stroke-linejoin="round"/>'
            f'<path d="M 164,82 C 168,66 184,56 202,56 C 186,62 174,76 170,104 C 164,96 162,88 164,82 Z" fill="{skin_hi}" stroke="none"/>'
            f'<path d="M 232,84 C 240,104 238,128 228,146 C 221,157 212,162 204,163 C 219,152 230,126 232,84 Z" fill="{skin_sh}" stroke="none"/>'
            '<path d="M 199,98 C 198,108 196,113 200,115 C 204,113 202,108 201,98" fill="none" stroke="#141416" stroke-width="2.8" stroke-linecap="round"/>'
            + _hair_svg(headgear, hair_c, hair_hi, accent)
        )
        face_tint_skin = skin
        brow_col = "#141416"
        eyewear_markup = _eyewear_svg(eyewear, accent)

    face_family = "humanoid-visor" if is_astro else "humanoid"
    eff_eyewear = "none" if is_astro else eyewear
    shock_rx = 12.2 if eff_eyewear != "none" else 13.4
    shock_ry = 12.8 if eff_eyewear != "none" else 13.8

    return f'''<svg xmlns="http://www.w3.org/2000/svg"
     viewBox="0 0 400 520" width="400" height="520"
     data-puppet-id="{cid}" data-archetype="{archetype}" data-contract="svg-puppet-rig.v1"
     data-face-family="{face_family}" data-lid-color="{face_tint_skin}" data-ink-color="{brow_col}" data-accent-color="{accent}" data-eyewear="{eff_eyewear}"
     shape-rendering="geometricPrecision">
  <g id="puppet-root" data-pivot="200,485">

    <g id="coat-lining-back">
      <path d="M 158,298 C 152,322 150,348 158,364 L 242,364 C 250,348 248,322 242,298 Z"
            fill="{coat_back}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
    </g>

    <g id="leg-l" data-pivot="182,312">
      <g id="thigh-l">
        <path d="M 164,284 C 164,272 198,272 198,284 L 194,392 C 191,403 167,403 164,392 Z" fill="{pants}" stroke="none"/>
        <path d="M 185,288 L 195,288 L 191,392 L 182,392 Z" fill="{pants_sh}" stroke="none"/>
        <path d="M 164,288 L 164,392 M 195,296 L 191,392" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
        <circle cx="178" cy="392" r="14" fill="{pants}" stroke="none"/>
      </g>
      <g id="shin-l" data-pivot="178,392">
        <circle cx="178" cy="392" r="14" fill="{pants}" stroke="none"/>
        <path d="M 164,392 L 161,462 C 168,466 180,466 187,462 L 191,392 Z" fill="{pants}" stroke="none"/>
        <path d="M 181,392 L 189,392 L 185,462 L 179,463 Z" fill="{pants_sh}" stroke="none"/>
        <path d="M 164,392 L 161,462 C 168,466 180,466 187,462 L 191,392" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M 161,460 C 153,466 139,472 128,477 C 122,480 124,486 132,486 L 184,485 C 188,484 189,472 187,462 Z"
              fill="{shoe}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
      </g>
    </g>

    <g id="leg-r" data-pivot="218,312">
      <g id="thigh-r">
        <path d="M 202,284 C 202,272 236,272 236,284 L 236,392 C 233,403 209,403 206,392 Z" fill="{pants}" stroke="none"/>
        <path d="M 205,288 L 215,288 L 218,392 L 209,392 Z" fill="{pants_sh}" stroke="none"/>
        <path d="M 236,288 L 236,392 M 205,296 L 209,392" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
        <circle cx="222" cy="392" r="14" fill="{pants}" stroke="none"/>
      </g>
      <g id="shin-r" data-pivot="222,392">
        <circle cx="222" cy="392" r="14" fill="{pants}" stroke="none"/>
        <path d="M 209,392 L 213,462 C 220,466 232,466 239,462 L 236,392 Z" fill="{pants}" stroke="none"/>
        <path d="M 211,392 L 219,392 L 221,463 L 215,462 Z" fill="{pants_sh}" stroke="none"/>
        <path d="M 209,392 L 213,462 C 220,466 232,466 239,462 L 236,392" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M 239,460 C 247,466 261,472 272,477 C 278,480 276,486 268,486 L 216,485 C 212,484 211,472 213,462 Z"
              fill="{shoe}" stroke="#141416" stroke-width="4.4" stroke-linejoin="round"/>
      </g>
    </g>

    <g id="upper-body" data-pivot="200,310">
      <g id="head" data-pivot="200,174">
        <g id="head-base">
          <path d="M 183,150 L 217,150 L 217,186 C 217,199 183,199 183,186 Z"
                fill="{skin}" stroke="#141416" stroke-width="4.2" stroke-linejoin="round"/>
          <path d="M 185,158 L 215,158 L 215,170 C 206,176 194,176 185,170 Z" fill="{skin_sh}" stroke="none"/>
          {head_extra}
        </g>

        <g id="face-calm">
          <ellipse cx="179" cy="96" rx="11.5" ry="11.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="180" cy="96" r="4.8" fill="#141416"/>
          <circle cx="182" cy="94" r="1.7" fill="#FFFFFF"/>
          <ellipse cx="221" cy="96" rx="11.5" ry="11.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="220" cy="96" r="4.8" fill="#141416"/>
          <circle cx="222" cy="94" r="1.7" fill="#FFFFFF"/>
          <path d="M 167,79 C 175,75 184,75 191,79 M 209,79 C 216,75 225,75 233,79" fill="none" stroke="{brow_col}" stroke-width="3.8" stroke-linecap="round"/>
          {eyewear_markup}
        </g>

        <g id="face-smug" style="display:none">
          <ellipse cx="179" cy="97" rx="11.5" ry="10.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="181" cy="97" r="4.5" fill="#141416"/>
          <path d="M 166,94 C 170,84 188,84 192,94 Z" fill="{face_tint_skin}" stroke="none"/>
          <path d="M 166,93 L 192,93" stroke="#141416" stroke-width="3.6" stroke-linecap="round"/>
          <ellipse cx="221" cy="97" rx="11.5" ry="10.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="219" cy="97" r="4.5" fill="#141416"/>
          <path d="M 208,94 C 212,84 230,84 234,94 Z" fill="{face_tint_skin}" stroke="none"/>
          <path d="M 208,93 L 234,93" stroke="#141416" stroke-width="3.6" stroke-linecap="round"/>
          <path d="M 167,79 L 191,77 M 209,75 C 217,68 227,69 234,76" fill="none" stroke="{brow_col}" stroke-width="3.8" stroke-linecap="round"/>
          {eyewear_markup}
        </g>

        <g id="face-shock" style="display:none">
          <ellipse cx="179" cy="96" rx="{shock_rx}" ry="{shock_ry}" fill="#FFFFFF" stroke="#141416" stroke-width="3.4"/>
          <circle cx="179" cy="96" r="3.1" fill="#141416"/>
          <ellipse cx="221" cy="96" rx="{shock_rx}" ry="{shock_ry}" fill="#FFFFFF" stroke="#141416" stroke-width="3.4"/>
          <circle cx="221" cy="96" r="3.1" fill="#141416"/>
          <path d="M 166,73 C 174,66 184,67 191,73 M 209,73 C 216,67 226,66 234,73" fill="none" stroke="{brow_col}" stroke-width="4" stroke-linecap="round"/>
          {eyewear_markup}
        </g>

        <g id="face-angry" style="display:none">
          <ellipse cx="179" cy="97" rx="11.5" ry="10.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="182" cy="98" r="4.8" fill="#141416"/>
          <ellipse cx="221" cy="97" rx="11.5" ry="10.5" fill="#FFFFFF" stroke="#141416" stroke-width="3.2"/>
          <circle cx="218" cy="98" r="4.8" fill="#141416"/>
          <path d="M 165,75 L 193,85 M 235,75 L 207,85" stroke="{brow_col}" stroke-width="4.6" stroke-linecap="round"/>
          {eyewear_markup}
        </g>

        <g id="mouth-closed">
          <path d="M 187,138 C 195,143 205,143 213,137" fill="none" stroke="{brow_col}" stroke-width="3.6" stroke-linecap="round"/>
        </g>

        <g id="mouth-open" style="display:none">
          <path d="M 185,134 C 194,132 206,132 215,134 C 217,147 210,154 200,154 C 190,154 183,147 185,134 Z"
                fill="#59121B" stroke="#141416" stroke-width="3.4" stroke-linejoin="round"/>
          <path d="M 189,136 L 211,136 L 210,141 L 190,141 Z" fill="#FFFFFF" stroke="none"/>
          <ellipse cx="200" cy="149" rx="8" ry="3.5" fill="#FB7185" stroke="none"/>
        </g>
      </g>

      <g id="torso">
        <path d="{torso_path}" fill="{suit}" stroke="#141416" stroke-width="4.8" stroke-linejoin="round"/>
        <path d="M 160,192 C 166,184 180,180 194,180 C 176,188 164,218 160,264 C 156,232 156,204 160,192 Z" fill="{suit_hi}" stroke="none"/>
        <path d="M 226,184 C 238,188 244,196 244,208 L 246,318 C 244,328 234,334 220,335 C 230,320 234,264 226,184 Z" fill="{suit_sh}" stroke="none"/>
        {_chest_detail_svg(chest_detail, accent, suit_sh, archetype)}
      </g>

      <g id="arm-l" data-pivot="152,202">
        <g id="upper-arm-l">
          <circle cx="152" cy="202" r="15" fill="{suit}" stroke="none"/>
          <path d="M 140,196 L 164,206 L 122,266 L 98,254 Z" fill="{suit}" stroke="none"/>
          <path d="M 140,196 L 98,254 M 162,212 L 122,266" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="108" cy="260" r="13.5" fill="{suit}" stroke="none"/>
        </g>
        <g id="forearm-l" data-pivot="108,260">
          <circle cx="108" cy="260" r="13.5" fill="{suit}" stroke="none"/>
          <path d="M 97,255 L 119,266 L 95,318 L 75,308 Z" fill="{suit}" stroke="none"/>
          <path d="M 97,255 L 75,308 M 119,266 L 95,318" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="83" cy="320" r="13.5" fill="{hand_fill}" stroke="#141416" stroke-width="4.2"/>
          <g id="prop-socket-l" data-pivot="83,320"/>
        </g>
      </g>

      <g id="arm-r" data-pivot="248,202">
        <g id="upper-arm-r">
          <circle cx="248" cy="202" r="15" fill="{suit}" stroke="none"/>
          <path d="M 260,196 L 236,206 L 278,266 L 302,254 Z" fill="{suit}" stroke="none"/>
          <path d="M 260,196 L 302,254 M 238,212 L 278,266" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="292" cy="260" r="13.5" fill="{suit}" stroke="none"/>
        </g>
        <g id="forearm-r" data-pivot="292,260">
          <circle cx="292" cy="260" r="13.5" fill="{suit}" stroke="none"/>
          <path d="M 303,255 L 281,266 L 305,318 L 325,308 Z" fill="{suit}" stroke="none"/>
          <path d="M 303,255 L 325,308 M 281,266 L 305,318" fill="none" stroke="#141416" stroke-width="4.6" stroke-linecap="round"/>
          <circle cx="317" cy="320" r="13.5" fill="{hand_fill}" stroke="#141416" stroke-width="4.2"/>
          <g id="prop-socket-r" data-pivot="317,320"/>
        </g>
      </g>
    </g>

  </g>
</svg>
'''


def hydrate_cast_manifest(project: dict[str, Any], project_dir: Path) -> dict[str, str]:
    """Forge all characters declared in `project.castManifest` into `project_dir/assets/puppets/<id>.svg`."""
    cast = project.get("castManifest") or []
    if not isinstance(cast, list) or not cast:
        return {}
    out_dir = project_dir / "assets" / "puppets"
    out_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, str] = {}
    for entry in cast:
        if not isinstance(entry, dict):
            continue
        cid = str(entry.get("id") or entry.get("svgKey") or "").strip()
        if not cid:
            continue
        target = out_dir / f"{cid}.svg"
        if entry.get("custom") and target.is_file():
            result[cid] = str(target.resolve())
            continue
        svg_text = build_character_svg(entry)
        if not target.is_file() or target.read_text(encoding="utf-8") != svg_text:
            target.write_text(svg_text, encoding="utf-8")
        result[cid] = str(target.resolve())
    return result
