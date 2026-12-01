/**
 * @file StudioWorkspace.tsx
 * @description 3-Pane NLE Studio Workspace with ResizableSplitter, honest panel tabs,
 * Sidecar health & save indicators, global keyboard shortcuts, and Export Modal trigger.
 */

import React, { useCallback, useEffect, useState } from 'react';
import {
  Captions,
  CheckCircle2,
  Download,
  Film,
  FolderKanban,
  Loader2,
  Palette,
  Redo2,
  Sliders,
  Sparkles,
  Undo2,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { MIN_CLIP_DURATION } from '../../store/trimMath';
import { useStudioStore } from '../../store/useStudioStore';
import { AiAssistantPanel } from '../ai/AiAssistantPanel';
import { ColorGradingPanel } from '../color-node/ColorGradingPanel';
import { ExportPublishModal } from '../export/ExportPublishModal';
import { ClipInspector } from '../inspector/ClipInspector';
import { MediaPoolPanel } from '../media-pool/MediaPoolPanel';
import { ProgramMonitor } from '../monitor/ProgramMonitor';
import { ProjectsPanel } from '../projects/ProjectsPanel';
import { CaptionsPanel } from '../timeline/CaptionsPanel';
import { MultiTrackTimeline } from '../timeline/MultiTrackTimeline';
import { ResizableSplitter } from './ResizableSplitter';

type LeftTab = 'media' | 'ai' | 'captions' | 'projects';
type RightTab = 'inspector' | 'color';

const DEFAULT_LEFT_WIDTH = 310;
const DEFAULT_RIGHT_WIDTH = 300;
const DEFAULT_TIMELINE_HEIGHT = 290;

function isEditableElement(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName.toLowerCase();
  return tag === 'input' || tag === 'textarea' || tag === 'select' || target.isContentEditable;
}

export const StudioWorkspace: React.FC = () => {
  const document = useStudioStore((s) => s.document);
  const sidecarOnline = useStudioStore((s) => s.sidecarOnline);
  const saveStatus = useStudioStore((s) => s.saveStatus);
  const undoStack = useStudioStore((s) => s.undoStack);
  const redoStack = useStudioStore((s) => s.redoStack);

  const executeCommand = useStudioStore((s) => s.executeCommand);
  const beginTransaction = useStudioStore((s) => s.beginTransaction);
  const commitTransaction = useStudioStore((s) => s.commitTransaction);
  const undo = useStudioStore((s) => s.undo);
  const redo = useStudioStore((s) => s.redo);
  const saveProjectNow = useStudioStore((s) => s.saveProjectNow);

  const [leftTab, setLeftTab] = useState<LeftTab>('media');
  const [rightTab, setRightTab] = useState<RightTab>('inspector');
  const [exportOpen, setExportOpen] = useState(false);

  const [leftWidth, setLeftWidth] = useState(DEFAULT_LEFT_WIDTH);
  const [rightWidth, setRightWidth] = useState(DEFAULT_RIGHT_WIDTH);
  const [timelineHeight, setTimelineHeight] = useState(DEFAULT_TIMELINE_HEIGHT);

  const handleResizeLeft = useCallback((delta: number) => {
    setLeftWidth((w) => Math.max(230, Math.min(520, w + delta)));
  }, []);

  const handleResizeRight = useCallback((delta: number) => {
    setRightWidth((w) => Math.max(240, Math.min(480, w - delta)));
  }, []);

  const handleResizeTimeline = useCallback((delta: number) => {
    setTimelineHeight((h) => Math.max(180, Math.min(520, h - delta)));
  }, []);

  // Global keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (isEditableElement(e.target)) return;

      const metaOrCtrl = e.metaKey || e.ctrlKey;

      if (metaOrCtrl && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) {
          redo();
        } else {
          undo();
        }
        return;
      }

      if (metaOrCtrl && e.key.toLowerCase() === 'y') {
        e.preventDefault();
        redo();
        return;
      }

      if (e.code === 'Space' && !metaOrCtrl) {
        e.preventDefault();
        useStudioStore.getState().togglePlay();
        return;
      }

      if (!metaOrCtrl && !e.altKey && (e.key.toLowerCase() === 's' || e.key.toLowerCase() === 'c')) {
        const state = useStudioStore.getState();
        const primaryId = state.selectedClipIds[0];
        if (!primaryId) return;
        const clip = state.document.clips.find((c) => c.id === primaryId);
        if (!clip) return;
        if (
          state.playheadSec > clip.startTime + MIN_CLIP_DURATION &&
          state.playheadSec < clip.startTime + clip.duration - MIN_CLIP_DURATION
        ) {
          e.preventDefault();
          state.executeCommand(
            { type: 'SPLIT_CLIP', clipId: clip.id, splitTime: state.playheadSec },
            { label: 'Split clip' }
          );
        }
        return;
      }

      if (e.key === 'Delete' || e.key === 'Backspace') {
        const state = useStudioStore.getState();
        if (state.selectedClipIds.length === 0) return;
        e.preventDefault();
        if (state.selectedClipIds.length === 1) {
          state.executeCommand(
            { type: 'DELETE_CLIP', clipId: state.selectedClipIds[0] },
            { label: 'Delete clip' }
          );
        } else {
          state.executeCommand(
            {
              type: 'BATCH_COMMANDS',
              commands: state.selectedClipIds.map((clipId) => ({ type: 'DELETE_CLIP', clipId })),
            },
            { label: 'Delete clips' }
          );
        }
        state.selectClip(null);
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [redo, undo]);

  const saveLabel = !sidecarOnline
    ? 'Offline'
    : saveStatus === 'saving'
      ? 'Saving'
      : saveStatus === 'error'
        ? 'Save Error'
        : 'Saved';

  return (
    <div className="flex flex-col h-screen w-screen bg-[#0a0c11] text-zinc-100 overflow-hidden">
      {/* Top Header Bar */}
      <header className="h-11 shrink-0 px-3 bg-[#10131c] border-b border-[#1d2230] flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2 shrink-0">
            <div className="w-6 h-6 rounded bg-[#00e5cc]/15 border border-[#00e5cc]/40 flex items-center justify-center">
              <Film className="w-3.5 h-3.5 text-[#00e5cc]" />
            </div>
            <span className="text-xs font-semibold tracking-wide text-zinc-100">
              Autonomous Studio Pro
            </span>
          </div>

          <div className="w-[1px] h-4 bg-[#222838]" />

          <input
            type="text"
            value={document.projectName}
            onFocus={() => beginTransaction('Rename project')}
            onChange={(e) =>
              executeCommand(
                { type: 'SET_CANVAS', canvas: {}, projectName: e.target.value },
                { recordHistory: false }
              )
            }
            onBlur={() => commitTransaction('Rename project')}
            className="px-2 py-1 rounded bg-[#141824] border border-transparent hover:border-[#252b3d] focus:border-[#00e5cc] focus:outline-none text-xs font-medium text-zinc-200 w-48 truncate"
          />

          <button
            type="button"
            disabled={!sidecarOnline}
            onClick={() => void saveProjectNow()}
            title={sidecarOnline ? 'Save project to Sidecar' : 'Sidecar offline (auto-saved locally)'}
            className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-[#151924] border border-[#23293a] text-[11px] text-zinc-400 hover:text-zinc-200 disabled:opacity-70"
          >
            {saveStatus === 'saving' ? (
              <Loader2 className="w-3 h-3 animate-spin text-[#00e5cc]" />
            ) : (
              <CheckCircle2
                className={`w-3 h-3 ${
                  sidecarOnline
                    ? saveStatus === 'error'
                      ? 'text-rose-400'
                      : 'text-emerald-400'
                    : 'text-zinc-500'
                }`}
              />
            )}
            <span>{saveLabel}</span>
          </button>
        </div>

        {/* Right Controls */}
        <div className="flex items-center gap-2 shrink-0">
          <div
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border ${
              sidecarOnline
                ? 'bg-emerald-500/10 border-emerald-500/35 text-emerald-300'
                : 'bg-rose-500/10 border-rose-500/35 text-rose-300'
            }`}
          >
            {sidecarOnline ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
            <span>Sidecar :8765 {sidecarOnline ? 'Online' : 'Offline'}</span>
          </div>

          <button
            type="button"
            disabled={undoStack.length === 0}
            onClick={undo}
            title="Undo (Cmd/Ctrl+Z)"
            className="p-1.5 rounded bg-[#161a25] hover:bg-[#202636] disabled:opacity-40 disabled:pointer-events-none border border-[#262c3f] text-zinc-300"
          >
            <Undo2 className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            disabled={redoStack.length === 0}
            onClick={redo}
            title="Redo (Cmd/Ctrl+Shift+Z)"
            className="p-1.5 rounded bg-[#161a25] hover:bg-[#202636] disabled:opacity-40 disabled:pointer-events-none border border-[#262c3f] text-zinc-300"
          >
            <Redo2 className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={() => setExportOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#00e5cc] hover:bg-[#1ff2da] text-[#080b10] text-xs font-semibold shadow-[0_0_12px_rgba(0,229,204,0.25)] transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export MP4</span>
          </button>
        </div>
      </header>

      {/* Main Middle Row: Left Panel | Monitor | Right Panel */}
      <div className="flex-1 min-h-0 flex overflow-hidden">
        {/* Left Panel */}
        <aside
          className="shrink-0 flex flex-col bg-[#10131c] border-r border-[#1d2230] overflow-hidden"
          style={{ width: leftWidth }}
        >
          <div className="h-9 shrink-0 grid grid-cols-4 border-b border-[#1d2230] bg-[#0e1119]">
            {(
              [
                { id: 'media', label: 'Media', icon: Film },
                { id: 'ai', label: 'AI Studio', icon: Sparkles },
                { id: 'captions', label: 'Captions', icon: Captions },
                { id: 'projects', label: 'Projects', icon: FolderKanban },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              const active = leftTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setLeftTab(tab.id)}
                  className={`flex items-center justify-center gap-1 text-[11px] font-medium border-b-2 transition-colors ${
                    active
                      ? 'border-[#00e5cc] text-[#00e5cc] bg-[#141825]'
                      : 'border-transparent text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate">{tab.label}</span>
                </button>
              );
            })}
          </div>

          <div className="flex-1 min-h-0 overflow-hidden">
            {leftTab === 'media' && <MediaPoolPanel />}
            {leftTab === 'ai' && <AiAssistantPanel />}
            {leftTab === 'captions' && <CaptionsPanel />}
            {leftTab === 'projects' && <ProjectsPanel />}
          </div>
        </aside>

        <ResizableSplitter
          direction="horizontal"
          onResize={handleResizeLeft}
          onReset={() => setLeftWidth(DEFAULT_LEFT_WIDTH)}
        />

        {/* Center Program Monitor */}
        <main className="flex-1 min-w-0 min-h-0 overflow-hidden">
          <ProgramMonitor />
        </main>

        <ResizableSplitter
          direction="horizontal"
          onResize={handleResizeRight}
          onReset={() => setRightWidth(DEFAULT_RIGHT_WIDTH)}
        />

        {/* Right Panel: Inspector & Color */}
        <aside
          className="shrink-0 flex flex-col bg-[#10131c] border-l border-[#1d2230] overflow-hidden"
          style={{ width: rightWidth }}
        >
          <div className="h-9 shrink-0 grid grid-cols-2 border-b border-[#1d2230] bg-[#0e1119]">
            <button
              type="button"
              onClick={() => setRightTab('inspector')}
              className={`flex items-center justify-center gap-1.5 text-[11px] font-medium border-b-2 transition-colors ${
                rightTab === 'inspector'
                  ? 'border-[#00e5cc] text-[#00e5cc] bg-[#141825]'
                  : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <Sliders className="w-3.5 h-3.5" />
              <span>Inspector</span>
            </button>

            <button
              type="button"
              onClick={() => setRightTab('color')}
              className={`flex items-center justify-center gap-1.5 text-[11px] font-medium border-b-2 transition-colors ${
                rightTab === 'color'
                  ? 'border-[#00e5cc] text-[#00e5cc] bg-[#141825]'
                  : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <Palette className="w-3.5 h-3.5" />
              <span>Color</span>
            </button>
          </div>

          <div className="flex-1 min-h-0 overflow-hidden">
            {rightTab === 'inspector' ? <ClipInspector /> : <ColorGradingPanel />}
          </div>
        </aside>
      </div>

      <ResizableSplitter
        direction="vertical"
        onResize={handleResizeTimeline}
        onReset={() => setTimelineHeight(DEFAULT_TIMELINE_HEIGHT)}
      />

      {/* Bottom Multi-Track Timeline */}
      <section className="shrink-0 border-t border-[#1d2230] overflow-hidden" style={{ height: timelineHeight }}>
        <MultiTrackTimeline />
      </section>

      <ExportPublishModal isOpen={exportOpen} onClose={() => setExportOpen(false)} />
    </div>
  );
};
