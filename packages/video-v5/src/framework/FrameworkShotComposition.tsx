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
import { AlphaOverlayStage, type AlphaOverlayPayload } from './AlphaOverlayStage';
import { AnimatedMapStage } from './AnimatedMapStage';
import { VisualExplainerStage, type VisualExplainerPayload } from './VisualExplainerStage';
import { PaperCutoutPuppetStage, type PaperCutoutPuppetPayload } from './PaperCutoutPuppetStage';
import { TornPaperCollageStage, type TornPaperCollagePayload } from './TornPaperCollageStage';
import { CuttingMatEvidenceStage, type CuttingMatEvidencePayload } from './CuttingMatEvidenceStage';
import { EditorialLineChartStage, type EditorialLineChartPayload } from './EditorialLineChartStage';
import { SvgPuppetStage, type SvgPuppetStagePayload } from './SvgPuppetStage';
import { BenchmarkMatrixStage } from './BenchmarkMatrixStage';
import { ProgressiveArchitectureStage } from './ProgressiveArchitectureStage';
import { ShikiCodeDiffStage } from './ShikiCodeDiffStage';
import { SystemsSimulationStage, type SystemsSimulationMode } from './SystemsSimulationStage';
import { ThreeHardwareTopologyStage, type HardwareTopologyKind } from './ThreeHardwareTopologyStage';
import {
  CorkboardCanvasStage,
  type CorkboardCameraKeyframe,
  type CorkboardCardItem,
  type CorkboardFocusCallout,
  type CorkboardHeaderNote,
} from './CorkboardCanvasStage';
import { KineticBeatMontageStage, type KineticBeatItem } from './KineticBeatMontageStage';
import {
  FlowLedgerStage,
  type DualClockRow,
  type SplitTreeEdge,
  type SplitTreeNode,
  type UnitGridGroup,
} from './FlowLedgerStage';
import {
  DocumentProofStage,
  type CharDiffCompareSpec,
  type DocumentFieldRow,
} from './DocumentProofStage';
import { KineticCaptionOverlay } from './KineticCaptionOverlay';
import { KineticImpactFX } from './KineticImpactFX';
import { TransitionOverlay } from './TransitionOverlay';
import { MysteryTeaseStage } from './MysteryTeaseStage';
import { SmoothStillStage } from './SmoothStillStage';
import { TwoClockCardStage, type TwoClockCardItem } from './TwoClockCardStage';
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
  ArchitectureEdgeSpec,
  ArchitectureNodeSpec,
  BenchmarkColumnSpec,
  BenchmarkRowSpec,
  DataChartPoint,
  DeviceScreenSlide,
  DocumentFocusTarget,
  FrameworkShotRenderProps,
  GlobeCameraStop,
  HardwareCalloutSpec,
  HighlightedCountrySpec,
  MapLegendItem,
  MapPinSpec,
  MapRouteSpec,
  SkeletalPoseKeyframe,
  ThreeCameraBeatSpec,
} from './types';

export const FrameworkShotComposition: React.FC<FrameworkShotRenderProps> = (props) => {
  const { shot, artDirection } = props;
  const showCaptions = shot.showKineticCaptions !== false &&
    Array.isArray(shot.captionWords) && shot.captionWords.length > 0;
  const overlay = shot.overlay?.style === 'editorial-bar' && showCaptions
    ? { ...shot.overlay, editorialBarBottomPx: Math.max(200, shot.overlay.editorialBarBottomPx ?? 0) }
    : shot.overlay;
  const stage = <FrameworkShotStage {...props} shot={{ ...shot, overlay }} />;
  const impact = shot.payload?.impactFx;
  const transition = String(shot.payload?.transitionFx ?? shot.transitionIn ?? '');
  return (
    <AbsoluteFill>
      {shot.shotKind === 'visual_explainer_stage' || shot.shotKind === 'paper_cutout_puppet_stage' || !impact ? stage : (
        <KineticImpactFX art={artDirection} spec={impact}>{stage}</KineticImpactFX>
      )}
      <TransitionOverlay kind={transition} />
      {showCaptions && <KineticCaptionOverlay words={shot.captionWords} art={artDirection} />}
    </AbsoluteFill>
  );
};

const FrameworkShotStage: React.FC<FrameworkShotRenderProps> = ({
  artDirection,
  shot,
  mediaUrls,
  svgMarkups = {},
  lottieAssets = {},
}) => {
  const { durationInFrames } = useVideoConfig();
  const payload = (shot.payload ?? {}) as Record<string, unknown>;

  if (shot.shotKind === 'mystery_tease_stage') {
    const bgKey = payload.backdropMediaKey ? String(payload.backdropMediaKey) : '';
    const silKey = payload.silhouetteMediaKey ? String(payload.silhouetteMediaKey) : '';
    return (
      <MysteryTeaseStage
        art={artDirection}
        mode={(payload.mode as 'silhouette-tease' | 'chapter-stinger') ?? 'silhouette-tease'}
        backdropUrl={bgKey ? mediaUrls[bgKey] : undefined}
        backdropPosterUrl={bgKey ? mediaUrls[`${bgKey}__poster`] : undefined}
        silhouetteImageUrl={silKey ? mediaUrls[silKey] : undefined}
        chapterBadge={payload.chapterBadge ? String(payload.chapterBadge) : undefined}
        kicker={payload.kicker ? String(payload.kicker) : undefined}
        headline={String(payload.headline ?? '')}
        subline={payload.subline ? String(payload.subline) : undefined}
        redactedHint={payload.redactedHint ? String(payload.redactedHint) : undefined}
        docHeaderLeft={payload.docHeaderLeft ? String(payload.docHeaderLeft) : undefined}
        docHeaderRight={payload.docHeaderRight ? String(payload.docHeaderRight) : undefined}
        docRows={Array.isArray(payload.docRows) ? (payload.docRows as never[]) : undefined}
        stampText={payload.stampText ? String(payload.stampText) : undefined}
        unlockTag={payload.unlockTag ? String(payload.unlockTag) : undefined}
        accentColor={payload.accentColor ? String(payload.accentColor) : undefined}
        impactAtSec={Array.isArray(payload.impactAtSec) ? (payload.impactAtSec as number[]) : undefined}

        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'alpha_overlay_stage') {
    return (
      <AlphaOverlayStage
        art={artDirection}
        alphaOverlay={payload.alphaOverlay as AlphaOverlayPayload | undefined}
        mediaUrls={mediaUrls}
        overlay={shot.overlay}

        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'smooth_still_stage') {
    const mediaKey = String(payload.mediaKey ?? '');
    const cutoutKey = payload.foregroundCutoutKey ? String(payload.foregroundCutoutKey) : '';
    return (
      <SmoothStillStage
        art={artDirection}
        imageUrl={mediaUrls[mediaKey] ?? ''}
        foregroundCutoutUrl={cutoutKey ? mediaUrls[cutoutKey] : undefined}
        cameraMove={shot.cameraMove}
        gradeMood={shot.gradeMood}
        duotoneTint={payload.duotoneTint ? String(payload.duotoneTint) : undefined}
        blurBackground={Boolean(payload.blurBackground)}

        zHeadline={payload.zHeadline as { text: string; subline?: string; color?: string; fontSizePx?: number } | undefined}
        alphaOverlay={payload.alphaOverlay as AlphaOverlayPayload | undefined}
        mediaUrls={mediaUrls}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'corkboard_canvas_stage') {
    return (
      <CorkboardCanvasStage
        art={artDirection}
        surface={(payload.surface as 'corkboard' | 'detective-dark' | 'editorial-paper') ?? 'corkboard'}
        topicBadge={payload.topicBadge ? String(payload.topicBadge) : undefined}
        cameraPath={(payload.cameraPath ?? []) as CorkboardCameraKeyframe[]}
        headerNote={payload.headerNote as CorkboardHeaderNote | undefined}
        items={(payload.items ?? []) as CorkboardCardItem[]}
        strings={(payload.strings ?? []) as Array<{ fromId: string; toId: string; appearAtSec?: number }>}
        focusCallout={payload.focusCallout as CorkboardFocusCallout | undefined}
        mediaUrls={mediaUrls}

        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'kinetic_beat_montage') {
    return (
      <KineticBeatMontageStage
        art={artDirection}
        beats={(payload.beats ?? []) as KineticBeatItem[]}
        mediaUrls={mediaUrls}

        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'two_clock_card_stage') {
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    return (
      <TwoClockCardStage
        art={artDirection}
        layout={(payload.layout as 'swap' | 'stack-3' | 'split-2') ?? 'swap'}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}
        backdropVariant={(payload.backdropVariant as 'photo-blur' | 'blueprint-grid' | 'cinema-grain') ?? 'photo-blur'}
        topicHeader={payload.topicHeader ? String(payload.topicHeader) : undefined}
        cards={(payload.cards ?? []) as TwoClockCardItem[]}
        mediaUrls={mediaUrls}

        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'graded_footage') {
    if (Boolean(payload.overlayOnly)) {
      return (
        <AlphaOverlayStage
          art={artDirection}
          alphaOverlay={payload.alphaOverlay as AlphaOverlayPayload | undefined}
          mediaUrls={mediaUrls}
          overlay={shot.overlay}
          durationInFrames={durationInFrames}
        />
      );
    }
    const mediaKey = String(payload.mediaKey ?? '');
    const videoUrl = mediaUrls[mediaKey] ?? '';
    return (
      <GradedFootageStage
        art={artDirection}
        videoUrl={videoUrl}
        posterUrl={mediaKey ? mediaUrls[`${mediaKey}__poster`] : undefined}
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
    const secExprMap = (payload.secondaryExpressionMediaKeys ?? {}) as Record<string, string>;
    const secondaryExpressionUrls: Record<string, string> = {};
    for (const [expr, mkey] of Object.entries(secExprMap)) {
      if (mediaUrls[mkey]) secondaryExpressionUrls[expr] = mediaUrls[mkey];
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
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';

    return (
      <SkeletalRigStage
        art={artDirection}
        expressionUrls={expressionUrls}
        secondaryExpressionUrls={Object.keys(secondaryExpressionUrls).length > 0 ? secondaryExpressionUrls : undefined}
        modularParts={modularParts}
        poseTrack={(payload.poseTrack ?? []) as SkeletalPoseKeyframe[]}
        svgMarkups={svgMarkups}
        lottieAssets={lottieAssets}
        layout={(payload.layout as 'split-prop' | 'stage-pair' | 'photo-pip') ?? 'split-prop'}
        headline={payload.headline ? String(payload.headline) : undefined}
        accentWords={Array.isArray(payload.accentWords) ? (payload.accentWords as string[]) : undefined}
        characterLabel={payload.characterLabel ? String(payload.characterLabel) : undefined}
        secondaryCharacterLabel={payload.secondaryCharacterLabel ? String(payload.secondaryCharacterLabel) : undefined}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}
        sourceLabel={payload.sourceLabel ? String(payload.sourceLabel) : undefined}
        backdropMood={(payload.backdropMood as 'warm-morning' | 'cold-studio' | 'paper-editorial') ?? 'warm-morning'}
        cameraMove={shot.cameraMove}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'flow_ledger_stage') {
    return (
      <FlowLedgerStage
        art={artDirection}
        mode={(payload.mode as 'dual-clock-timeline' | 'unit-grid' | 'money-split-tree') ?? 'money-split-tree'}
        kicker={payload.kicker ? String(payload.kicker) : undefined}
        title={String(payload.title ?? '')}
        footerNote={payload.footerNote ? String(payload.footerNote) : undefined}
        clockRows={(payload.clockRows ?? []) as DualClockRow[]}
        highlightWindowText={payload.highlightWindowText ? String(payload.highlightWindowText) : undefined}
        highlightAppearAtSec={payload.highlightAppearAtSec !== undefined ? Number(payload.highlightAppearAtSec) : undefined}
        totalUnits={payload.totalUnits !== undefined ? Number(payload.totalUnits) : undefined}
        unitLabel={payload.unitLabel ? String(payload.unitLabel) : undefined}
        unitGroups={(payload.unitGroups ?? []) as UnitGridGroup[]}
        nodes={(payload.nodes ?? []) as SplitTreeNode[]}
        edges={(payload.edges ?? []) as SplitTreeEdge[]}

        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'document_proof_stage') {
    return (
      <DocumentProofStage
        art={artDirection}
        documentTitle={String(payload.documentTitle ?? 'DOCUMENT PROOF')}
        documentMeta={payload.documentMeta ? String(payload.documentMeta) : undefined}
        stampBadge={payload.stampBadge ? String(payload.stampBadge) : undefined}
        stampAppearAtSec={payload.stampAppearAtSec !== undefined ? Number(payload.stampAppearAtSec) : undefined}
        fields={(payload.fields ?? []) as DocumentFieldRow[]}
        focusZoomAtSec={payload.focusZoomAtSec !== undefined ? Number(payload.focusZoomAtSec) : undefined}
        charDiffCompare={payload.charDiffCompare as CharDiffCompareSpec | undefined}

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
        focusLon={Number(payload.focusLon ?? 90.4)}
        focusLat={Number(payload.focusLat ?? 23.8)}
        startZoom={Number(payload.startZoom ?? 1.15)}
        endZoom={Number(payload.endZoom ?? 1.65)}
        cameraStops={payload.cameraStops as GlobeCameraStop[] | undefined}
        highlightedCountries={(payload.highlightedCountries ?? []) as HighlightedCountrySpec[]}
        pins={(payload.pins ?? []) as MapPinSpec[]}
        routes={(payload.routes ?? []) as MapRouteSpec[]}
        legend={(payload.legend ?? []) as MapLegendItem[]}
        theme={(payload.theme as 'dark-telemetry' | 'paper-vox') ?? 'dark-telemetry'}

        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'data_story_chart') {
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    const resolvedFocus =
      payload.focusIndex !== undefined
        ? Number(payload.focusIndex)
        : payload.highlightIndex !== undefined
          ? Number(payload.highlightIndex)
          : undefined;
    return (
      <DataStoryChartStage
        art={artDirection}
        eyebrow={payload.eyebrow ? String(payload.eyebrow) : undefined}
        title={String(payload.title ?? '')}
        subtitle={payload.subtitle ? String(payload.subtitle) : undefined}
        sourceLabel={payload.sourceLabel ? String(payload.sourceLabel) : undefined}
        unit={payload.unit !== undefined ? String(payload.unit) : '%'}
        maxValue={payload.maxValue !== undefined ? Number(payload.maxValue) : undefined}
        points={(payload.points ?? []) as DataChartPoint[]}
        focusIndex={resolvedFocus}
        highlightAtSec={Number(payload.highlightAtSec ?? 1.2)}
        chartStyle={(payload.chartStyle as 'bars' | 'waffle-grid') ?? 'bars'}
        totalCells={payload.totalCells !== undefined ? Number(payload.totalCells) : undefined}
        activeCells={payload.activeCells !== undefined ? Number(payload.activeCells) : undefined}
        activeLabel={payload.activeLabel ? String(payload.activeLabel) : undefined}
        idleLabel={payload.idleLabel ? String(payload.idleLabel) : undefined}
        heroMetric={payload.heroMetric ? String(payload.heroMetric) : undefined}
        heroCaption={payload.heroCaption ? String(payload.heroCaption) : undefined}
        dimAtSec={payload.dimAtSec !== undefined ? Number(payload.dimAtSec) : undefined}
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

  if (shot.shotKind === 'progressive_architecture_stage') {
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    return (
      <ProgressiveArchitectureStage
        art={artDirection}
        eyebrow={payload.eyebrow ? String(payload.eyebrow) : undefined}
        title={String(payload.title ?? '')}
        subtitle={payload.subtitle ? String(payload.subtitle) : undefined}
        sourceLabel={payload.sourceLabel ? String(payload.sourceLabel) : undefined}
        nodes={(payload.nodes ?? []) as ArchitectureNodeSpec[]}
        edges={(payload.edges ?? []) as ArchitectureEdgeSpec[]}
        focusNodeId={payload.focusNodeId ? String(payload.focusNodeId) : undefined}
        focusAtSec={payload.focusAtSec !== undefined ? Number(payload.focusAtSec) : undefined}
        theme={(payload.theme as 'dark-editorial' | 'paper-editorial') ?? 'dark-editorial'}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}
        svgMarkups={svgMarkups}

        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'shiki_code_diff_stage') {
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    return (
      <ShikiCodeDiffStage
        art={artDirection}
        eyebrow={payload.eyebrow ? String(payload.eyebrow) : undefined}
        title={String(payload.title ?? '')}
        filename={payload.filename ? String(payload.filename) : undefined}
        lang={payload.lang ? String(payload.lang) : undefined}
        code={String(payload.code ?? '')}
        focusLines={Array.isArray(payload.focusLines) ? (payload.focusLines as number[]) : undefined}
        addedLines={Array.isArray(payload.addedLines) ? (payload.addedLines as number[]) : undefined}
        removedLines={Array.isArray(payload.removedLines) ? (payload.removedLines as number[]) : undefined}
        focusAtSec={payload.focusAtSec !== undefined ? Number(payload.focusAtSec) : undefined}
        diffRevealAtSec={payload.diffRevealAtSec !== undefined ? Number(payload.diffRevealAtSec) : undefined}
        calloutText={payload.calloutText ? String(payload.calloutText) : undefined}
        calloutLine={payload.calloutLine !== undefined ? Number(payload.calloutLine) : undefined}
        terminalCommand={payload.terminalCommand ? String(payload.terminalCommand) : undefined}
        terminalLine={payload.terminalLine ? String(payload.terminalLine) : undefined}
        terminalStatus={(payload.terminalStatus as 'PASS' | 'FAIL' | 'WARN' | 'LIVE') ?? 'PASS'}
        sourceLabel={payload.sourceLabel ? String(payload.sourceLabel) : undefined}
        theme={(payload.theme as 'dark-editorial' | 'paper-editorial') ?? 'dark-editorial'}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}

        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'systems_simulation_stage') {
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    return (
      <SystemsSimulationStage
        art={artDirection}
        mode={(payload.mode as SystemsSimulationMode) ?? 'queue_bottleneck'}
        eyebrow={payload.eyebrow ? String(payload.eyebrow) : undefined}
        title={String(payload.title ?? '')}
        sourceLabel={payload.sourceLabel ? String(payload.sourceLabel) : undefined}
        config={(payload.config as Record<string, unknown> | undefined) ?? payload}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}

        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'three_hardware_topology_stage') {
    return (
      <ThreeHardwareTopologyStage
        art={artDirection}
        topology={(payload.topology as HardwareTopologyKind) ?? 'gpu_cluster'}
        eyebrow={payload.eyebrow ? String(payload.eyebrow) : undefined}
        title={String(payload.title ?? '')}
        sourceLabel={payload.sourceLabel ? String(payload.sourceLabel) : undefined}
        callouts={(payload.callouts ?? []) as HardwareCalloutSpec[]}
        cameraBeats={Array.isArray(payload.cameraBeats) ? (payload.cameraBeats as ThreeCameraBeatSpec[]) : undefined}
        bpm={payload.bpm !== undefined ? Number(payload.bpm) : undefined}
        bloomStrength={payload.bloomStrength !== undefined ? Number(payload.bloomStrength) : undefined}
        activeRatio={payload.activeRatio !== undefined ? Number(payload.activeRatio) : undefined}
        unitCount={payload.unitCount !== undefined ? Number(payload.unitCount) : undefined}
        alertUnitIndex={payload.alertUnitIndex !== undefined ? Number(payload.alertUnitIndex) : undefined}
        cameraOrbitStartDeg={
          payload.cameraOrbitStartDeg !== undefined ? Number(payload.cameraOrbitStartDeg) : undefined
        }
        cameraOrbitEndDeg={payload.cameraOrbitEndDeg !== undefined ? Number(payload.cameraOrbitEndDeg) : undefined}
        accentColor={payload.accentColor ? String(payload.accentColor) : undefined}

        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'visual_explainer_stage') {
    return (
      <VisualExplainerStage
        art={artDirection}
        payload={payload as unknown as VisualExplainerPayload}
        svgMarkups={svgMarkups}
        lottieAssets={lottieAssets}
        mediaUrls={mediaUrls}
        overlay={shot.overlay}
      />
    );
  }

  if (shot.shotKind === 'paper_cutout_puppet_stage') {
    return (
      <PaperCutoutPuppetStage
        art={artDirection}
        payload={payload as unknown as PaperCutoutPuppetPayload}
        mediaUrls={mediaUrls}
        svgMarkups={svgMarkups}
        lottieAssets={lottieAssets}
        captionWords={shot.captionWords}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'torn_paper_collage_stage') {
    return (
      <TornPaperCollageStage
        art={artDirection}
        payload={payload as unknown as TornPaperCollagePayload}
        mediaUrls={mediaUrls}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'cutting_mat_evidence_stage') {
    return (
      <CuttingMatEvidenceStage
        art={artDirection}
        payload={payload as unknown as CuttingMatEvidencePayload}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'editorial_line_chart_stage') {
    return (
      <EditorialLineChartStage
        art={artDirection}
        payload={payload as unknown as EditorialLineChartPayload}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'svg_puppet_stage') {
    return (
      <SvgPuppetStage
        art={artDirection}
        payload={payload as unknown as SvgPuppetStagePayload}
        mediaUrls={mediaUrls}
        svgMarkups={svgMarkups}
        captionWords={shot.captionWords}
        overlay={shot.overlay}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (shot.shotKind === 'benchmark_matrix_stage') {
    const bgKey = payload.backdropImageKey ? String(payload.backdropImageKey) : '';
    return (
      <BenchmarkMatrixStage
        art={artDirection}
        eyebrow={payload.eyebrow ? String(payload.eyebrow) : undefined}
        title={String(payload.title ?? '')}
        subtitle={payload.subtitle ? String(payload.subtitle) : undefined}
        sourceLabel={String(payload.sourceLabel ?? '')}
        asOfDate={payload.asOfDate ? String(payload.asOfDate) : undefined}
        columns={(payload.columns ?? []) as BenchmarkColumnSpec[]}
        rows={(payload.rows ?? []) as BenchmarkRowSpec[]}
        highlightRowIndex={payload.highlightRowIndex !== undefined ? Number(payload.highlightRowIndex) : undefined}
        highlightAtSec={payload.highlightAtSec !== undefined ? Number(payload.highlightAtSec) : undefined}
        summaryCallout={
          payload.summaryCallout as
            | { label: string; value: string; tone?: 'amber' | 'cyan' | 'success' | 'alert' }
            | undefined
        }
        theme={(payload.theme as 'dark-editorial' | 'paper-editorial') ?? 'dark-editorial'}
        backdropImageUrl={bgKey ? mediaUrls[bgKey] : undefined}

        overlay={shot.overlay}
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
