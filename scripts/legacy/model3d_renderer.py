#!/usr/bin/env python3
"""
@file model3d_renderer.py
@description High-Craft 3D `.glb`/`.gltf`/Parametric Mesh Turntable Renderer.

Key upgrades (Engine v3.5):
- Preserves real PBR/UV texture colors via `trimesh.visual.to_color()`
- Watertight spatial vertex-clustering simplification (NEVER randomly drops
  triangles with `faces[::step]` — zero Swiss-cheese polygon holes!)
- 2x Supersampling Anti-Aliasing (SSAA) for razor-sharp silhouettes
- Backface culling on watertight meshes + Painter depth-sort + 3-point studio
  lighting (key, warm fill, Fresnel colored rim, specular) + soft floor shadow
- Supports declarative parametric `geometry` primitives in DirectorBrief JSON
  so any technical/abstract concept can be modeled cleanly without hardcoding.
"""

from __future__ import annotations

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from studio_common import resolve_portable_path


def _parse_rgba(val: Any, default: tuple[int, int, int, int] = (160, 195, 225, 255)) -> list[int]:
    if isinstance(val, (list, tuple)) and len(val) >= 3:
        return [int(val[0]), int(val[1]), int(val[2]), int(val[3]) if len(val) >= 4 else 255]
    if isinstance(val, str):
        s = val.strip().lstrip("#")
        if len(s) == 6:
            try:
                return [int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 255]
            except ValueError:
                pass
    return list(default)


def _build_declarative_geometry(primitives: list[dict[str, Any]]):
    """Build a multi-part 3D mesh purely from declarative JSON primitive specs."""
    import trimesh

    parts = []
    for spec in primitives[:24]:
        shape = str(spec.get("shape", spec.get("type", "box"))).lower().strip()
        pos = spec.get("pos") or [0.0, 0.0, 0.0]
        rot = spec.get("rot") or [0.0, 0.0, 0.0]
        scale = spec.get("scale") or [1.0, 1.0, 1.0]
        color = _parse_rgba(spec.get("color"))

        if shape == "cylinder":
            m = trimesh.creation.cylinder(
                radius=float(spec.get("radius", 0.5)),
                height=float(spec.get("height", 0.3)),
                sections=int(spec.get("sections", 40)),
            )
        elif shape == "sphere":
            m = trimesh.creation.icosphere(
                subdivisions=int(spec.get("subdivisions", 2)),
                radius=float(spec.get("radius", 0.5)),
            )
        elif shape == "cone":
            m = trimesh.creation.cone(
                radius=float(spec.get("radius", 0.45)),
                height=float(spec.get("height", 0.7)),
                sections=int(spec.get("sections", 36)),
            )
        elif shape in ("annulus", "ring", "torus"):
            m = trimesh.creation.annulus(
                r_min=float(spec.get("innerRadius", 0.55)),
                r_max=float(spec.get("outerRadius", 0.72)),
                height=float(spec.get("height", 0.12)),
                sections=int(spec.get("sections", 44)),
            )
        else:
            ext = spec.get("extents") or [0.6, 0.6, 0.6]
            m = trimesh.creation.box(extents=[float(ext[0]), float(ext[1]), float(ext[2])])

        if isinstance(scale, (list, tuple)) and len(scale) == 3:
            S = np.diag([float(scale[0]), float(scale[1]), float(scale[2]), 1.0])
            m.apply_transform(S)
        if isinstance(rot, (list, tuple)) and len(rot) == 3:
            for axis_idx, deg in enumerate(rot):
                if abs(float(deg)) > 1e-4:
                    axis = [1.0 if i == axis_idx else 0.0 for i in range(3)]
                    m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(float(deg)), axis))
        if isinstance(pos, (list, tuple)) and len(pos) == 3:
            m.apply_translation([float(pos[0]), float(pos[1]), float(pos[2])])

        m.visual.face_colors = color
        parts.append(m)

    if not parts:
        return _build_procedural_mesh("globe")
    return trimesh.util.concatenate(parts)


def _build_procedural_mesh(kind: str):
    """Clean, high-detail geometric fallback presets (general-purpose engineering primitives)."""
    import trimesh

    kind = (kind or "globe").lower().strip()
    if kind in ("wafer", "disc", "disc-assembly", "chip", "silicon", "litho"):
        parts = []
        base = trimesh.creation.cylinder(radius=1.02, height=0.055, sections=64)
        base.visual.face_colors = [48, 86, 138, 255]
        parts.append(base)
        bevel = trimesh.creation.annulus(r_min=0.92, r_max=1.03, height=0.075, sections=64)
        bevel.apply_translation([0, 0, 0.01])
        bevel.visual.face_colors = [122, 186, 232, 255]
        parts.append(bevel)
        # Precision grid of raised metallic dies across the disc
        for gx in (-0.42, -0.14, 0.14, 0.42):
            for gy in (-0.42, -0.14, 0.14, 0.42):
                if gx * gx + gy * gy > 0.54:
                    continue
                is_core = abs(gx) < 0.2 and abs(gy) < 0.2
                die = trimesh.creation.box(extents=[0.21, 0.21, 0.095 if is_core else 0.055])
                die.apply_translation([gx, gy, 0.06 if is_core else 0.04])
                die.visual.face_colors = [238, 184, 68, 255] if is_core else [96, 152, 206, 255]
                parts.append(die)
        ring = trimesh.creation.annulus(r_min=0.76, r_max=0.84, height=0.08, sections=64)
        ring.apply_translation([0, 0, 0.05])
        ring.visual.face_colors = [200, 228, 248, 255]
        parts.append(ring)
        return trimesh.util.concatenate(parts)

    if kind in ("optics", "optics-stack", "mirror", "laser"):
        parts = []
        for idx, (rad, z_pos, col) in enumerate([
            (0.86, -0.52, [96, 150, 208, 255]),
            (0.72, -0.14, [152, 208, 244, 255]),
            (0.58, 0.22, [196, 232, 252, 255]),
        ]):
            lens = trimesh.creation.cylinder(radius=rad, height=0.09, sections=56)
            lens.apply_translation([0, 0, z_pos])
            lens.visual.face_colors = col
            parts.append(lens)
            collar = trimesh.creation.annulus(r_min=rad * 0.94, r_max=rad * 1.04, height=0.13, sections=56)
            collar.apply_translation([0, 0, z_pos])
            collar.visual.face_colors = [56, 68, 90, 255]
            parts.append(collar)
        emitter = trimesh.creation.cone(radius=0.26, height=0.42, sections=40)
        emitter.apply_translation([0, 0, 0.34])
        emitter.visual.face_colors = [244, 184, 64, 255]
        parts.append(emitter)
        return trimesh.util.concatenate(parts)

    if kind in ("network", "nodes", "graph"):
        parts = []
        hub = trimesh.creation.icosphere(subdivisions=2, radius=0.34)
        hub.visual.face_colors = [245, 178, 58, 255]
        parts.append(hub)
        for i in range(6):
            ang = i * (math.pi / 3.0)
            nx, ny, nz = math.cos(ang) * 0.85, math.sin(ang) * 0.85, (0.22 if i % 2 == 0 else -0.22)
            node = trimesh.creation.icosphere(subdivisions=2, radius=0.18)
            node.apply_translation([nx, ny, nz])
            node.visual.face_colors = [72, 182, 238, 255]
            parts.append(node)
        ring = trimesh.creation.annulus(r_min=0.81, r_max=0.87, height=0.04, sections=56)
        ring.visual.face_colors = [148, 176, 206, 255]
        parts.append(ring)
        return trimesh.util.concatenate(parts)

    # Default: stylized icosphere globe + dual orbital rings
    sphere = trimesh.creation.icosphere(subdivisions=3, radius=0.72)
    sphere.visual.face_colors = [76, 152, 212, 255]
    ring1 = trimesh.creation.annulus(r_min=0.94, r_max=1.02, height=0.04, sections=60)
    ring1.apply_transform(trimesh.transformations.rotation_matrix(math.radians(24), [1, 0, 0]))
    ring1.visual.face_colors = [242, 190, 68, 255]
    ring2 = trimesh.creation.annulus(r_min=0.86, r_max=0.90, height=0.03, sections=60)
    ring2.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-38), [0, 1, 0]))
    ring2.visual.face_colors = [120, 212, 246, 255]
    return trimesh.util.concatenate([sphere, ring1, ring2])


def _extract_mesh_face_rgb(mesh) -> np.ndarray:
    """Extract per-face RGB colors from a trimesh object, baking UV textures when present."""
    n_faces = len(mesh.faces)
    default_rgb = np.full((n_faces, 3), [172, 194, 216], dtype=np.float32)
    if n_faces == 0:
        return default_rgb
    try:
        vis = mesh.visual
        # Convert textured PBR visuals into vertex/face colors so .glb models keep their real look!
        if hasattr(vis, "kind") and vis.kind == "texture" and hasattr(vis, "to_color"):
            try:
                vis = vis.to_color()
            except Exception:
                pass
        fc = getattr(vis, "face_colors", None)
        if fc is not None and len(fc) == n_faces:
            arr = np.asarray(fc, dtype=np.float32)[:, :3]
            if arr.std() > 1.0 or arr.mean() < 245.0:
                return arr
        vc = getattr(vis, "vertex_colors", None)
        if vc is not None and len(vc) == len(mesh.vertices):
            varr = np.asarray(vc, dtype=np.float32)[:, :3]
            farr = varr[mesh.faces].mean(axis=1)
            if farr.std() > 1.0 or farr.mean() < 245.0:
                return farr
    except Exception:
        pass
    return default_rgb


def _cluster_simplify_mesh(
    verts: np.ndarray,
    faces: np.ndarray,
    base_rgb: np.ndarray,
    max_faces: int = 5500,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Watertight spatial vertex-clustering simplification (NEVER punches holes like `faces[::step]`)."""
    if len(faces) <= max_faces:
        return verts, faces, base_rgb

    # Normalize bounding box to [0, 1]^3 for uniform spatial clustering
    vmin = verts.min(axis=0)
    span = np.maximum(verts.max(axis=0) - vmin, 1e-6)
    norm_v = (verts - vmin) / span

    # Estimate grid resolution from target triangle ratio; iterate up to 4 times if still dense
    grid_res = int(max(14, min(96, round((max_faces / 2.2) ** 0.5))))
    cur_v, cur_f, cur_c = verts, faces, base_rgb
    for _ in range(4):
        keys = np.floor(norm_v * grid_res).astype(np.int64)
        _, inv, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
        n_clusters = len(counts)
        # Compute centroid of each vertex cluster
        new_v = np.zeros((n_clusters, 3), dtype=np.float32)
        np.add.at(new_v, inv, cur_v)
        new_v /= counts[:, None].astype(np.float32)

        remapped_f = inv[cur_f].astype(np.int32)
        # Keep only non-degenerate triangles (all 3 vertices in distinct clusters)
        valid = (
            (remapped_f[:, 0] != remapped_f[:, 1])
            & (remapped_f[:, 1] != remapped_f[:, 2])
            & (remapped_f[:, 2] != remapped_f[:, 0])
        )
        new_f = remapped_f[valid]
        new_c = cur_c[valid]
        if len(new_f) < 60:
            break
        cur_v, cur_f, cur_c = new_v, new_f, new_c
        if len(cur_f) <= max_faces:
            break
        norm_v = (cur_v - cur_v.min(axis=0)) / np.maximum(cur_v.max(axis=0) - cur_v.min(axis=0), 1e-6)
        grid_res = max(10, int(grid_res * 0.72))

    return cur_v, cur_f, cur_c


@lru_cache(maxsize=24)
def load_normalized_mesh(
    model_ref: str,
    geometry_json: str = "",
    max_faces: int = 5500,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, bool]:
    """Load `.glb`/`.gltf`, `procedural:<kind>`, or declarative geometry JSON.
    Returns `(vertices, faces, normals, face_rgb, is_watertight)`."""
    import trimesh

    mesh = None
    part_rgbs: list[np.ndarray] = []

    if geometry_json:
        try:
            prims = json.loads(geometry_json)
            if isinstance(prims, list) and prims:
                mesh = _build_declarative_geometry(prims)
        except Exception:
            mesh = None

    if mesh is None:
        if model_ref.startswith("procedural:"):
            mesh = _build_procedural_mesh(model_ref.split(":", 1)[1])
        else:
            p = resolve_portable_path(model_ref)
            if p is None:
                mesh = _build_procedural_mesh("globe")
            else:
                loaded = trimesh.load(str(p), force="scene")
                if isinstance(loaded, trimesh.Scene):
                    parts = []
                    for node_name in loaded.graph.nodes_geometry:
                        mat, geom_name = loaded.graph[node_name]
                        g = loaded.geometry.get(geom_name)
                        if isinstance(g, trimesh.Trimesh) and len(g.faces) > 0:
                            gc = g.copy()
                            gc.apply_transform(mat)
                            part_rgbs.append(_extract_mesh_face_rgb(gc))
                            parts.append(gc)
                    mesh = trimesh.util.concatenate(parts) if parts else _build_procedural_mesh("globe")
                else:
                    mesh = loaded

    verts = np.asarray(mesh.vertices, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int32)
    if len(faces) == 0:
        mesh = _build_procedural_mesh("globe")
        verts = np.asarray(mesh.vertices, dtype=np.float32)
        faces = np.asarray(mesh.faces, dtype=np.int32)
        part_rgbs = []

    if part_rgbs and sum(len(a) for a in part_rgbs) == len(faces):
        base_rgb = np.concatenate(part_rgbs, axis=0)
    else:
        base_rgb = _extract_mesh_face_rgb(mesh)

    is_watertight = bool(getattr(mesh, "is_watertight", False))

    # Watertight vertex-clustering simplification (never creates Swiss-cheese holes)
    if len(faces) > max_faces:
        verts, faces, base_rgb = _cluster_simplify_mesh(verts, faces, base_rgb, max_faces=max_faces)

    # Center and normalize into unit sphere radius 1.0
    center = (verts.min(axis=0) + verts.max(axis=0)) * 0.5
    verts = verts - center
    radius = float(np.linalg.norm(verts, axis=1).max())
    if radius > 1e-6:
        verts = verts / radius

    # Compute unit face normals
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    lens = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = normals / np.maximum(lens, 1e-6)
    return verts, faces, normals, base_rgb, is_watertight


def render_3d_turntable_rgba(
    model_ref: str,
    width: int = 560,
    height: int = 480,
    yaw_deg: float = 25.0,
    pitch_deg: float = 18.0,
    accent_rgb: tuple[int, int, int] = (56, 189, 248),
    geometry: list[dict[str, Any]] | None = None,
    ssaa: int = 2,
) -> Image.Image:
    """Render a 3D mesh rotated to (yaw_deg, pitch_deg) with 3-point lighting & 2x SSAA."""
    geom_json = json.dumps(geometry, sort_keys=True) if geometry else ""
    verts, faces, normals, base_rgb, is_watertight = load_normalized_mesh(model_ref, geom_json)

    scale = max(1, min(2, int(ssaa)))
    rw, rh = width * scale, height * scale

    ry = math.radians(yaw_deg)
    rx = math.radians(pitch_deg)
    cy, sy = math.cos(ry), math.sin(ry)
    cx, sx = math.cos(rx), math.sin(rx)

    R_y = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float32)
    R_x = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float32)
    R = R_x @ R_y

    rv = verts @ R.T
    rn = normals @ R.T

    # Perspective projection (camera at z = +3.1 looking toward origin)
    cam_z = 3.1
    z_dist = np.maximum(0.4, cam_z - rv[:, 2])
    focal = min(rw, rh) * 1.18
    px = rw * 0.5 + (rv[:, 0] / z_dist) * focal
    py = rh * 0.47 - (rv[:, 1] / z_dist) * focal

    # Optional backface culling on verified watertight meshes (2x faster & cleaner depth sort)
    if is_watertight:
        tri_centers = rv[faces].mean(axis=1)
        to_cam = np.array([0.0, 0.0, cam_z], dtype=np.float32) - tri_centers
        front_mask = (rn * to_cam).sum(axis=1) > -0.05
        vis_indices = np.nonzero(front_mask)[0]
    else:
        vis_indices = np.arange(len(faces))

    tri_z = rv[faces[vis_indices], 2].mean(axis=1)
    order = vis_indices[np.argsort(tri_z)]

    # 3-Point Studio Lighting (Key + Warm Fill + Colored Rim + Specular)
    l_key = np.array([0.45, 0.65, 0.61], dtype=np.float32)
    l_fill = np.array([-0.60, 0.25, 0.75], dtype=np.float32)
    l_rim = np.array([0.0, 0.35, -0.94], dtype=np.float32)
    view_dir = np.array([0.0, 0.0, 1.0], dtype=np.float32)

    n_dot_key = np.clip(np.abs(rn @ l_key), 0.0, 1.0)
    n_dot_fill = np.clip(np.abs(rn @ l_fill), 0.0, 1.0)
    fresnel = np.power(1.0 - np.clip(np.abs(rn @ view_dir), 0.0, 1.0), 2.2)
    rim_boost = fresnel * np.clip(0.35 + 0.65 * np.abs(rn @ l_rim), 0.0, 1.0)

    half_vec = l_key + view_dir
    half_vec /= np.linalg.norm(half_vec)
    spec = np.power(np.clip(np.abs(rn @ half_vec), 0.0, 1.0), 20.0) * 68.0

    lit = (
        base_rgb * (0.28 + 0.66 * n_dot_key[:, None] + 0.22 * n_dot_fill[:, None])
        + np.array(accent_rgb, dtype=np.float32)[None, :] * (rim_boost[:, None] * 0.52)
        + spec[:, None]
    )
    lit = np.clip(lit, 0, 255).astype(np.uint8)

    img = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Soft studio floor shadow ellipse
    shadow = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.ellipse([rw * 0.24, rh * 0.78, rw * 0.76, rh * 0.90], fill=(8, 12, 22, 105))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14 * scale))
    img.alpha_composite(shadow)

    # Rasterize depth-sorted triangles
    for fi in order:
        f = faces[fi]
        poly = [
            (float(px[f[0]]), float(py[f[0]])),
            (float(px[f[1]]), float(py[f[1]])),
            (float(px[f[2]]), float(py[f[2]])),
        ]
        c = (int(lit[fi, 0]), int(lit[fi, 1]), int(lit[fi, 2]), 255)
        draw.polygon(poly, fill=c)

    if scale > 1:
        img = img.resize((width, height), Image.Resampling.LANCZOS)
    return img
