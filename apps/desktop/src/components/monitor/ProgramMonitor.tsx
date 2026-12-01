/**
 * @file ProgramMonitor.tsx
 * @description Real-time Multi-Track Canvas Program Monitor with live drag-to-reposition,
 * transport controls, aspect ratio presets, and honest empty state.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Film,
  Move,
  Pause,
  Play,
  SkipBack,
} from 'lucide-react';
import { sharedPlaybackEngine } from '../../engine/PlaybackEngine';
import { computeDocumentDuration } from '../../store/trimMath';
import { useStudioStore } from '../../store/useStudioStore';
import type { Clip } from '../../types/studio';

interface CanvasPreset {
  readonly label: string;
  readonly width: number;
  readonly height: number;
}

const CANVAS_PRESETS: readonly CanvasPreset[] = [
  { label: '1920×1080', width: 1920, height: 1080 },
  { label: '1280×720', width: 1280, height: 720 },
  { label: '1080×1920', width: 1080, height: 1920 },
];

function formatTimecode(sec: number, fps: number): string {
  const safeSec = Math.max(0, Number.isFinite(sec) ? sec : 0);
  const safeFps = Math.max(1, fps || 30);
  const wholeSec = Math.floor(safeSec);
  const mins = Math.floor(wholeSec / 60);
  const secs = wholeSec % 60;
  const frames = Math.floor((safeSec - wholeSec) * safeFps) % safeFps;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}.${String(frames).padStart(2, '0')}`;
}

export const ProgramMonitor: React.FC = () => {
  const document = useStudioStore((s) => s.document);
  const playheadSec = useStudioStore((s) => s.playheadSec);
  const isPlaying = useStudioStore((s) => s.isPlaying);
  const selectedClipIds = useStudioStore((s) => s.selectedClipIds);

  const setPlayheadSec = useStudioStore((s) => s.setPlayheadSec);
  const togglePlay = useStudioStore((s) => s.togglePlay);
  const executeCommand = useStudioStore((s) => s.executeCommand);
  const beginTransaction = useStudioStore((s) => s.beginTransaction);
  const commitTransaction = useStudioStore((s) => s.commitTransaction);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [presetMenuOpen, setPresetMenuOpen] = useState(false);
  const [isDraggingClip, setIsDraggingClip] = useState(false);

  const dragRef = useRef<{
    clipId: string;
    startClientX: number;
    startClientY: number;
    initialX: number;
    initialY: number;
    scaleX: number;
    scaleY: number;
  } | null>(null);

  const totalDuration = useMemo(() => computeDocumentDuration(document), [document]);

  // Attach canvas once on mount
  useEffect(() => {
    sharedPlaybackEngine.attachCanvas(canvasRef.current);
    return () => {
      sharedPlaybackEngine.attachCanvas(null);
    };
  }, []);

  // Start/stop 60fps RAF loop when isPlaying toggles
  useEffect(() => {
    if (!isPlaying) {
      sharedPlaybackEngine.stopLoop();
      return;
    }
    const currentSec = useStudioStore.getState().playheadSec;
    sharedPlaybackEngine.setPlayhead(currentSec);
    sharedPlaybackEngine.startLoop({
      getDocument: () => useStudioStore.getState().document,
      onPlayheadTick: (s) => useStudioStore.getState().setPlayheadSec(s),
      onEnded: () => useStudioStore.getState().setIsPlaying(false),
    });
    return () => {
      sharedPlaybackEngine.stopLoop();
    };
  }, [isPlaying]);

  // Sync media and render canvas whenever document or playhead changes while paused
  useEffect(() => {
    if (!isPlaying) {
      sharedPlaybackEngine.setPlayhead(playheadSec);
      sharedPlaybackEngine.syncMediaAndRender(document, playheadSec, false);
    }
  }, [document, playheadSec, isPlaying]);

  // Determine if the primary selected clip is a visual clip currently visible at playhead
  const activeSelectedVisualClip: Clip | null = useMemo(() => {
    const primaryId = selectedClipIds[0];
    if (!primaryId) return null;
    const clip = document.clips.find((c) => c.id === primaryId);
    if (!clip || clip.kind === 'audio' || !clip.enabled) return null;
    const track = document.tracks.find((t) => t.id === clip.trackId);
    if (!track || !track.visible || track.locked) return null;
    if (playheadSec < clip.startTime || playheadSec >= clip.startTime + clip.duration) {
      return null;
    }
    return clip;
  }, [document.clips, document.tracks, playheadSec, selectedClipIds]);

  const handlePointerDown = useCallback(
    (e: React.PointerEvent<HTMLCanvasElement>) => {
      if (e.button !== 0 || !activeSelectedVisualClip || !canvasRef.current) return;
      const rect = canvasRef.current.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;

      e.preventDefault();
      e.currentTarget.setPointerCapture(e.pointerId);
      beginTransaction('Reposition clip');
      setIsDraggingClip(true);

      dragRef.current = {
        clipId: activeSelectedVisualClip.id,
        startClientX: e.clientX,
        startClientY: e.clientY,
        initialX: activeSelectedVisualClip.transform.x,
        initialY: activeSelectedVisualClip.transform.y,
        scaleX: (document.canvas.width || 1920) / rect.width,
        scaleY: (document.canvas.height || 1080) / rect.height,
      };
    },
    [activeSelectedVisualClip, beginTransaction, document.canvas.height, document.canvas.width]
  );

  const handlePointerMove = useCallback(
    (e: React.PointerEvent<HTMLCanvasElement>) => {
      const drag = dragRef.current;
      if (!drag) return;
      const dx = (e.clientX - drag.startClientX) * drag.scaleX;
      const dy = (e.clientY - drag.startClientY) * drag.scaleY;
      executeCommand(
        {
          type: 'UPDATE_CLIP',
          clipId: drag.clipId,
          patch: {
            transform: {
              x: Math.round(drag.initialX + dx),
              y: Math.round(drag.initialY + dy),
            },
          },
        },
        { recordHistory: false }
      );
    },
    [executeCommand]
  );

  const finishDrag = useCallback(
    (e: React.PointerEvent<HTMLCanvasElement>) => {
      if (!dragRef.current) return;
      dragRef.current = null;
      setIsDraggingClip(false);
      if (e.currentTarget.hasPointerCapture(e.pointerId)) {
        e.currentTarget.releasePointerCapture(e.pointerId);
      }
      commitTransaction('Reposition clip');
    },
    [commitTransaction]
  );

  const handleSelectPreset = useCallback(
    (preset: CanvasPreset) => {
      executeCommand({
        type: 'SET_CANVAS',
        canvas: { width: preset.width, height: preset.height },
      });
      setPresetMenuOpen(false);
    },
    [executeCommand]
  );

  const aspectRatioCss = `${document.canvas.width || 1920} / ${document.canvas.height || 1080}`;
  const currentCanvasLabel = `${document.canvas.width}×${document.canvas.height}`;

  return (
    <div className="flex flex-col h-full w-full bg-[#0b0d13] select-none overflow-hidden">
      {/* Monitor Viewport */}
      <div className="relative flex-1 min-h-0 flex items-center justify-center p-3 bg-[#080a0f]">
        <div
          className="relative max-w-full max-h-full flex items-center justify-center shadow-2xl border border-[#1f2433] bg-[#090b10] rounded overflow-hidden"
          style={{ aspectRatio: aspectRatioCss, height: '100%', maxHeight: '100%', width: 'auto' }}
        >
          <canvas
            ref={canvasRef}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={finishDrag}
            onPointerCancel={finishDrag}
            className={`w-full h-full block object-contain ${
              activeSelectedVisualClip
                ? isDraggingClip
                  ? 'cursor-grabbing'
                  : 'cursor-move'
                : 'cursor-default'
            }`}
          />

          {/* Honest Empty State when timeline has zero clips */}
          {document.clips.length === 0 && (
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center bg-[#090b10]/85 text-center px-6">
              <div className="w-11 h-11 rounded-full bg-[#151926] border border-[#262c3f] flex items-center justify-center mb-3">
                <Film className="w-5 h-5 text-[#00e5cc]" />
              </div>
              <p className="text-sm font-medium text-zinc-200">Timeline is empty</p>
              <p className="text-xs text-zinc-400 mt-1 max-w-xs">
                Upload or import media from the <span className="text-zinc-200">Media</span> pool, or generate a scene in <span className="text-zinc-200">AI Studio</span>.
              </p>
            </div>
          )}

          {/* Selected clip drag hint badge */}
          {activeSelectedVisualClip && (
            <div className="pointer-events-none absolute top-2 left-2 flex items-center gap-1.5 px-2 py-1 rounded bg-black/65 border border-[#00e5cc]/35 text-[11px] text-[#00e5cc] backdrop-blur-sm">
              <Move className="w-3 h-3" />
              <span>
                {activeSelectedVisualClip.name} ({Math.round(activeSelectedVisualClip.transform.x)},{' '}
                {Math.round(activeSelectedVisualClip.transform.y)})
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Transport Bar */}
      <div className="h-11 shrink-0 px-3 bg-[#11141d] border-t border-[#1e2332] flex items-center justify-between gap-2">
        {/* Left: Live Timecode */}
        <div className="flex items-center gap-2 min-w-[140px]">
          <span className="font-mono text-xs text-[#00e5cc] tracking-tight">
            {formatTimecode(playheadSec, document.canvas.fps)}
          </span>
          <span className="text-zinc-600 text-xs">/</span>
          <span className="font-mono text-xs text-zinc-400 tracking-tight">
            {formatTimecode(totalDuration, document.canvas.fps)}
          </span>
        </div>

        {/* Center: Playback Controls */}
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setPlayheadSec(0)}
            title="Jump to Start"
            className="p-1.5 rounded text-zinc-300 hover:text-white hover:bg-[#1c2130] transition-colors"
          >
            <SkipBack className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setPlayheadSec(playheadSec - 1)}
            title="Step Back 1s"
            className="px-2 py-1 rounded text-xs text-zinc-300 hover:text-white hover:bg-[#1c2130] flex items-center gap-0.5 transition-colors"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span>1s</span>
          </button>
          <button
            type="button"
            onClick={togglePlay}
            title={isPlaying ? 'Pause (Space)' : 'Play (Space)'}
            className="mx-1 w-8 h-8 rounded-full bg-[#00e5cc] hover:bg-[#1ff2da] text-[#090b10] flex items-center justify-center shadow-[0_0_12px_rgba(0,229,204,0.3)] transition-transform active:scale-95"
          >
            {isPlaying ? <Pause className="w-4 h-4 fill-current" /> : <Play className="w-4 h-4 fill-current ml-0.5" />}
          </button>
          <button
            type="button"
            onClick={() => setPlayheadSec(playheadSec + 1)}
            title="Step Forward 1s"
            className="px-2 py-1 rounded text-xs text-zinc-300 hover:text-white hover:bg-[#1c2130] flex items-center gap-0.5 transition-colors"
          >
            <span>1s</span>
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Right: Canvas Aspect Preset Selector */}
        <div className="relative min-w-[140px] flex justify-end">
          <button
            type="button"
            onClick={() => setPresetMenuOpen((o) => !o)}
            title="Change Canvas Aspect Ratio"
            className="px-2.5 py-1 rounded bg-[#181c28] hover:bg-[#212738] border border-[#293044] text-[11px] font-mono text-zinc-200 transition-colors"
          >
            {currentCanvasLabel} • {document.canvas.fps}fps
          </button>

          {presetMenuOpen && (
            <div className="absolute bottom-full right-0 mb-1.5 w-40 rounded-md bg-[#161a25] border border-[#2a3145] shadow-xl py-1 z-40">
              {CANVAS_PRESETS.map((preset) => {
                const active =
                  document.canvas.width === preset.width &&
                  document.canvas.height === preset.height;
                return (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => handleSelectPreset(preset)}
                    className={`w-full text-left px-3 py-1.5 text-xs font-mono flex items-center justify-between hover:bg-[#23293a] ${
                      active ? 'text-[#00e5cc] font-semibold' : 'text-zinc-300'
                    }`}
                  >
                    <span>{preset.label}</span>
                    <span className="text-[10px] text-zinc-500">
                      {preset.width > preset.height ? '16:9' : '9:16'}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
