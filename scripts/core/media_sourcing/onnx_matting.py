"""Local ONNX Neural Background Removal (IS-Net General Use) — 0 API cost, zero white/cream leftovers.

Replaces naive RGB white-threshold flood-fill with true semantic foreground segmentation using
`onnxruntime` + `cache/models/isnet-general-use.onnx` (1024x1024 input resolution).
Handles warm cream washes, floor shadows, interior holes (between legs, under arms, inside archways)
cleanly on illustrated storybook gouache characters, props, and photographs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
ISNET_MODEL_PATH = ROOT / "cache" / "models" / "isnet-general-use.onnx"
U2NETP_MODEL_PATH = ROOT / "cache" / "models" / "u2netp.onnx"

_SESSION_CACHE: dict[str, Any] = {}


def _get_session(model_path: Path) -> Any:
    key = str(model_path)
    if key in _SESSION_CACHE:
        return _SESSION_CACHE[key]
    import onnxruntime as ort

    sess = ort.InferenceSession(key, providers=["CPUExecutionProvider"])
    _SESSION_CACHE[key] = sess
    return sess


def predict_foreground_alpha(im: Image.Image) -> np.ndarray | None:
    """Return float32 foreground alpha mask [0..1] shaped (H, W) using local ONNX model, or None if unavailable."""
    model_path = ISNET_MODEL_PATH if ISNET_MODEL_PATH.exists() else (U2NETP_MODEL_PATH if U2NETP_MODEL_PATH.exists() else None)
    if model_path is None:
        return None
    try:
        sess = _get_session(model_path)
    except Exception:
        return None

    orig_w, orig_h = im.size
    inp = sess.get_inputs()[0]
    inp_shape = inp.shape
    target_h = int(inp_shape[2]) if len(inp_shape) >= 4 and isinstance(inp_shape[2], int) else (1024 if "isnet" in model_path.name else 320)
    target_w = int(inp_shape[3]) if len(inp_shape) >= 4 and isinstance(inp_shape[3], int) else target_h

    rgb = im.convert("RGB").resize((target_w, target_h), Image.Resampling.BILINEAR)
    arr = np.asarray(rgb, dtype=np.float32) / 255.0

    if "isnet" in model_path.name:
        # IS-Net normalization: (x - 0.5) / 1.0 -> [-0.5, 0.5]
        arr = (arr - 0.5) / 1.0
    else:
        # U2-Net ImageNet normalization
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        arr = (arr - mean) / std

    tensor = np.transpose(arr, (2, 0, 1))[None, :, :, :].astype(np.float32)
    outputs = sess.run(None, {inp.name: tensor})
    pred = np.asarray(outputs[0], dtype=np.float32)
    while pred.ndim > 2:
        pred = pred[0]

    # Normalize to [0, 1]
    p_min, p_max = float(pred.min()), float(pred.max())
    if p_max - p_min > 1e-6:
        pred = (pred - p_min) / (p_max - p_min)
    else:
        pred = np.zeros_like(pred)

    mask_im = Image.fromarray(np.clip(pred * 255.0, 0, 255).astype(np.uint8), mode="L")
    mask_im = mask_im.resize((orig_w, orig_h), Image.Resampling.BICUBIC)
    alpha = np.asarray(mask_im, dtype=np.float32) / 255.0
    # Crisp clean silhouette without harsh aliasing
    alpha = np.clip((alpha - 0.22) / 0.62, 0.0, 1.0)
    return alpha


def neural_cutout(
    src_path: str | Path,
    dst_path: str | Path,
    *,
    max_height: int = 1024,
    pad: int = 10,
    erode_fringe: bool = True,
) -> Path | None:
    """Extract crisp transparent RGBA cutout using local ONNX IS-Net with fringe decontamination."""
    im = Image.open(src_path).convert("RGBA")
    if im.height > max_height:
        ratio = max_height / float(im.height)
        im = im.resize((int(im.width * ratio), max_height), Image.Resampling.LANCZOS)

    alpha = predict_foreground_alpha(im)
    if alpha is None:
        return None

    arr = np.asarray(im, dtype=np.float32)
    mask_u8 = Image.fromarray(np.clip(alpha * 255.0, 0, 255).astype(np.uint8), mode="L")
    if erode_fringe:
        # Remove subtle 1px bright paper fringe and pull interior edge colors outward
        mask_u8 = mask_u8.filter(ImageFilter.MinFilter(size=3)).filter(ImageFilter.GaussianBlur(radius=0.6))
        alpha = np.clip((np.asarray(mask_u8, dtype=np.float32) / 255.0 - 0.18) * 1.45, 0.0, 1.0)

    eroded_rgb = np.asarray(im.convert("RGB").filter(ImageFilter.MinFilter(size=3)), dtype=np.float32)
    inner_w = np.clip((alpha - 0.60) / 0.40, 0.0, 1.0)
    out_rgb = arr[:, :, :3] * inner_w[:, :, None] + eroded_rgb * (1.0 - inner_w[:, :, None])
    out_rgba = np.dstack([
        np.clip(out_rgb, 0, 255).astype(np.uint8),
        np.clip(alpha * 255.0, 0, 255).astype(np.uint8),
    ])
    out_im = Image.fromarray(out_rgba, mode="RGBA")
    bbox = out_im.getbbox()
    if bbox:
        w, h = out_im.size
        out_im = out_im.crop((
            max(0, bbox[0] - pad),
            max(0, bbox[1] - pad),
            min(w, bbox[2] + pad),
            min(h, bbox[3] + pad),
        ))

    dst = Path(dst_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(dst, format="PNG")
    return dst
