import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  Mic,
  Scissors,
  Search,
  Sparkles,
  Video,
  Wand2,
} from 'lucide-react';
import { sidecarClient } from '../../api/sidecarClient';
import { useStudioStore } from '../../store/useStudioStore';
import type { BrollCandidate, MediaAsset } from '../../types/studio';

function makeClipId(prefix: string): string {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

export const AiAssistantPanel: React.FC = () => {
  const capabilities = useStudioStore((s) => s.capabilities);
  const sidecarOnline = useStudioStore((s) => s.sidecarOnline);
  const document = useStudioStore((s) => s.document);
  const playheadSec = useStudioStore((s) => s.playheadSec);
  const selectedClipIds = useStudioStore((s) => s.selectedClipIds);

  const executeCommand = useStudioStore((s) => s.executeCommand);
  const upsertMediaAsset = useStudioStore((s) => s.upsertMediaAsset);
  const setWaveform = useStudioStore((s) => s.setWaveform);
  const setPlayheadSec = useStudioStore((s) => s.setPlayheadSec);

  // Script-to-Timeline state
  const [scriptText, setScriptText] = useState('');
  const [scriptVoice, setScriptVoice] = useState('');
  const [includeBroll, setIncludeBroll] = useState(true);
  const [scriptLoading, setScriptLoading] = useState(false);
  const [scriptSummary, setScriptSummary] = useState<string | null>(null);

  // TTS Voiceover state
  const [ttsText, setTtsText] = useState('');
  const [ttsEngine, setTtsEngine] = useState<'auto' | 'edge-tts' | 'macos-say'>('auto');
  const [ttsVoice, setTtsVoice] = useState('');
  const [ttsLoading, setTtsLoading] = useState(false);
  const [ttsSummary, setTtsSummary] = useState<string | null>(null);

  // Auto-Cut Silences state
  const [silenceLoading, setSilenceLoading] = useState(false);
  const [silenceSummary, setSilenceSummary] = useState<string | null>(null);

  // B-Roll Search & Import state
  const [brollQuery, setBrollQuery] = useState('');
  const [brollMediaType, setBrollMediaType] = useState<'all' | 'image' | 'video'>('all');
  const [brollLoading, setBrollLoading] = useState(false);
  const [brollResults, setBrollResults] = useState<BrollCandidate[]>([]);
  const [importingUrl, setImportingUrl] = useState<string | null>(null);

  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const selectedClip = useMemo(
    () => document.clips.find((c) => c.id === selectedClipIds[0]) ?? null,
    [document.clips, selectedClipIds]
  );

  const selectedClipAsset = useMemo(
    () => (selectedClip ? document.assets[selectedClip.assetId] ?? null : null),
    [document.assets, selectedClip]
  );

  const selectedClipHasAudio = Boolean(
    selectedClip && (selectedClip.kind === 'audio' || selectedClipAsset?.hasAudio)
  );

  const fetchWaveformsForAssets = (assets: MediaAsset[]) => {
    for (const asset of assets) {
      if (asset.hasAudio || asset.kind === 'audio') {
        sidecarClient
          .getWaveform(asset.id)
          .then((peaks) => {
            if (peaks.length > 0) setWaveform(asset.id, peaks);
          })
          .catch(() => {
            // Non-blocking waveform fetch
          });
      }
    }
  };

  const handleScriptToTimeline = async () => {
    const trimmed = scriptText.trim();
    if (!trimmed) {
      setErrorMsg('Please enter a script before generating a timeline.');
      return;
    }
    if (!sidecarOnline) {
      setErrorMsg('Sidecar is offline (:8765).');
      return;
    }

    setScriptLoading(true);
    setErrorMsg(null);
    setScriptSummary(null);
    try {
      const res = await sidecarClient.scriptToTimeline({
        script: trimmed,
        voice: scriptVoice.trim() || undefined,
        includeBroll,
      });

      for (const asset of res.assets) {
        upsertMediaAsset(asset);
      }

      executeCommand(
        { type: 'BATCH_COMMANDS', commands: res.commands },
        { label: 'AI Script to Timeline' }
      );

      fetchWaveformsForAssets(res.assets);
      setPlayheadSec(0);
      setScriptSummary(
        `Built timeline (${res.duration.toFixed(1)}s) via ${res.engineUsed} • timing: ${res.timingSource}`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Script-to-Timeline failed');
    } finally {
      setScriptLoading(false);
    }
  };

  const handleGenerateTts = async () => {
    const trimmed = ttsText.trim();
    if (!trimmed) {
      setErrorMsg('Enter voiceover text to synthesize.');
      return;
    }
    if (!sidecarOnline) {
      setErrorMsg('Sidecar is offline (:8765).');
      return;
    }

    setTtsLoading(true);
    setErrorMsg(null);
    setTtsSummary(null);
    try {
      const res = await sidecarClient.synthesizeTts({
        text: trimmed,
        engine: ttsEngine === 'auto' ? undefined : ttsEngine,
        voice: ttsVoice.trim() || undefined,
      });

      upsertMediaAsset(res.asset);
      const dur = Math.max(0.5, res.asset.duration || 2);
      executeCommand(
        {
          type: 'BATCH_COMMANDS',
          commands: [
            { type: 'ADD_ASSET', asset: res.asset },
            {
              type: 'ADD_CLIP',
              trackId: 'track-audio-voice',
              clip: {
                id: makeClipId('tts'),
                assetId: res.asset.id,
                trackId: 'track-audio-voice',
                kind: 'audio',
                name: res.asset.name,
                startTime: Math.max(0, playheadSec),
                duration: dur,
                sourceStart: 0,
                sourceDuration: dur,
              },
            },
          ],
        },
        { label: 'Add TTS Voiceover' }
      );

      fetchWaveformsForAssets([res.asset]);
      setTtsSummary(
        `Added ${dur.toFixed(1)}s voiceover (${res.engineUsed}) at ${playheadSec.toFixed(1)}s`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'TTS synthesis failed');
    } finally {
      setTtsLoading(false);
    }
  };

  const handleAutoCutSilences = async () => {
    if (!selectedClip || !selectedClipHasAudio) {
      setErrorMsg('Select a clip with audio on the timeline first.');
      return;
    }
    if (!sidecarOnline) {
      setErrorMsg('Sidecar is offline (:8765).');
      return;
    }

    setSilenceLoading(true);
    setErrorMsg(null);
    setSilenceSummary(null);
    try {
      const res = await sidecarClient.detectSilences({ assetId: selectedClip.assetId });
      if (!res.keepRanges || res.keepRanges.length === 0) {
        setSilenceSummary('No speech segments found to keep.');
        return;
      }

      executeCommand(
        {
          type: 'APPLY_KEEP_RANGES',
          clipId: selectedClip.id,
          keepRanges: res.keepRanges,
          closeGaps: true,
        },
        { label: 'Auto-Cut Silences' }
      );

      const totalRemoved = res.silences.reduce((sum, s) => sum + s.duration, 0);
      setSilenceSummary(
        `Removed ${res.silences.length} silence(s) (${totalRemoved.toFixed(2)}s cut), kept ${res.keepRanges.length} segment(s).`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Silence detection failed');
    } finally {
      setSilenceLoading(false);
    }
  };

  const handleSearchBroll = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = brollQuery.trim();
    if (!q) return;
    if (!sidecarOnline) {
      setErrorMsg('Sidecar is offline (:8765).');
      return;
    }

    setBrollLoading(true);
    setErrorMsg(null);
    try {
      const results = await sidecarClient.searchBroll(q, brollMediaType, 8);
      setBrollResults(results);
      if (results.length === 0) {
        setErrorMsg(`No B-Roll results found for "${q}".`);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'B-Roll search failed');
    } finally {
      setBrollLoading(false);
    }
  };

  const handleImportBroll = async (candidate: BrollCandidate) => {
    if (!sidecarOnline) {
      setErrorMsg('Sidecar is offline (:8765).');
      return;
    }

    setImportingUrl(candidate.url);
    setErrorMsg(null);
    try {
      const asset = await sidecarClient.importBroll({
        url: candidate.url,
        title: candidate.title,
        kind: candidate.kind,
      });

      upsertMediaAsset(asset);
      const dur =
        asset.kind === 'image'
          ? 4
          : Math.max(1, Number.isFinite(asset.duration) && asset.duration > 0 ? asset.duration : 4);

      executeCommand(
        {
          type: 'BATCH_COMMANDS',
          commands: [
            { type: 'ADD_ASSET', asset },
            {
              type: 'ADD_CLIP',
              trackId: 'track-video-overlay',
              clip: {
                id: makeClipId('broll'),
                assetId: asset.id,
                trackId: 'track-video-overlay',
                kind: asset.kind,
                name: asset.name,
                startTime: Math.max(0, playheadSec),
                duration: dur,
                sourceStart: 0,
                sourceDuration: dur,
              },
            },
          ],
        },
        { label: `Import B-Roll: ${candidate.title}` }
      );

      fetchWaveformsForAssets([asset]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : `Failed to import ${candidate.title}`);
    } finally {
      setImportingUrl(null);
    }
  };

  const renderBadge = (label: string, available: boolean) => (
    <span
      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium ${
        available
          ? 'border border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
          : 'border border-zinc-700 bg-zinc-800/60 text-zinc-500'
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${available ? 'bg-emerald-400' : 'bg-zinc-500'}`}
      />
      {label}
    </span>
  );

  return (
    <div className="flex h-full flex-col bg-[#141721] text-zinc-200">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[#272c3d] bg-[#1a1e2b] px-3 py-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[#00e5cc]" />
          <span className="text-xs font-semibold tracking-wide text-zinc-100">AI ASSISTANT</span>
        </div>
        <span
          className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
            sidecarOnline ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/15 text-rose-300'
          }`}
        >
          {sidecarOnline ? 'Sidecar Online' : 'Offline'}
        </span>
      </div>

      {/* Live Capabilities Badges */}
      <div className="flex flex-wrap gap-1.5 border-b border-[#272c3d] bg-[#0d0f14]/60 px-3 py-2">
        {renderBadge('edge-tts', Boolean(capabilities?.tts.edgeTts))}
        {renderBadge('macos-say', Boolean(capabilities?.tts.macosSay))}
        {renderBadge('Whisper ASR', Boolean(capabilities?.asr.fasterWhisper))}
        {renderBadge('Wikimedia B-Roll', Boolean(capabilities?.broll.wikimedia))}
        {renderBadge('Pexels', Boolean(capabilities?.broll.pexels))}
        {renderBadge('FFmpeg Silence', Boolean(capabilities?.silenceDetect.ffmpeg))}
      </div>

      {errorMsg && (
        <div className="mx-3 mt-2 flex items-start justify-between gap-2 rounded border border-rose-500/40 bg-rose-500/10 px-2.5 py-2 text-[11px] text-rose-300">
          <div className="flex items-start gap-1.5">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span className="break-words">{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={() => setErrorMsg(null)}
            className="text-[10px] text-rose-200 underline"
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="capcut-scroll flex-1 space-y-3 p-3">
        {/* 1. Script to Timeline */}
        <section className="rounded-lg border border-[#272c3d] bg-[#0d0f14]/70 p-2.5">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-zinc-100">
            <Wand2 className="h-3.5 w-3.5 text-[#00e5cc]" />
            <span>Script-to-Timeline</span>
          </div>
          <textarea
            rows={3}
            value={scriptText}
            onChange={(e) => setScriptText(e.target.value)}
            placeholder="Write narration script to synthesize voiceover, fetch B-Roll, and generate timed captions..."
            className="w-full rounded border border-[#272c3d] bg-[#141721] px-2 py-1.5 text-xs text-zinc-100 placeholder-zinc-500 focus:border-[#3b82f6] focus:outline-none"
          />
          <div className="mt-2 flex items-center gap-2">
            <input
              type="text"
              value={scriptVoice}
              onChange={(e) => setScriptVoice(e.target.value)}
              placeholder="Voice (optional, e.g. en-US-AriaNeural)"
              className="min-w-0 flex-1 rounded border border-[#272c3d] bg-[#141721] px-2 py-1 text-[11px] text-zinc-200 placeholder-zinc-500 focus:border-[#3b82f6] focus:outline-none"
            />
            <label className="flex cursor-pointer items-center gap-1 text-[11px] text-zinc-300">
              <input
                type="checkbox"
                checked={includeBroll}
                onChange={(e) => setIncludeBroll(e.target.checked)}
                className="accent-[#00e5cc]"
              />
              B-Roll
            </label>
          </div>
          <button
            type="button"
            onClick={() => void handleScriptToTimeline()}
            disabled={!sidecarOnline || scriptLoading}
            className="mt-2 flex w-full items-center justify-center gap-1.5 rounded bg-[#3b82f6] px-3 py-1.5 text-xs font-medium text-white transition hover:bg-[#2563eb] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {scriptLoading ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Building Timeline...</span>
              </>
            ) : (
              <>
                <Wand2 className="h-3.5 w-3.5" />
                <span>Generate Timeline</span>
              </>
            )}
          </button>
          {scriptSummary && (
            <div className="mt-2 flex items-center gap-1.5 text-[11px] text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span>{scriptSummary}</span>
            </div>
          )}
        </section>

        {/* 2. TTS Voiceover Generator */}
        <section className="rounded-lg border border-[#272c3d] bg-[#0d0f14]/70 p-2.5">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-zinc-100">
            <Mic className="h-3.5 w-3.5 text-emerald-400" />
            <span>TTS Voiceover Generator</span>
          </div>
          <textarea
            rows={2}
            value={ttsText}
            onChange={(e) => setTtsText(e.target.value)}
            placeholder="Line of dialogue or voiceover to insert at playhead..."
            className="w-full rounded border border-[#272c3d] bg-[#141721] px-2 py-1.5 text-xs text-zinc-100 placeholder-zinc-500 focus:border-[#3b82f6] focus:outline-none"
          />
          <div className="mt-2 grid grid-cols-2 gap-2">
            <select
              value={ttsEngine}
              onChange={(e) => setTtsEngine(e.target.value as 'auto' | 'edge-tts' | 'macos-say')}
              className="rounded border border-[#272c3d] bg-[#141721] px-2 py-1 text-[11px] text-zinc-200 focus:border-[#3b82f6] focus:outline-none"
            >
              <option value="auto">Engine: Auto</option>
              <option value="edge-tts">edge-tts</option>
              <option value="macos-say">macos-say</option>
            </select>
            <input
              type="text"
              value={ttsVoice}
              onChange={(e) => setTtsVoice(e.target.value)}
              placeholder="Voice (optional)"
              className="rounded border border-[#272c3d] bg-[#141721] px-2 py-1 text-[11px] text-zinc-200 placeholder-zinc-500 focus:border-[#3b82f6] focus:outline-none"
            />
          </div>
          <button
            type="button"
            onClick={() => void handleGenerateTts()}
            disabled={!sidecarOnline || ttsLoading}
            className="mt-2 flex w-full items-center justify-center gap-1.5 rounded border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-200 transition hover:bg-emerald-500/25 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {ttsLoading ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Synthesizing...</span>
              </>
            ) : (
              <>
                <Mic className="h-3.5 w-3.5" />
                <span>Synthesize & Add to Voice Track</span>
              </>
            )}
          </button>
          {ttsSummary && (
            <div className="mt-2 flex items-center gap-1.5 text-[11px] text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span>{ttsSummary}</span>
            </div>
          )}
        </section>

        {/* 3. Auto-Cut Silences */}
        <section className="rounded-lg border border-[#272c3d] bg-[#0d0f14]/70 p-2.5">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-zinc-100">
            <Scissors className="h-3.5 w-3.5 text-amber-400" />
            <span>Auto-Cut Silences</span>
          </div>
          <p className="mb-2 text-[11px] text-zinc-400">
            {selectedClip && selectedClipHasAudio
              ? `Selected: ${selectedClip.name} (${selectedClip.duration.toFixed(1)}s)`
              : 'Select a timeline clip with audio to detect & remove dead air.'}
          </p>
          <button
            type="button"
            onClick={() => void handleAutoCutSilences()}
            disabled={!sidecarOnline || !selectedClipHasAudio || silenceLoading}
            className="flex w-full items-center justify-center gap-1.5 rounded border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-200 transition hover:bg-amber-500/25 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {silenceLoading ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Analyzing Audio...</span>
              </>
            ) : (
              <>
                <Scissors className="h-3.5 w-3.5" />
                <span>Remove Silences & Close Gaps</span>
              </>
            )}
          </button>
          {silenceSummary && (
            <div className="mt-2 flex items-center gap-1.5 text-[11px] text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span>{silenceSummary}</span>
            </div>
          )}
        </section>

        {/* 4. Real B-Roll Search & Import */}
        <section className="rounded-lg border border-[#272c3d] bg-[#0d0f14]/70 p-2.5">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-zinc-100">
            <Video className="h-3.5 w-3.5 text-sky-400" />
            <span>B-Roll Search & Import</span>
          </div>
          <form onSubmit={(e) => void handleSearchBroll(e)} className="flex gap-1.5">
            <input
              type="text"
              value={brollQuery}
              onChange={(e) => setBrollQuery(e.target.value)}
              placeholder="Search Wikimedia / Pexels..."
              className="min-w-0 flex-1 rounded border border-[#272c3d] bg-[#141721] px-2 py-1 text-xs text-zinc-100 placeholder-zinc-500 focus:border-[#3b82f6] focus:outline-none"
            />
            <select
              value={brollMediaType}
              onChange={(e) => setBrollMediaType(e.target.value as 'all' | 'image' | 'video')}
              className="rounded border border-[#272c3d] bg-[#141721] px-1.5 py-1 text-[11px] text-zinc-200 focus:border-[#3b82f6] focus:outline-none"
            >
              <option value="all">All</option>
              <option value="image">Image</option>
              <option value="video">Video</option>
            </select>
            <button
              type="submit"
              disabled={!sidecarOnline || brollLoading || !brollQuery.trim()}
              className="inline-flex items-center gap-1 rounded bg-[#3b82f6] px-2.5 py-1 text-xs font-medium text-white transition hover:bg-[#2563eb] disabled:cursor-not-allowed disabled:opacity-40"
            >
              {brollLoading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Search className="h-3.5 w-3.5" />
              )}
            </button>
          </form>

          {brollResults.length > 0 && (
            <div className="mt-2.5 space-y-2">
              {brollResults.map((item) => {
                const isImporting = importingUrl === item.url;
                return (
                  <div
                    key={item.url}
                    className="flex items-center gap-2 rounded border border-[#272c3d] bg-[#141721] p-1.5"
                  >
                    {item.previewUrl ? (
                      <img
                        src={item.previewUrl}
                        alt={item.title}
                        className="h-11 w-16 shrink-0 rounded object-cover"
                      />
                    ) : (
                      <div className="flex h-11 w-16 shrink-0 items-center justify-center rounded bg-[#1a1e2b] text-[10px] uppercase text-zinc-400">
                        {item.kind}
                      </div>
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[11px] font-medium text-zinc-100" title={item.title}>
                        {item.title}
                      </div>
                      <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-zinc-400">
                        <span className="uppercase">{item.kind}</span>
                        <span>•</span>
                        <span className="truncate">{item.source}</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleImportBroll(item)}
                      disabled={isImporting || !sidecarOnline}
                      className="shrink-0 rounded bg-[#00e5cc]/15 border border-[#00e5cc]/40 px-2 py-1 text-[10px] font-medium text-[#00e5cc] transition hover:bg-[#00e5cc]/25 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {isImporting ? (
                        <Loader2 className="h-3 w-3 animate-spin" />
                      ) : (
                        'Import & Add'
                      )}
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
