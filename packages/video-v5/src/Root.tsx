import React from 'react';
import { Composition } from 'remotion';
import { AlmaStageShowComposition } from './alma/AlmaStageShowComposition';
import type { AlmaStageShowProps } from './alma/types';
import { EpisodeChapterComposition } from './EpisodeChapterComposition';
import { FrameworkShotComposition } from './framework/FrameworkShotComposition';
import type { FrameworkShotRenderProps } from './framework/types';
import type { HydratedChapterProps } from './types/v5-brief';

const DEFAULT_PROPS: HydratedChapterProps = {
  brief: {
    schemaVersion: '5.0.0',
    episodeId: 'preview',
    nicheTrack: 'track-1-tech-ai',
    brandKitId: 'obsidian-signal',
    targetLanguage: 'en-US',
    hostless: true,
    mlaCleanVisuals: true,
    nonPhotorealisticVerified: true,
    meta: {
      title: 'Preview',
      logline: 'Preview',
      widthPx: 1920,
      heightPx: 1080,
      fps: 30,
      targetDurationSec: 10,
    },
    audio: {
      voice: { provider: 'elevenlabs' },
      music: { mood: 'dark-ambient-tech', gainDb: -15.5, duckAmountDb: -13 },
      chapterMidrollPauseSec: 1.0,
      loudnessTargetLufs: -14,
      truePeakDb: -1.5,
    },
    citations: [],
    chapters: [],
  },
  chapter: {
    id: 'ch_01',
    index: 1,
    title: 'Preview Chapter',
    beats: [],
  },
  chapterTiming: {
    chapter_id: 'ch_01',
    title: 'Preview Chapter',
    start_sec: 0,
    end_sec: 5,
    duration_sec: 5,
    trailing_pause_sec: 0,
    chapter_wav_path: '',
    beats: [],
  },
  evidenceAssets: {},
};

const DEFAULT_FRAMEWORK_SHOT_PROPS: FrameworkShotRenderProps = {
  artDirection: {
    fontDisplay: '"Inter", "Helvetica Neue", Arial, sans-serif',
    fontSerif: 'Georgia, "Times New Roman", serif',
    fontMono: '"JetBrains Mono", Menlo, monospace',
    inkPrimary: '#F4F5F7',
    inkMuted: '#98A2B3',
    accentPrimary: '#F5A623',
    accentAlert: '#F04438',
    paperSurface: '#E8E3D9',
    darkSurface: '#0D1017',
  },
  shot: {
    shotId: 'preview_shot',
    shotKind: 'multiframe_character',
    renderer: 'remotion-v7',
    startSec: 0,
    endSec: 4,
    durationSec: 4,
    cameraMove: 'dolly-in',
    gradeMood: 'warm-cinema',
    payload: { frames: [] },
  },
  mediaUrls: {},
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="EpisodeChapter"
        component={EpisodeChapterComposition as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={150}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={DEFAULT_PROPS as unknown as Record<string, unknown>}
        calculateMetadata={({ props }) => {
          const p = props as unknown as HydratedChapterProps;
          const fps = p.brief?.meta?.fps || 30;
          const width = p.brief?.meta?.widthPx || 1920;
          const height = p.brief?.meta?.heightPx || 1080;
          const durSec = p.chapterTiming?.duration_sec || 5;
          return {
            fps,
            width,
            height,
            durationInFrames: Math.max(15, Math.round(durSec * fps)),
          };
        }}
      />
      <Composition
        id="FrameworkShot"
        component={FrameworkShotComposition as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={120}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={DEFAULT_FRAMEWORK_SHOT_PROPS as unknown as Record<string, unknown>}
        calculateMetadata={({ props }) => {
          const p = props as unknown as FrameworkShotRenderProps & { fps?: number; width?: number; height?: number };
          const fps = p.fps || 30;
          const width = p.width || 1920;
          const height = p.height || 1080;
          const durSec = p.shot?.durationSec || 4;
          return {
            fps,
            width,
            height,
            durationInFrames: Math.max(15, Math.round(durSec * fps)),
          };
        }}
      />
      <Composition
        id="AlmaStageShow"
        component={AlmaStageShowComposition as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={2385}
        fps={30}
        width={3840}
        height={1080}
        defaultProps={{
          fps: 30,
          width: 3840,
          height: 1080,
          durationSec: 79.5,
          mediaUrls: {
            earthNight: '',
            almaEmblemWhiteNeon: '',
            satZ06: '',
            satZ08: '',
            satZ10: '',
            satZ12: '',
            satZ15: '',
            satZ17: '',
            satZ18: '',
          },
        }}
        calculateMetadata={({ props }) => {
          const p = props as unknown as AlmaStageShowProps;
          const fps = p.fps || 30;
          const width = p.width || 3840;
          const height = p.height || 1080;
          const durSec = p.durationSec || 79.5;
          return {
            fps,
            width,
            height,
            durationInFrames: Math.max(30, Math.round(durSec * fps)),
          };
        }}
      />
    </>
  );
};
