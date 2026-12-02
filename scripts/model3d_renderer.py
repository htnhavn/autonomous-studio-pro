#!/usr/bin/env python3
"""
@file model3d_renderer.py
@description Real 3D `.glb`/`.gltf`/procedural Mesh Turntable Renderer for Autonomous Studio Pro.

Loads real 3D meshes via `trimesh` (from Poly Haven CC0, Khronos glTF-Sample-Assets,
or procedural trimesh geometry), simplifies to fast real-time polycount, and renders
with perspective camera projection, Painter depth-sorted flat/Phong 3-point studio
lighting (key + warm fill + cyan/gold rim), and soft ground shadow onto a crisp RGBA
image ready to composite into any video scene at 30fps!
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def _build_procedural_mesh(kind: str):
    import trimesh

    kind = (kind or "wafer").lower().strip()
    if kind in ("wafer", "chip", "silicon", "litho"):
        # Multi-part 3D silicon wafer disc + raised central processor die + optical ring
        disc = trimesh.creation.cylinder(radius=1.0, height=0.07, sections=48)
        disc.visual.face_colors = [72, 130, 198, 255]
        die = trimesh.creation.box(extents=[0.52, 0.52, 0.14])
        die.apply_translation([0, 0, 0.08])
        die.visual.face_colors = [228, 178, 72, 255]
        ring = trimesh.creation.annulus(r_min=0.72, r_max=0.84, height=0.11, sections=48)
        ring.apply_translation([0, 0, 0.05])
        ring.visual.face_colors = [180, 218, 245, 255]
        return trimesh.util.concatenate([disc, die, ring])
    if kind in ("optics", "mirror", "laser"):
        # Stacked precision optical mirror lenses + golden emitter cone
        m1 = trimesh.creation.cylinder(radius=0.82, height=0.14, sections=40)
        m1.apply_translation([0, 0, -0.45])
        m1.visual.face_colors = [140, 200, 238, 255]
        m2 = trimesh.creation.cylinder(radius=0.62, height=0.14, sections=40)
        m2.apply_translation([0, 0, 0.15])
        m2.visual.face_colors = [195, 228, 250, 255]
        cone = trimesh.creation.cone(radius=0.35, height=0.55, sections=32)
        cone.apply_translation([0, 0, 0.32])
        cone.visual.face_colors = [242, 186, 68, 255]
        return trimesh.util.concatenate([m1, m2, cone])
    # Default: stylized icosphere globe + orbital ring
    sphere = trimesh.creation.icosphere(subdivisions=2, radius=0.78)
    sphere.visual.face_colors = [88, 168, 224, 255]
    ring = trimesh.creation.annulus(r_min=0.98, r_max=1.08, height=0.04, sections=48)
    ring.apply_transform(trimesh.transformations.rotation_matrix(math.radians(24), [1, 0, 0]))
    ring.visual.face_colors = [240, 192, 74, 255]
    return trimesh.util.concatenate([sphere, ring])


@lru_cache(maxsize=24)
def load_normalized_mesh(model_ref: str, max_faces: int = 2400) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Load `.glb`/`.gltf` or `procedural:<kind>` and return (vertices, faces, normals, face_rgb)."""
    import trimesh

    if model_ref.startswith("procedural:"):
        mesh = _build_procedural_mesh(model_ref.split(":", 1)[1])
    else:
        p = Path(model_ref)
        if not p.exists():
            mesh = _build_procedural_mesh("globe")
        else:
            loaded = trimesh.load(str(p), force="scene")
            if isinstance(loaded, trimesh.Scene):
                geoms = [g for g in loaded.geometry.values() if isinstance(g, trimesh.Trimesh) and len(g.faces) > 0]
                if not geoms:
                    mesh = _build_procedural_mesh("globe")
                else:
                    # Apply scene graph transforms for each geometry node
                    parts = []
                    for node_name in loaded.graph.nodes_geometry:
                        mat, geom_name = loaded.graph[node_name]
                        g = loaded.geometry.get(geom_name)
                        if isinstance(g, trimesh.Trimesh) and len(g.faces) > 0:
                            gc = g.copy()
                            gc.apply_transform(mat)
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

    # Extract per-face base color if available, otherwise clean metallic studio slate-gold
    base_rgb = np.full((len(faces), 3), [175, 196, 218], dtype=np.float32)
    try:
        fc = getattr(mesh.visual, "face_colors", None)
        if fc is not None and len(fc) == len(faces):
            arr_fc = np.asarray(fc, dtype=np.float32)[:, :3]
            if arr_fc.std() > 1.0 or arr_fc.mean() < 245.0:
                base_rgb = arr_fc
    except Exception:
        pass

    # Uniform stride decimation if mesh is very dense so 30fps software render stays blazing fast
    if len(faces) > max_faces:
        step = max(1, len(faces) // max_faces)
        faces = faces[::step]
        base_rgb = base_rgb[::step]

    # Center and normalize into unit sphere radius 1.0
    center = (verts.min(axis=0) + verts.max(axis=0)) * 0.5
    verts = verts - center
    radius = float(np.linalg.norm(verts, axis=1).max())
    if radius > 1e-6:
        verts = verts / radius

    # Compute face normals
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    lens = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = normals / np.maximum(lens, 1e-6)
    return verts, faces, normals, base_rgb


def render_3d_turntable_rgba(
    model_ref: str,
    width: int = 560,
    height: int = 480,
    yaw_deg: float = 25.0,
    pitch_deg: float = 18.0,
    accent_rgb: tuple[int, int, int] = (56, 189, 248),
) -> Image.Image:
    """Render a real 3D mesh rotated to (yaw_deg, pitch_deg) with 3-point studio lighting."""
    verts, faces, normals, base_rgb = load_normalized_mesh(model_ref)

    ry = math.radians(yaw_deg)
    rx = math.radians(pitch_deg)
    cy, sy = math.cos(ry), math.sin(ry)
    cx, sx = math.cos(rx), math.sin(rx)

    R_y = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float32)
    R_x = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float32)
    R = R_x @ R_y

    rv = verts @ R.T
    rn = normals @ R.T

    # Perspective projection (camera at z = +3.2 looking toward origin)
    cam_z = 3.2
    z_dist = np.maximum(0.4, cam_z - rv[:, 2])
    focal = min(width, height) * 1.18
    px = width * 0.5 + (rv[:, 0] / z_dist) * focal
    py = height * 0.48 - (rv[:, 1] / z_dist) * focal

    # Face depth (back-to-front Painter sort)
    tri_z = rv[faces, 2].mean(axis=1)
    # Keep front-facing or double-sided shaded nicely
    order = np.argsort(tri_z)

    # 3-Point Studio Lighting (Key + Warm Fill + Colored Rim)
    l_key = np.array([0.45, 0.65, 0.61], dtype=np.float32)
    l_fill = np.array([-0.60, 0.25, 0.75], dtype=np.float32)
    l_rim = np.array([0.0, 0.35, -0.94], dtype=np.float32)
    view_dir = np.array([0.0, 0.0, 1.0], dtype=np.float32)

    n_dot_key = np.clip(np.abs(rn @ l_key), 0.0, 1.0)
    n_dot_fill = np.clip(np.abs(rn @ l_fill), 0.0, 1.0)
    fresnel = np.power(1.0 - np.clip(np.abs(rn @ view_dir), 0.0, 1.0), 2.2)
    rim_boost = fresnel * np.clip(0.35 + 0.65 * np.abs(rn @ l_rim), 0.0, 1.0)

    # Specular highlight
    half_vec = l_key + view_dir
    half_vec /= np.linalg.norm(half_vec)
    spec = np.power(np.clip(np.abs(rn @ half_vec), 0.0, 1.0), 18.0) * 65.0

    lit = (
        base_rgb * (0.26 + 0.68 * n_dot_key[:, None] + 0.22 * n_dot_fill[:, None])
        + np.array(accent_rgb, dtype=np.float32)[None, :] * (rim_boost[:, None] * 0.55)
        + spec[:, None]
    )
    lit = np.clip(lit, 0, 255).astype(np.uint8)

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Soft studio floor shadow ellipse
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.ellipse([width * 0.26, height * 0.78, width * 0.74, height * 0.90], fill=(10, 14, 24, 95))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    img.alpha_composite(shadow)

    # Rasterize sorted triangles
    for fi in order:
        f = faces[fi]
        poly = [(float(px[f[0]]), float(py[f[0]])), (float(px[f[1]]), float(py[f[1]])), (float(px[f[2]]), float(py[f[2]]))]
        c = (int(lit[fi, 0]), int(lit[fi, 1]), int(lit[fi, 2]), 255)
        draw.polygon(poly, fill=c)

    return img
