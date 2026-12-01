/**
 * @file MultiTrackTimeline.tsx
 * @description Multi-Track NLE Timeline with 60fps direct-DOM playhead needle,
 * real audio waveforms from Sidecar, cross-track clip dragging, deterministic trim handles,
 * track Mute/Solo/Visible/Lock controls, and dedicated Captions Lane.
 */

import React, { useCallback, useEffect, useMemo, useRef } from 'react';
import {
  Eye,
  EyeOff,
  Lock,
  Redo2,
  Scissors,
  Trash2,
  Undo2,
  Unlock,
  Volume2,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { sidecarClient } from '../../api/sidecarClient';
import { sharedPlaybackEngine } from '../../engine/PlaybackEngine';
import {
  computeDocumentDuration,
  computeTrimEnd,
  computeTrimStart,
  MIN_CLIP_DURATION,
} from '../../store/trimMath';
import { useStudioStore } from '../../store/useStudioStore';
import type { Clip, Track } from '../../types/studio';

const TRACK_HEADER_WIDTH = 208;
const RULER_HEIGHT = 28;
const CAPTION_LANE_HEIGHT = 34;

// Track in-flight waveform requests so shared assets aren't fetched repeatedly
const inFlightWaveforms = new Set<string>();

interface ClipWaveformProps {
  readonly clip: Clip;
  readonly widthPx: number;
  readonly heightPx: number;
}

const ClipWaveformCanvas: React.FC<ClipWaveformProps> = ({ clip, widthPx, heightPx }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const asset = useStudioStore((s) => s.document.assets[clip.assetId]);
  const peaks = useStudioStore((s) => s.waveforms[clip.assetId]);
  const sidecarOnline = useStudioStore((s) => s.sidecarOnline);
  const setWaveform = useStudioStore((s) => s.setWaveform);

  const shouldShowWaveform =
    clip.kind === 'audio' || (clip.kind === 'video' && Boolean(asset?.hasAudio));

  useEffect(() => {
    if (!shouldShowWaveform || peaks || !sidecarOnline || !asset?.hasAudio) return;
    if (inFlightWaveforms.has(clip.assetId)) return;

    inFlightWaveforms.add(clip.assetId);
    void sidecarClient
      .getWaveform(clip.assetId)
      .then((fetched) => {
        if (fetched.length > 0) {
          setWaveform(clip.assetId, fetched);
        }
      })
      .catch(() => {
        // leave empty if sidecar fails
      })
      .finally(() => {
        inFlightWaveforms.delete(clip.assetId);
      });
  }, [asset?.hasAudio, clip.assetId, peaks, setWaveform, shouldShowWaveform, sidecarOnline]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !peaks || peaks.length === 0) return;

    const w = Math.max(4, Math.floor(widthPx));
    const h = Math.max(8, Math.floor(heightPx));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = clip.kind === 'audio' ? 'rgba(0, 229, 204, 0.55)' : 'rgba(147, 197, 253, 0.45)';

    const assetDur = asset?.duration && asset.duration > 0 ? asset.duration : clip.sourceDuration || clip.duration;
    const srcStartFrac = Math.max(0, Math.min(1, clip.sourceStart / Math.max(0.01, assetDur)));
    const srcEndFrac = Math.max(
      srcStartFrac,
      Math.min(1, (clip.sourceStart + clip.duration * clip.speed) / Math.max(0.01, assetDur))
    );

    const startIdx = Math.floor(srcStartFrac * peaks.length);
    const endIdx = Math.max(startIdx + 1, Math.ceil(srcEndFrac * peaks.length));
    const sliceLen = endIdx - startIdx;

    const barWidth = 2;
    const gap = 1;
    const stepPx = barWidth + gap;
    const midY = h / 2;

    for (let x = 0; x < w; x += stepPx) {
      const t = x / w;
      const idx = Math.min(peaks.length - 1, startIdx + Math.floor(t * sliceLen));
      const amp = Math.max(0.05, Math.min(1, peaks[idx] ?? 0));
      const barH = Math.max(2, amp * (h - 6));
      ctx.fillRect(x, midY - barH / 2, barWidth, barH);
    }
  }, [asset?.duration, clip.duration, clip.kind, clip.sourceDuration, clip.sourceStart, clip.speed, heightPx, peaks, widthPx]);

  if (!shouldShowWaveform || !peaks || peaks.length === 0) return null;

  return (
    <canvas
      ref={canvasRef}
      className="pointer-events-none absolute inset-x-0 bottom-0.5 h-[65%] w-full opacity-90"
    />
  );
};

function isTrackCompatible(clip: Clip, track: Track): boolean {
  if (track.locked) return false;
  if (clip.kind === 'audio') {
    return track.kind === 'audio-voice' || track.kind === 'audio-music' || track.kind === 'audio-sfx';
  }
  return track.kind === 'video';
}

function getClipAccent(trackKind: Track['kind']): string {
  switch (trackKind) {
    case 'video':
      return 'bg-[#1a2c42] border-[#3b82f6]/60 text-blue-100';
    case 'audio-voice':
      return 'bg-[#10302e] border-[#00e5cc]/60 text-teal-100';
    case 'audio-music':
      return 'bg-[#281c3d] border-purple-400/60 text-purple-100';
    case 'audio-sfx':
      return 'bg-[#362614] border-amber-400/60 text-amber-100';
    default:
      return 'bg-[#1f2433] border-zinc-500/60 text-zinc-100';
  }
}

export const MultiTrackTimeline: React.FC = () => {
  const document = useStudioStore((s) => s.document);
  const playheadSec = useStudioStore((s) => s.playheadSec);
  const selectedClipIds = useStudioStore((s) => s.selectedClipIds);
  const selectedTrackId = useStudioStore((s) => s.selectedTrackId);
  const zoomPxPerSec = useStudioStore((s) => s.zoomPxPerSec);
  const undoStack = useStudioStore((s) => s.undoStack);
  const redoStack = useStudioStore((s) => s.redoStack);

  const executeCommand = useStudioStore((s) => s.executeCommand);
  const beginTransaction = useStudioStore((s) => s.beginTransaction);
  const commitTransaction = useStudioStore((s) => s.commitTransaction);
  const undo = useStudioStore((s) => s.undo);
  const redo = useStudioStore((s) => s.redo);
  const setPlayheadSec = useStudioStore((s) => s.setPlayheadSec);
  const setIsPlaying = useStudioStore((s) => s.setIsPlaying);
  const selectClip = useStudioStore((s) => s.selectClip);
  const selectTrack = useStudioStore((s) => s.selectTrack);
  const setZoomPxPerSec = useStudioStore((s) => s.setZoomPxPerSec);

  const needleRef = useRef<HTMLDivElement | null>(null);
  const zoomRef = useRef<number>(zoomPxPerSec);
  zoomRef.current = zoomPxPerSec;

  const trackLaneRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const rulerRef = useRef<HTMLDivElement | null>(null);

  // Register 60fps direct-DOM needle callback
  useEffect(() => {
    sharedPlaybackEngine.setNeedleCallback((sec) => {
      if (needleRef.current) {
        needleRef.current.style.transform = `translateX(${sec * zoomRef.current}px)`;
      }
    });
    return () => {
      sharedPlaybackEngine.setNeedleCallback(null);
    };
  }, []);

  // Keep needle synchronized when zoom or playhead updates outside RAF loop
  useEffect(() => {
    if (needleRef.current) {
      needleRef.current.style.transform = `translateX(${playheadSec * zoomPxPerSec}px)`;
    }
  }, [playheadSec, zoomPxPerSec]);

  const sortedTracks = useMemo(
    () => document.tracks.slice().sort((a, b) => b.order - a.order),
    [document.tracks]
  );

  const timelineDuration = useMemo(
    () => Math.max(30, computeDocumentDuration(document) + 10),
    [document]
  );
  const timelineWidthPx = Math.ceil(timelineDuration * zoomPxPerSec);

  const rulerStepSec = useMemo(() => {
    if (zoomPxPerSec >= 120) return 1;
    if (zoomPxPerSec >= 50) return 2;
    if (zoomPxPerSec >= 25) return 5;
    return 10;
  }, [zoomPxPerSec]);

  const rulerTicks = useMemo(() => {
    const ticks: number[] = [];
    for (let t = 0; t <= timelineDuration; t += rulerStepSec) {
      ticks.push(t);
    }
    return ticks;
  }, [rulerStepSec, timelineDuration]);

  // Primary selected clip split eligibility
  const primaryClip = useMemo(
    () => document.clips.find((c) => c.id === selectedClipIds[0]) ?? null,
    [document.clips, selectedClipIds]
  );

  const canSplitPrimary = Boolean(
    primaryClip &&
      playheadSec > primaryClip.startTime + MIN_CLIP_DURATION &&
      playheadSec < primaryClip.startTime + primaryClip.duration - MIN_CLIP_DURATION
  );

  const handleSplitSelected = useCallback(() => {
    if (!primaryClip || !canSplitPrimary) return;
    executeCommand(
      { type: 'SPLIT_CLIP', clipId: primaryClip.id, splitTime: playheadSec },
      { label: 'Split clip' }
    );
  }, [canSplitPrimary, executeCommand, playheadSec, primaryClip]);

  const handleDeleteSelected = useCallback(() => {
    if (selectedClipIds.length === 0) return;
    if (selectedClipIds.length === 1) {
      executeCommand({ type: 'DELETE_CLIP', clipId: selectedClipIds[0] }, { label: 'Delete clip' });
    } else {
      executeCommand(
        {
          type: 'BATCH_COMMANDS',
          commands: selectedClipIds.map((clipId) => ({ type: 'DELETE_CLIP', clipId })),
        },
        { label: 'Delete clips' }
      );
    }
    selectClip(null);
  }, [executeCommand, selectClip, selectedClipIds]);

  // Scrubbing on ruler
  const handleRulerMouseDown = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      if (e.button !== 0 || !rulerRef.current) return;
      e.preventDefault();
      if (useStudioStore.getState().isPlaying) {
        setIsPlaying(false);
      }

      const updateFromClientX = (clientX: number) => {
        if (!rulerRef.current) return;
        const rect = rulerRef.current.getBoundingClientRect();
        const relX = Math.max(0, clientX - rect.left);
        setPlayheadSec(relX / zoomRef.current);
      };

      updateFromClientX(e.clientX);

      const onMouseMove = (moveEvt: MouseEvent) => {
        updateFromClientX(moveEvt.clientX);
      };

      const onMouseUp = () => {
        window.removeEventListener('mousemove', onMouseMove);
        window.removeEventListener('mouseup', onMouseUp);
      };

      window.addEventListener('mousemove', onMouseMove);
      window.addEventListener('mouseup', onMouseUp);
    },
    [setIsPlaying, setPlayheadSec]
  );

  // Move clip (same-track or cross-track)
  const handleClipBodyMouseDown = useCallback(
    (e: React.MouseEvent, clip: Clip) => {
      if (e.button !== 0) return;
      e.stopPropagation();
      selectClip(clip.id, e.shiftKey);

      const srcTrack = document.tracks.find((t) => t.id === clip.trackId);
      if (srcTrack?.locked) return;

      const startX = e.clientX;
      const initialStart = clip.startTime;
      const initialTrackId = clip.trackId;
      beginTransaction('Move clip');

      const onMouseMove = (moveEvt: MouseEvent) => {
        const dx = moveEvt.clientX - startX;
        const newStartTime = Math.max(0, initialStart + dx / zoomRef.current);

        // Detect compatible hovered track lane under pointer Y
        let targetTrackId = initialTrackId;
        const latestTracks = useStudioStore.getState().document.tracks;
        for (const [trackId, el] of trackLaneRefs.current.entries()) {
          const rect = el.getBoundingClientRect();
          if (moveEvt.clientY >= rect.top && moveEvt.clientY <= rect.bottom) {
            const candidate = latestTracks.find((t) => t.id === trackId);
            if (candidate && isTrackCompatible(clip, candidate)) {
              targetTrackId = candidate.id;
            }
            break;
          }
        }

        executeCommand(
          {
            type: 'MOVE_CLIP',
            clipId: clip.id,
            startTime: newStartTime,
            trackId: targetTrackId,
          },
          { recordHistory: false }
        );
      };

      const onMouseUp = () => {
        window.removeEventListener('mousemove', onMouseMove);
        window.removeEventListener('mouseup', onMouseUp);
        commitTransaction('Move clip');
      };

      window.addEventListener('mousemove', onMouseMove);
      window.addEventListener('mouseup', onMouseUp);
    },
    [beginTransaction, commitTransaction, document.tracks, executeCommand, selectClip]
  );

  // Trim Start (left handle)
  const handleTrimStartMouseDown = useCallback(
    (e: React.MouseEvent, clip: Clip) => {
      if (e.button !== 0) return;
      e.stopPropagation();
      selectClip(clip.id);

      const track = document.tracks.find((t) => t.id === clip.trackId);
      if (track?.locked) return;

      const startX = e.clientX;
      const initialStart = clip.startTime;
      const initialDuration = clip.duration;
      const initialSourceStart = clip.sourceStart;

      let leftNeighborEnd: number | undefined;
      for (const other of document.clips) {
        if (other.id === clip.id || other.trackId !== clip.trackId) continue;
        const otherEnd = other.startTime + other.duration;
        if (otherEnd <= initialStart + 0.001) {
          leftNeighborEnd = leftNeighborEnd === undefined ? otherEnd : Math.max(leftNeighborEnd, otherEnd);
        }
      }

      beginTransaction('Trim start');

      const onMouseMove = (moveEvt: MouseEvent) => {
        const deltaSec = (moveEvt.clientX - startX) / zoomRef.current;
        const res = computeTrimStart({
          initialStart,
          initialDuration,
          initialSourceStart,
          speed: clip.speed,
          deltaSec,
          leftNeighborEnd,
        });
        executeCommand(
          {
            type: 'TRIM_CLIP',
            clipId: clip.id,
            startTime: res.startTime,
            duration: res.duration,
            sourceStart: res.sourceStart,
          },
          { recordHistory: false }
        );
      };

      const onMouseUp = () => {
        window.removeEventListener('mousemove', onMouseMove);
        window.removeEventListener('mouseup', onMouseUp);
        commitTransaction('Trim start');
      };

      window.addEventListener('mousemove', onMouseMove);
      window.addEventListener('mouseup', onMouseUp);
    },
    [beginTransaction, commitTransaction, document.clips, document.tracks, executeCommand, selectClip]
  );

  // Trim End (right handle)
  const handleTrimEndMouseDown = useCallback(
    (e: React.MouseEvent, clip: Clip) => {
      if (e.button !== 0) return;
      e.stopPropagation();
      selectClip(clip.id);

      const track = document.tracks.find((t) => t.id === clip.trackId);
      if (track?.locked) return;

      const startX = e.clientX;
      const initialDuration = clip.duration;
      const clipEnd = clip.startTime + clip.duration;

      let rightNeighborStart: number | undefined;
      for (const other of document.clips) {
        if (other.id === clip.id || other.trackId !== clip.trackId) continue;
        if (other.startTime >= clipEnd - 0.001) {
          rightNeighborStart =
            rightNeighborStart === undefined ? other.startTime : Math.min(rightNeighborStart, other.startTime);
        }
      }

      const asset = document.assets[clip.assetId];
      const assetKind = asset?.kind ?? clip.kind;
      const assetDuration = asset?.duration ?? 0;

      beginTransaction('Trim end');

      const onMouseMove = (moveEvt: MouseEvent) => {
        const deltaSec = (moveEvt.clientX - startX) / zoomRef.current;
        const res = computeTrimEnd({
          startTime: clip.startTime,
          initialDuration,
          sourceStart: clip.sourceStart,
          speed: clip.speed,
          deltaSec,
          assetKind,
          assetDuration,
          rightNeighborStart,
        });
        executeCommand(
          {
            type: 'TRIM_CLIP',
            clipId: clip.id,
            startTime: res.startTime,
            duration: res.duration,
            sourceStart: res.sourceStart,
          },
          { recordHistory: false }
        );
      };

      const onMouseUp = () => {
        window.removeEventListener('mousemove', onMouseMove);
        window.removeEventListener('mouseup', onMouseUp);
        commitTransaction('Trim end');
      };

      window.addEventListener('mousemove', onMouseMove);
      window.addEventListener('mouseup', onMouseUp);
    },
    [beginTransaction, commitTransaction, document.assets, document.clips, document.tracks, executeCommand, selectClip]
  );

  return (
    <div className="flex flex-col h-full w-full bg-[#0d1017] select-none overflow-hidden">
      {/* Timeline Toolbar */}
      <div className="h-9 shrink-0 px-3 bg-[#11151f] border-b border-[#1e2332] flex items-center justify-between gap-3">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={!canSplitPrimary}
            onClick={handleSplitSelected}
            title="Split selected clip at playhead (S)"
            className="flex items-center gap-1 px-2 py-1 rounded text-[11px] bg-[#171c29] hover:bg-[#22293b] disabled:opacity-40 disabled:pointer-events-none border border-[#272e42] text-zinc-200 transition-colors"
          >
            <Scissors className="w-3.5 h-3.5 text-[#00e5cc]" />
            <span>Split (S)</span>
          </button>

          <button
            type="button"
            disabled={selectedClipIds.length === 0}
            onClick={handleDeleteSelected}
            title="Delete selected clip (Del)"
            className="flex items-center gap-1 px-2 py-1 rounded text-[11px] bg-[#171c29] hover:bg-rose-500/20 disabled:opacity-40 disabled:pointer-events-none border border-[#272e42] hover:border-rose-500/40 text-zinc-200 transition-colors"
          >
            <Trash2 className="w-3.5 h-3.5 text-rose-400" />
            <span>Delete (Del)</span>
          </button>

          <div className="w-[1px] h-4 bg-[#22283a] mx-1" />

          <button
            type="button"
            disabled={undoStack.length === 0}
            onClick={undo}
            title="Undo (Cmd/Ctrl+Z)"
            className="p-1.5 rounded bg-[#171c29] hover:bg-[#22293b] disabled:opacity-40 disabled:pointer-events-none border border-[#272e42] text-zinc-300"
          >
            <Undo2 className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            disabled={redoStack.length === 0}
            onClick={redo}
            title="Redo (Cmd/Ctrl+Shift+Z)"
            className="p-1.5 rounded bg-[#171c29] hover:bg-[#22293b] disabled:opacity-40 disabled:pointer-events-none border border-[#272e42] text-zinc-300"
          >
            <Redo2 className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Right: Auto-Ducking & Zoom */}
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() =>
              executeCommand(
                {
                  type: 'SET_AUDIO_MIX',
                  audioMix: { autoDucking: !document.audioMix.autoDucking },
                },
                { label: 'Toggle Auto-Ducking' }
              )
            }
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded text-[11px] border transition-colors ${
              document.audioMix.autoDucking
                ? 'bg-[#00e5cc]/15 border-[#00e5cc]/50 text-[#00e5cc]'
                : 'bg-[#171c29] border-[#272e42] text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <Volume2 className="w-3.5 h-3.5" />
            <span>Auto-Ducking {document.audioMix.autoDucking ? 'ON' : 'OFF'}</span>
          </button>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setZoomPxPerSec(zoomPxPerSec - 15)}
              title="Zoom Out"
              className="p-1 rounded bg-[#171c29] hover:bg-[#22293b] border border-[#272e42] text-zinc-300"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="w-12 text-center font-mono text-[10px] text-zinc-400">
              {Math.round(zoomPxPerSec)}px/s
            </span>
            <button
              type="button"
              onClick={() => setZoomPxPerSec(zoomPxPerSec + 15)}
              title="Zoom In"
              className="p-1 rounded bg-[#171c29] hover:bg-[#22293b] border border-[#272e42] text-zinc-300"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Unified Scrollable Timeline Matrix (Sticky Headers + Ruler + Playhead Needle) */}
      <div className="relative flex-1 min-h-0 overflow-auto bg-[#0b0e14]">
        <div
          className="relative flex flex-col"
          style={{ width: `${TRACK_HEADER_WIDTH + timelineWidthPx}px`, minWidth: '100%' }}
        >
          {/* Top Row: Corner + Time Ruler */}
          <div className="sticky top-0 z-30 flex bg-[#10141e] border-b border-[#22283a]" style={{ height: RULER_HEIGHT }}>
            <div
              className="sticky left-0 z-40 shrink-0 bg-[#10141e] border-r border-[#22283a] px-3 flex items-center text-[10px] font-semibold uppercase tracking-wider text-zinc-400"
              style={{ width: TRACK_HEADER_WIDTH }}
            >
              Tracks ({sortedTracks.length})
            </div>

            <div
              ref={rulerRef}
              onMouseDown={handleRulerMouseDown}
              className="relative flex-1 cursor-ew-resize bg-[#0f131d]"
              style={{ width: timelineWidthPx }}
            >
              {rulerTicks.map((t) => (
                <div
                  key={t}
                  className="absolute top-0 bottom-0 border-l border-[#293044] pointer-events-none"
                  style={{ left: `${t * zoomPxPerSec}px` }}
                >
                  <span className="pl-1 text-[10px] font-mono text-zinc-400 leading-none pt-1 block">
                    {Math.floor(t / 60)}:{String(t % 60).padStart(2, '0')}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Captions Lane */}
          <div className="flex border-b border-[#1c2231]" style={{ height: CAPTION_LANE_HEIGHT }}>
            <div
              className="sticky left-0 z-20 shrink-0 bg-[#111520] border-r border-[#22283a] px-3 flex items-center justify-between text-[11px] text-zinc-300"
              style={{ width: TRACK_HEADER_WIDTH }}
            >
              <span className="font-medium truncate">CC • Captions</span>
              <span className="text-[10px] font-mono text-zinc-500">{document.captions.length}</span>
            </div>

            <div className="relative flex-1 bg-[#0d1018]" style={{ width: timelineWidthPx }}>
              {document.captions.map((cue) => {
                const leftPx = cue.startTime * zoomPxPerSec;
                const widthPx = Math.max(18, (cue.endTime - cue.startTime) * zoomPxPerSec);
                return (
                  <button
                    key={cue.id}
                    type="button"
                    onClick={() => setPlayheadSec(cue.startTime)}
                    title={`${cue.text} (${cue.startTime.toFixed(2)}s - ${cue.endTime.toFixed(2)}s)`}
                    className="absolute top-1 bottom-1 rounded bg-emerald-500/20 hover:bg-emerald-500/35 border border-emerald-400/50 px-1.5 text-left text-[10px] text-emerald-100 truncate transition-colors"
                    style={{ left: `${leftPx}px`, width: `${widthPx}px` }}
                  >
                    {cue.text}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Media Tracks */}
          {sortedTracks.map((track) => {
            const trackClips = document.clips.filter((c) => c.trackId === track.id);
            const isSelectedTrack = selectedTrackId === track.id;

            return (
              <div
                key={track.id}
                className="flex border-b border-[#191e2c]"
                style={{ height: track.heightPx }}
              >
                {/* Sticky Track Header */}
                <div
                  onClick={() => selectTrack(track.id)}
                  className={`sticky left-0 z-20 shrink-0 border-r border-[#22283a] px-2.5 flex items-center justify-between gap-1.5 cursor-pointer transition-colors ${
                    isSelectedTrack ? 'bg-[#171c2b]' : 'bg-[#11141e] hover:bg-[#141824]'
                  }`}
                  style={{ width: TRACK_HEADER_WIDTH }}
                >
                  <span className="text-[11px] font-medium text-zinc-200 truncate" title={track.name}>
                    {track.name}
                  </span>

                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        executeCommand(
                          { type: 'UPDATE_TRACK', trackId: track.id, patch: { muted: !track.muted } },
                          { label: 'Toggle track mute' }
                        );
                      }}
                      title="Mute Track"
                      className={`w-5 h-5 rounded text-[10px] font-bold flex items-center justify-center border ${
                        track.muted
                          ? 'bg-rose-500/25 border-rose-500/60 text-rose-300'
                          : 'bg-[#181c28] border-[#262d40] text-zinc-400 hover:text-zinc-200'
                      }`}
                    >
                      M
                    </button>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        executeCommand(
                          { type: 'UPDATE_TRACK', trackId: track.id, patch: { solo: !track.solo } },
                          { label: 'Toggle track solo' }
                        );
                      }}
                      title="Solo Track"
                      className={`w-5 h-5 rounded text-[10px] font-bold flex items-center justify-center border ${
                        track.solo
                          ? 'bg-amber-500/25 border-amber-400/70 text-amber-300'
                          : 'bg-[#181c28] border-[#262d40] text-zinc-400 hover:text-zinc-200'
                      }`}
                    >
                      S
                    </button>

                    {track.kind === 'video' && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          executeCommand(
                            {
                              type: 'UPDATE_TRACK',
                              trackId: track.id,
                              patch: { visible: !track.visible },
                            },
                            { label: 'Toggle track visibility' }
                          );
                        }}
                        title="Toggle Track Visibility"
                        className={`w-5 h-5 rounded flex items-center justify-center border ${
                          track.visible
                            ? 'bg-[#181c28] border-[#262d40] text-zinc-300 hover:text-white'
                            : 'bg-zinc-800 border-zinc-700 text-zinc-500'
                        }`}
                      >
                        {track.visible ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        executeCommand(
                          {
                            type: 'UPDATE_TRACK',
                            trackId: track.id,
                            patch: { locked: !track.locked },
                          },
                          { label: 'Toggle track lock' }
                        );
                      }}
                      title="Lock Track"
                      className={`w-5 h-5 rounded flex items-center justify-center border ${
                        track.locked
                          ? 'bg-sky-500/20 border-sky-400/60 text-sky-300'
                          : 'bg-[#181c28] border-[#262d40] text-zinc-400 hover:text-zinc-200'
                      }`}
                    >
                      {track.locked ? <Lock className="w-3 h-3" /> : <Unlock className="w-3 h-3" />}
                    </button>
                  </div>
                </div>

                {/* Track Lane */}
                <div
                  ref={(el) => {
                    if (el) trackLaneRefs.current.set(track.id, el);
                    else trackLaneRefs.current.delete(track.id);
                  }}
                  onClick={() => selectClip(null)}
                  className={`relative flex-1 ${
                    track.locked ? 'bg-[#0b0d12]/90 opacity-75' : 'bg-[#0c0f16]'
                  }`}
                  style={{ width: timelineWidthPx }}
                >
                  {trackClips.map((clip) => {
                    const leftPx = clip.startTime * zoomPxPerSec;
                    const widthPx = Math.max(12, clip.duration * zoomPxPerSec);
                    const isSelected = selectedClipIds.includes(clip.id);

                    return (
                      <div
                        key={clip.id}
                        onMouseDown={(e) => handleClipBodyMouseDown(e, clip)}
                        className={`group absolute top-1 bottom-1 rounded border overflow-hidden cursor-grab active:cursor-grabbing ${getClipAccent(
                          track.kind
                        )} ${
                          isSelected
                            ? 'ring-2 ring-[#00e5cc] border-[#00e5cc] z-10'
                            : 'hover:brightness-110'
                        } ${!clip.enabled ? 'opacity-45' : ''}`}
                        style={{ left: `${leftPx}px`, width: `${widthPx}px` }}
                      >
                        <ClipWaveformCanvas
                          clip={clip}
                          widthPx={widthPx}
                          heightPx={track.heightPx - 8}
                        />

                        {/* Clip Label */}
                        <div className="relative z-10 px-2 pt-0.5 text-[10px] font-medium truncate pointer-events-none drop-shadow">
                          {clip.name}
                        </div>

                        {/* Left Trim Handle */}
                        <div
                          onMouseDown={(e) => handleTrimStartMouseDown(e, clip)}
                          title="Trim Start"
                          className="absolute left-0 top-0 bottom-0 w-2 z-20 cursor-col-resize bg-white/0 hover:bg-[#00e5cc]/70 transition-colors"
                        />

                        {/* Right Trim Handle */}
                        <div
                          onMouseDown={(e) => handleTrimEndMouseDown(e, clip)}
                          title="Trim End"
                          className="absolute right-0 top-0 bottom-0 w-2 z-20 cursor-col-resize bg-white/0 hover:bg-[#00e5cc]/70 transition-colors"
                        />
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}

          {/* 60fps Direct-DOM Playhead Needle */}
          <div
            className="pointer-events-none absolute top-0 bottom-0 z-30"
            style={{ left: TRACK_HEADER_WIDTH, width: timelineWidthPx }}
          >
            <div
              ref={needleRef}
              className="absolute top-0 bottom-0 w-[2px] -ml-[1px] bg-[#00e5cc] shadow-[0_0_8px_rgba(0,229,204,0.75)] will-change-transform"
              style={{ transform: `translateX(${playheadSec * zoomPxPerSec}px)` }}
            >
              <div className="w-2.5 h-2.5 -ml-[4px] bg-[#00e5cc] rotate-45 -mt-0.5 rounded-[1px]" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
