"""
@file ai_image_gen.py
@description Free AI Image Generation Pipeline for Autonomous Studio Pro.
Supports:
  1. Pollinations.ai Flux (100% free, zero API key, fast 1024x576 generation,
     automatic bottom watermark trim for clean documentary framing)
  2. Perchance Adapter (uses local PERCHANCE_API_URL OpenAI-compatible bridge or
     installed `perchance` Python package when available; never bypasses CAPTCHAs)
  3. AI Horde / Stable Horde (free community cluster anonymous API fallback)

All generated images are Pillow-verified and cached permanently in `cache/ai_images/`.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict

from PIL import Image

USER_AGENT = "AutonomousStudioPro/3.0 (ai-image-gen)"


class FreeAIImageGenerator:
    def __init__(self, cache_dir: str = "./cache/ai_images") -> None:
        self.cache_dir = Path(cache_dir).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _generate_perchance_bridge(self, prompt: str, width: int, height: int) -> bytes | None:
        """Call local Perchance OpenAI-compatible bridge if PERCHANCE_API_URL is configured."""
        base_url = os.environ.get("PERCHANCE_API_URL", "").strip().rstrip("/")
        if not base_url:
            return None
        try:
            payload = json.dumps({
                "prompt": prompt,
                "n": 1,
                "size": f"{width}x{height}",
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{base_url}/v1/images/generations",
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": "Bearer local", "User-Agent": USER_AGENT},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            img_url = (data.get("data") or [{}])[0].get("url")
            if not img_url:
                return None
            with urllib.request.urlopen(urllib.request.Request(img_url, headers={"User-Agent": USER_AGENT}), timeout=25) as r2:
                return r2.read()
        except Exception:
            return None

    def _generate_pollinations(self, prompt: str, width: int, height: int, seed: int) -> bytes | None:
        """Free zero-key Flux/Turbo generation via image.pollinations.ai."""
        encoded = urllib.parse.quote(prompt, safe="")
        # Request slightly taller frame so we can cleanly crop out any bottom corner logo
        req_h = int(height * 1.12)
        for model in ("flux", "turbo"):
            url = (
                f"https://image.pollinations.ai/prompt/{encoded}"
                f"?width={width}&height={req_h}&nologo=true&seed={seed}&model={model}"
            )
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = resp.read()
                if len(data) < 6000:
                    continue
                im = Image.open(io.BytesIO(data)).convert("RGB")
                # Trim bottom 10% where Pollinations sometimes places a tiny badge, then fit cleanly
                crop_h = int(im.height * 0.89)
                im = im.crop((0, 0, im.width, crop_h)).resize((width, height), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=92)
                return buf.getvalue()
            except Exception:
                continue
        return None

    def _generate_ai_horde(self, prompt: str, width: int, height: int) -> bytes | None:
        """Free community Stable Horde anonymous fallback (0000000000)."""
        api_key = os.environ.get("AI_HORDE_API_KEY", "0000000000")
        w = max(512, (min(width, 768) // 64) * 64)
        h = max(384, (min(height, 512) // 64) * 64)
        try:
            payload = json.dumps({
                "prompt": prompt,
                "params": {"width": w, "height": h, "steps": 20, "n": 1},
                "nsfw": False,
                "r2": True,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://stablehorde.net/api/v2/generate/async",
                data=payload,
                headers={"Content-Type": "application/json", "apikey": api_key, "Client-Agent": USER_AGENT},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                job_id = json.loads(r.read().decode()).get("id")
            if not job_id:
                return None
            for _ in range(18):
                time.sleep(2.5)
                st_req = urllib.request.Request(
                    f"https://stablehorde.net/api/v2/generate/status/{job_id}",
                    headers={"Client-Agent": USER_AGENT},
                )
                with urllib.request.urlopen(st_req, timeout=12) as sr:
                    st = json.loads(sr.read().decode())
                if st.get("done") and st.get("generations"):
                    img_url = st["generations"][0].get("img")
                    if img_url and img_url.startswith("http"):
                        with urllib.request.urlopen(urllib.request.Request(img_url, headers={"User-Agent": USER_AGENT}), timeout=20) as ir:
                            return ir.read()
                    break
        except Exception:
            pass
        return None

    def generate_sync(
        self,
        prompt: str,
        width: int = 1024,
        height: int = 576,
        provider: str = "auto",
        style_suffix: str = "clean editorial documentary illustration, crisp composition, no text, no watermark",
    ) -> Dict[str, Any]:
        full_prompt = f"{prompt.strip()}, {style_suffix}" if style_suffix else prompt.strip()
        digest = hashlib.sha256(
            json.dumps({"p": full_prompt, "w": width, "h": height, "prov": provider}, sort_keys=True).encode("utf-8")
        ).hexdigest()[:16]
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", prompt).strip("_").lower()[:32] or "ai"
        target_file = self.cache_dir / f"ai_{slug}_{digest}.jpg"
        meta_file = target_file.with_suffix(".meta.json")

        if target_file.exists() and target_file.stat().st_size > 6000 and meta_file.exists():
            try:
                rec = json.loads(meta_file.read_text(encoding="utf-8"))
                rec["localFilePath"] = str(target_file)
                rec["cached"] = True
                return rec
            except Exception:
                pass

        seed = int(digest[:8], 16) % 999999
        raw_bytes = None
        used_provider = None

        order = (
            ["perchance", "pollinations", "ai-horde"]
            if provider in ("perchance", "auto")
            else [provider, "pollinations"]
        )
        for prov in order:
            if prov == "perchance":
                raw_bytes = self._generate_perchance_bridge(full_prompt, width, height)
            elif prov == "pollinations":
                raw_bytes = self._generate_pollinations(full_prompt, width, height, seed)
            elif prov == "ai-horde":
                raw_bytes = self._generate_ai_horde(full_prompt, width, height)
            if raw_bytes:
                used_provider = prov
                break

        if not raw_bytes:
            raise RuntimeError(f"All free AI image providers failed for prompt='{prompt}'")

        im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        im = im.resize((width, height), Image.LANCZOS)
        im.save(target_file, format="JPEG", quality=92)

        record = {
            "id": f"ai_{digest}",
            "name": prompt[:60],
            "kind": "image",
            "localFilePath": str(target_file),
            "sizeBytes": target_file.stat().st_size,
            "width": width,
            "height": height,
            "citation": f"Minh họa AI ({used_provider})",
            "origin": {"provider": used_provider, "prompt": full_prompt},
            "cached": False,
        }
        meta_file.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return record
