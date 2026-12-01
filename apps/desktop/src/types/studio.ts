/**
 * @file studio.ts
 * @description Canonical Schema v2 types for Autonomous Studio Pro NLE + FFmpeg Sidecar.
 * Single source of truth shared across Store, PlaybackEngine, UI Panels, and Render Jobs.
 */

export type MediaKind = 'video' | 'audio' | 'image';

export interface MediaAsset {
  readonly id: string;
  readonly name: string;
  readonly kind: MediaKind;
  readonly mimeType: string;
  readonly fileUrl: string;
  readonly thumbnailUrl: string | null;
  readonly waveformUrl: string | null;
  readonly sizeBytes: number;
  readonly duration: number;
  readonly width: number;
  readonly height: number;
  readonly fps: number;
  readonly hasAudio: boolean;
  readonly sampleRate: number;
  readonly channels: number;
  readonly source: string;
  readonly createdAt: string;
}

export type TrackKind =
  | 'video'
  | 'audio-voice'
  | 'audio-music'
  | 'audio-sfx'
  | 'caption';

export interface Track {
  readonly id: string;
  readonly name: string;
  readonly kind: TrackKind;
  /** Visual z-order (higher renders on top in canvas & FFmpeg overlay) */
  readonly order: number;
  readonly muted: boolean;
  readonly solo: boolean;
  readonly visible: boolean;
  readonly locked: boolean;
  readonly heightPx: number;
}

export interface ClipTransform {
  readonly x: number;
  readonly y: number;
  readonly scaleX: number;
  readonly scaleY: number;
  readonly rotationDeg: number;
  readonly opacity: number;
  readonly fit: 'contain' | 'cover';
}

export interface ColorGrade {
  readonly enabled: boolean;
  readonly brightness: number; // -1.0 .. 1.0
  readonly contrast: number;   // 0.0 .. 3.0
  readonly saturation: number; // 0.0 .. 3.0
  readonly gamma: number;      // 0.1 .. 10.0
  readonly temperature: number; // -1.0 .. 1.0
  readonly tint: number;        // -1.0 .. 1.0
}

export interface ClipAudioSettings {
  readonly mute: boolean;
  readonly volume: number; // linear 0.0 .. 2.0
  readonly fadeIn: number; // seconds
  readonly fadeOut: number; // seconds
  readonly duckingRole: 'none' | 'voice-trigger' | 'music-ducked';
}

export interface Clip {
  readonly id: string;
  readonly assetId: string;
  readonly trackId: string;
  readonly kind: MediaKind;
  readonly name: string;
  readonly startTime: number;
  readonly duration: number;
  readonly sourceStart: number;
  readonly sourceDuration: number;
  readonly speed: number;
  readonly enabled: boolean;
  readonly transform: ClipTransform;
  readonly colorGrade: ColorGrade;
  readonly audio: ClipAudioSettings;
}

export interface CaptionStyle {
  readonly fontSize: number;
  readonly color: string;
  readonly outlineColor: string;
  readonly yMargin: number;
}

export interface CaptionCue {
  readonly id: string;
  readonly text: string;
  readonly startTime: number;
  readonly endTime: number;
  readonly style?: Partial<CaptionStyle>;
}

export interface CanvasConfig {
  readonly width: number;
  readonly height: number;
  readonly fps: number;
}

export interface AudioMixConfig {
  readonly autoDucking: boolean;
  readonly masterVolume: number;
}

export interface StudioDocument {
  readonly schemaVersion: 2;
  readonly projectId: string | null;
  readonly projectName: string;
  readonly canvas: CanvasConfig;
  readonly assets: Record<string, MediaAsset>;
  readonly tracks: Track[];
  readonly clips: Clip[];
  readonly captions: CaptionCue[];
  readonly audioMix: AudioMixConfig;
}

export type RenderPreset = '1080p_mp4_h264' | '720p_mp4_h264' | 'vertical_1080x1920' | 'custom';

export interface TechnicalQcReport {
  readonly verified: boolean;
  readonly durationSec: number;
  readonly width: number;
  readonly height: number;
  readonly fps: number;
  readonly videoCodec: string | null;
  readonly audioCodec: string | null;
  readonly fileSizeBytes: number;
  readonly meanVolumeDb: number | null;
  readonly maxVolumeDb: number | null;
  readonly warnings: string[];
}

export interface RenderJob {
  readonly jobId: string;
  readonly status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  readonly progress: number;
  readonly currentTimeSec: number;
  readonly totalDurationSec: number;
  readonly preset: string;
  readonly outputUrl: string | null;
  readonly qcReport: TechnicalQcReport | null;
  readonly error: string | null;
}

export interface ProjectSummary {
  readonly id: string;
  readonly name: string;
  readonly updatedAt: string;
  readonly duration?: number;
  readonly width?: number;
  readonly height?: number;
  readonly fps?: number;
}

export interface ProjectRecord {
  readonly id: string;
  readonly name: string;
  readonly updatedAt: string;
  readonly snapshot: StudioDocument;
}

export interface AiCapabilities {
  readonly tts: { readonly edgeTts: boolean; readonly macosSay: boolean };
  readonly asr: { readonly fasterWhisper: boolean; readonly reason?: string | null };
  readonly broll: { readonly wikimedia: boolean; readonly pexels: boolean };
  readonly silenceDetect: { readonly ffmpeg: boolean };
}

export interface BrollCandidate {
  readonly title: string;
  readonly kind: 'video' | 'image';
  readonly url: string;
  readonly previewUrl?: string;
  readonly mimeType?: string;
  readonly source: string;
  readonly license?: string;
  readonly width?: number;
  readonly height?: number;
  readonly duration?: number;
}

export interface KeepRange {
  readonly start: number;
  readonly end: number;
}

export type TimelineCommand =
  | { type: 'ADD_ASSET'; asset: MediaAsset }
  | { type: 'REMOVE_ASSET'; assetId: string }
  | { type: 'ADD_CLIP'; trackId?: string; clip: Partial<Clip> & Pick<Clip, 'id' | 'assetId' | 'trackId' | 'kind' | 'name' | 'startTime' | 'duration'> }
  | { type: 'UPDATE_CLIP'; clipId: string; patch: {
      name?: string;
      enabled?: boolean;
      speed?: number;
      startTime?: number;
      duration?: number;
      sourceStart?: number;
      transform?: Partial<ClipTransform>;
      colorGrade?: Partial<ColorGrade>;
      audio?: Partial<ClipAudioSettings>;
    } }
  | { type: 'MOVE_CLIP'; clipId: string; startTime: number; trackId?: string }
  | { type: 'TRIM_CLIP'; clipId: string; startTime: number; duration: number; sourceStart: number }
  | { type: 'SPLIT_CLIP'; clipId: string; splitTime: number; newClipId?: string }
  | { type: 'DELETE_CLIP'; clipId: string }
  | { type: 'APPLY_KEEP_RANGES'; clipId: string; keepRanges: KeepRange[]; closeGaps?: boolean }
  | { type: 'UPDATE_TRACK'; trackId: string; patch: Partial<Omit<Track, 'id'>> }
  | { type: 'ADD_TRACK'; track: Track }
  | { type: 'ADD_CAPTION'; cue: CaptionCue }
  | { type: 'UPDATE_CAPTION'; captionId: string; patch: Partial<Omit<CaptionCue, 'id'>> }
  | { type: 'DELETE_CAPTION'; captionId: string }
  | { type: 'SET_CANVAS'; canvas: Partial<CanvasConfig>; projectName?: string }
  | { type: 'SET_AUDIO_MIX'; audioMix: Partial<AudioMixConfig> }
  | { type: 'BATCH_COMMANDS'; commands: TimelineCommand[] };

export const DEFAULT_TRANSFORM: ClipTransform = {
  x: 0,
  y: 0,
  scaleX: 1,
  scaleY: 1,
  rotationDeg: 0,
  opacity: 1,
  fit: 'contain',
};

export const DEFAULT_COLOR_GRADE: ColorGrade = {
  enabled: false,
  brightness: 0,
  contrast: 1,
  saturation: 1,
  gamma: 1,
  temperature: 0,
  tint: 0,
};

export function defaultAudioForTrack(trackKind?: TrackKind): ClipAudioSettings {
  return {
    mute: false,
    volume: 1,
    fadeIn: 0,
    fadeOut: 0,
    duckingRole:
      trackKind === 'audio-voice'
        ? 'voice-trigger'
        : trackKind === 'audio-music'
          ? 'music-ducked'
          : 'none',
  };
}

export function createEmptyDocument(projectName = 'Untitled Project'): StudioDocument {
  return {
    schemaVersion: 2,
    projectId: null,
    projectName,
    canvas: {
      width: 1920,
      height: 1080,
      fps: 30,
    },
    assets: {},
    tracks: [
      {
        id: 'track-video-overlay',
        name: 'V2 • Overlay / B-Roll',
        kind: 'video',
        order: 20,
        muted: false,
        solo: false,
        visible: true,
        locked: false,
        heightPx: 54,
      },
      {
        id: 'track-video-main',
        name: 'V1 • Main Video',
        kind: 'video',
        order: 10,
        muted: false,
        solo: false,
        visible: true,
        locked: false,
        heightPx: 64,
      },
      {
        id: 'track-audio-voice',
        name: 'A1 • Voiceover',
        kind: 'audio-voice',
        order: 5,
        muted: false,
        solo: false,
        visible: true,
        locked: false,
        heightPx: 50,
      },
      {
        id: 'track-audio-music',
        name: 'A2 • Music / BGM',
        kind: 'audio-music',
        order: 4,
        muted: false,
        solo: false,
        visible: true,
        locked: false,
        heightPx: 50,
      },
      {
        id: 'track-audio-sfx',
        name: 'A3 • SFX',
        kind: 'audio-sfx',
        order: 3,
        muted: false,
        solo: false,
        visible: true,
        locked: false,
        heightPx: 44,
      },
    ],
    clips: [],
    captions: [],
    audioMix: {
      autoDucking: true,
      masterVolume: 1,
    },
  };
}
