"""Fast, zero-cost Perchance AI batch generator for Stack-3 Blended Storybook Puppet Theater.

Drives https://perchance.org/ai-text-to-image-generator via Playwright (`~/.venv/bin/python`)
over persistent Chrome CDP port 9222 (or a dedicated Playwright Chromium fallback) to generate
dozens of cohesive character poses and painted backdrops in seconds at $0 API/quota cost.

For `kind == "cutout"` items, automatically runs `make_paper_cutout(..., rim_style="integrated")`
so characters & setpieces integrate seamlessly into painted or documentary scenes with zero harsh
white sticker halos.

Usage (via `~/.venv/bin/python`, which has Playwright installed):
  ~/.venv/bin/python scripts/core/media_sourcing/perchance_hunter.py \
      --spec projects/<slug>/perchance_batch.json

  ~/.venv/bin/python scripts/core/media_sourcing/perchance_hunter.py \
      --prompt "anthropomorphic green grasshopper strumming fiddle" \
      --out projects/<slug>/assets/cutouts/grasshopper_play.png \
      --kind cutout --count 2
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PERCHANCE_URL = "https://perchance.org/ai-text-to-image-generator"
DEFAULT_CDP_URL = "http://127.0.0.1:9222"
CHANNEL_DNA_PATH = ROOT / "presets" / "art-bibles" / "channel_dna.json"


def load_channel_dna(path: Path | None = None) -> dict[str, Any]:
    """Load the locked Channel Visual DNA Art Bible (defaults to Style 4 Gritty Satire Cartoon)."""
    p = path or CHANNEL_DNA_PATH
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def _build_gritty_satire_preset() -> dict[str, str]:
    dna = load_channel_dna().get("styleTokens") or {}
    return {
        "cutout_prefix": dna.get(
            "characterPrefix",
            "viral satirical YouTube documentary cartoon illustration inspired by OverSimplified, South Park paper cutouts, and BlueJay: "
            "slightly oversized goofy round cartoon head (1:2.8 proportion), huge expressive white oval eyes with tiny black dot pupils, "
            "thick uneven hand-drawn black marker outlines, flat matte construction-paper color fills, ",
        ),
        "cutout_suffix": dna.get(
            "characterSuffix",
            ", zero 3D shading, zero gradients, zero floor shadow, zero text, strictly centered full body on pure flat solid #FFFFFF white background",
        ),
        "apose_rules": dna.get("aposeRules", ""),
        "expressions_rules": dna.get("expressionsRules", ""),
        "backdrop_prefix": dna.get(
            "backdropCrowdedPrefix",
            "wide 16:9 horizontal establishing shot in OverSimplified x South Park thick black marker cartoon cut-paper style, monumental architecture 4x human height, ",
        ),
        "backdrop_suffix": dna.get(
            "backdropCrowdedSuffix",
            ", populated with 12 to 18 smaller funny background crowd characters along the left and right edges in softer muted contrast, clear open foreground floor stage, zero text, zero watermark",
        ),
        "prop_prefix": dna.get("propPrefix", "standalone comical cartoon prop cutout in OverSimplified thick black marker style, "),
        "prop_suffix": dna.get("propSuffix", ", centered on pure flat solid #FFFFFF white background, zero shadow, zero text"),
        "negative": dna.get(
            "negative",
            "3d render, photorealistic, anime, soft gradients, blurry, text, watermark, floor shadow, cropped feet",
        ),
    }


STYLE_PRESETS: dict[str, dict[str, str]] = {
    "gritty-satire": _build_gritty_satire_preset(),
    "gouache": {
        "cutout_prefix": (
            "editorial storybook gouache illustration, warm hand-painted gouache texture, "
            "crisp dark-ink painterly outlines, expressive theatrical character design, "
        ),
        "cutout_suffix": (
            ", full body centered with generous margin, strictly isolated on a pure flat solid #FFFFFF white background, "
            "no drop shadow, no floor line, no ground, no background scenery, no text, no watermark"
        ),
        "backdrop_prefix": (
            "wide 16:9 editorial storybook gouache landscape painting, lush hand-painted gouache and watercolor texture, "
            "clean open center staging space for puppets, "
        ),
        "backdrop_suffix": ", no animals, no characters, no text, no watermark",
        "negative": (
            "photorealistic, 3d render, blurry, watermark, signature, text, letters, frame, border, "
            "ground shadow, drop shadow, gray background, cropped limbs, multiple characters"
        ),
    },
    "paper-collage": {
        "cutout_prefix": (
            "editorial cut-paper collage illustration, tactile matte gouache craft texture, crisp hand-cut edges, "
        ),
        "cutout_suffix": (
            ", centered full object on pure flat solid #FFFFFF white background, "
            "no shadow, no background, no text, no watermark"
        ),
        "backdrop_prefix": "wide 16:9 layered paper diorama scenic background, warm editorial theater lighting, ",
        "backdrop_suffix": ", no characters, no text, no watermark",
        "negative": "3d render, neon, blurry, text, watermark, shadow, cropped",
    },
}


def build_perchance_prompt(
    description: str,
    *,
    kind: str = "cutout",
    style: str = "gouache",
    character_bible: str = "",
) -> tuple[str, str]:
    """Compose a consistent Perchance prompt + negative prompt for cutouts, A-pose rigs, 2x2 faces, props, or crowded 16:9 backdrops."""
    preset = STYLE_PRESETS.get(style, STYLE_PRESETS["gouache"])
    bible = f"{character_bible.strip()}, " if character_bible.strip() else ""
    if kind in ("backdrop", "backdrop_crowded"):
        prompt = f"{preset['backdrop_prefix']}{bible}{description.strip()}{preset['backdrop_suffix']}"
    elif kind == "prop":
        p_pre = preset.get("prop_prefix", preset["cutout_prefix"])
        p_suf = preset.get("prop_suffix", preset["cutout_suffix"])
        prompt = f"{p_pre}{bible}{description.strip()}{p_suf}"
    elif kind == "apose":
        apose_rules = preset.get("apose_rules") or (
            "strict front-facing symmetrical anatomical A-pose character turnaround sheet, "
            "both arms stretched wide outward downward at 40 degrees completely clear of the torso with empty white gap under armpits, "
            "both legs standing straight slightly apart with clear white gap between legs, hands empty and open, "
            "full body from head to shoes centered with generous margin"
        )
        prompt = f"{preset['cutout_prefix']}{bible}{description.strip()}, {apose_rules}{preset['cutout_suffix']}"
    elif kind == "expressions_2x2":
        expr_rules = preset.get("expressions_rules") or (
            "clean 2x2 grid of 4 separate floating character heads only (no torso) showing 4 distinct facial expressions: "
            "top-left calm neutral face, top-right huge smug laughing grin, bottom-left wide-eyed shocked panic, bottom-right stern skeptical frown, "
            "evenly spaced in 4 quadrants with generous white margin between each head on pure flat solid #FFFFFF white background, "
            "no grid border lines, no text, no labels, no shadows"
        )
        prompt = f"{preset['cutout_prefix']}{bible}{description.strip()}, {expr_rules}"
    else:
        prompt = f"{preset['cutout_prefix']}{bible}{description.strip()}{preset['cutout_suffix']}"
    return prompt, preset["negative"]


def _cdp_alive(cdp_url: str = DEFAULT_CDP_URL) -> bool:
    try:
        with urllib.request.urlopen(f"{cdp_url.rstrip('/')}/json/version", timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _extract_oopif_images_via_cdp(cdp_url: str = DEFAULT_CDP_URL, *, min_bytes: int = 12000) -> list[bytes]:
    """Fast 0.3s OOPIF extractor for Chrome 159+ where `image-generation.perchance.org/embed` lives out-of-process."""
    sidecar_py = ROOT / "services" / "ai-sidecar" / ".venv" / "bin" / "python"
    py_exe = str(sidecar_py) if sidecar_py.exists() else sys.executable
    pull_code = f"""
import asyncio, json, urllib.request, websockets
tabs = json.loads(urllib.request.urlopen({cdp_url.rstrip('/') + '/json/list'!r}, timeout=5).read())
embeds = [t for t in tabs if t.get("type") == "iframe" and "image-generation.perchance.org" in t.get("url", "")]
async def pull(ws_url):
    try:
        async with websockets.connect(ws_url, max_size=50*1024*1024, open_timeout=4) as ws:
            await ws.send(json.dumps({{
                "id": 1, "method": "Runtime.evaluate",
                "params": {{
                    "expression": "(async () => {{ const imgs = Array.from(document.querySelectorAll('img')).filter(i => (i.naturalWidth||0) >= 256); if (!imgs.length) return ''; const s = imgs[0].currentSrc || imgs[0].src || ''; if (s.startsWith('data:image/')) return s; const r = await fetch(s); const b = await r.blob(); return await new Promise(res => {{ const fr = new FileReader(); fr.onloadend = () => res(fr.result || ''); fr.readAsDataURL(b); }}); }})()",
                    "awaitPromise": True, "returnByValue": True
                }}
            }}))
            for _ in range(10):
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                if msg.get("id") == 1:
                    val = msg.get("result", {{}}).get("result", {{}}).get("value", "")
                    return val if isinstance(val, str) and val.startswith("data:image/") else ""
    except Exception:
        return ""
    return ""
async def main():
    vals = await asyncio.gather(*(pull(t["webSocketDebuggerUrl"]) for t in embeds))
    print(json.dumps([v for v in vals if v]))
asyncio.run(main())
"""
    try:
        raw_out = subprocess.check_output([py_exe, "-c", pull_code], stderr=subprocess.DEVNULL, text=True, timeout=14).strip()
    except Exception:
        return []
    if not raw_out:
        return []
    results: list[bytes] = []
    seen_sigs: set[tuple[int, bytes]] = set()
    for uri in json.loads(raw_out):
        if "," not in uri:
            continue
        raw = base64.b64decode(uri.split(",", 1)[1])
        sig = (len(raw), raw[:48])
        if len(raw) >= min_bytes and sig not in seen_sigs:
            seen_sigs.add(sig)
            results.append(raw)
    return results


def _extract_generated_images(page_or_frame: Any, *, min_bytes: int = 12000, cdp_url: str = DEFAULT_CDP_URL) -> list[bytes]:
    """Pull generated images across ALL Perchance iframes + Chrome 159 OOPIF embed targets."""
    frames = page_or_frame.frames if hasattr(page_or_frame, "frames") else [page_or_frame]
    results: list[bytes] = []
    seen_sigs: set[tuple[int, bytes]] = set()
    for fr in frames:
        try:
            data_urls: list[str] = fr.evaluate(
                """async () => {
                    const imgs = Array.from(document.querySelectorAll('img'));
                    const out = [];
                    for (const img of imgs) {
                        const src = img.currentSrc || img.src || '';
                        if (!src) continue;
                        const w = img.naturalWidth || img.width || 0;
                        const h = img.naturalHeight || img.height || 0;
                        if (w < 256 || h < 256) continue;
                        if (src.startsWith('data:image/')) {
                            out.push(src);
                        } else if (src.startsWith('blob:') || src.startsWith('http')) {
                            try {
                                const r = await fetch(src);
                                const blob = await r.blob();
                                const b64 = await new Promise((resolve) => {
                                    const fr2 = new FileReader();
                                    fr2.onloadend = () => resolve(fr2.result || '');
                                    fr2.readAsDataURL(blob);
                                });
                                if (typeof b64 === 'string' && b64.startsWith('data:image/')) out.push(b64);
                            } catch (_) {}
                        }
                    }
                    return out;
                }"""
            )
        except Exception:
            continue
        for uri in data_urls or []:
            if "," not in uri:
                continue
            raw = base64.b64decode(uri.split(",", 1)[1])
            sig = (len(raw), raw[:48])
            if len(raw) >= min_bytes and sig not in seen_sigs:
                seen_sigs.add(sig)
                results.append(raw)
    if not results and _cdp_alive(cdp_url):
        for raw in _extract_oopif_images_via_cdp(cdp_url, min_bytes=min_bytes):
            sig = (len(raw), raw[:48])
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                results.append(raw)
    return results


def _find_generator_frame(page: Any) -> Any:
    """Locate the Perchance generator iframe containing the visible `description` textarea and Generate button."""
    for frame in page.frames:
        try:
            if frame.locator("textarea[data-name='description']").count() > 0:
                return frame
        except Exception:
            continue
    for frame in page.frames:
        try:
            has_prompt = frame.locator("textarea:visible").count() > 0
            has_btn = frame.locator("button:has-text('generate'), button:has-text('Generate')").count() > 0
            if has_prompt and has_btn:
                return frame
        except Exception:
            continue
    return page.main_frame


def _configure_perchance_controls(frame: Any, *, prompt: str, negative: str, shape: str, count: int) -> None:
    """Fill Perchance `description`, `artStyle`, `shape`, `numImages`, and click Generate."""
    desc = frame.locator("textarea[data-name='description']")
    if desc.count() > 0:
        desc.first.fill(prompt)
    else:
        frame.locator("textarea:visible").first.fill(prompt)

    neg_box = frame.locator("textarea[data-name='negative'], input[data-name='negative']")
    if neg_box.count() > 0 and neg_box.first.is_visible():
        neg_box.first.fill(negative)

    # Set artStyle to "No style" (or Digital Painting) so our gouache prompt controls the art direction cleanly
    art_sel = frame.locator("select[data-name='artStyle']")
    if art_sel.count() > 0:
        try:
            for opt in art_sel.first.locator("option").all():
                txt = (opt.inner_text() or "").strip()
                if "style" in txt.lower() and ("no" in txt.lower() or "𝗡𝗼" in txt):
                    art_sel.first.select_option(value=opt.get_attribute("value") or txt)
                    break
        except Exception:
            pass

    shape_sel = frame.locator("select[data-name='shape']")
    if shape_sel.count() > 0:
        try:
            target = "Landscape" if shape == "landscape" else ("Square" if shape == "square" else "Portrait")
            for opt in shape_sel.first.locator("option").all():
                if target.lower() in (opt.inner_text() or "").lower():
                    shape_sel.first.select_option(value=opt.get_attribute("value") or target)
                    break
        except Exception:
            pass

    num_sel = frame.locator("select[data-name='numImages']")
    if num_sel.count() > 0:
        try:
            chosen = "2" if count <= 2 else ("4" if count <= 4 else "6")
            num_sel.first.select_option(value=chosen)
        except Exception:
            pass

    gen_btn = frame.locator("button:has-text('generate'), button:has-text('Generate')").first
    gen_btn.click()


def _run_cutout(raw_path: Path, dst_path: Path, *, rim_style: str = "integrated") -> None:
    """Run make_paper_cutout in-process if numpy/PIL exist, else delegate to sidecar venv python."""
    try:
        from scripts.core.media_sourcing.paper_cutout import make_paper_cutout
        make_paper_cutout(raw_path, dst_path, rim_style=rim_style)
        return
    except ImportError:
        pass
    sidecar_py = ROOT / "services" / "ai-sidecar" / ".venv" / "bin" / "python"
    py_exe = str(sidecar_py) if sidecar_py.exists() else sys.executable
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from scripts.core.media_sourcing.paper_cutout import make_paper_cutout; "
        "make_paper_cutout(%r, %r, rim_style=%r)"
    ) % (str(ROOT), str(raw_path), str(dst_path), rim_style)
    subprocess.run([py_exe, "-c", code], check=True)


def generate_perchance_batch(
    items: list[dict[str, Any]],
    *,
    raw_dir: Path,
    cutout_dir: Path,
    backdrop_dir: Path,
    style: str = "gouache",
    rim_style: str = "integrated",
    cdp_url: str = DEFAULT_CDP_URL,
    timeout_sec: float = 55.0,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Generate a full multi-pose character + backdrop batch via Perchance AI (zero quota cost)."""

    raw_dir.mkdir(parents=True, exist_ok=True)
    cutout_dir.mkdir(parents=True, exist_ok=True)
    backdrop_dir.mkdir(parents=True, exist_ok=True)

    plan: list[dict[str, Any]] = []
    for item in items:
        key = str(item["key"]).strip()
        kind = str(item.get("kind") or "cutout").strip().lower()
        shape = str(
            item.get("shape")
            or ("landscape" if kind == "backdrop" else ("square" if kind == "expressions_2x2" else "portrait"))
        ).strip().lower()
        count = max(1, int(item.get("variants") or 2))
        prompt, negative = build_perchance_prompt(
            str(item["prompt"]),
            kind=kind,
            style=str(item.get("style") or style),
            character_bible=str(item.get("characterBible") or ""),
        )
        if kind == "backdrop":
            dst_path = backdrop_dir / f"{key}.jpg"
        elif kind == "expressions_2x2":
            dst_path = raw_dir / f"{key}_2x2.jpg"
        else:
            dst_path = cutout_dir / f"{key}.png"
        plan.append({
            "key": key,
            "kind": kind,
            "shape": shape,
            "variants": count,
            "prompt": prompt,
            "negative": negative,
            "rawPath": str(raw_dir / f"{key}_raw.jpg"),
            "outputPath": str(dst_path),
            "skipIfExists": bool(item.get("skipIfExists", True)),
        })

    if dry_run:
        return {"ok": True, "dryRun": True, "count": len(plan), "items": plan}

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is required for Perchance batch generation. Run with `~/.venv/bin/python`."
        ) from exc

    generated: list[dict[str, Any]] = []
    errors: list[str] = []

    with sync_playwright() as pw:
        use_cdp = _cdp_alive(cdp_url)
        if use_cdp:
            browser = pw.chromium.connect_over_cdp(cdp_url)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.new_page()
        else:
            chrome_bin = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
            launch_kwargs: dict[str, Any] = {"headless": True}
            if chrome_bin.exists():
                launch_kwargs["executable_path"] = str(chrome_bin)
            browser = pw.chromium.launch(**launch_kwargs)
            context = browser.new_context(viewport={"width": 1366, "height": 900})
            page = context.new_page()

        try:
            page.goto(PERCHANCE_URL, wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(2500)
            frame = _find_generator_frame(page)

            for spec in plan:
                out_path = Path(spec["outputPath"])
                if spec["skipIfExists"] and out_path.exists() and out_path.stat().st_size > 10000:
                    generated.append({**spec, "status": "cached"})
                    continue

                before_imgs = _extract_generated_images(page)
                before_sigs = {(len(b), b[:48]) for b in before_imgs}
                _configure_perchance_controls(
                    frame,
                    prompt=spec["prompt"],
                    negative=spec["negative"],
                    shape=spec["shape"],
                    count=spec["variants"],
                )

                deadline = time.time() + timeout_sec
                new_blobs: list[bytes] = []
                while time.time() < deadline:
                    time.sleep(1.5)
                    current = _extract_generated_images(page)
                    fresh = [b for b in current if (len(b), b[:48]) not in before_sigs]
                    if fresh:
                        new_blobs = fresh
                        break

                if not new_blobs:
                    errors.append(f"Perchance timed out generating `{spec['key']}`")
                    continue

                # Save all variants to raw_dir so human/agent can pick alternates, and use the sharpest largest blob
                best_blob = max(new_blobs, key=len)
                raw_path = Path(spec["rawPath"])
                raw_path.write_bytes(best_blob)
                for vi, blob in enumerate(new_blobs[:4]):
                    (raw_dir / f"{spec['key']}_v{vi}.jpg").write_bytes(blob)

                if spec["kind"] in ("backdrop", "expressions_2x2"):
                    out_path.write_bytes(best_blob)
                else:
                    _run_cutout(raw_path, out_path, rim_style=rim_style)

                generated.append({
                    **spec,
                    "status": "generated",
                    "variantsSaved": len(new_blobs[:4]),
                    "bytes": out_path.stat().st_size,
                })
        finally:
            page.close()
            if not use_cdp:
                browser.close()

    return {
        "ok": len(errors) == 0,
        "provider": "perchance-ai",
        "generatedCount": len(generated),
        "errors": errors,
        "items": generated,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Perchance AI Zero-Cost Multi-Pose Puppet & Backdrop Batch Hunter")
    parser.add_argument("--spec", help="Path to JSON batch spec ({rawDir, cutoutDir, backdropDir, style, items[]})")
    parser.add_argument("--prompt", help="Single prompt mode")
    parser.add_argument("--key", default="puppet_pose_01")
    parser.add_argument("--out", help="Output path for single prompt mode")
    parser.add_argument("--kind", choices=["cutout", "backdrop"], default="cutout")
    parser.add_argument("--style", default="gouache")
    parser.add_argument("--rim-style", default="integrated")
    parser.add_argument("--variants", type=int, default=2)
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.spec:
        spec_path = Path(args.spec)
        data = json.loads(spec_path.read_text(encoding="utf-8"))
        base = spec_path.parent
        res = generate_perchance_batch(
            list(data.get("items") or []),
            raw_dir=Path(data.get("rawDir") or (base / "assets" / "raw")),
            cutout_dir=Path(data.get("cutoutDir") or (base / "assets" / "cutouts")),
            backdrop_dir=Path(data.get("backdropDir") or (base / "assets" / "backgrounds")),
            style=str(data.get("style") or args.style),
            rim_style=str(data.get("rimStyle") or args.rim_style),
            cdp_url=args.cdp_url,
            dry_run=args.dry_run,
        )
    elif args.prompt and args.out:
        out_p = Path(args.out)
        res = generate_perchance_batch(
            [{"key": args.key, "prompt": args.prompt, "kind": args.kind, "variants": args.variants}],
            raw_dir=out_p.parent.parent / "raw",
            cutout_dir=out_p.parent if args.kind == "cutout" else out_p.parent.parent / "cutouts",
            backdrop_dir=out_p.parent if args.kind == "backdrop" else out_p.parent.parent / "backgrounds",
            style=args.style,
            rim_style=args.rim_style,
            cdp_url=args.cdp_url,
            dry_run=args.dry_run,
        )
    else:
        parser.error("Provide either --spec <batch.json> or both --prompt and --out")
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if not res.get("ok"):
        sys.exit(1)


if __name__ == "__main__":
    main()
