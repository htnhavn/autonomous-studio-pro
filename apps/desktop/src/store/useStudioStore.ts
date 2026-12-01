/**
 * @file useStudioStore.ts
 * @description Unified Single-Gateway Zustand Store for Autonomous Studio Pro.
 * All UI edits, pointer drags, AI tools, and WebSocket commands flow through ONE
 * executeCommand() pipeline with pointer transactions (zero mousemove undo spam).
 */

import { create } from 'zustand';
import { sidecarClient } from '../api/sidecarClient';
import {
  createEmptyDocument,
  type AiCapabilities,
  type MediaAsset,
  type StudioDocument,
  type TimelineCommand,
} from '../types/studio';
import { applyCommandToDocument, computeDocumentDuration } from './trimMath';

const LOCAL_STORAGE_KEY = 'autonomous_studio_doc_v2';
const MAX_HISTORY = 100;

export interface HistoryEntry {
  readonly label: string;
  readonly before: StudioDocument;
  readonly after: StudioDocument;
}

export interface ActiveTransaction {
  readonly label: string;
  readonly beforeDoc: StudioDocument;
}

export interface StudioStoreState {
  document: StudioDocument;
  undoStack: HistoryEntry[];
  redoStack: HistoryEntry[];
  activeTx: ActiveTransaction | null;

  playheadSec: number;
  isPlaying: boolean;
  selectedClipIds: string[];
  selectedTrackId: string | null;
  zoomPxPerSec: number;

  sidecarOnline: boolean;
  saveStatus: 'idle' | 'saving' | 'saved' | 'error';
  capabilities: AiCapabilities | null;
  mediaLibrary: MediaAsset[];
  waveforms: Record<string, number[]>;
}

export interface ExecuteOptions {
  recordHistory?: boolean;
  label?: string;
}

export interface StudioStoreActions {
  executeCommand: (cmd: TimelineCommand, opts?: ExecuteOptions) => void;
  beginTransaction: (label: string) => void;
  commitTransaction: (label?: string) => void;
  cancelTransaction: () => void;
  undo: () => boolean;
  redo: () => boolean;

  setPlayheadSec: (sec: number) => void;
  setIsPlaying: (playing: boolean) => void;
  togglePlay: () => void;
  selectClip: (clipId: string | null, multi?: boolean) => void;
  selectTrack: (trackId: string | null) => void;
  setZoomPxPerSec: (px: number) => void;

  setSidecarStatus: (online: boolean, capabilities?: AiCapabilities | null) => void;
  setMediaLibrary: (assets: MediaAsset[]) => void;
  upsertMediaAsset: (asset: MediaAsset) => void;
  setWaveform: (assetId: string, peaks: number[]) => void;

  loadDocument: (doc: StudioDocument) => void;
  resetProject: (name?: string) => void;
  saveProjectNow: () => Promise<void>;
}

export type StudioStore = StudioStoreState & StudioStoreActions;

function stripBlobUrls(doc: StudioDocument): StudioDocument {
  const cleanAssets: Record<string, MediaAsset> = {};
  for (const [id, asset] of Object.entries(doc.assets || {})) {
    if (
      typeof asset.fileUrl === 'string' &&
      asset.fileUrl.startsWith('blob:')
    ) {
      continue;
    }
    cleanAssets[id] = asset;
  }
  return { ...doc, assets: cleanAssets };
}

function loadInitialDocument(): StudioDocument {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      const raw = window.localStorage.getItem(LOCAL_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as StudioDocument;
        if (parsed && parsed.schemaVersion === 2 && Array.isArray(parsed.tracks)) {
          return stripBlobUrls(parsed);
        }
      }
    }
  } catch {
    // ignore corrupt localStorage
  }
  return createEmptyDocument('Untitled Project');
}

function persistLocalDocument(doc: StudioDocument): void {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.setItem(LOCAL_STORAGE_KEY, JSON.stringify(stripBlobUrls(doc)));
    }
  } catch {
    // ignore storage quota errors
  }
}

let autoSaveTimer: ReturnType<typeof setTimeout> | null = null;

function scheduleBackendSave(getState: () => StudioStore, setState: (partial: Partial<StudioStore>) => void): void {
  if (typeof window === 'undefined') return;
  if (autoSaveTimer) clearTimeout(autoSaveTimer);
  autoSaveTimer = setTimeout(() => {
    void getState().saveProjectNow().catch(() => {
      setState({ saveStatus: 'error' });
    });
  }, 900);
}

export const useStudioStore = create<StudioStore>((set, get) => ({
  document: loadInitialDocument(),
  undoStack: [],
  redoStack: [],
  activeTx: null,

  playheadSec: 0,
  isPlaying: false,
  selectedClipIds: [],
  selectedTrackId: 'track-video-main',
  zoomPxPerSec: 60,

  sidecarOnline: false,
  saveStatus: 'idle',
  capabilities: null,
  mediaLibrary: [],
  waveforms: {},

  executeCommand: (cmd, opts) => {
    const state = get();
    const recordHistory = opts?.recordHistory !== false && state.activeTx === null;
    const label = opts?.label || cmd.type;
    const before = state.document;
    const after = applyCommandToDocument(before, cmd);

    if (after === before) return;

    persistLocalDocument(after);

    if (recordHistory) {
      const nextUndo = [...state.undoStack, { label, before, after }].slice(-MAX_HISTORY);
      set({
        document: after,
        undoStack: nextUndo,
        redoStack: [],
      });
      if (state.sidecarOnline && after.projectId) {
        scheduleBackendSave(get, set);
      }
    } else {
      set({ document: after });
    }
  },

  beginTransaction: (label) => {
    const state = get();
    if (state.activeTx) return;
    set({
      activeTx: {
        label,
        beforeDoc: state.document,
      },
    });
  },

  commitTransaction: (labelOverride) => {
    const state = get();
    const tx = state.activeTx;
    if (!tx) return;

    const after = state.document;
    if (after === tx.beforeDoc) {
      set({ activeTx: null });
      return;
    }

    const entry: HistoryEntry = {
      label: labelOverride || tx.label,
      before: tx.beforeDoc,
      after,
    };
    persistLocalDocument(after);
    set({
      activeTx: null,
      undoStack: [...state.undoStack, entry].slice(-MAX_HISTORY),
      redoStack: [],
    });

    if (state.sidecarOnline && after.projectId) {
      scheduleBackendSave(get, set);
    }
  },

  cancelTransaction: () => {
    const state = get();
    if (!state.activeTx) return;
    const restored = state.activeTx.beforeDoc;
    persistLocalDocument(restored);
    set({
      document: restored,
      activeTx: null,
    });
  },

  undo: () => {
    const state = get();
    if (state.undoStack.length === 0) return false;
    const entry = state.undoStack[state.undoStack.length - 1];
    persistLocalDocument(entry.before);
    set({
      document: entry.before,
      undoStack: state.undoStack.slice(0, -1),
      redoStack: [...state.redoStack, entry],
      activeTx: null,
    });
    if (state.sidecarOnline && entry.before.projectId) {
      scheduleBackendSave(get, set);
    }
    return true;
  },

  redo: () => {
    const state = get();
    if (state.redoStack.length === 0) return false;
    const entry = state.redoStack[state.redoStack.length - 1];
    persistLocalDocument(entry.after);
    set({
      document: entry.after,
      undoStack: [...state.undoStack, entry].slice(-MAX_HISTORY),
      redoStack: state.redoStack.slice(0, -1),
      activeTx: null,
    });
    if (state.sidecarOnline && entry.after.projectId) {
      scheduleBackendSave(get, set);
    }
    return true;
  },

  setPlayheadSec: (sec) => {
    const docDur = Math.max(10, computeDocumentDuration(get().document) + 2);
    const clamped = Math.max(0, Math.min(docDur, sec));
    set({ playheadSec: clamped });
  },

  setIsPlaying: (playing) => set({ isPlaying: playing }),

  togglePlay: () => set((s) => ({ isPlaying: !s.isPlaying })),

  selectClip: (clipId, multi = false) => {
    if (!clipId) {
      set({ selectedClipIds: [] });
      return;
    }
    set((s) => {
      if (!multi) return { selectedClipIds: [clipId] };
      const exists = s.selectedClipIds.includes(clipId);
      return {
        selectedClipIds: exists
          ? s.selectedClipIds.filter((id) => id !== clipId)
          : [...s.selectedClipIds, clipId],
      };
    });
  },

  selectTrack: (trackId) => set({ selectedTrackId: trackId }),

  setZoomPxPerSec: (px) => set({ zoomPxPerSec: Math.max(15, Math.min(240, px)) }),

  setSidecarStatus: (online, capabilities) =>
    set((s) => ({
      sidecarOnline: online,
      capabilities: capabilities !== undefined ? capabilities : s.capabilities,
    })),

  setMediaLibrary: (assets) => {
    set((s) => {
      const nextAssets = { ...s.document.assets };
      for (const a of assets) {
        nextAssets[a.id] = a;
      }
      return {
        mediaLibrary: assets,
        document: { ...s.document, assets: nextAssets },
      };
    });
  },

  upsertMediaAsset: (asset) => {
    set((s) => ({
      mediaLibrary: [asset, ...s.mediaLibrary.filter((a) => a.id !== asset.id)],
      document: {
        ...s.document,
        assets: { ...s.document.assets, [asset.id]: asset },
      },
    }));
  },

  setWaveform: (assetId, peaks) =>
    set((s) => ({
      waveforms: { ...s.waveforms, [assetId]: peaks },
    })),

  loadDocument: (doc) => {
    const clean = stripBlobUrls(doc);
    persistLocalDocument(clean);
    set({
      document: clean,
      undoStack: [],
      redoStack: [],
      activeTx: null,
      playheadSec: 0,
      isPlaying: false,
      selectedClipIds: [],
    });
  },

  resetProject: (name = 'Untitled Project') => {
    const fresh = createEmptyDocument(name);
    persistLocalDocument(fresh);
    set({
      document: fresh,
      undoStack: [],
      redoStack: [],
      activeTx: null,
      playheadSec: 0,
      isPlaying: false,
      selectedClipIds: [],
    });
  },

  saveProjectNow: async () => {
    const state = get();
    if (!state.sidecarOnline) return;
    const cleanDoc = stripBlobUrls(state.document);
    set({ saveStatus: 'saving' });
    try {
      if (cleanDoc.projectId) {
        await sidecarClient.updateProject(cleanDoc.projectId, cleanDoc, cleanDoc.projectName);
        set({ saveStatus: 'saved' });
      } else {
        const created = await sidecarClient.createProject(cleanDoc.projectName, cleanDoc);
        const withId: StudioDocument = { ...cleanDoc, projectId: created.id };
        persistLocalDocument(withId);
        set({ document: withId, saveStatus: 'saved' });
      }
    } catch (err) {
      set({ saveStatus: 'error' });
      throw err;
    }
  },
}));
