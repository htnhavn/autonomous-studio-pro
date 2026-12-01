/**
 * @file trimMath.ts
 * @description Pure deterministic timeline mutation & trim math for StudioDocument v2.
 */

import {
  DEFAULT_COLOR_GRADE,
  DEFAULT_TRANSFORM,
  defaultAudioForTrack,
  type Clip,
  type MediaAsset,
  type StudioDocument,
  type TimelineCommand,
} from '../types/studio';

export const MIN_CLIP_DURATION = 0.1;

function clamp(val: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, val));
}

function roundSec(val: number): number {
  return Math.round(val * 10000) / 10000;
}

export interface TrimResult {
  startTime: number;
  duration: number;
  sourceStart: number;
}

/**
 * Compute exact left-handle (trim-start) bounds keeping the clip's right edge pinned
 * and updating sourceStart by `actualDt * speed` without allowing negative sourceStart.
 */
export function computeTrimStart(params: {
  initialStart: number;
  initialDuration: number;
  initialSourceStart: number;
  speed: number;
  deltaSec: number;
  leftNeighborEnd?: number;
}): TrimResult {
  const speed = clamp(params.speed || 1, 0.25, 4);
  const pinnedEnd = params.initialStart + params.initialDuration;
  const minBySource = params.initialStart - params.initialSourceStart / speed;
  const minStart = Math.max(0, params.leftNeighborEnd ?? 0, minBySource);
  const maxStart = Math.max(minStart, pinnedEnd - MIN_CLIP_DURATION);

  const newStart = clamp(params.initialStart + params.deltaSec, minStart, maxStart);
  const actualDt = newStart - params.initialStart;
  const newSourceStart = Math.max(0, params.initialSourceStart + actualDt * speed);
  const newDuration = Math.max(MIN_CLIP_DURATION, pinnedEnd - newStart);

  return {
    startTime: roundSec(newStart),
    duration: roundSec(newDuration),
    sourceStart: roundSec(newSourceStart),
  };
}

/**
 * Compute exact right-handle (trim-end) bounds respecting asset duration (for video/audio)
 * and right neighbor start time.
 */
export function computeTrimEnd(params: {
  startTime: number;
  initialDuration: number;
  sourceStart: number;
  speed: number;
  deltaSec: number;
  assetKind: 'video' | 'audio' | 'image';
  assetDuration: number;
  rightNeighborStart?: number;
}): TrimResult {
  const speed = clamp(params.speed || 1, 0.25, 4);
  const maxSourceDur =
    params.assetKind === 'image' || params.assetDuration <= 0
      ? Number.POSITIVE_INFINITY
      : Math.max(MIN_CLIP_DURATION, (params.assetDuration - params.sourceStart) / speed);
  const maxNeighborDur =
    params.rightNeighborStart !== undefined
      ? Math.max(MIN_CLIP_DURATION, params.rightNeighborStart - params.startTime)
      : Number.POSITIVE_INFINITY;

  const upperBound = Math.max(MIN_CLIP_DURATION, Math.min(maxSourceDur, maxNeighborDur));
  const newDuration = clamp(params.initialDuration + params.deltaSec, MIN_CLIP_DURATION, upperBound);

  return {
    startTime: roundSec(params.startTime),
    duration: roundSec(newDuration),
    sourceStart: roundSec(params.sourceStart),
  };
}

export function buildClipFromPartial(
  partial: Partial<Clip> & Pick<Clip, 'id' | 'assetId' | 'trackId' | 'kind' | 'name' | 'startTime' | 'duration'>,
  doc: StudioDocument
): Clip {
  const track = doc.tracks.find((t) => t.id === partial.trackId);
  const defaultAudio = defaultAudioForTrack(track?.kind);
  return {
    id: partial.id,
    assetId: partial.assetId,
    trackId: partial.trackId,
    kind: partial.kind,
    name: partial.name,
    startTime: roundSec(Math.max(0, partial.startTime)),
    duration: roundSec(Math.max(MIN_CLIP_DURATION, partial.duration)),
    sourceStart: roundSec(Math.max(0, partial.sourceStart ?? 0)),
    sourceDuration: roundSec(Math.max(MIN_CLIP_DURATION, partial.sourceDuration ?? partial.duration)),
    speed: clamp(partial.speed ?? 1, 0.25, 4),
    enabled: partial.enabled ?? true,
    transform: { ...DEFAULT_TRANSFORM, ...(partial.transform || {}) },
    colorGrade: { ...DEFAULT_COLOR_GRADE, ...(partial.colorGrade || {}) },
    audio: { ...defaultAudio, ...(partial.audio || {}) },
  };
}

export function computeDocumentDuration(doc: StudioDocument): number {
  let maxEnd = 0;
  for (const clip of doc.clips) {
    if (!clip.enabled) continue;
    maxEnd = Math.max(maxEnd, clip.startTime + clip.duration);
  }
  for (const cap of doc.captions) {
    maxEnd = Math.max(maxEnd, cap.endTime);
  }
  return roundSec(maxEnd);
}

export function applyCommandToDocument(doc: StudioDocument, cmd: TimelineCommand): StudioDocument {
  switch (cmd.type) {
    case 'ADD_ASSET': {
      const asset: MediaAsset = cmd.asset;
      return {
        ...doc,
        assets: { ...doc.assets, [asset.id]: asset },
      };
    }

    case 'REMOVE_ASSET': {
      const nextAssets = { ...doc.assets };
      delete nextAssets[cmd.assetId];
      return {
        ...doc,
        assets: nextAssets,
        clips: doc.clips.filter((c) => c.assetId !== cmd.assetId),
      };
    }

    case 'ADD_CLIP': {
      const targetTrackId = cmd.trackId || cmd.clip.trackId;
      const track = doc.tracks.find((t) => t.id === targetTrackId);
      if (track?.locked) return doc;
      const newClip = buildClipFromPartial({ ...cmd.clip, trackId: targetTrackId }, doc);
      return {
        ...doc,
        clips: [...doc.clips.filter((c) => c.id !== newClip.id), newClip],
      };
    }

    case 'UPDATE_CLIP': {
      return {
        ...doc,
        clips: doc.clips.map((c) => {
          if (c.id !== cmd.clipId) return c;
          const track = doc.tracks.find((t) => t.id === c.trackId);
          if (track?.locked) return c;
          return {
            ...c,
            ...(cmd.patch.name !== undefined ? { name: cmd.patch.name } : {}),
            ...(cmd.patch.enabled !== undefined ? { enabled: cmd.patch.enabled } : {}),
            ...(cmd.patch.speed !== undefined ? { speed: clamp(cmd.patch.speed, 0.25, 4) } : {}),
            ...(cmd.patch.startTime !== undefined ? { startTime: roundSec(Math.max(0, cmd.patch.startTime)) } : {}),
            ...(cmd.patch.duration !== undefined ? { duration: roundSec(Math.max(MIN_CLIP_DURATION, cmd.patch.duration)) } : {}),
            ...(cmd.patch.sourceStart !== undefined ? { sourceStart: roundSec(Math.max(0, cmd.patch.sourceStart)) } : {}),
            transform: cmd.patch.transform ? { ...c.transform, ...cmd.patch.transform } : c.transform,
            colorGrade: cmd.patch.colorGrade ? { ...c.colorGrade, ...cmd.patch.colorGrade } : c.colorGrade,
            audio: cmd.patch.audio ? { ...c.audio, ...cmd.patch.audio } : c.audio,
          };
        }),
      };
    }

    case 'MOVE_CLIP': {
      return {
        ...doc,
        clips: doc.clips.map((c) => {
          if (c.id !== cmd.clipId) return c;
          const srcTrack = doc.tracks.find((t) => t.id === c.trackId);
          const dstTrackId = cmd.trackId || c.trackId;
          const dstTrack = doc.tracks.find((t) => t.id === dstTrackId);
          if (srcTrack?.locked || dstTrack?.locked) return c;
          return {
            ...c,
            startTime: roundSec(Math.max(0, cmd.startTime)),
            trackId: dstTrackId,
          };
        }),
      };
    }

    case 'TRIM_CLIP': {
      return {
        ...doc,
        clips: doc.clips.map((c) => {
          if (c.id !== cmd.clipId) return c;
          const track = doc.tracks.find((t) => t.id === c.trackId);
          if (track?.locked) return c;
          return {
            ...c,
            startTime: roundSec(Math.max(0, cmd.startTime)),
            duration: roundSec(Math.max(MIN_CLIP_DURATION, cmd.duration)),
            sourceStart: roundSec(Math.max(0, cmd.sourceStart)),
          };
        }),
      };
    }

    case 'SPLIT_CLIP': {
      const target = doc.clips.find((c) => c.id === cmd.clipId);
      if (!target) return doc;
      const track = doc.tracks.find((t) => t.id === target.trackId);
      if (track?.locked) return doc;

      const splitAt = cmd.splitTime;
      if (splitAt <= target.startTime + MIN_CLIP_DURATION || splitAt >= target.startTime + target.duration - MIN_CLIP_DURATION) {
        return doc;
      }
      const leftDur = roundSec(splitAt - target.startTime);
      const rightDur = roundSec(target.duration - leftDur);
      const rightSourceStart = roundSec(target.sourceStart + leftDur * target.speed);
      const leftClip: Clip = { ...target, duration: leftDur };
      const rightClip: Clip = {
        ...target,
        id: cmd.newClipId || `${target.id}_part_${Math.random().toString(36).slice(2, 7)}`,
        name: target.name.endsWith(' (2)') ? target.name : `${target.name} (2)`,
        startTime: roundSec(splitAt),
        duration: rightDur,
        sourceStart: rightSourceStart,
      };
      return {
        ...doc,
        clips: doc.clips.flatMap((c) => (c.id === target.id ? [leftClip, rightClip] : [c])),
      };
    }

    case 'DELETE_CLIP': {
      const target = doc.clips.find((c) => c.id === cmd.clipId);
      if (!target) return doc;
      const track = doc.tracks.find((t) => t.id === target.trackId);
      if (track?.locked) return doc;
      return {
        ...doc,
        clips: doc.clips.filter((c) => c.id !== cmd.clipId),
      };
    }

    case 'APPLY_KEEP_RANGES': {
      const target = doc.clips.find((c) => c.id === cmd.clipId);
      if (!target || cmd.keepRanges.length === 0) return doc;
      const track = doc.tracks.find((t) => t.id === target.trackId);
      if (track?.locked) return doc;

      const clipSrcEnd = target.sourceStart + target.duration * target.speed;
      const validSegments = cmd.keepRanges
        .map((r) => ({
          srcStart: Math.max(target.sourceStart, r.start),
          srcEnd: Math.min(clipSrcEnd, r.end),
        }))
        .filter((s) => (s.srcEnd - s.srcStart) / target.speed >= MIN_CLIP_DURATION);

      if (validSegments.length === 0) return doc;

      const closeGaps = cmd.closeGaps !== false;
      let cursor = target.startTime;
      const replacementClips: Clip[] = validSegments.map((seg, idx) => {
        const dur = roundSec((seg.srcEnd - seg.srcStart) / target.speed);
        const start = closeGaps
          ? roundSec(cursor)
          : roundSec(target.startTime + (seg.srcStart - target.sourceStart) / target.speed);
        cursor += dur;
        return {
          ...target,
          id: idx === 0 ? target.id : `${target.id}_seg${idx + 1}`,
          startTime: start,
          duration: dur,
          sourceStart: roundSec(seg.srcStart),
        };
      });

      return {
        ...doc,
        clips: doc.clips.flatMap((c) => (c.id === target.id ? replacementClips : [c])),
      };
    }

    case 'UPDATE_TRACK': {
      return {
        ...doc,
        tracks: doc.tracks.map((t) => (t.id === cmd.trackId ? { ...t, ...cmd.patch } : t)),
      };
    }

    case 'ADD_TRACK': {
      if (doc.tracks.some((t) => t.id === cmd.track.id)) return doc;
      return {
        ...doc,
        tracks: [...doc.tracks, cmd.track],
      };
    }

    case 'ADD_CAPTION': {
      return {
        ...doc,
        captions: [
          ...doc.captions.filter((c) => c.id !== cmd.cue.id),
          cmd.cue,
        ].sort((a, b) => a.startTime - b.startTime),
      };
    }

    case 'UPDATE_CAPTION': {
      return {
        ...doc,
        captions: doc.captions
          .map((c) => (c.id === cmd.captionId ? { ...c, ...cmd.patch } : c))
          .sort((a, b) => a.startTime - b.startTime),
      };
    }

    case 'DELETE_CAPTION': {
      return {
        ...doc,
        captions: doc.captions.filter((c) => c.id !== cmd.captionId),
      };
    }

    case 'SET_CANVAS': {
      return {
        ...doc,
        ...(cmd.projectName !== undefined ? { projectName: cmd.projectName } : {}),
        canvas: { ...doc.canvas, ...cmd.canvas },
      };
    }

    case 'SET_AUDIO_MIX': {
      return {
        ...doc,
        audioMix: { ...doc.audioMix, ...cmd.audioMix },
      };
    }

    case 'BATCH_COMMANDS': {
      return cmd.commands.reduce((acc, sub) => applyCommandToDocument(acc, sub), doc);
    }

    default:
      return doc;
  }
}
