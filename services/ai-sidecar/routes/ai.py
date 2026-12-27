"""FastAPI routes for local/free AI capabilities: TTS, ASR, silence detect, B-Roll, script planning."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ai.asr import AsrUnavailableError, transcribe_asset
from ai.broll import import_broll_url, search_broll
from ai.capabilities import get_ai_capabilities
from ai.script_planner import build_script_to_timeline
from ai.silence import detect_silences
from ai.tts import synthesize_tts
from media.probe import probe_media
from routes.media import get_media_store

router = APIRouter(prefix="/api/ai", tags=["ai"])


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1)
    voice: str | None = None
    rate: str = "+0%"
    engine: str = "auto"


class TranscribeRequest(BaseModel):
    assetId: str = Field(..., min_length=1)
    language: str | None = None
    modelSize: str = "base"


class SilenceDetectRequest(BaseModel):
    assetId: str = Field(..., min_length=1)
    noiseDb: float = -32.0
    minSilenceSec: float = Field(default=0.45, gt=0.0)
    paddingSec: float = Field(default=0.08, ge=0.0)


class BrollSearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    mediaType: str = "all"
    limit: int = Field(default=8, ge=1, le=30)


class BrollImportRequest(BaseModel):
    url: str = Field(..., min_length=1)
    title: str = ""
    kind: str = "image"


class ScriptToTimelineRequest(BaseModel):
    script: str = Field(..., min_length=1)
    voice: str | None = None
    includeBroll: bool = True


class DirectorBriefRequest(BaseModel):
    brief: dict[str, Any]
    outputFilename: str | None = None
    framesPerScene: int = Field(default=1, ge=1, le=3)
    withAudio: bool = True


@router.get("/capabilities")
async def ai_capabilities() -> dict[str, Any]:
    """Report runtime availability of local and free AI features."""
    return await run_in_threadpool(get_ai_capabilities)


@router.post("/tts")
async def ai_tts(request: Request, body: TtsRequest) -> dict[str, Any]:
    """Synthesize speech audio and register it in MediaStore."""
    store = get_media_store(request)
    try:
        return await synthesize_tts(
            text=body.text,
            media_store=store,
            voice=body.voice,
            rate=body.rate,
            engine=body.engine,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/transcribe")
async def ai_transcribe(request: Request, body: TranscribeRequest) -> Any:
    """Transcribe a MediaStore asset via faster-whisper or return honest 501 if uninstalled."""
    store = get_media_store(request)
    asset_path = await run_in_threadpool(store.get_asset_path, body.assetId)
    if asset_path is None:
        raise HTTPException(status_code=404, detail=f"Media asset '{body.assetId}' not found")

    try:
        return await run_in_threadpool(
            transcribe_asset,
            asset_path,
            body.language,
            body.modelSize,
        )
    except AsrUnavailableError as exc:
        return JSONResponse(
            status_code=501,
            content={
                "error": "asr_unavailable",
                "detail": str(exc),
                "installHint": "uv pip install faster-whisper",
            },
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/silence-detect")
async def ai_silence_detect(request: Request, body: SilenceDetectRequest) -> dict[str, Any]:
    """Detect silent spans in a MediaStore asset via FFmpeg silencedetect."""
    store = get_media_store(request)
    asset = await run_in_threadpool(store.get_asset, body.assetId)
    asset_path = await run_in_threadpool(store.get_asset_path, body.assetId)
    if asset is None or asset_path is None:
        raise HTTPException(status_code=404, detail=f"Media asset '{body.assetId}' not found")

    duration = float(asset.get("duration") or 0.0)
    if duration <= 0.0:
        meta = await run_in_threadpool(probe_media, asset_path)
        duration = float(meta.get("duration") or 0.0)

    try:
        return await run_in_threadpool(
            detect_silences,
            asset_path,
            duration,
            body.noiseDb,
            body.minSilenceSec,
            body.paddingSec,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/broll-search")
async def ai_broll_search(body: BrollSearchRequest) -> dict[str, Any]:
    """Search real free B-Roll candidates from Wikimedia Commons (and Pexels if configured)."""
    try:
        results = await search_broll(
            query=body.query,
            media_type=body.mediaType,
            limit=body.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "query": body.query,
        "results": results,
    }


@router.post("/broll-import")
async def ai_broll_import(request: Request, body: BrollImportRequest) -> dict[str, Any]:
    """Download, validate, and import a remote B-Roll URL into MediaStore."""
    store = get_media_store(request)
    try:
        return await import_broll_url(
            url=body.url,
            title=body.title,
            kind=body.kind,
            media_store=store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/script-to-timeline")
async def ai_script_to_timeline(
    request: Request,
    body: ScriptToTimelineRequest,
) -> dict[str, Any]:
    """Generate TTS narration, optional Wikimedia B-Roll, captions, and TimelineCommands from a script."""
    store = get_media_store(request)
    try:
        return await build_script_to_timeline(
            script=body.script,
            media_store=store,
            voice=body.voice,
            include_broll=body.includeBroll,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _load_studio_render_engine():
    import sys
    from utils.binaries import REPO_ROOT

    for sub in ("scripts", "scripts/legacy"):
        p = str(REPO_ROOT / sub)
        if p not in sys.path:
            sys.path.insert(0, p)
    import studio_render_engine  # type: ignore[import-not-found]

    return studio_render_engine


@router.post("/director-brief/hunt-assets")
async def ai_hunt_director_brief_assets(body: DirectorBriefRequest) -> dict[str, Any]:
    """Resolve web photos (Wikipedia/Openverse/Wikimedia), free AI art (Pollinations/Perchance), and 3D models."""
    import json
    import uuid
    from utils.binaries import TMP_DIR, ensure_data_dirs

    ensure_data_dirs()
    engine = _load_studio_render_engine()
    brief_path = TMP_DIR / f"brief_hunt_{uuid.uuid4().hex[:8]}.json"
    brief_path.write_text(json.dumps(body.brief, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        res = await run_in_threadpool(engine.resolve_brief_assets, brief_path, False)
        res["brief"] = json.loads(brief_path.read_text(encoding="utf-8"))
        return res
    finally:
        brief_path.unlink(missing_ok=True)


@router.post("/director-brief/validate")
async def ai_validate_director_brief(body: DirectorBriefRequest) -> dict[str, Any]:
    """Validate a DirectorBrief JSON against the deterministic studio engine."""
    engine = _load_studio_render_engine()
    errors = engine.validate_brief(body.brief)
    if errors:
        return {"valid": False, "errors": errors}
    compiled = engine.compile_brief(body.brief)
    warnings = engine.audit_brief_quality(body.brief) if hasattr(engine, "audit_brief_quality") else []
    return {
        "valid": True,
        "errors": [],
        "warnings": warnings,
        "genre": compiled.genre,
        "scenes": len(compiled.scenes),
        "estimatedDurationSec": compiled.total_duration_sec,
    }


@router.post("/director-brief/probe")
async def ai_probe_director_brief(body: DirectorBriefRequest) -> dict[str, Any]:
    """Render probe keyframes + single-image contact sheet for low-token AI QA."""
    import json
    import uuid
    from utils.binaries import EXPORTS_DIR, TMP_DIR, ensure_data_dirs

    ensure_data_dirs()
    engine = _load_studio_render_engine()
    brief_path = TMP_DIR / f"brief_probe_{uuid.uuid4().hex[:8]}.json"
    out_dir = EXPORTS_DIR / f"probe_{uuid.uuid4().hex[:8]}"
    brief_path.write_text(json.dumps(body.brief, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        return await run_in_threadpool(
            engine.render_probe_frames, brief_path, out_dir, body.framesPerScene
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        brief_path.unlink(missing_ok=True)


@router.post("/director-brief/render")
async def ai_render_director_brief(request: Request, body: DirectorBriefRequest) -> dict[str, Any]:
    """Render a full DirectorBrief MP4 via the Studio Render Engine and register in MediaStore."""
    import json
    import uuid
    from utils.binaries import EXPORTS_DIR, TMP_DIR, ensure_data_dirs

    ensure_data_dirs()
    engine = _load_studio_render_engine()
    brief_path = TMP_DIR / f"brief_render_{uuid.uuid4().hex[:8]}.json"
    fname = body.outputFilename or f"studio_brief_{uuid.uuid4().hex[:8]}.mp4"
    if not fname.endswith(".mp4"):
        fname += ".mp4"
    out_mp4 = EXPORTS_DIR / fname
    brief_path.write_text(json.dumps(body.brief, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        result = await run_in_threadpool(
            lambda: engine.render_brief(brief_path, out_mp4, with_audio=body.withAudio)
        )
        store = get_media_store(request)
        try:
            asset = await run_in_threadpool(store.import_local_path, out_mp4, False, "ai-director", fname)
            result["mediaAsset"] = asset
        except Exception:
            pass
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        brief_path.unlink(missing_ok=True)
