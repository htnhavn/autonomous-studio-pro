/**
 * @file ClipInspector.tsx
 * @description Transaction-wrapped Clip Inspector for timing, 2.5D transform, speed, and audio mixing.
 */

import React, { useCallback } from 'react';
import { RotateCcw, Sliders, Volume2, VolumeX } from 'lucide-react';
import { MIN_CLIP_DURATION } from '../../store/trimMath';
import { useStudioStore } from '../../store/useStudioStore';
import { DEFAULT_TRANSFORM, type ClipAudioSettings } from '../../types/studio';

export const ClipInspector: React.FC = () => {
  const document = useStudioStore((s) => s.document);
  const selectedClipIds = useStudioStore((s) => s.selectedClipIds);

  const executeCommand = useStudioStore((s) => s.executeCommand);
  const beginTransaction = useStudioStore((s) => s.beginTransaction);
  const commitTransaction = useStudioStore((s) => s.commitTransaction);

  const clip = document.clips.find((c) => c.id === selectedClipIds[0]) ?? null;
  const asset = clip ? document.assets[clip.assetId] : undefined;

  const startTx = useCallback(
    (label: string) => () => {
      beginTransaction(label);
    },
    [beginTransaction]
  );

  const endTx = useCallback(
    (label: string) => () => {
      commitTransaction(label);
    },
    [commitTransaction]
  );

  if (!clip) {
    return (
      <div className="flex flex-col items-center justify-center h-full px-6 text-center text-zinc-400">
        <Sliders className="w-7 h-7 text-zinc-600 mb-2.5" />
        <p className="text-xs font-medium text-zinc-300">No Clip Selected</p>
        <p className="text-[11px] text-zinc-500 mt-1">
          Click a clip on the timeline to inspect timing, transform, speed, and audio settings.
        </p>
      </div>
    );
  }

  const isVisual = clip.kind !== 'audio';
  const hasAudio =
    clip.kind === 'audio' ||
    (clip.kind === 'video' && (asset ? asset.hasAudio : true));

  const uniformScale = Number(((clip.transform.scaleX + clip.transform.scaleY) / 2).toFixed(2));

  return (
    <div className="capcut-scroll h-full p-3 space-y-4 text-xs">
      {/* General Section */}
      <section className="space-y-2.5">
        <div className="flex items-center justify-between">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
            Clip Properties
          </h3>
          <label className="flex items-center gap-1.5 cursor-pointer text-[11px] text-zinc-300">
            <input
              type="checkbox"
              checked={clip.enabled}
              onChange={(e) =>
                executeCommand(
                  { type: 'UPDATE_CLIP', clipId: clip.id, patch: { enabled: e.target.checked } },
                  { label: 'Toggle clip enabled' }
                )
              }
              className="accent-[#00e5cc] rounded"
            />
            <span>Enabled</span>
          </label>
        </div>

        <div className="space-y-1">
          <label className="block text-[11px] text-zinc-400">Name</label>
          <input
            type="text"
            value={clip.name}
            onFocus={startTx('Rename clip')}
            onChange={(e) =>
              executeCommand(
                { type: 'UPDATE_CLIP', clipId: clip.id, patch: { name: e.target.value } },
                { recordHistory: false }
              )
            }
            onBlur={endTx('Rename clip')}
            className="w-full px-2.5 py-1.5 rounded bg-[#141824] border border-[#262c3f] text-zinc-100 focus:outline-none focus:border-[#00e5cc]"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <label className="block text-[11px] text-zinc-400">Start (s)</label>
            <input
              type="number"
              min={0}
              step={0.05}
              value={Number(clip.startTime.toFixed(2))}
              onFocus={startTx('Edit start time')}
              onChange={(e) => {
                const val = Number(e.target.value);
                if (!Number.isFinite(val)) return;
                executeCommand(
                  { type: 'UPDATE_CLIP', clipId: clip.id, patch: { startTime: Math.max(0, val) } },
                  { recordHistory: false }
                );
              }}
              onBlur={endTx('Edit start time')}
              className="w-full px-2 py-1 rounded bg-[#141824] border border-[#262c3f] font-mono text-zinc-100 focus:outline-none focus:border-[#00e5cc]"
            />
          </div>
          <div className="space-y-1">
            <label className="block text-[11px] text-zinc-400">Duration (s)</label>
            <input
              type="number"
              min={MIN_CLIP_DURATION}
              step={0.05}
              value={Number(clip.duration.toFixed(2))}
              onFocus={startTx('Edit duration')}
              onChange={(e) => {
                const val = Number(e.target.value);
                if (!Number.isFinite(val)) return;
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: { duration: Math.max(MIN_CLIP_DURATION, val) },
                  },
                  { recordHistory: false }
                );
              }}
              onBlur={endTx('Edit duration')}
              className="w-full px-2 py-1 rounded bg-[#141824] border border-[#262c3f] font-mono text-zinc-100 focus:outline-none focus:border-[#00e5cc]"
            />
          </div>
        </div>
      </section>

      {/* Speed Section */}
      <section className="pt-3 border-t border-[#1e2332] space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
            Speed
          </h3>
          <span className="font-mono text-[11px] text-[#00e5cc]">{clip.speed.toFixed(2)}x</span>
        </div>
        <input
          type="range"
          min={0.25}
          max={4}
          step={0.05}
          value={clip.speed}
          onPointerDown={startTx('Adjust speed')}
          onChange={(e) =>
            executeCommand(
              { type: 'UPDATE_CLIP', clipId: clip.id, patch: { speed: Number(e.target.value) } },
              { recordHistory: false }
            )
          }
          onPointerUp={endTx('Adjust speed')}
          onPointerCancel={endTx('Adjust speed')}
          className="w-full"
        />
      </section>

      {/* Transform Section (Visual Clips) */}
      {isVisual && (
        <section className="pt-3 border-t border-[#1e2332] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
              Transform
            </h3>
            <button
              type="button"
              onClick={() =>
                executeCommand(
                  { type: 'UPDATE_CLIP', clipId: clip.id, patch: { transform: DEFAULT_TRANSFORM } },
                  { label: 'Reset transform' }
                )
              }
              className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#181c28] hover:bg-[#23293a] text-[11px] text-zinc-300 border border-[#293044]"
            >
              <RotateCcw className="w-3 h-3" />
              <span>Reset</span>
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1">
              <label className="block text-[11px] text-zinc-400">Position X</label>
              <input
                type="number"
                step={1}
                value={Math.round(clip.transform.x)}
                onFocus={startTx('Edit X position')}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  if (!Number.isFinite(val)) return;
                  executeCommand(
                    { type: 'UPDATE_CLIP', clipId: clip.id, patch: { transform: { x: val } } },
                    { recordHistory: false }
                  );
                }}
                onBlur={endTx('Edit X position')}
                className="w-full px-2 py-1 rounded bg-[#141824] border border-[#262c3f] font-mono text-zinc-100 focus:outline-none focus:border-[#00e5cc]"
              />
            </div>
            <div className="space-y-1">
              <label className="block text-[11px] text-zinc-400">Position Y</label>
              <input
                type="number"
                step={1}
                value={Math.round(clip.transform.y)}
                onFocus={startTx('Edit Y position')}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  if (!Number.isFinite(val)) return;
                  executeCommand(
                    { type: 'UPDATE_CLIP', clipId: clip.id, patch: { transform: { y: val } } },
                    { recordHistory: false }
                  );
                }}
                onBlur={endTx('Edit Y position')}
                className="w-full px-2 py-1 rounded bg-[#141824] border border-[#262c3f] font-mono text-zinc-100 focus:outline-none focus:border-[#00e5cc]"
              />
            </div>
          </div>

          {/* Uniform Scale Helper */}
          <div className="space-y-1">
            <div className="flex justify-between text-[11px]">
              <span className="text-zinc-400">Uniform Scale</span>
              <span className="font-mono text-zinc-200">{uniformScale.toFixed(2)}x</span>
            </div>
            <input
              type="range"
              min={0.1}
              max={3}
              step={0.01}
              value={uniformScale}
              onPointerDown={startTx('Scale clip')}
              onChange={(e) => {
                const v = Number(e.target.value);
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: { transform: { scaleX: v, scaleY: v } },
                  },
                  { recordHistory: false }
                );
              }}
              onPointerUp={endTx('Scale clip')}
              onPointerCancel={endTx('Scale clip')}
              className="w-full"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1">
              <div className="flex justify-between text-[11px]">
                <span className="text-zinc-400">Scale X</span>
                <span className="font-mono text-zinc-300">{clip.transform.scaleX.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0.1}
                max={3}
                step={0.01}
                value={clip.transform.scaleX}
                onPointerDown={startTx('Scale X')}
                onChange={(e) =>
                  executeCommand(
                    {
                      type: 'UPDATE_CLIP',
                      clipId: clip.id,
                      patch: { transform: { scaleX: Number(e.target.value) } },
                    },
                    { recordHistory: false }
                  )
                }
                onPointerUp={endTx('Scale X')}
                onPointerCancel={endTx('Scale X')}
                className="w-full"
              />
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-[11px]">
                <span className="text-zinc-400">Scale Y</span>
                <span className="font-mono text-zinc-300">{clip.transform.scaleY.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0.1}
                max={3}
                step={0.01}
                value={clip.transform.scaleY}
                onPointerDown={startTx('Scale Y')}
                onChange={(e) =>
                  executeCommand(
                    {
                      type: 'UPDATE_CLIP',
                      clipId: clip.id,
                      patch: { transform: { scaleY: Number(e.target.value) } },
                    },
                    { recordHistory: false }
                  )
                }
                onPointerUp={endTx('Scale Y')}
                onPointerCancel={endTx('Scale Y')}
                className="w-full"
              />
            </div>
          </div>

          {/* Rotation */}
          <div className="space-y-1">
            <div className="flex justify-between text-[11px]">
              <span className="text-zinc-400">Rotation</span>
              <span className="font-mono text-zinc-200">{Math.round(clip.transform.rotationDeg)}°</span>
            </div>
            <input
              type="range"
              min={-180}
              max={180}
              step={1}
              value={clip.transform.rotationDeg}
              onPointerDown={startTx('Rotate clip')}
              onChange={(e) =>
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: { transform: { rotationDeg: Number(e.target.value) } },
                  },
                  { recordHistory: false }
                )
              }
              onPointerUp={endTx('Rotate clip')}
              onPointerCancel={endTx('Rotate clip')}
              className="w-full"
            />
          </div>

          {/* Opacity */}
          <div className="space-y-1">
            <div className="flex justify-between text-[11px]">
              <span className="text-zinc-400">Opacity</span>
              <span className="font-mono text-zinc-200">{Math.round(clip.transform.opacity * 100)}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={1}
              step={0.01}
              value={clip.transform.opacity}
              onPointerDown={startTx('Adjust opacity')}
              onChange={(e) =>
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: { transform: { opacity: Number(e.target.value) } },
                  },
                  { recordHistory: false }
                )
              }
              onPointerUp={endTx('Adjust opacity')}
              onPointerCancel={endTx('Adjust opacity')}
              className="w-full"
            />
          </div>

          {/* Fit Mode */}
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-zinc-400">Fit Mode</span>
            <select
              value={clip.transform.fit}
              onChange={(e) =>
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: { transform: { fit: e.target.value as 'contain' | 'cover' } },
                  },
                  { label: 'Change fit mode' }
                )
              }
              className="px-2 py-1 rounded bg-[#141824] border border-[#262c3f] text-zinc-100 focus:outline-none focus:border-[#00e5cc]"
            >
              <option value="contain">Contain</option>
              <option value="cover">Cover</option>
            </select>
          </div>
        </section>
      )}

      {/* Audio Section */}
      {hasAudio && (
        <section className="pt-3 border-t border-[#1e2332] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
              Audio
            </h3>
            <button
              type="button"
              onClick={() =>
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: { audio: { mute: !clip.audio.mute } },
                  },
                  { label: clip.audio.mute ? 'Unmute clip' : 'Mute clip' }
                )
              }
              className={`flex items-center gap-1 px-2 py-0.5 rounded border text-[11px] ${
                clip.audio.mute
                  ? 'bg-rose-500/15 border-rose-500/40 text-rose-300'
                  : 'bg-[#181c28] border-[#293044] text-zinc-300 hover:bg-[#23293a]'
              }`}
            >
              {clip.audio.mute ? <VolumeX className="w-3 h-3" /> : <Volume2 className="w-3 h-3" />}
              <span>{clip.audio.mute ? 'Muted' : 'Mute'}</span>
            </button>
          </div>

          {/* Volume */}
          <div className="space-y-1">
            <div className="flex justify-between text-[11px]">
              <span className="text-zinc-400">Volume</span>
              <span className="font-mono text-zinc-200">{Math.round(clip.audio.volume * 100)}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={2}
              step={0.01}
              value={clip.audio.volume}
              onPointerDown={startTx('Adjust volume')}
              onChange={(e) =>
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: { audio: { volume: Number(e.target.value) } },
                  },
                  { recordHistory: false }
                )
              }
              onPointerUp={endTx('Adjust volume')}
              onPointerCancel={endTx('Adjust volume')}
              className="w-full"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1">
              <div className="flex justify-between text-[11px]">
                <span className="text-zinc-400">Fade In (s)</span>
                <span className="font-mono text-zinc-300">{clip.audio.fadeIn.toFixed(1)}s</span>
              </div>
              <input
                type="range"
                min={0}
                max={5}
                step={0.1}
                value={clip.audio.fadeIn}
                onPointerDown={startTx('Adjust fade in')}
                onChange={(e) =>
                  executeCommand(
                    {
                      type: 'UPDATE_CLIP',
                      clipId: clip.id,
                      patch: { audio: { fadeIn: Number(e.target.value) } },
                    },
                    { recordHistory: false }
                  )
                }
                onPointerUp={endTx('Adjust fade in')}
                onPointerCancel={endTx('Adjust fade in')}
                className="w-full"
              />
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-[11px]">
                <span className="text-zinc-400">Fade Out (s)</span>
                <span className="font-mono text-zinc-300">{clip.audio.fadeOut.toFixed(1)}s</span>
              </div>
              <input
                type="range"
                min={0}
                max={5}
                step={0.1}
                value={clip.audio.fadeOut}
                onPointerDown={startTx('Adjust fade out')}
                onChange={(e) =>
                  executeCommand(
                    {
                      type: 'UPDATE_CLIP',
                      clipId: clip.id,
                      patch: { audio: { fadeOut: Number(e.target.value) } },
                    },
                    { recordHistory: false }
                  )
                }
                onPointerUp={endTx('Adjust fade out')}
                onPointerCancel={endTx('Adjust fade out')}
                className="w-full"
              />
            </div>
          </div>

          {/* Ducking Role */}
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-zinc-400">Ducking Role</span>
            <select
              value={clip.audio.duckingRole}
              onChange={(e) =>
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: {
                      audio: {
                        duckingRole: e.target.value as ClipAudioSettings['duckingRole'],
                      },
                    },
                  },
                  { label: 'Set ducking role' }
                )
              }
              className="px-2 py-1 rounded bg-[#141824] border border-[#262c3f] text-zinc-100 focus:outline-none focus:border-[#00e5cc]"
            >
              <option value="none">None</option>
              <option value="voice-trigger">Voice Trigger</option>
              <option value="music-ducked">Music Ducked</option>
            </select>
          </div>
        </section>
      )}
    </div>
  );
};
