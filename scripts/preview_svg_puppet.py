#!/usr/bin/env python3
"""Deterministic SVG Puppet Validator & 4-Pose + In-Scene Visual Preview Renderer (svg-puppet-rig.v1).

Validates an authored SVG puppet against `presets/art-bibles/svg_puppet_rig_contract.json`,
then renders two high-res PNG audit artifacts via headless Chromium (Playwright):
  1. `<out_dir>/<id>_4pose_stress.png`  (2x2 grid: idle + pivot markers, point-accuse/smug, panic-arms-up/shock, walk-stride/angry)
  2. `<out_dir>/<id>_in_scene.png`      (1920x1080 real YouTube frame over a Style 4 crowded backdrop)
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "presets" / "art-bibles" / "svg_puppet_rig_contract.json"


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def validate_svg_puppet(svg_path: Path, contract_path: Path = CONTRACT_PATH) -> dict[str, Any]:
    """Validate SVG puppet structure, required groups, nesting, pivots, and banned tags."""
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    raw = svg_path.read_text(encoding="utf-8")
    errors: list[str] = []
    warnings: list[str] = []

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        return {"ok": False, "errors": [f"XML_PARSE_ERROR: {exc}"], "warnings": [], "pivots": {}}

    if _local_tag(root.tag) != "svg":
        errors.append(f"ROOT_NOT_SVG: got <{_local_tag(root.tag)}>")

    expected_vb = contract["canvas"]["viewBox"]
    actual_vb = (root.attrib.get("viewBox") or "").strip()
    if actual_vb != expected_vb:
        warnings.append(f"VIEWBOX_MISMATCH: expected '{expected_vb}', got '{actual_vb}'")

    forbidden = set(contract["styleRules"]["forbidElements"])
    id_to_elem: dict[str, ET.Element] = {}
    parent_map: dict[ET.Element, ET.Element] = {}

    for elem in root.iter():
        tname = _local_tag(elem.tag)
        if tname in forbidden:
            errors.append(f"FORBIDDEN_ELEMENT: <{tname}> is disallowed in svg-puppet-rig.v1")
        for child in elem:
            parent_map[child] = elem
        eid = elem.attrib.get("id")
        if eid:
            if eid in id_to_elem:
                errors.append(f"DUPLICATE_ID: '{eid}' appears more than once")
            id_to_elem[eid] = elem

    pivots: dict[str, tuple[float, float]] = {}
    for req in contract["requiredGroups"]:
        gid = req["id"]
        elem = id_to_elem.get(gid)
        if elem is None:
            errors.append(f"MISSING_GROUP: required <g id=\"{gid}\"> not found")
            continue
        if _local_tag(elem.tag) != "g":
            errors.append(f"WRONG_TAG: id='{gid}' must be <g>, got <{_local_tag(elem.tag)}>")

        req_parent = req.get("parent")
        if req_parent:
            # Verify req_parent is an ancestor of elem
            cur = parent_map.get(elem)
            found_ancestor = False
            while cur is not None:
                if cur.attrib.get("id") == req_parent:
                    found_ancestor = True
                    break
                cur = parent_map.get(cur)
            if not found_ancestor:
                errors.append(f"BAD_HIERARCHY: '{gid}' must be nested inside '{req_parent}'")

        if req.get("requiresPivot"):
            pv = (elem.attrib.get("data-pivot") or "").strip()
            if not pv:
                errors.append(f"MISSING_PIVOT: '{gid}' missing required data-pivot=\"x,y\"")
            else:
                parts = [p.strip() for p in pv.split(",")]
                if len(parts) != 2:
                    errors.append(f"BAD_PIVOT_FORMAT: '{gid}' data-pivot='{pv}' (expected 'x,y')")
                else:
                    try:
                        pivots[gid] = (float(parts[0]), float(parts[1]))
                    except ValueError:
                        errors.append(f"NON_NUMERIC_PIVOT: '{gid}' data-pivot='{pv}'")

    # Verify DOM order: legs before upper-body inside puppet-root
    order_ids = [e.attrib.get("id") for e in root.iter() if e.attrib.get("id") in ("leg-l", "leg-r", "upper-body")]
    if "upper-body" in order_ids:
        ub_idx = order_ids.index("upper-body")
        for leg_id in ("leg-l", "leg-r"):
            if leg_id in order_ids and order_ids.index(leg_id) > ub_idx:
                errors.append(f"BAD_Z_ORDER: '{leg_id}' must appear BEFORE 'upper-body' so coat hides hip joint")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "pivots": pivots,
        "groupCount": len(id_to_elem),
        "bytes": len(raw.encode("utf-8")),
    }


STRESS_POSES: list[dict[str, Any]] = [
    {
        "name": "1. IDLE + PIVOTS (face-calm, closed)",
        "face": "face-calm",
        "mouth": "mouth-closed",
        "showPivots": True,
        "rot": {},
    },
    {
        "name": "2. POINT ACCUSE (face-smug, open)",
        "face": "face-smug",
        "mouth": "mouth-open",
        "showPivots": False,
        "rot": {
            "upper-body": 5,
            "head": -7,
            "arm-l": 26,
            "forearm-l": -68,
            "arm-r": -88,
            "forearm-r": -24,
            "leg-l": -4,
            "leg-r": 5,
        },
    },
    {
        "name": "3. PANIC ARMS UP (face-shock, open)",
        "face": "face-shock",
        "mouth": "mouth-open",
        "showPivots": False,
        "rot": {
            "upper-body": -6,
            "head": 8,
            "arm-l": 108,
            "forearm-l": 42,
            "arm-r": -108,
            "forearm-r": -42,
            "leg-l": 14,
            "shin-l": -22,
            "leg-r": -14,
            "shin-r": 22,
        },
    },
    {
        "name": "4. ANGRY WALK STRIDE (face-angry, open)",
        "face": "face-angry",
        "mouth": "mouth-open",
        "showPivots": False,
        "rot": {
            "upper-body": 9,
            "head": -6,
            "arm-l": -34,
            "forearm-l": -52,
            "arm-r": 46,
            "forearm-r": -65,
            "leg-l": 26,
            "shin-l": -18,
            "leg-r": -28,
            "shin-r": 28,
        },
    },
]


def _build_pose_script() -> str:
    return r"""
    function applyPose(svgEl, pose) {
      const faces = ['face-calm', 'face-smug', 'face-shock', 'face-angry'];
      faces.forEach((fid) => {
        const g = svgEl.querySelector('#' + fid);
        if (g) g.setAttribute('display', fid === pose.face ? 'inline' : 'none');
      });
      const mouths = ['mouth-closed', 'mouth-open'];
      mouths.forEach((mid) => {
        const g = svgEl.querySelector('#' + mid);
        if (g) g.setAttribute('display', mid === pose.mouth ? 'inline' : 'none');
      });
      Object.entries(pose.rot || {}).forEach(([gid, deg]) => {
        const g = svgEl.querySelector('#' + gid);
        if (!g) return;
        const pv = (g.getAttribute('data-pivot') || '').split(',').map(Number);
        if (pv.length === 2 && !Number.isNaN(pv[0]) && !Number.isNaN(pv[1])) {
          g.setAttribute('transform', `rotate(${deg} ${pv[0]} ${pv[1]})`);
        }
      });
      if (pose.showPivots) {
        const ns = 'http://www.w3.org/2000/svg';
        const overlay = document.createElementNS(ns, 'g');
        overlay.setAttribute('id', '__pivot_overlay');
        svgEl.querySelectorAll('[data-pivot]').forEach((el) => {
          const pv = (el.getAttribute('data-pivot') || '').split(',').map(Number);
          if (pv.length !== 2) return;
          const c = document.createElementNS(ns, 'circle');
          c.setAttribute('cx', pv[0]);
          c.setAttribute('cy', pv[1]);
          c.setAttribute('r', '5');
          c.setAttribute('fill', '#FF1E56');
          c.setAttribute('stroke', '#FFFFFF');
          c.setAttribute('stroke-width', '2');
          overlay.appendChild(c);
        });
        svgEl.appendChild(overlay);
      }
    }
    """


def _find_chromium_binary() -> str:
    import shutil
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        str(ROOT / "packages/video-v5/node_modules/.remotion/chrome-headless-shell/mac-arm64/chrome-headless-shell-mac-arm64/chrome-headless-shell"),
        str(ROOT / "packages/video-v5/node_modules/.remotion/chrome-headless-shell/mac-x64/chrome-headless-shell-mac-x64/chrome-headless-shell"),
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError("No Chromium/Chrome binary found for headless SVG preview")


def render_previews(svg_path: Path, out_dir: Path, backdrop_path: Path | None = None) -> tuple[Path, Path | None]:
    import subprocess
    import tempfile

    out_dir.mkdir(parents=True, exist_ok=True)
    svg_markup = svg_path.read_text(encoding="utf-8")
    stem = svg_path.stem
    grid_out = out_dir / f"{stem}_4pose_stress.png"
    scene_out = out_dir / f"{stem}_in_scene.png" if (backdrop_path and backdrop_path.exists()) else None

    cards_html = "\n".join(
        f"""
        <div class="card">
          <div class="label">{p['name']}</div>
          <div class="stage" data-pose-idx="{idx}">{svg_markup}</div>
        </div>
        """
        for idx, p in enumerate(STRESS_POSES)
    )

    grid_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1600px; height: 1200px; background: #F5EFE0;
    font-family: -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif;
    display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr;
    gap: 18px; padding: 18px;
  }}
  .card {{
    background: #FFFFFF; border: 3px solid #141416; border-radius: 12px;
    display: flex; flex-direction: column; overflow: hidden;
    box-shadow: 6px 6px 0 #141416;
  }}
  .label {{
    background: #1E2D40; color: #F5EFE0; font-weight: 800; font-size: 18px;
    padding: 10px 16px; letter-spacing: 0.4px;
  }}
  .stage {{
    flex: 1; display: flex; align-items: center; justify-content: center;
    background-image: radial-gradient(#D8D2C5 1px, transparent 1px);
    background-size: 20px 20px; padding: 8px;
  }}
  .stage svg {{ width: 420px; height: 520px; overflow: visible; }}
</style>
</head>
<body>
{cards_html}
<script>
const POSES = {json.dumps(STRESS_POSES)};
{_build_pose_script()}
document.querySelectorAll('.stage').forEach((st) => {{
  const idx = Number(st.dataset.poseIdx);
  const svg = st.querySelector('svg');
  if (svg) applyPose(svg, POSES[idx]);
}});
</script>
</body>
</html>"""

    scene_html = None
    if scene_out and backdrop_path:
        b64 = base64.b64encode(backdrop_path.read_bytes()).decode("ascii")
        mime = "image/png" if backdrop_path.suffix.lower() == ".png" else "image/jpeg"
        scene_pose = STRESS_POSES[1]  # Point accuse + smug + talking
        scene_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1920px; height: 1080px; position: relative; overflow: hidden;
    background: #141416;
    font-family: -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif;
  }}
  .bg {{
    position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover;
  }}
  .vignette {{
    position: absolute; inset: 0;
    background: radial-gradient(ellipse at center, rgba(0,0,0,0) 56%, rgba(16,14,12,0.38) 100%);
  }}
  .shadow {{
    position: absolute; left: 50%; bottom: 130px; transform: translateX(-50%);
    width: 280px; height: 42px; border-radius: 50%;
    background: rgba(16, 14, 12, 0.36); filter: blur(4px);
  }}
  .puppet {{
    position: absolute; left: 50%; bottom: 112px; transform: translateX(-50%);
    width: 520px; height: 676px;
    filter: drop-shadow(0 10px 14px rgba(0,0,0,0.28));
  }}
  .puppet svg {{ width: 100%; height: 100%; overflow: visible; }}
  .subtitle {{
    position: absolute; left: 50%; bottom: 42px; transform: translateX(-50%);
    background: rgba(20, 20, 22, 0.88); color: #F5EFE0;
    border: 3px solid #E5A823; border-radius: 14px;
    padding: 14px 32px; font-size: 38px; font-weight: 900; letter-spacing: 0.4px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }}
  .subtitle span {{ color: #E5A823; }}
</style>
</head>
<body>
  <img class="bg" src="data:{mime};base64,{b64}" />
  <div class="vignette"></div>
  <div class="shadow"></div>
  <div class="puppet" id="hero">{svg_markup}</div>
  <div class="subtitle">"Your Majesty, only <span>geniuses</span> can see this fabric."</div>
<script>
const POSE = {json.dumps(scene_pose)};
{_build_pose_script()}
applyPose(document.querySelector('#hero svg'), POSE);
</script>
</body>
</html>"""

    chrome_bin = _find_chromium_binary()
    with tempfile.TemporaryDirectory(prefix="svg_puppet_preview_") as td:
        grid_html_path = Path(td) / "grid.html"
        grid_html_path.write_text(grid_html, encoding="utf-8")
        subprocess.run(
            [
                chrome_bin,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                "--window-size=1600,1200",
                f"--screenshot={grid_out}",
                grid_html_path.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        if scene_html and scene_out:
            scene_html_path = Path(td) / "scene.html"
            scene_html_path.write_text(scene_html, encoding="utf-8")
            subprocess.run(
                [
                    chrome_bin,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-sandbox",
                    "--hide-scrollbars",
                    "--force-device-scale-factor=1",
                    "--window-size=1920,1080",
                    f"--screenshot={scene_out}",
                    scene_html_path.as_uri(),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    return grid_out, scene_out


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate & preview svg-puppet-rig.v1 asset")
    parser.add_argument("svg", type=Path, help="Path to SVG puppet file")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "assets" / "puppets" / "previews")
    parser.add_argument("--backdrop", type=Path, default=ROOT / "assets" / "references" / "style4" / "backdrop_throne_hall_crowd.jpg")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    res = validate_svg_puppet(args.svg)
    print(json.dumps(res, indent=2))
    if not res["ok"]:
        return 1
    if args.validate_only:
        return 0
    grid_out, scene_out = render_previews(args.svg, args.out_dir, args.backdrop)
    print(f"RENDERED_GRID={grid_out}")
    if scene_out:
        print(f"RENDERED_SCENE={scene_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
