/**
 * @file GradedFootageStage.tsx
 * @description Generic Commercial-Safe Real Footage Stage with Unidirectional Cinema Motion.
 *
 * Plays real commercial-safe 1080p footage via Remotion `<OffthreadVideo>` with:
 *   - Strictly UNIDIRECTIONAL smooth camera move (ZERO dizzy sinusoidal shake!)
 *   - Topic-adaptive cinema color grade (`warm-cinema` | `cold-dystopia` | `neutral-doc`)
 *   - Subtle cinema lens vignette
 *   - Optional `<StampTitle />` physical stamping or editorial typography overlay.
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, Video, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { StampTitle } from './StampTitle';
import type { ArtDirectionTokens, StampOverlaySpec, UnidirectionalCameraMove } from './types';

interface GradedFootageStageProps {
  art: ArtDirectionTokens;
  videoUrl: string;
  posterUrl?: string;
  overlayOnly?: boolean;
  startFromSec?: number;
  playbackRate?: number;
  cameraMove?: UnidirectionalCameraMove;
  gradeMood?: 'warm-cinema' | 'cold-dystopia' | 'neutral-doc';
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const GradedFootageStage: React.FC<GradedFootageStageProps> = ({
  art,
  videoUrl,
  posterUrl,
  overlayOnly = false,
  startFromSec = 0,
  playbackRate = 1.0,
  cameraMove = 'dolly-in',
  gradeMood = 'neutral-doc',
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  if (overlayOnly) {
    // Transparent Chromium overlay pass (composited over real FFmpeg-graded 1080p MP4 at 75x speed!)
    return (
      <AbsoluteFill style={{ backgroundColor: 'transparent', overflow: 'hidden' }}>
        {overlay && (
          <StampTitle
            art={art}
            spec={{ ...overlay, blurBackground: false }}
            durationInFrames={durationInFrames}
          />
        )}
      </AbsoluteFill>
    );
  }

  let scale = 1.0;
  let tx = 0;
  if (cameraMove === 'dolly-in') {
    scale = interpolate(p, [0, 1], [1.0, 1.055]);
  } else if (cameraMove === 'dolly-out') {
    scale = interpolate(p, [0, 1], [1.06, 1.0]);
  } else if (cameraMove === 'pan-right') {
    scale = 1.06;
    tx = interpolate(p, [0, 1], [-24, 24]);
  } else if (cameraMove === 'pan-left') {
    scale = 1.06;
    tx = interpolate(p, [0, 1], [24, -24]);
  } else if (cameraMove === 'snap-in') {
    const snap = interpolate(t, [0, 0.22], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.exp),
    });
    scale = 1.0 + 0.055 * snap + 0.02 * p;
  }

  const gradeFilter =
    gradeMood === 'cold-dystopia'
      ? 'contrast(1.10) saturate(0.84) brightness(0.92)'
      : gradeMood === 'warm-cinema'
        ? 'contrast(1.06) saturate(1.08) brightness(0.98)'
        : 'contrast(1.04) saturate(1.02)';

  return (
    <AbsoluteFill style={{ backgroundColor: art.darkSurface, overflow: 'hidden' }}>
      <AbsoluteFill
        style={{
          transform: `translate3d(${tx.toFixed(2)}px, 0, 0) scale(${scale.toFixed(4)})`,
          filter: gradeFilter,
        }}
      >
        {posterUrl && (
          <Img
            src={posterUrl}
            style={{
              position: 'absolute',
              inset: 0,
              width: '100%',
              height: '100%',
              objectFit: 'cover',
            }}
          />
        )}
        <Video
          src={videoUrl}
          muted
          loop
          startFrom={Math.max(1, Math.round(startFromSec * fps))}
          playbackRate={playbackRate}
          style={{
            position: 'relative',
            width: '100%',
            height: '100%',
            objectFit: 'cover',
          }}
        />
      </AbsoluteFill>

      {/* Subtle cinema lens vignette */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background: 'radial-gradient(ellipse 84% 78% at 50% 50%, transparent 56%, rgba(5,7,11,0.52) 100%)',
        }}
      />

      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
