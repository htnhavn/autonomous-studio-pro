/**
 * @file TactileFX.tsx
 * @description Framework v10.0 Anti-AI Tactile & Optical Finishing Primitives (ZERO Runtime SVG Turbulence!).
 *
 * Phase 0 Performance Rule:
 *   Runtime `<feTurbulence>` / `<feDisplacementMap>` SVG filters are PERMANENTLY BANNED because
 *   Chromium software-rasterizes them every frame (5x-10x slowdown on 8GB machines).
 *   Instead we use:
 *     1. Pre-baked seamless 512x512 PNG grain/crumple tiles (`public/textures/`) stepped at 12fps via CSS.
 *     2. Deterministic CSS `clip-path: polygon(...)` torn-paper & marker-stroke masks (GPU instant).
 *     3. `useImpactMicroShake`: damped camera kick exclusively inside 220ms impact windows.
 *     4. `FilmGateFrame`: rounded 16mm archival film-gate mask.
 */

import React from 'react';
import { AbsoluteFill, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

const FILM_GRAIN_TILES = [
  staticFile('textures/film_grain_0.png'),
  staticFile('textures/film_grain_1.png'),
  staticFile('textures/film_grain_2.png'),
  staticFile('textures/film_grain_3.png'),
];

const PAPER_CRUMPLE_TILES = [
  staticFile('textures/paper_crumple_0.png'),
  staticFile('textures/paper_crumple_1.png'),
  staticFile('textures/paper_crumple_2.png'),
  staticFile('textures/paper_crumple_3.png'),
];

/** Organic hand-drawn felt-tip marker polygon (instant CSS clip-path, zero feDisplacementMap). */
export const MARKER_CLIP_PATH =
  'polygon(0.6% 8%, 14% 2%, 31% 6%, 52% 1%, 74% 5%, 91% 2%, 99.4% 9%, 98.8% 92%, 84% 98%, 63% 93%, 41% 99%, 19% 94%, 1.2% 96%)';

/** Organic torn-paper cutout border polygon (instant CSS clip-path, zero feDisplacementMap). */
export const TORN_PAPER_CLIP_PATH =
  'polygon(0.3% 0.8%, 8% 0.2%, 17% 0.9%, 28% 0.3%, 39% 0.8%, 51% 0.2%, 63% 0.9%, 75% 0.3%, 87% 0.8%, 96% 0.2%, 99.7% 0.9%, 99.4% 14%, 99.8% 29%, 99.3% 46%, 99.8% 63%, 99.4% 81%, 99.7% 99.1%, 91% 99.7%, 79% 99.1%, 67% 99.8%, 54% 99.2%, 41% 99.7%, 27% 99.1%, 14% 99.8%, 3% 99.2%, 0.3% 99.4%, 0.6% 82%, 0.2% 64%, 0.7% 45%, 0.2% 27%, 0.6% 12%)';

/** No-op legacy mount kept for backwards-compatible imports (runtime SVG filters removed). */
export const RoughenEdgesDefs: React.FC = () => null;

interface DualFpsCrumpleOverlayProps {
  /** 'paper' for light editorial surfaces (multiply blend), 'film' for dark cinema/footage (screen blend) */
  mode?: 'paper' | 'film';
  opacity?: number;
  stepFps?: number;
}

export const DualFpsCrumpleOverlay: React.FC<DualFpsCrumpleOverlayProps> = ({
  mode = 'paper',
  opacity = 0.22,
  stepFps = 12,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const step = Math.max(1, Math.round(fps / stepFps));
  const steppedTick = Math.floor(frame / step);

  const tileIdx = steppedTick % 4;
  const posX = (steppedTick * 97) % 512;
  const posY = (steppedTick * 131) % 512;

  if (mode === 'film') {
    return (
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          backgroundImage: `url(${FILM_GRAIN_TILES[tileIdx]})`,
          backgroundRepeat: 'repeat',
          backgroundSize: '512px 512px',
          backgroundPosition: `${posX}px ${posY}px`,
          opacity,
          mixBlendMode: 'screen',
        }}
      />
    );
  }

  return (
    <AbsoluteFill
      style={{
        pointerEvents: 'none',
        backgroundImage: `url(${PAPER_CRUMPLE_TILES[tileIdx]})`,
        backgroundRepeat: 'repeat',
        backgroundSize: '512px 512px',
        backgroundPosition: `${posX}px ${posY}px`,
        opacity,
        mixBlendMode: 'multiply',
      }}
    />
  );
};

/**
 * Compute damped impact-only camera micro-shake (ZERO shake outside 220ms impact window!).
 * Always pair with 101-102% overscan on the outer wrapper so edges never show black gaps.
 */
export function useImpactMicroShake(impactAtSec: number[] = [], amplitudePx = 10): { x: number; y: number; rot: number } {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  let sx = 0;
  let sy = 0;
  let srot = 0;

  for (const imp of impactAtSec) {
    const dt = t - imp;
    if (dt >= 0 && dt < 0.24) {
      const decay = Math.exp(-dt * 14.0);
      sx += Math.sin(dt * 175.0) * amplitudePx * decay;
      sy += Math.cos(dt * 210.0) * amplitudePx * 0.72 * decay;
      srot += Math.sin(dt * 150.0) * 0.45 * decay;
    }
  }
  return { x: sx, y: sy, rot: srot };
}

export const FilmGateFrame: React.FC<{ enabled?: boolean }> = ({ enabled = false }) => {
  if (!enabled) return null;
  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      <svg width={1920} height={1080} style={{ position: 'absolute', inset: 0 }}>
        <defs>
          <mask id="film16mmGate">
            <rect width={1920} height={1080} fill="white" />
            <rect x={44} y={32} width={1832} height={1016} rx={36} ry={36} fill="black" />
          </mask>
        </defs>
        <rect width={1920} height={1080} fill="#08090C" mask="url(#film16mmGate)" />
        <rect x={44} y={32} width={1832} height={1016} rx={36} ry={36} fill="none" stroke="rgba(255,244,225,0.12)" strokeWidth={2} />
      </svg>
    </AbsoluteFill>
  );
};
