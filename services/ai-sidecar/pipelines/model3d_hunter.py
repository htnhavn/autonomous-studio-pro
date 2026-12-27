"""
@file model3d_hunter.py
@description Free 3D Model API Hunter for Autonomous Studio Pro.
Fetches real CC0/open `.glb`/`.gltf` 3D models with strict semantic matching
(never forces an unrelated object like an antique camera or wristwatch onto
an off-topic scene!):
  1. Poly Haven Public REST API (522+ CC0 3D models with direct `.gltf` + textures)
  2. Khronos glTF-Sample-Assets (strict exact-domain `.glb` models on GitHub)
  3. Clean parametric/procedural `trimesh` spec (`procedural:<preset>` or custom
     declarative `geometry` primitives from the brief)
All downloaded `.glb`/`.gltf` files are cached locally in `cache/models3d/`.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict

USER_AGENT = "AutonomousStudioPro/3.5 (model3d-hunter)"

# Verified direct `.glb` models from KhronosGroup/glTF-Sample-Assets (public CC/MIT)
# Tags are strictly literal to the object so off-topic queries never falsely match!
KHRONOS_BASE = "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/Models"
KHRONOS_CURATED: list[dict[str, Any]] = [
    {"id": "AntiqueCamera", "tags": ["antique", "camera", "vintage", "photography"], "glb": f"{KHRONOS_BASE}/AntiqueCamera/glTF-Binary/AntiqueCamera.glb"},
    {"id": "DamagedHelmet", "tags": ["helmet", "astronaut", "spacesuit", "armor", "visor"], "glb": f"{KHRONOS_BASE}/DamagedHelmet/glTF-Binary/DamagedHelmet.glb"},
    {"id": "SciFiHelmet", "tags": ["helmet", "robot", "cyborg", "scifi"], "glb": f"{KHRONOS_BASE}/SciFiHelmet/glTF-Binary/SciFiHelmet.glb"},
    {"id": "BoomBox", "tags": ["boombox", "radio", "cassette", "stereo", "speaker"], "glb": f"{KHRONOS_BASE}/BoomBox/glTF-Binary/BoomBox.glb"},
    {"id": "Lantern", "tags": ["lantern", "oil", "lamp", "candle"], "glb": f"{KHRONOS_BASE}/Lantern/glTF-Binary/Lantern.glb"},
    {"id": "ToyCar", "tags": ["car", "automobile", "vehicle", "sedan", "toy"], "glb": f"{KHRONOS_BASE}/ToyCar/glTF-Binary/ToyCar.glb"},
    {"id": "ChronographWatch", "tags": ["watch", "wristwatch", "chronograph", "timepiece", "clock"], "glb": f"{KHRONOS_BASE}/ChronographWatch/glTF-Binary/ChronographWatch.glb"},
    {"id": "SheenChair", "tags": ["chair", "furniture", "armchair", "sofa"], "glb": f"{KHRONOS_BASE}/SheenChair/glTF-Binary/SheenChair.glb"},
]

_STOPWORDS = frozenset({"a", "an", "and", "of", "the", "for", "with", "3d", "model", "render", "object"})


def _get_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", text.lower())) - _STOPWORDS


class Free3DModelHunter:
    def __init__(self, cache_dir: str = "./cache/models3d") -> None:
        self.cache_dir = Path(cache_dir).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._polyhaven_index: dict[str, Any] | None = None

    def _get_polyhaven_index(self) -> dict[str, Any]:
        if self._polyhaven_index is None:
            idx_cache = self.cache_dir / "_polyhaven_models_index.json"
            if idx_cache.exists() and idx_cache.stat().st_size > 1000:
                self._polyhaven_index = json.loads(idx_cache.read_text(encoding="utf-8"))
            else:
                try:
                    self._polyhaven_index = _get_json("https://api.polyhaven.com/assets?t=models", timeout=12)
                    idx_cache.write_text(json.dumps(self._polyhaven_index), encoding="utf-8")
                except Exception:
                    self._polyhaven_index = {}
        return self._polyhaven_index

    def _search_khronos(self, query: str) -> tuple[dict[str, Any] | None, int]:
        q_tokens = _tokens(query)
        if not q_tokens:
            return None, 0
        best = None
        best_score = 0
        for item in KHRONOS_CURATED:
            tags = set(item["tags"]) | {item["id"].lower()}
            exact = len(q_tokens & tags)
            score = exact * 4
            if score > best_score:
                best_score = score
                best = item
        return (best, best_score) if best_score >= 4 else (None, 0)

    def _search_polyhaven(self, query: str) -> tuple[str | None, dict[str, Any] | None, int]:
        index = self._get_polyhaven_index()
        if not index:
            return None, None, 0
        q_tokens = _tokens(query)
        if not q_tokens:
            return None, None, 0
        best_id, best_info, best_score = None, None, 0
        for asset_id, info in index.items():
            name_toks = _tokens(f"{asset_id.replace('_', ' ')} {info.get('name', '')}")
            tag_toks = _tokens(" ".join(info.get("tags") or []) + " " + " ".join(info.get("categories") or []))
            score = len(q_tokens & name_toks) * 4 + len(q_tokens & tag_toks) * 2
            if score > best_score:
                best_score = score
                best_id, best_info = asset_id, info
        if best_id and best_info and best_score >= 4:
            return best_id, best_info, best_score
        return None, None, 0

    def _download_polyhaven_gltf(self, asset_id: str) -> Path | None:
        try:
            files = _get_json(f"https://api.polyhaven.com/files/{asset_id}", timeout=12)
            gltf_sec = files.get("gltf") or {}
            res_key = next((k for k in ("1k", "2k", "4k") if k in gltf_sec), None)
            if not res_key:
                return None
            entry = (gltf_sec[res_key] or {}).get("gltf") or {}
            main_url = entry.get("url")
            if not main_url:
                return None
            model_dir = self.cache_dir / f"ph_{asset_id}"
            model_dir.mkdir(parents=True, exist_ok=True)
            main_path = model_dir / Path(urllib.parse.urlparse(main_url).path).name
            if not main_path.exists():
                req = urllib.request.Request(main_url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=25) as r:
                    main_path.write_bytes(r.read())
            # Download required .bin buffers and diffuse textures when lightweight
            for rel_path, inc in (entry.get("include") or {}).items():
                inc_url = inc.get("url")
                low_rel = rel_path.lower()
                if not inc_url or not (low_rel.endswith(".bin") or ("diff" in low_rel and low_rel.endswith((".jpg", ".png")))):
                    continue
                dst = model_dir / rel_path
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    with urllib.request.urlopen(urllib.request.Request(inc_url, headers={"User-Agent": USER_AGENT}), timeout=25) as r:
                        dst.write_bytes(r.read())
            return main_path
        except Exception:
            return None

    def hunt_3d_model_sync(self, query: str, preset: str | None = None) -> Dict[str, Any]:
        """Find & cache a semantically matching `.glb`/`.gltf` 3D model,
        or fall back cleanly to a parametric procedural 3D spec (`procedural:<kind>`)."""
        q = (query or preset or "globe").strip()
        key = hashlib.sha256(q.lower().encode("utf-8")).hexdigest()[:12]

        # Compare strict semantic matches across Poly Haven & Khronos — pick higher semantic score!
        kh_item, kh_score = self._search_khronos(q)
        ph_id, ph_info, ph_score = self._search_polyhaven(q)

        # Try whichever real mesh source scored higher first
        order = [("polyhaven", ph_score), ("khronos", kh_score)]
        order.sort(key=lambda pair: pair[1], reverse=True)

        for source_name, sc in order:
            if sc < 4:
                continue
            if source_name == "khronos" and kh_item is not None:
                target = self.cache_dir / f"khronos_{kh_item['id']}.glb"
                if not target.exists() or target.stat().st_size < 4096:
                    try:
                        req = urllib.request.Request(kh_item["glb"], headers={"User-Agent": USER_AGENT})
                        with urllib.request.urlopen(req, timeout=25) as r:
                            target.write_bytes(r.read())
                    except Exception:
                        target.unlink(missing_ok=True)
                if target.exists() and target.stat().st_size >= 4096:
                    return {
                        "id": f"3d_kh_{kh_item['id']}",
                        "name": kh_item["id"],
                        "kind": "3d-model",
                        "localFilePath": str(target),
                        "sizeBytes": target.stat().st_size,
                        "citation": f"3D Model: Khronos glTF · {kh_item['id']}",
                        "origin": {"provider": "khronos-gltf", "sourceUrl": kh_item["glb"]},
                    }
            elif source_name == "polyhaven" and ph_id and ph_info:
                gltf_path = self._download_polyhaven_gltf(ph_id)
                if gltf_path and gltf_path.exists():
                    return {
                        "id": f"3d_ph_{ph_id}",
                        "name": ph_info.get("name") or ph_id,
                        "kind": "3d-model",
                        "localFilePath": str(gltf_path),
                        "sizeBytes": gltf_path.stat().st_size,
                        "citation": f"3D Model: Poly Haven CC0 · {ph_info.get('name', ph_id)}",
                        "origin": {"provider": "polyhaven-cc0", "assetId": ph_id},
                    }

        # Clean procedural 3D spec (never forces an unrelated .glb!)
        proc_kind = (preset or "globe").strip().lower()
        return {
            "id": f"3d_proc_{key}",
            "name": f"3D {q}",
            "kind": "3d-model",
            "localFilePath": f"procedural:{proc_kind}",
            "sizeBytes": 0,
            "citation": "3D Render: Autonomous Studio Engine",
            "origin": {"provider": "procedural-trimesh", "preset": proc_kind},
        }
