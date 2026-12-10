/**
 * @file v5-brief.ts
 * @description Engine v5.0 Chaptered Documentary Brief & Episode Render Contract.
 * 100% Hostless, Non-Photorealistic, MLA-Ready, aligned with `REPO-LINK.json`.
 */

export type NicheTrackId = 'track-1-tech-ai' | 'track-2-systems-econ';

export type BrandKitId = 'obsidian-signal' | 'archival-ledger';

export type CameraMoveId =
  | 'slow-push'
  | 'slow-pull'
  | 'drift-right'
  | 'drift-left'
  | 'rack-focus'
  | 'impact-settle'
  | 'static-handheld';

export type BeatEngineKind =
  | 'cold-open-thesis'
  | 'three-topology'
  | 'canvas-simulation'
  | 'primary-source-plate'
  | 'd3-data-chart'
  | 'shiki-code-stage'
  | 'progressive-architecture'
  | 'chapter-card';

export interface CitationItem {
  id: string;
  sourceLabel: string;
  sourceUrl: string;
  timestampSec?: number;
  note?: string;
}

export interface WordTiming {
  word: string;
  start_sec: number;
  end_sec: number;
}

export interface V5BeatSpec {
  id: string;
  engine: BeatEngineKind;
  narration: string;
  minDurationSec?: number;
  durationSec?: number;
  camera?: CameraMoveId;
  pacingValley?: boolean;
  sfx?: string;
  sfxOffsetSec?: number;
  sfxGainDb?: number;
  citationId?: string;
  /** Engine-specific declarative props (each beat is bespoke, never rigid slide cards) */
  payload: Record<string, unknown>;
}

export interface V5ChapterSpec {
  id: string;
  index: number;
  title: string;
  subtitle?: string;
  openLoopQuestion?: string;
  beats: V5BeatSpec[];
}

export interface V5EpisodeBrief {
  schemaVersion: '5.0.0';
  episodeId: string;
  nicheTrack: NicheTrackId;
  brandKitId: BrandKitId;
  targetLanguage: string;
  hostless: true;
  mlaCleanVisuals: boolean;
  nonPhotorealisticVerified: true;
  meta: {
    title: string;
    logline: string;
    widthPx: number;
    heightPx: number;
    fps: number;
    targetDurationSec: number;
  };
  audio: {
    voice: {
      provider: 'elevenlabs' | 'edge-tts' | 'auto';
      voiceId?: string;
      modelId?: string;
      edgeVoice?: string;
    };
    music: {
      mood: 'dark-ambient-tech' | 'neoclassical-tension' | 'analytical-minimal';
      searchQuery?: string;
      gainDb: number;
      duckAmountDb: number;
    };
    chapterMidrollPauseSec: number;
    beatGapSec?: number;
    loudnessTargetLufs: number;
    truePeakDb: number;
  };
  citations: CitationItem[];
  chapters: V5ChapterSpec[];
}

export interface HydratedBeatTiming {
  beat_id: string;
  chapter_id: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  voice_start_sec: number;
  voice_end_sec: number;
  words: WordTiming[];
}

export interface HydratedChapterProps {
  brief: V5EpisodeBrief;
  chapter: V5ChapterSpec;
  chapterTiming: {
    chapter_id: string;
    title: string;
    start_sec: number;
    end_sec: number;
    duration_sec: number;
    trailing_pause_sec: number;
    chapter_wav_path: string;
    beats: HydratedBeatTiming[];
  };
  /** Pre-resolved evidence PNG data URIs or relative public paths keyed by plate id */
  evidenceAssets: Record<string, string>;
  /** Audio file path served via Remotion staticFile or HTTP */
  chapterAudioUrl?: string;
}
