import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Film,
  Loader2,
  X,
  XCircle,
} from 'lucide-react';
import { resolveSidecarUrl, sidecarClient } from '../../api/sidecarClient';
import { computeDocumentDuration } from '../../store/trimMath';
import { useStudioStore } from '../../store/useStudioStore';
import type { RenderJob, RenderPreset } from '../../types/studio';

export interface ExportPublishModalProps {
  readonly isOpen: boolean;
  readonly onClose: () => void;
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const ExportPublishModal: React.FC<ExportPublishModalProps> = ({
  isOpen,
  onClose,
}) => {
  const document = useStudioStore((s) => s.document);
  const sidecarOnline = useStudioStore((s) => s.sidecarOnline);
  const executeCommand = useStudioStore((s) => s.executeCommand);

  const [outputName, setOutputName] = useState(document.projectName || 'export');
  const [preset, setPreset] = useState<RenderPreset>('1080p_mp4_h264');
  const [fps, setFps] = useState<24 | 30 | 60>(30);
  const [crf, setCrf] = useState<15 | 18 | 23>(18);
  const [burnCaptions, setBurnCaptions] = useState(true);

  const [job, setJob] = useState<RenderJob | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const [isCancelling, setIsCancelling] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (isOpen) {
      setOutputName(document.projectName || 'export');
    }
  }, [isOpen, document.projectName]);

  const stopPolling = () => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      stopPolling();
    };
  }, []);

  useEffect(() => {
    if (!job || (job.status !== 'queued' && job.status !== 'running')) {
      stopPolling();
      return;
    }

    stopPolling();
    pollTimerRef.current = setInterval(() => {
      void sidecarClient
        .getRenderJob(job.jobId)
        .then((updated) => {
          setJob(updated);
          if (
            updated.status === 'completed' ||
            updated.status === 'failed' ||
            updated.status === 'cancelled'
          ) {
            stopPolling();
          }
        })
        .catch((err) => {
          setErrorMsg(err instanceof Error ? err.message : 'Failed to poll render job');
          stopPolling();
        });
    }, 500);

    return () => stopPolling();
  }, [job?.jobId, job?.status]);

  const timelineDuration = useMemo(() => computeDocumentDuration(document), [document]);
  const isTimelineEmpty =
    document.clips.length === 0 && document.captions.length === 0;
  const isJobActive = job?.status === 'queued' || job?.status === 'running';

  if (!isOpen) return null;

  const handleStartExport = async () => {
    if (isTimelineEmpty || !sidecarOnline || isJobActive) return;
    setIsStarting(true);
    setErrorMsg(null);
    setJob(null);

    try {
      const created = await sidecarClient.createRenderJob({
        snapshot: document,
        preset,
        fps,
        crf,
        burnCaptions,
        outputName: outputName.trim() || undefined,
      });
      setJob(created);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to start FFmpeg render job');
    } finally {
      setIsStarting(false);
    }
  };

  const handleCancelJob = async () => {
    if (!job) return;
    setIsCancelling(true);
    try {
      const updated = await sidecarClient.cancelRenderJob(job.jobId);
      setJob(updated);
      stopPolling();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to cancel render job');
    } finally {
      setIsCancelling(false);
    }
  };

  const progressPct = job ? Math.max(0, Math.min(100, Math.round(job.progress * 100))) : 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden rounded-xl border border-[#272c3d] bg-[#141721] text-zinc-200 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#272c3d] bg-[#1a1e2b] px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <Film className="h-5 w-5 text-[#00e5cc]" />
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">Export Video (FFmpeg)</h2>
              <p className="text-[11px] text-zinc-400">
                {document.clips.length} clip(s) • {document.captions.length} caption(s) •{' '}
                {timelineDuration.toFixed(2)}s total
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-400 transition hover:bg-[#252a3b] hover:text-white"
            aria-label="Close export modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="capcut-scroll flex-1 space-y-4 p-5">
          {!sidecarOnline && (
            <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2.5 text-xs text-amber-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                FFmpeg Sidecar is offline (:8765). Start the sidecar service to render MP4 output.
              </span>
            </div>
          )}

          {isTimelineEmpty && (
            <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2.5 text-xs text-amber-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>Timeline is empty. Add at least one clip or caption before exporting.</span>
            </div>
          )}

          {errorMsg && (
            <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2.5 text-xs text-rose-300">
              <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span className="break-words">{errorMsg}</span>
            </div>
          )}

          {/* Render Settings */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="block sm:col-span-2">
              <span className="mb-1 block text-[11px] font-medium text-zinc-400">
                Output Filename
              </span>
              <input
                type="text"
                value={outputName}
                onChange={(e) => setOutputName(e.target.value)}
                disabled={isJobActive}
                placeholder="my-video"
                className="w-full rounded-lg border border-[#272c3d] bg-[#0d0f14] px-3 py-2 text-xs text-zinc-100 focus:border-[#3b82f6] focus:outline-none disabled:opacity-50"
              />
            </label>

            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-zinc-400">
                Resolution Preset
              </span>
              <select
                value={preset}
                onChange={(e) => setPreset(e.target.value as RenderPreset)}
                disabled={isJobActive}
                className="w-full rounded-lg border border-[#272c3d] bg-[#0d0f14] px-3 py-2 text-xs text-zinc-100 focus:border-[#3b82f6] focus:outline-none disabled:opacity-50"
              >
                <option value="1080p_mp4_h264">1080p MP4 (H.264)</option>
                <option value="720p_mp4_h264">720p MP4 (H.264)</option>
                <option value="vertical_1080x1920">Vertical 1080×1920 (9:16)</option>
                <option value="custom">Custom (Project Canvas)</option>
              </select>
            </label>

            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-zinc-400">
                Frame Rate (FPS)
              </span>
              <select
                value={fps}
                onChange={(e) => setFps(Number(e.target.value) as 24 | 30 | 60)}
                disabled={isJobActive}
                className="w-full rounded-lg border border-[#272c3d] bg-[#0d0f14] px-3 py-2 text-xs text-zinc-100 focus:border-[#3b82f6] focus:outline-none disabled:opacity-50"
              >
                <option value={24}>24 fps (Cinema)</option>
                <option value={30}>30 fps (Standard)</option>
                <option value={60}>60 fps (Smooth)</option>
              </select>
            </label>

            <label className="block sm:col-span-2">
              <span className="mb-1 block text-[11px] font-medium text-zinc-400">
                Quality (CRF)
              </span>
              <select
                value={crf}
                onChange={(e) => setCrf(Number(e.target.value) as 15 | 18 | 23)}
                disabled={isJobActive}
                className="w-full rounded-lg border border-[#272c3d] bg-[#0d0f14] px-3 py-2 text-xs text-zinc-100 focus:border-[#3b82f6] focus:outline-none disabled:opacity-50"
              >
                <option value={15}>CRF 15 • High Quality</option>
                <option value={18}>CRF 18 • Standard</option>
                <option value={23}>CRF 23 • Compact File</option>
              </select>
            </label>
          </div>

          {/* Toggles */}
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <label className="flex cursor-pointer items-center justify-between rounded-lg border border-[#272c3d] bg-[#0d0f14] px-3 py-2.5 text-xs">
              <span className="text-zinc-200">Burn Captions</span>
              <input
                type="checkbox"
                checked={burnCaptions}
                disabled={isJobActive}
                onChange={(e) => setBurnCaptions(e.target.checked)}
                className="h-4 w-4 accent-[#00e5cc]"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-between rounded-lg border border-[#272c3d] bg-[#0d0f14] px-3 py-2.5 text-xs">
              <span className="text-zinc-200">Audio Auto-Ducking</span>
              <input
                type="checkbox"
                checked={document.audioMix.autoDucking}
                disabled={isJobActive}
                onChange={(e) =>
                  executeCommand(
                    {
                      type: 'SET_AUDIO_MIX',
                      audioMix: { autoDucking: e.target.checked },
                    },
                    { label: 'Toggle Auto-Ducking' }
                  )
                }
                className="h-4 w-4 accent-[#00e5cc]"
              />
            </label>
          </div>

          {/* Render Job Progress / Result */}
          {job && (
            <div className="rounded-lg border border-[#272c3d] bg-[#0d0f14] p-3.5 space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-zinc-200">
                  Render Status:{' '}
                  <span className="uppercase text-[#00e5cc]">{job.status}</span>
                </span>
                <span className="font-mono text-[11px] text-zinc-400">
                  {job.currentTimeSec.toFixed(1)}s / {job.totalDurationSec.toFixed(1)}s ({progressPct}
                  %)
                </span>
              </div>

              <div className="h-2 w-full overflow-hidden rounded-full bg-[#1a1e2b]">
                <div
                  className={`h-full transition-all duration-200 ${
                    job.status === 'failed'
                      ? 'bg-rose-500'
                      : job.status === 'cancelled'
                        ? 'bg-amber-500'
                        : 'bg-[#00e5cc]'
                  }`}
                  style={{ width: `${progressPct}%` }}
                />
              </div>

              {job.error && (
                <div className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-[11px] text-rose-300">
                  {job.error}
                </div>
              )}

              {job.status === 'completed' && job.qcReport && (
                <div className="space-y-2 rounded border border-emerald-500/30 bg-emerald-500/5 p-3 text-[11px]">
                  <div className="flex items-center gap-1.5 font-semibold text-emerald-300">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>Technical QC Report</span>
                  </div>
                  <div className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-zinc-300">
                    <div>Video: {job.qcReport.videoCodec ?? 'none'}</div>
                    <div>Audio: {job.qcReport.audioCodec ?? 'none'}</div>
                    <div>
                      Resolution: {job.qcReport.width}×{job.qcReport.height}
                    </div>
                    <div>Duration: {job.qcReport.durationSec.toFixed(2)}s</div>
                    <div>Size: {formatBytes(job.qcReport.fileSizeBytes)}</div>
                    <div>
                      Mean Vol:{' '}
                      {job.qcReport.meanVolumeDb !== null
                        ? `${job.qcReport.meanVolumeDb.toFixed(1)} dB`
                        : 'N/A'}
                    </div>
                  </div>

                  {job.qcReport.warnings.length > 0 && (
                    <div className="mt-1 space-y-1 text-amber-300">
                      {job.qcReport.warnings.map((w, idx) => (
                        <div key={idx}>• {w}</div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {job.status === 'completed' && job.outputUrl && (
                <a
                  href={resolveSidecarUrl(job.outputUrl)}
                  download
                  className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
                >
                  <Download className="h-4 w-4" />
                  <span>Download MP4</span>
                </a>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2.5 border-t border-[#272c3d] bg-[#1a1e2b] px-5 py-3">
          {isJobActive && job ? (
            <button
              type="button"
              onClick={() => void handleCancelJob()}
              disabled={isCancelling}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-4 py-2 text-xs font-medium text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-50"
            >
              {isCancelling ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <XCircle className="h-3.5 w-3.5" />
              )}
              <span>Cancel Export</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-[#272c3d] bg-[#141721] px-4 py-2 text-xs font-medium text-zinc-300 transition hover:border-zinc-500 hover:text-white"
            >
              Close
            </button>
          )}

          <button
            type="button"
            onClick={() => void handleStartExport()}
            disabled={!sidecarOnline || isTimelineEmpty || isStarting || isJobActive}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#3b82f6] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#2563eb] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {isStarting || isJobActive ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Rendering...</span>
              </>
            ) : (
              <>
                <Film className="h-3.5 w-3.5" />
                <span>Start FFmpeg Export</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
};
