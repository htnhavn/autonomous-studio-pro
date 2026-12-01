import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  Captions,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { sidecarClient } from '../../api/sidecarClient';
import { useStudioStore } from '../../store/useStudioStore';
import type { TimelineCommand } from '../../types/studio';

function makeCaptionId(): string {
  return `cap_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

function parseAsrError(err: unknown): { message: string; installHint: string | null } {
  if (!(err instanceof Error)) {
    return { message: 'Transcription failed.', installHint: null };
  }
  const status = (err as Error & { status?: number }).status;
  let message = err.message;
  let installHint: string | null = null;

  try {
    const parsed = JSON.parse(err.message) as { error?: string; installHint?: string };
    if (parsed && typeof parsed === 'object') {
      if (parsed.error) message = parsed.error;
      if (parsed.installHint) installHint = parsed.installHint;
    }
  } catch {
    const hintMatch = err.message.match(/\(([^)]+)\)\s*$/);
    if (hintMatch && status === 501) {
      installHint = hintMatch[1];
    }
  }

  return { message, installHint };
}

export const CaptionsPanel: React.FC = () => {
  const captions = useStudioStore((s) => s.document.captions);
  const clips = useStudioStore((s) => s.document.clips);
  const assets = useStudioStore((s) => s.document.assets);
  const playheadSec = useStudioStore((s) => s.playheadSec);
  const selectedClipIds = useStudioStore((s) => s.selectedClipIds);
  const sidecarOnline = useStudioStore((s) => s.sidecarOnline);
  const capabilities = useStudioStore((s) => s.capabilities);

  const executeCommand = useStudioStore((s) => s.executeCommand);
  const setPlayheadSec = useStudioStore((s) => s.setPlayheadSec);

  const [isTranscribing, setIsTranscribing] = useState(false);
  const [asrUnavailableHint, setAsrUnavailableHint] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const sortedCaptions = useMemo(
    () => [...captions].sort((a, b) => a.startTime - b.startTime),
    [captions]
  );

  const selectedClip = useMemo(
    () => clips.find((c) => c.id === selectedClipIds[0]) ?? null,
    [clips, selectedClipIds]
  );

  const selectedHasAudio = useMemo(() => {
    if (!selectedClip) return false;
    const asset = assets[selectedClip.assetId];
    return selectedClip.kind === 'audio' || Boolean(asset?.hasAudio);
  }, [assets, selectedClip]);

  const handleAddCaptionAtPlayhead = () => {
    const start = Math.round(Math.max(0, playheadSec) * 100) / 100;
    const end = Math.round((start + 2.5) * 100) / 100;
    executeCommand(
      {
        type: 'ADD_CAPTION',
        cue: {
          id: makeCaptionId(),
          text: 'New caption',
          startTime: start,
          endTime: end,
        },
      },
      { label: 'Add Caption' }
    );
  };

  const handleTranscribeSelected = async () => {
    if (!selectedClip) {
      setErrorMsg('Select a clip on the timeline first.');
      return;
    }
    if (!sidecarOnline) {
      setErrorMsg('Sidecar is offline (:8765).');
      return;
    }

    setIsTranscribing(true);
    setErrorMsg(null);
    setAsrUnavailableHint(null);

    try {
      const res = await sidecarClient.transcribeAsset(selectedClip.assetId);
      const speed = selectedClip.speed || 1;
      const clipSrcStart = selectedClip.sourceStart;
      const clipSrcEnd = selectedClip.sourceStart + selectedClip.duration * speed;

      const commands: TimelineCommand[] = [];
      for (const seg of res.segments) {
        if (seg.end <= clipSrcStart || seg.start >= clipSrcEnd) continue;
        const clampedSrcStart = Math.max(clipSrcStart, seg.start);
        const clampedSrcEnd = Math.min(clipSrcEnd, seg.end);
        const timelineStart =
          selectedClip.startTime + (clampedSrcStart - clipSrcStart) / speed;
        const timelineEnd =
          selectedClip.startTime + (clampedSrcEnd - clipSrcStart) / speed;
        const text = seg.text.trim();
        if (!text || timelineEnd <= timelineStart) continue;

        commands.push({
          type: 'ADD_CAPTION',
          cue: {
            id: makeCaptionId(),
            text,
            startTime: Math.round(timelineStart * 100) / 100,
            endTime: Math.round(timelineEnd * 100) / 100,
          },
        });
      }

      if (commands.length === 0) {
        setErrorMsg('Whisper returned no speech segments within the selected clip range.');
      } else {
        executeCommand(
          { type: 'BATCH_COMMANDS', commands },
          { label: `Auto-Transcribe (${commands.length} cues)` }
        );
      }
    } catch (err) {
      const status = (err as Error & { status?: number })?.status;
      const parsed = parseAsrError(err);
      if (status === 501) {
        setAsrUnavailableHint(
          parsed.installHint ||
            capabilities?.asr.reason ||
            'Install faster-whisper in the Python sidecar environment to enable local transcription.'
        );
      } else {
        setErrorMsg(parsed.message);
      }
    } finally {
      setIsTranscribing(false);
    }
  };

  return (
    <div className="flex h-full flex-col bg-[#141721] text-zinc-200">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[#272c3d] bg-[#1a1e2b] px-3 py-2">
        <div className="flex items-center gap-2">
          <Captions className="h-4 w-4 text-[#00e5cc]" />
          <span className="text-xs font-semibold tracking-wide text-zinc-100">CAPTIONS</span>
          <span className="rounded bg-[#252a3b] px-1.5 py-0.5 text-[10px] text-zinc-400">
            {sortedCaptions.length}
          </span>
        </div>
        <button
          type="button"
          onClick={handleAddCaptionAtPlayhead}
          className="inline-flex items-center gap-1 rounded bg-[#3b82f6] px-2 py-1 text-[11px] font-medium text-white transition hover:bg-[#2563eb]"
        >
          <Plus className="h-3 w-3" />
          <span>Add at Playhead</span>
        </button>
      </div>

      {/* Whisper Action Bar */}
      <div className="border-b border-[#272c3d] bg-[#0d0f14]/60 px-3 py-2">
        <button
          type="button"
          onClick={() => void handleTranscribeSelected()}
          disabled={!sidecarOnline || !selectedClip || !selectedHasAudio || isTranscribing}
          className="flex w-full items-center justify-center gap-1.5 rounded border border-[#00e5cc]/40 bg-[#00e5cc]/10 px-2.5 py-1.5 text-xs font-medium text-[#00e5cc] transition hover:bg-[#00e5cc]/20 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {isTranscribing ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>Transcribing with Whisper...</span>
            </>
          ) : (
            <>
              <Sparkles className="h-3.5 w-3.5" />
              <span>
                Auto-Transcribe (Whisper)
                {selectedClip ? ` • ${selectedClip.name}` : ''}
              </span>
            </>
          )}
        </button>
        {!selectedClip && (
          <p className="mt-1 text-[10px] text-zinc-500">
            Select a clip with audio on the timeline to auto-transcribe.
          </p>
        )}
      </div>

      {/* Honest 501 / InstallHint Banner */}
      {asrUnavailableHint && (
        <div className="mx-3 mt-2 rounded border border-amber-500/40 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
          <div className="flex items-start justify-between gap-2">
            <div className="font-semibold">Whisper ASR Unavailable (HTTP 501)</div>
            <button
              type="button"
              onClick={() => setAsrUnavailableHint(null)}
              className="text-[10px] underline"
            >
              Dismiss
            </button>
          </div>
          <p className="mt-1 break-words text-amber-300/90">{asrUnavailableHint}</p>
        </div>
      )}

      {errorMsg && (
        <div className="mx-3 mt-2 flex items-start justify-between gap-2 rounded border border-rose-500/40 bg-rose-500/10 px-2.5 py-2 text-[11px] text-rose-300">
          <div className="flex items-start gap-1.5">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span className="break-words">{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={() => setErrorMsg(null)}
            className="text-[10px] underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Captions List */}
      <div className="capcut-scroll flex-1 space-y-2 p-3">
        {sortedCaptions.length === 0 ? (
          <div className="rounded-lg border border-[#272c3d] bg-[#0d0f14]/50 p-4 text-center text-xs text-zinc-500">
            No captions yet. Click &ldquo;Add at Playhead&rdquo; or run Auto-Transcribe.
          </div>
        ) : (
          sortedCaptions.map((cue) => {
            const isActive = playheadSec >= cue.startTime && playheadSec <= cue.endTime;
            return (
              <div
                key={cue.id}
                className={`rounded-lg border p-2 transition ${
                  isActive
                    ? 'border-[#00e5cc]/70 bg-[#00e5cc]/5'
                    : 'border-[#272c3d] bg-[#0d0f14]/80 hover:border-[#3b82f6]/50'
                }`}
              >
                <div className="mb-1.5 flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setPlayheadSec(cue.startTime)}
                    title="Seek playhead to cue start"
                    className="rounded bg-[#1a1e2b] px-1.5 py-0.5 font-mono text-[10px] text-[#00e5cc] hover:bg-[#252a3b]"
                  >
                    Seek {cue.startTime.toFixed(2)}s
                  </button>

                  <label className="flex items-center gap-1 text-[10px] text-zinc-400">
                    Start
                    <input
                      type="number"
                      step="0.1"
                      min="0"
                      value={cue.startTime}
                      onChange={(e) => {
                        const val = Number(e.target.value);
                        if (!Number.isFinite(val)) return;
                        const nextStart = Math.max(0, val);
                        executeCommand(
                          {
                            type: 'UPDATE_CAPTION',
                            captionId: cue.id,
                            patch: {
                              startTime: nextStart,
                              endTime: Math.max(nextStart + 0.1, cue.endTime),
                            },
                          },
                          { label: 'Edit caption start' }
                        );
                      }}
                      className="w-16 rounded border border-[#272c3d] bg-[#141721] px-1.5 py-0.5 font-mono text-[10px] text-zinc-200 focus:border-[#3b82f6] focus:outline-none"
                    />
                  </label>

                  <label className="flex items-center gap-1 text-[10px] text-zinc-400">
                    End
                    <input
                      type="number"
                      step="0.1"
                      min={cue.startTime + 0.1}
                      value={cue.endTime}
                      onChange={(e) => {
                        const val = Number(e.target.value);
                        if (!Number.isFinite(val)) return;
                        executeCommand(
                          {
                            type: 'UPDATE_CAPTION',
                            captionId: cue.id,
                            patch: { endTime: Math.max(cue.startTime + 0.1, val) },
                          },
                          { label: 'Edit caption end' }
                        );
                      }}
                      className="w-16 rounded border border-[#272c3d] bg-[#141721] px-1.5 py-0.5 font-mono text-[10px] text-zinc-200 focus:border-[#3b82f6] focus:outline-none"
                    />
                  </label>

                  <button
                    type="button"
                    onClick={() =>
                      executeCommand(
                        { type: 'DELETE_CAPTION', captionId: cue.id },
                        { label: 'Delete caption' }
                      )
                    }
                    title="Delete caption"
                    className="ml-auto rounded p-1 text-zinc-400 transition hover:bg-rose-500/15 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                <textarea
                  rows={2}
                  value={cue.text}
                  onChange={(e) =>
                    executeCommand(
                      {
                        type: 'UPDATE_CAPTION',
                        captionId: cue.id,
                        patch: { text: e.target.value },
                      },
                      { label: 'Edit caption text' }
                    )
                  }
                  className="w-full rounded border border-[#272c3d] bg-[#141721] px-2 py-1 text-xs text-zinc-100 focus:border-[#3b82f6] focus:outline-none"
                />
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
