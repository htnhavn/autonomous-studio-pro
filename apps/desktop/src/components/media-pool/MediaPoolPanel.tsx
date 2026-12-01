import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Film,
  Image as ImageIcon,
  Loader2,
  Music,
  Plus,
  RefreshCw,
  Trash2,
  Upload,
  Volume2,
} from 'lucide-react';
import { resolveMediaThumbnailUrl, sidecarClient } from '../../api/sidecarClient';
import { useStudioStore } from '../../store/useStudioStore';
import type { MediaAsset } from '../../types/studio';

function formatDuration(sec: number): string {
  if (!Number.isFinite(sec) || sec <= 0) return '0:00';
  const total = Math.floor(sec);
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function makeClipId(prefix = 'clip'): string {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

export const MediaPoolPanel: React.FC = () => {
  const mediaLibrary = useStudioStore((s) => s.mediaLibrary);
  const sidecarOnline = useStudioStore((s) => s.sidecarOnline);
  const document = useStudioStore((s) => s.document);
  const playheadSec = useStudioStore((s) => s.playheadSec);
  const selectedTrackId = useStudioStore((s) => s.selectedTrackId);

  const setMediaLibrary = useStudioStore((s) => s.setMediaLibrary);
  const upsertMediaAsset = useStudioStore((s) => s.upsertMediaAsset);
  const setWaveform = useStudioStore((s) => s.setWaveform);
  const executeCommand = useStudioStore((s) => s.executeCommand);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isLoadingLibrary, setIsLoadingLibrary] = useState(false);
  const [uploadingCount, setUploadingCount] = useState(0);
  const [uploadProgressLabel, setUploadProgressLabel] = useState<string | null>(null);
  const [deletingIds, setDeletingIds] = useState<Record<string, boolean>>({});
  const [brokenThumbIds, setBrokenThumbIds] = useState<Record<string, boolean>>({});
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const refreshLibrary = useCallback(async () => {
    if (!sidecarOnline) return;
    setIsLoadingLibrary(true);
    try {
      const assets = await sidecarClient.listMedia();
      setMediaLibrary(assets);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load media library');
    } finally {
      setIsLoadingLibrary(false);
    }
  }, [sidecarOnline, setMediaLibrary]);

  useEffect(() => {
    if (sidecarOnline) {
      void refreshLibrary();
    }
  }, [sidecarOnline, refreshLibrary]);

  const handleUploadFiles = useCallback(
    async (files: FileList | File[]) => {
      const list = Array.from(files);
      if (list.length === 0) return;

      if (!sidecarOnline) {
        setErrorMsg('FFmpeg Sidecar is offline. Start the sidecar (:8765) before uploading media.');
        return;
      }

      setErrorMsg(null);
      setUploadingCount(list.length);

      const failures: string[] = [];
      for (let i = 0; i < list.length; i++) {
        const file = list[i];
        setUploadProgressLabel(`Uploading ${i + 1}/${list.length}: ${file.name}`);
        try {
          const uploaded = await sidecarClient.uploadMedia(file, 'upload');
          upsertMediaAsset(uploaded);
          if (uploaded.hasAudio) {
            sidecarClient
              .getWaveform(uploaded.id)
              .then((peaks) => {
                if (peaks.length > 0) setWaveform(uploaded.id, peaks);
              })
              .catch(() => {
                // Waveform extraction is non-blocking
              });
          }
        } catch (err) {
          const reason = err instanceof Error ? err.message : 'Upload failed';
          failures.push(`${file.name}: ${reason}`);
        }
      }

      setUploadingCount(0);
      setUploadProgressLabel(null);
      if (failures.length > 0) {
        setErrorMsg(failures.join(' | '));
      }
    },
    [sidecarOnline, upsertMediaAsset, setWaveform]
  );

  const handleDrop = useCallback(
    (e: React.DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      e.stopPropagation();
      setIsDragging(false);
      if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        void handleUploadFiles(e.dataTransfer.files);
      }
    },
    [handleUploadFiles]
  );

  const handleAddToTimeline = useCallback(
    (asset: MediaAsset, audioTarget?: 'track-audio-voice' | 'track-audio-music') => {
      let targetTrackId = 'track-video-main';
      if (asset.kind === 'audio') {
        if (audioTarget) {
          targetTrackId = audioTarget;
        } else if (
          selectedTrackId === 'track-audio-voice' ||
          selectedTrackId === 'track-audio-music'
        ) {
          targetTrackId = selectedTrackId;
        } else {
          targetTrackId = 'track-audio-voice';
        }
      } else if (selectedTrackId === 'track-video-overlay') {
        targetTrackId = 'track-video-overlay';
      }

      const trackClips = document.clips.filter((c) => c.trackId === targetTrackId);
      const lastClipEnd = trackClips.reduce(
        (maxEnd, clip) => Math.max(maxEnd, clip.startTime + clip.duration),
        0
      );
      const startTime = trackClips.length > 0 ? lastClipEnd : Math.max(0, playheadSec);
      const clipDuration =
        asset.kind === 'image'
          ? 5
          : Math.max(0.5, Number.isFinite(asset.duration) && asset.duration > 0 ? asset.duration : 5);

      executeCommand(
        {
          type: 'BATCH_COMMANDS',
          commands: [
            { type: 'ADD_ASSET', asset },
            {
              type: 'ADD_CLIP',
              trackId: targetTrackId,
              clip: {
                id: makeClipId('clip'),
                assetId: asset.id,
                trackId: targetTrackId,
                kind: asset.kind,
                name: asset.name,
                startTime,
                duration: clipDuration,
                sourceStart: 0,
                sourceDuration: clipDuration,
              },
            },
          ],
        },
        { label: `Add ${asset.name} to timeline` }
      );

      if (asset.hasAudio) {
        sidecarClient
          .getWaveform(asset.id)
          .then((peaks) => {
            if (peaks.length > 0) setWaveform(asset.id, peaks);
          })
          .catch(() => {
            // Non-fatal waveform fetch error
          });
      }
    },
    [document.clips, executeCommand, playheadSec, selectedTrackId, setWaveform]
  );

  const handleDeleteAsset = useCallback(
    async (asset: MediaAsset) => {
      if (!sidecarOnline) {
        setErrorMsg('Cannot delete from sidecar while offline.');
        return;
      }
      setDeletingIds((prev) => ({ ...prev, [asset.id]: true }));
      setErrorMsg(null);
      try {
        await sidecarClient.deleteMedia(asset.id);
        executeCommand({ type: 'REMOVE_ASSET', assetId: asset.id }, { label: `Delete ${asset.name}` });
        const refreshed = await sidecarClient.listMedia();
        setMediaLibrary(refreshed);
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : `Failed to delete ${asset.name}`);
      } finally {
        setDeletingIds((prev) => {
          const next = { ...prev };
          delete next[asset.id];
          return next;
        });
      }
    },
    [executeCommand, setMediaLibrary, sidecarOnline]
  );

  return (
    <div className="flex h-full flex-col bg-[#141721] text-zinc-200">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[#272c3d] bg-[#1a1e2b] px-3 py-2">
        <div className="flex items-center gap-2">
          <Film className="h-4 w-4 text-[#00e5cc]" />
          <span className="text-xs font-semibold tracking-wide text-zinc-100">MEDIA POOL</span>
          <span className="rounded bg-[#252a3b] px-1.5 py-0.5 text-[10px] text-zinc-400">
            {mediaLibrary.length}
          </span>
        </div>
        <button
          type="button"
          onClick={() => void refreshLibrary()}
          disabled={!sidecarOnline || isLoadingLibrary}
          title="Refresh media library"
          className="flex items-center gap-1 rounded border border-[#272c3d] bg-[#141721] px-2 py-1 text-[11px] text-zinc-300 transition hover:border-[#3b82f6] hover:text-white disabled:cursor-not-allowed disabled:opacity-40"
        >
          <RefreshCw className={`h-3 w-3 ${isLoadingLibrary ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Offline / Error Banner */}
      {!sidecarOnline && (
        <div className="mx-3 mt-2 flex items-start gap-2 rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-2 text-[11px] text-amber-300">
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>Sidecar offline (:8765). Start the Python FFmpeg sidecar to upload or manage media.</span>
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
            className="text-[10px] text-rose-200 underline hover:text-white"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Upload Dropzone */}
      <div className="p-3">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-3 py-4 text-center transition ${
            isDragging
              ? 'border-[#00e5cc] bg-[#00e5cc]/10 text-[#00e5cc]'
              : 'border-[#2f364d] bg-[#0d0f14]/60 text-zinc-400 hover:border-[#3b82f6] hover:bg-[#1a1e2b]/70 hover:text-zinc-200'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept="video/*,audio/*,image/*"
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files) {
                void handleUploadFiles(e.target.files);
                e.target.value = '';
              }
            }}
          />
          {uploadingCount > 0 ? (
            <div className="flex flex-col items-center gap-1.5 text-[#00e5cc]">
              <Loader2 className="h-5 w-5 animate-spin" />
              <span className="text-xs font-medium">{uploadProgressLabel || 'Uploading...'}</span>
            </div>
          ) : (
            <>
              <Upload className="mb-1.5 h-5 w-5 text-[#3b82f6]" />
              <span className="text-xs font-medium text-zinc-200">
                Drop video, audio, or image files
              </span>
              <span className="mt-0.5 text-[10px] text-zinc-500">
                or click to browse local media
              </span>
            </>
          )}
        </div>
      </div>

      {/* Media Grid / List */}
      <div className="capcut-scroll flex-1 space-y-2 px-3 pb-3">
        {mediaLibrary.length === 0 ? (
          <div className="rounded-lg border border-[#272c3d] bg-[#0d0f14]/50 p-4 text-center text-xs text-zinc-500">
            {sidecarOnline
              ? 'No media assets uploaded yet. Drop files above to start editing.'
              : 'Connect sidecar to view uploaded project media.'}
          </div>
        ) : (
          mediaLibrary.map((asset) => {
            const isDeleting = Boolean(deletingIds[asset.id]);
            const showImageThumb =
              (asset.kind === 'video' || asset.kind === 'image') && !brokenThumbIds[asset.id];

            return (
              <div
                key={asset.id}
                className="group rounded-lg border border-[#272c3d] bg-[#0d0f14]/80 p-2 transition hover:border-[#3b82f6]/60"
              >
                <div className="flex gap-2.5">
                  {/* Thumbnail */}
                  <div className="relative h-14 w-24 shrink-0 overflow-hidden rounded border border-[#272c3d] bg-[#1a1e2b] flex items-center justify-center">
                    {showImageThumb ? (
                      <img
                        src={resolveMediaThumbnailUrl(asset.id)}
                        alt={asset.name}
                        className="h-full w-full object-cover"
                        onError={() =>
                          setBrokenThumbIds((prev) => ({ ...prev, [asset.id]: true }))
                        }
                      />
                    ) : asset.kind === 'audio' ? (
                      <Music className="h-6 w-6 text-emerald-400" />
                    ) : asset.kind === 'image' ? (
                      <ImageIcon className="h-6 w-6 text-sky-400" />
                    ) : (
                      <Film className="h-6 w-6 text-indigo-400" />
                    )}
                    <span className="absolute bottom-1 right-1 rounded bg-black/75 px-1 py-0.5 text-[9px] font-mono text-zinc-200">
                      {asset.kind === 'image' ? 'IMG' : formatDuration(asset.duration)}
                    </span>
                  </div>

                  {/* Metadata */}
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-medium text-zinc-100" title={asset.name}>
                      {asset.name}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-zinc-400">
                      <span className="rounded bg-[#1a1e2b] px-1.5 py-0.5 uppercase text-zinc-300">
                        {asset.kind}
                      </span>
                      {asset.width > 0 && asset.height > 0 && (
                        <span>
                          {asset.width}×{asset.height}
                        </span>
                      )}
                      {asset.hasAudio && (
                        <span className="inline-flex items-center gap-0.5 rounded bg-emerald-500/15 px-1.5 py-0.5 text-emerald-300">
                          <Volume2 className="h-2.5 w-2.5" />
                          Audio
                        </span>
                      )}
                      <span>{formatBytes(asset.sizeBytes)}</span>
                    </div>

                    {/* Actions */}
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      {asset.kind === 'audio' ? (
                        <>
                          <button
                            type="button"
                            onClick={() => handleAddToTimeline(asset, 'track-audio-voice')}
                            className="inline-flex items-center gap-1 rounded bg-[#3b82f6] px-2 py-1 text-[10px] font-medium text-white transition hover:bg-[#2563eb]"
                          >
                            <Plus className="h-3 w-3" />
                            <span>Add to Voice</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => handleAddToTimeline(asset, 'track-audio-music')}
                            className="inline-flex items-center gap-1 rounded border border-[#272c3d] bg-[#1a1e2b] px-2 py-1 text-[10px] font-medium text-zinc-200 transition hover:border-[#3b82f6] hover:text-white"
                          >
                            <Plus className="h-3 w-3" />
                            <span>Music</span>
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleAddToTimeline(asset)}
                          className="inline-flex items-center gap-1 rounded bg-[#3b82f6] px-2 py-1 text-[10px] font-medium text-white transition hover:bg-[#2563eb]"
                        >
                          <Plus className="h-3 w-3" />
                          <span>Add to Timeline</span>
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => void handleDeleteAsset(asset)}
                        disabled={isDeleting || !sidecarOnline}
                        title="Delete media asset"
                        className="ml-auto inline-flex items-center gap-1 rounded border border-rose-500/30 bg-rose-500/10 px-1.5 py-1 text-[10px] text-rose-300 transition hover:bg-rose-500/20 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        {isDeleting ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Trash2 className="h-3 w-3" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
