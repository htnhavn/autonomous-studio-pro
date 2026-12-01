"""Project CRUD routes with atomic JSON persistence and blob: URL rejection."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from storage.project_store import ProjectStore

router = APIRouter(prefix="/api/projects", tags=["projects"])

_default_project_store: ProjectStore | None = None


def get_project_store(request: Request) -> ProjectStore:
    """Resolve ProjectStore from app.state for test isolation, else lazy singleton."""
    global _default_project_store
    store = getattr(request.app.state, "project_store", None)
    if store is not None:
        return store
    if _default_project_store is None:
        _default_project_store = ProjectStore()
    return _default_project_store


class CreateProjectRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    snapshot: dict[str, Any]


class UpdateProjectRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    snapshot: dict[str, Any]


@router.get("")
async def list_projects(request: Request) -> dict[str, Any]:
    store = get_project_store(request)
    projects = await run_in_threadpool(store.list_projects)
    return {"projects": projects}


@router.post("")
async def create_project(
    request: Request, body: CreateProjectRequest
) -> dict[str, Any]:
    store = get_project_store(request)
    try:
        return await run_in_threadpool(store.create_project, body.name, body.snapshot)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{project_id}")
async def get_project(request: Request, project_id: str) -> dict[str, Any]:
    store = get_project_store(request)
    project = await run_in_threadpool(store.get_project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return project


@router.put("/{project_id}")
async def update_project(
    request: Request, project_id: str, body: UpdateProjectRequest
) -> dict[str, Any]:
    store = get_project_store(request)
    try:
        updated = await run_in_threadpool(
            store.update_project, project_id, body.name, body.snapshot
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return updated


@router.delete("/{project_id}")
async def delete_project(request: Request, project_id: str) -> dict[str, Any]:
    store = get_project_store(request)
    deleted = await run_in_threadpool(store.delete_project, project_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return {"deleted": True, "id": project_id}
