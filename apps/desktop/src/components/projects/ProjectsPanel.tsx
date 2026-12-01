import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  FilePlus2,
  FolderOpen,
  Loader2,
  RefreshCw,
  Save,
  Trash2,
} from 'lucide-react';
import { sidecarClient } from '../../api/sidecarClient';
import { useStudioStore } from '../../store/useStudioStore';
import type { ProjectSummary } from '../../types/studio';

function formatTimestamp(iso: string): string {
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString();
  } catch {
    return iso;
  }
}

export const ProjectsPanel: React.FC = () => {
  const document = useStudioStore((s) => s.document);
  const sidecarOnline = useStudioStore((s) => s.sidecarOnline);
  const saveStatus = useStudioStore((s) => s.saveStatus);

  const executeCommand = useStudioStore((s) => s.executeCommand);
  const saveProjectNow = useStudioStore((s) => s.saveProjectNow);
  const resetProject = useStudioStore((s) => s.resetProject);
  const loadDocument = useStudioStore((s) => s.loadDocument);

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchProjects = useCallback(async () => {
    if (!sidecarOnline) return;
    setIsLoading(true);
    try {
      const list = await sidecarClient.listProjects();
      setProjects(list);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to list projects');
    } finally {
      setIsLoading(false);
    }
  }, [sidecarOnline]);

  useEffect(() => {
    if (sidecarOnline) {
      void fetchProjects();
    }
  }, [sidecarOnline, fetchProjects]);

  const handleSave = async () => {
    if (!sidecarOnline) {
      setErrorMsg('Sidecar is offline (:8765).');
      return;
    }
    setErrorMsg(null);
    try {
      await saveProjectNow();
      await fetchProjects();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to save project');
    }
  };

  const handleOpen = async (id: string) => {
    if (!sidecarOnline) return;
    setOpeningId(id);
    setErrorMsg(null);
    try {
      const rec = await sidecarClient.getProject(id);
      loadDocument(rec.snapshot);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to open project');
    } finally {
      setOpeningId(null);
    }
  };

  const handleDelete = async (proj: ProjectSummary) => {
    if (!sidecarOnline) return;
    setDeletingId(proj.id);
    setErrorMsg(null);
    try {
      await sidecarClient.deleteProject(proj.id);
      setProjects((prev) => prev.filter((p) => p.id !== proj.id));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : `Failed to delete ${proj.name}`);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="flex h-full flex-col bg-[#141721] text-zinc-200">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[#272c3d] bg-[#1a1e2b] px-3 py-2">
        <div className="flex items-center gap-2">
          <FolderOpen className="h-4 w-4 text-[#00e5cc]" />
          <span className="text-xs font-semibold tracking-wide text-zinc-100">PROJECTS</span>
        </div>
        <button
          type="button"
          onClick={() => void fetchProjects()}
          disabled={!sidecarOnline || isLoading}
          className="flex items-center gap-1 rounded border border-[#272c3d] bg-[#141721] px-2 py-1 text-[11px] text-zinc-300 transition hover:border-[#3b82f6] hover:text-white disabled:cursor-not-allowed disabled:opacity-40"
        >
          <RefreshCw className={`h-3 w-3 ${isLoading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Current Project Controls */}
      <div className="border-b border-[#272c3d] bg-[#0d0f14]/60 p-3 space-y-2">
        <div className="flex items-center justify-between text-[11px] text-zinc-400">
          <span>Active Project</span>
          <span className="font-mono text-[10px]">
            {saveStatus === 'saving'
              ? 'Saving...'
              : saveStatus === 'saved'
                ? 'Saved'
                : saveStatus === 'error'
                  ? 'Save Error'
                  : document.projectId
                    ? `ID: ${document.projectId.slice(0, 8)}`
                    : 'Unsaved Draft'}
          </span>
        </div>
        <input
          type="text"
          value={document.projectName}
          onChange={(e) =>
            executeCommand(
              { type: 'SET_CANVAS', canvas: {}, projectName: e.target.value },
              { label: 'Rename project' }
            )
          }
          placeholder="Project Name"
          className="w-full rounded border border-[#272c3d] bg-[#141721] px-2.5 py-1.5 text-xs font-medium text-zinc-100 focus:border-[#3b82f6] focus:outline-none"
        />
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={!sidecarOnline || saveStatus === 'saving'}
            className="inline-flex items-center justify-center gap-1.5 rounded bg-[#3b82f6] px-2.5 py-1.5 text-xs font-medium text-white transition hover:bg-[#2563eb] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {saveStatus === 'saving' ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Save className="h-3.5 w-3.5" />
            )}
            <span>Save Project</span>
          </button>
          <button
            type="button"
            onClick={() => resetProject('Untitled Project')}
            className="inline-flex items-center justify-center gap-1.5 rounded border border-[#272c3d] bg-[#1a1e2b] px-2.5 py-1.5 text-xs font-medium text-zinc-200 transition hover:border-[#3b82f6] hover:text-white"
          >
            <FilePlus2 className="h-3.5 w-3.5" />
            <span>New Blank</span>
          </button>
        </div>
      </div>

      {!sidecarOnline && (
        <div className="mx-3 mt-2 flex items-start gap-2 rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-2 text-[11px] text-amber-300">
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>Sidecar offline. Connect (:8765) to load or persist saved projects.</span>
        </div>
      )}

      {errorMsg && (
        <div className="mx-3 mt-2 flex items-start justify-between gap-2 rounded border border-rose-500/40 bg-rose-500/10 px-2.5 py-2 text-[11px] text-rose-300">
          <span className="break-words">{errorMsg}</span>
          <button
            type="button"
            onClick={() => setErrorMsg(null)}
            className="text-[10px] underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Saved Projects List */}
      <div className="capcut-scroll flex-1 space-y-2 p-3">
        {projects.length === 0 ? (
          <div className="rounded-lg border border-[#272c3d] bg-[#0d0f14]/50 p-4 text-center text-xs text-zinc-500">
            {sidecarOnline
              ? 'No saved projects on sidecar yet.'
              : 'Saved projects will appear when sidecar is online.'}
          </div>
        ) : (
          projects.map((proj) => {
            const isCurrent = document.projectId === proj.id;
            const isOpening = openingId === proj.id;
            const isDeleting = deletingId === proj.id;

            return (
              <div
                key={proj.id}
                className={`rounded-lg border p-2.5 transition ${
                  isCurrent
                    ? 'border-[#00e5cc]/60 bg-[#00e5cc]/5'
                    : 'border-[#272c3d] bg-[#0d0f14]/80 hover:border-[#3b82f6]/50'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-xs font-semibold text-zinc-100">
                        {proj.name}
                      </span>
                      {isCurrent && (
                        <span className="rounded bg-[#00e5cc]/20 px-1.5 py-0.5 text-[9px] font-medium text-[#00e5cc]">
                          ACTIVE
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 text-[10px] text-zinc-400">
                      Updated: {formatTimestamp(proj.updatedAt)}
                    </div>
                    {(proj.width || proj.duration !== undefined) && (
                      <div className="mt-0.5 flex items-center gap-2 font-mono text-[10px] text-zinc-500">
                        {proj.width && proj.height && (
                          <span>
                            {proj.width}×{proj.height}@{proj.fps ?? 30}
                          </span>
                        )}
                        {proj.duration !== undefined && (
                          <span>{proj.duration.toFixed(1)}s</span>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                <div className="mt-2 flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleOpen(proj.id)}
                    disabled={!sidecarOnline || isOpening}
                    className="inline-flex items-center gap-1 rounded bg-[#3b82f6] px-2.5 py-1 text-[11px] font-medium text-white transition hover:bg-[#2563eb] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {isOpening ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <FolderOpen className="h-3 w-3" />
                    )}
                    <span>Open</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDelete(proj)}
                    disabled={!sidecarOnline || isDeleting}
                    className="ml-auto inline-flex items-center gap-1 rounded border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-[11px] text-rose-300 transition hover:bg-rose-500/20 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {isDeleting ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <Trash2 className="h-3 w-3" />
                    )}
                    <span>Delete</span>
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
