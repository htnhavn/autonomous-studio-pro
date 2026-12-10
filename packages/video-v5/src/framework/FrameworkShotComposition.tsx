/**
 * @file FrameworkShotComposition.tsx
 * @description Generic Top-Level Dispatcher for Autonomous Studio Framework v7.0 Shots.
 *
 * Renders ANY single atomic shot (`FrameworkShot`) independently for surgical per-shot caching
 * and `--rerender-shot <id>` editing without ever re-rendering the entire timeline.
 */

import React from 'react';
import { AbsoluteFill, useVideoConfig } from 'remotion';
import { DeviceHandStage } from './DeviceHandStage';
import { GradedFootageStage } from './GradedFootageStage';
import { MultiFrameCharacterStage } from './MultiFrameCharacterStage';
import { TiltedDocumentSpotlight } from './TiltedDocumentSpotlight';
import type { DeviceScreenSlide, DocumentFocusTarget, FrameworkShotRenderProps } from './types';

export const FrameworkShotComposition: React.FC<FrameworkShotRenderProps> = ({
  artDirection,
  shot,
  mediaUrls,
}) => {
  const { durationInFrames } = useVideoConfig();
  const payload = (shot.payload ?? {}) as Record<string, unknown>;

  if (shot.shotKind === 'graded_footage') {
    const mediaKey = String(payload.mediaKey ?? '');
    const videoUrl = mediaUrls[mediaKey] ?? '';
    return (
      <GradedFootageStage
        art={artDirection}
        videoUrl={videoUrl}
        overlayOnly={Boolean(payload.overlayOnly)}
        startFromSec={Number(payload.startFromSec ?? 0)}
        playbackRate={Number(payload.playbackRate ?? 1.0)}
        cameraMove={shot.cameraMove}
        gradeMood={shot.gradeMood}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'hero_video_slot') {
    const heroKey = String(payload.heroVideoKey ?? '');
    const heroUrl = heroKey ? mediaUrls[heroKey] : '';
    if (heroUrl) {
      return (
        <GradedFootageStage
          art={artDirection}
          videoUrl={heroUrl}
          startFromSec={Number(payload.startFromSec ?? 0)}
          cameraMove={shot.cameraMove ?? 'dolly-in'}
          gradeMood={shot.gradeMood ?? 'cold-dystopia'}
          overlay={shot.overlay}
          durationInFrames={durationInFrames}
        />
      );
    }
    // Graceful fallback to stylized multi-keyframe animation until Windows GPU render lands
    const fallbackFrames = (payload.fallbackFrames ?? []) as Array<{
      mediaKey: string;
      atSec: number;
      fadeDurSec?: number;
    }>;
    return (
      <MultiFrameCharacterStage
        art={artDirection}
        frames={fallbackFrames}
        mediaUrls={mediaUrls}
        cameraMove={shot.cameraMove ?? 'dolly-in'}
        atmosphere={(payload.atmosphere as 'rain' | 'dust' | 'screen_glow' | 'data_pulse' | 'none') ?? 'none'}
        gradeMood={shot.gradeMood ?? 'cold-dystopia'}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'multiframe_character') {
    const frames = (payload.frames ?? []) as Array<{
      mediaKey: string;
      atSec: number;
      fadeDurSec?: number;
    }>;
    return (
      <MultiFrameCharacterStage
        art={artDirection}
        frames={frames}
        mediaUrls={mediaUrls}
        cameraMove={shot.cameraMove}
        atmosphere={(payload.atmosphere as 'rain' | 'dust' | 'screen_glow' | 'data_pulse' | 'none') ?? 'none'}
        gradeMood={shot.gradeMood}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'device_hand_stage') {
    const backdropKey = String(payload.deviceBackdropKey ?? '');
    const thumbKey = String(payload.thumbHandKey ?? '');
    const screenRect = (payload.screenRect ?? {
      xPct: 26.6,
      yPct: 15.6,
      wPct: 17.6,
      hPct: 62.0,
      rotateDeg: -15.37,
      borderRadiusPx: 26,
    }) as {
      xPct: number;
      yPct: number;
      wPct: number;
      hPct: number;
      rotateDeg?: number;
      borderRadiusPx?: number;
    };
    const screens = (payload.screens ?? []) as DeviceScreenSlide[];
    return (
      <DeviceHandStage
        art={artDirection}
        deviceBackdropUrl={mediaUrls[backdropKey] ?? ''}
        thumbHandUrl={thumbKey ? mediaUrls[thumbKey] : undefined}
        screenRect={screenRect}
        screens={screens}
        sideHeader={String(payload.sideHeader ?? 'LIVE FEED')}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'tilted_document_spotlight') {
    const docKey = String(payload.docImageKey ?? '');
    const focusTargets = (payload.focusTargets ?? []) as DocumentFocusTarget[];
    return (
      <TiltedDocumentSpotlight
        art={artDirection}
        docImageUrl={mediaUrls[docKey] ?? ''}
        docAspectRatio={Number(payload.docAspectRatio ?? 1.207)}
        focusTargets={focusTargets}
        surroundBlurPx={Number(payload.surroundBlurPx ?? 15)}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  return (
    <AbsoluteFill
      style={{
        backgroundColor: artDirection.darkSurface,
        color: artDirection.inkPrimary,
        justifyContent: 'center',
        alignItems: 'center',
        fontFamily: artDirection.fontMono,
        fontSize: 28,
      }}
    >
      Unknown shotKind: {String(shot.shotKind)}
    </AbsoluteFill>
  );
};
