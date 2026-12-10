/**
 * @file EpisodeChapterComposition.tsx
 * @description Master Engine v5.0 Chapter Composition.
 *
 * Orchestrates all specialist visual engines (Three.js/GLSL 3D, Canvas2D Systems Sim,
 * 3D Primary-Source Evidence Plates + Rough.js, D3 Mathematical Data-Viz, Shiki Code AST,
 * Progressive Architecture Flows) inside our 30% locked `Obsidian Signal` Brand Kit,
 * complete with `@remotion/motion-blur` transitions and exact `1.0s` mid-roll silence breath.
 */

import React from 'react';
import { AbsoluteFill, Audio, Sequence, useVideoConfig } from 'remotion';
import { getBrandKit } from './brand/tokens';
import { ChapterDividerCard, ColdOpenThesisStage, SourceIndexBadge } from './brand/EditorialChrome';
import { OpticalAtmosphere } from './engines/OpticalAtmosphere';
import { CinematicCamera } from './engines/CinematicCamera';
import { ThreeTopologyStage } from './engines/ThreeTopologyStage';
import { CanvasSimulationStage } from './engines/CanvasSimulationStage';
import { PrimarySourcePlate } from './engines/PrimarySourcePlate';
import { EditorialDataStage } from './engines/EditorialDataStage';
import { ShikiCodeStage } from './engines/ShikiCodeStage';
import { ProgressiveArchitectureStage } from './engines/ProgressiveArchitectureStage';
import type { HydratedChapterProps, V5BeatSpec } from './types/v5-brief';

const BeatDispatcher: React.FC<{
  beat: V5BeatSpec;
  props: HydratedChapterProps;
  durationInFrames: number;
}> = ({ beat, props, durationInFrames }) => {
  const brand = getBrandKit(props.brief.brandKitId);
  const citation = props.brief.citations.find((c) => c.id === beat.citationId);
  const chapterLabel = `CH.${String(props.chapter.index).padStart(2, '0')} // ${props.chapter.title}`;

  const accentBias =
    beat.engine === 'three-topology' || beat.engine === 'shiki-code-stage'
      ? 'cyan'
      : beat.engine === 'cold-open-thesis'
        ? 'crimson'
        : beat.engine === 'primary-source-plate'
          ? 'amber'
          : 'neutral';

  const renderInner = () => {
    switch (beat.engine) {
      case 'chapter-card':
        return (
          <ChapterDividerCard
            brand={brand}
            chapterNumber={props.chapter.index}
            title={String(beat.payload.title ?? props.chapter.title)}
            subtitle={beat.payload.subtitle ? String(beat.payload.subtitle) : props.chapter.subtitle}
            openLoopQuestion={
              beat.payload.openLoopQuestion
                ? String(beat.payload.openLoopQuestion)
                : props.chapter.openLoopQuestion
            }
            durationInFrames={durationInFrames}
          />
        );
      case 'cold-open-thesis':
        return <ColdOpenThesisStage brand={brand} payload={beat.payload} durationInFrames={durationInFrames} />;
      case 'three-topology':
        return <ThreeTopologyStage brand={brand} payload={beat.payload} durationInFrames={durationInFrames} />;
      case 'canvas-simulation':
        return <CanvasSimulationStage brand={brand} payload={beat.payload} durationInFrames={durationInFrames} />;
      case 'primary-source-plate':
        return (
          <PrimarySourcePlate
            brand={brand}
            payload={beat.payload}
            evidenceAssets={props.evidenceAssets}
            durationInFrames={durationInFrames}
          />
        );
      case 'd3-data-chart':
        return <EditorialDataStage brand={brand} payload={beat.payload} durationInFrames={durationInFrames} />;
      case 'shiki-code-stage':
        return <ShikiCodeStage brand={brand} payload={beat.payload} durationInFrames={durationInFrames} />;
      case 'progressive-architecture':
        return (
          <ProgressiveArchitectureStage
            brand={brand}
            payload={beat.payload}
            durationInFrames={durationInFrames}
          />
        );
      default:
        return <ColdOpenThesisStage brand={brand} payload={beat.payload} durationInFrames={durationInFrames} />;
    }
  };

  return (
    <AbsoluteFill>
      <OpticalAtmosphere
        brand={brand}
        intensity={beat.pacingValley ? 'valley' : beat.engine === 'cold-open-thesis' ? 'dramatic' : 'subtle'}
        accentBias={accentBias}
        showGrid={beat.engine !== 'three-topology'}
      />
      <CinematicCamera
        move={beat.camera ?? (beat.engine === 'three-topology' ? 'static-handheld' : 'slow-push')}
        durationInFrames={durationInFrames}
        seed={beat.id}
      >
        {renderInner()}
      </CinematicCamera>
      {beat.engine !== 'chapter-card' && (
        <SourceIndexBadge brand={brand} citation={citation} chapterLabel={chapterLabel} />
      )}
    </AbsoluteFill>
  );
};

export const EpisodeChapterComposition: React.FC<HydratedChapterProps> = (props) => {
  const { fps } = useVideoConfig();
  const brand = getBrandKit(props.brief.brandKitId);
  const chStartSec = props.chapterTiming.start_sec;
  const totalChFrames = Math.max(1, Math.round(props.chapterTiming.duration_sec * fps));

  const beatTimingsById = new Map(props.chapterTiming.beats.map((b) => [b.beat_id, b]));

  return (
    <AbsoluteFill style={{ backgroundColor: brand.bgVoid }}>
      {props.chapterAudioUrl && <Audio src={props.chapterAudioUrl} />}

      {props.chapter.beats.map((beat) => {
        const t = beatTimingsById.get(beat.id);
        if (!t) return null;
        const from = Math.max(0, Math.round((t.start_sec - chStartSec) * fps));
        const dur = Math.max(15, Math.round(t.duration_sec * fps));
        return (
          <Sequence key={beat.id} from={from} durationInFrames={dur} name={beat.id}>
            <BeatDispatcher beat={beat} props={props} durationInFrames={dur} />
          </Sequence>
        );
      })}

      {/* Deliberate 1.0s clean breath / mid-roll transition hold at chapter end */}
      {props.chapterTiming.trailing_pause_sec > 0 && (() => {
        const pauseFrames = Math.max(1, Math.round(props.chapterTiming.trailing_pause_sec * fps));
        const pauseFrom = Math.max(0, totalChFrames - pauseFrames);
        return (
          <Sequence from={pauseFrom} durationInFrames={pauseFrames} name="midroll-pause-1s">
            <AbsoluteFill style={{ backgroundColor: brand.bgVoid }}>
              <OpticalAtmosphere brand={brand} intensity="valley" showGrid={false} />
            </AbsoluteFill>
          </Sequence>
        );
      })()}
    </AbsoluteFill>
  );
};
