/**
 * @file FrameworkShotComposition.tsx
 * @description Generic Top-Level Dispatcher for Autonomous Studio Framework v8.0 Shots.
 *
 * Dispatches ALL 11 pure-data shot primitives (`graded_footage`, `clean_device_3d`,
 * `skeletal_rig_stage`, `tilted_document_spotlight`, `animated_map_stage`, `data_story_chart`,
 * `evidence_cutout_stage`, `animated_svg_stage`, `multiframe_character`, `device_hand_stage`,
 * `hero_video_slot`) independently for atomic SHA-256 caching & surgical `--rerender-shot`.
 */

import React from 'react';
import { AbsoluteFill, useVideoConfig } from 'remotion';
import { AnimatedMapStage } from './AnimatedMapStage';
import { AnimatedSvgStage } from './AnimatedSvgStage';
import { CleanDevice3DStage } from './CleanDevice3DStage';
import { DataStoryChartStage } from './DataStoryChartStage';
import { DeviceHandStage } from './DeviceHandStage';
import { EscalationChainStage, type EscalationNode } from './EscalationChainStage';
import { EvidenceCutoutStage } from './EvidenceCutoutStage';
import { GradedFootageStage } from './GradedFootageStage';
import { MultiFrameCharacterStage } from './MultiFrameCharacterStage';
import { PhotoBurstStage, type PhotoBurstItem } from './PhotoBurstStage';
import { SkeletalRigStage } from './SkeletalRigStage';
import { TiltedDocumentSpotlight } from './TiltedDocumentSpotlight';
import type {
  DataChartPoint,
  DeviceScreenSlide,
  DocumentFocusTarget,
  FrameworkShotRenderProps,
  MapPinSpec,
  MapRouteSpec,
  SkeletalPoseKeyframe,
} from './types';

export const FrameworkShotComposition: React.FC<FrameworkShotRenderProps> = ({
  artDirection,
  shot,
  mediaUrls,
  svgMarkups = {},
  lottieAssets = {},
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

  if (shot.shotKind === 'clean_device_3d') {
    const screens = (payload.screens ?? []) as DeviceScreenSlide[];
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    return (
      <CleanDevice3DStage
        art={artDirection}
        deviceType={(payload.deviceType as 'phone' | 'laptop' | 'browser') ?? 'phone'}
        screens={screens}
        sideHeader={String(payload.sideHeader ?? 'LIVE TELEMETRY')}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}
        theme={(payload.theme as 'photo-blur' | 'paper-grain' | 'cinema-grain') ?? 'cinema-grain'}
        svgMarkups={svgMarkups}
        lottieAssets={lottieAssets}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'skeletal_rig_stage') {
    const exprMap = (payload.expressionMediaKeys ?? {}) as Record<string, string>;
    const expressionUrls: Record<string, string> = {};
    for (const [expr, mkey] of Object.entries(exprMap)) {
      if (mediaUrls[mkey]) expressionUrls[expr] = mediaUrls[mkey];
    }
    const modKeys = (payload.modularPartKeys ?? {}) as Record<string, string>;
    const modularParts =
      Object.keys(modKeys).length > 0
        ? {
            torsoUrl: modKeys.torso ? mediaUrls[modKeys.torso] : undefined,
            headUrl: modKeys.head ? mediaUrls[modKeys.head] : undefined,
            armLeftUrl: modKeys.armLeft ? mediaUrls[modKeys.armLeft] : undefined,
            armRightUrl: modKeys.armRight ? mediaUrls[modKeys.armRight] : undefined,
          }
        : undefined;

    return (
      <SkeletalRigStage
        art={artDirection}
        expressionUrls={expressionUrls}
        modularParts={modularParts}
        poseTrack={(payload.poseTrack ?? []) as SkeletalPoseKeyframe[]}
        svgMarkups={svgMarkups}
        lottieAssets={lottieAssets}
        backdropMood={(payload.backdropMood as 'warm-morning' | 'cold-studio' | 'paper-editorial') ?? 'warm-morning'}
        cameraMove={shot.cameraMove}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'animated_map_stage') {
    return (
      <AnimatedMapStage
        art={artDirection}
        title={payload.title ? String(payload.title) : undefined}
        subtitle={payload.subtitle ? String(payload.subtitle) : undefined}
        focusLon={Number(payload.focusLon ?? 10)}
        focusLat={Number(payload.focusLat ?? 26)}
        startZoom={Number(payload.startZoom ?? 1.05)}
        endZoom={Number(payload.endZoom ?? 1.38)}
        pins={(payload.pins ?? []) as MapPinSpec[]}
        routes={(payload.routes ?? []) as MapRouteSpec[]}
        theme={(payload.theme as 'dark-telemetry' | 'paper-vox') ?? 'dark-telemetry'}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'data_story_chart') {
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    return (
      <DataStoryChartStage
        art={artDirection}
        title={String(payload.title ?? '')}
        subtitle={payload.subtitle ? String(payload.subtitle) : undefined}
        sourceLabel={payload.sourceLabel ? String(payload.sourceLabel) : undefined}
        unit={payload.unit !== undefined ? String(payload.unit) : '%'}
        maxValue={payload.maxValue !== undefined ? Number(payload.maxValue) : undefined}
        points={(payload.points ?? []) as DataChartPoint[]}
        focusIndex={payload.focusIndex !== undefined ? Number(payload.focusIndex) : undefined}
        highlightAtSec={Number(payload.highlightAtSec ?? 1.2)}
        svgMarkups={svgMarkups}
        theme={(payload.theme as 'dark-editorial' | 'paper-editorial') ?? 'paper-editorial'}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'evidence_cutout_stage') {
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    return (
      <EvidenceCutoutStage
        art={artDirection}
        publication={String(payload.publication ?? 'REPORT')}
        dateLabel={payload.dateLabel ? String(payload.dateLabel) : undefined}
        headline={String(payload.headline ?? '')}
        bodyExcerpt={String(payload.bodyExcerpt ?? '')}
        highlightPhrase={payload.highlightPhrase ? String(payload.highlightPhrase) : undefined}
        highlightAtSec={Number(payload.highlightAtSec ?? 0.45)}
        badgeSvgKey={payload.badgeSvgKey ? String(payload.badgeSvgKey) : undefined}
        badgeLottieKey={payload.badgeLottieKey ? String(payload.badgeLottieKey) : undefined}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}
        theme={(payload.theme as 'paper-desk' | 'photo-blur' | 'cinema-dark') ?? 'paper-desk'}
        svgMarkups={svgMarkups}
        lottieAssets={lottieAssets}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'animated_svg_stage') {
    return (
      <AnimatedSvgStage
        art={artDirection}
        items={(payload.items ?? []) as Array<{ svgKey?: string; lottieKey?: string; label?: string; sublabel?: string; appearAtSec?: number; size?: number }>}
        svgMarkups={svgMarkups}
        lottieAssets={lottieAssets}
        headerKicker={payload.headerKicker ? String(payload.headerKicker) : undefined}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'photo_burst_stage') {
    return (
      <PhotoBurstStage
        art={artDirection}
        items={(payload.items ?? []) as PhotoBurstItem[]}
        mediaUrls={mediaUrls}
        filmGate={Boolean(payload.filmGate)}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'escalation_chain_stage') {
    return (
      <EscalationChainStage
        art={artDirection}
        mode={(payload.mode as 'chain-nodes' | 'diegetic-scrub') ?? 'chain-nodes'}
        title={String(payload.title ?? '')}
        subtitle={payload.subtitle ? String(payload.subtitle) : undefined}
        nodes={(payload.nodes ?? []) as EscalationNode[]}
        rewindAtSec={payload.rewindAtSec !== undefined ? Number(payload.rewindAtSec) : undefined}
        rewindHeadline={payload.rewindHeadline ? String(payload.rewindHeadline) : undefined}
        rewindSubline={payload.rewindSubline ? String(payload.rewindSubline) : undefined}
        theme={(payload.theme as 'paper-editorial' | 'cinema-dark') ?? 'paper-editorial'}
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
