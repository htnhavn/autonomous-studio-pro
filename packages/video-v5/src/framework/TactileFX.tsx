/**
 * @file TactileFX.tsx
 * @description Framework v9.0 Anti-AI Tactile & Optical Finishing Primitives.
 *
 * Directly ported from frame-by-frame study of Vox, Dodford, MagnatesMedia, Mustard & Flick Edit:
 *   1. `RoughenEdgesDefs`: SVG `<feTurbulence>` + `<feDisplacementMap>` filters that destroy
 *      sterile digital CSS rectangles on paper cutouts and yellow felt-tip highlighters.
 *   2. `DualFpsCrumpleOverlay`: Stepped **12fps** (`Math.floor(frame/2)*2`) animated paper crumple
 *      & subtle film dust floating over smooth 24/30fps camera motion (dual-framerate handmade feel!).
 *   3. `useImpactMicroShake`: Damped camera kick (`amplitude: 9–12px`, `decay: 220ms`) triggered
 *      EXCLUSIVELY on impact frames (`impactAtSec[]`) — strictly 0px outside impact windows!
 *   4. `FilmGateFrame`: Rounded 16mm archival film-gate mask with subtle warm edge halation (Mustard).
 */

import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';

export const RoughenEdgesDefs: React.FC = () => (
  <svg width={0} height={0} style={{ position: 'absolute', pointerEvents: 'none' }} aria-hidden>
    <defs>
      {/* Matches Premiere Pro `Roughen Edges (Border=38)` for hand-drawn marker highlights */}
      <filter id="roughenMarker" x="-8%" y="-25%" width="116%" height="150%">
        <feTurbulence type="fractalNoise" baseFrequency="0.045 0.14" numOctaves="3" seed="7" result="noise" />
        <feDisplacementMap in="SourceGraphic" in2="noise" scale="9" xChannelSelector="R" yChannelSelector="G" />
      </filter>

      {/* Jagged organic torn-paper border for physical editorial clippings */}
      <filter id="roughenPaper" x="-4%" y="-4%" width="108%" height="108%">
        <feTurbulence type="fractalNoise" baseFrequency="0.032" numOctaves="4" seed="19" result="pnoise" />
        <feDisplacementMap in="SourceGraphic" in2="pnoise" scale="11" xChannelSelector="R" yChannelSelector="G" />
      </filter>
    </defs>
  </svg>
);

interface DualFpsCrumpleOverlayProps {
  /** 'paper' for light Vox surfaces (multiply blend), 'film' for dark cinema/footage (screen blend) */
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

  // Subtle discrete 12fps texture jump (organic stop-motion paper/film life, NEVER smooth digital drift!)
  const seed = (steppedTick % 8) + 1;
  const shiftX = ((steppedTick * 37) % 18) - 9;
  const shiftY = ((steppedTick * 53) % 18) - 9;

  if (mode === 'film') {
    return (
      <AbsoluteFill style={{ pointerEvents: 'none', overflow: 'hidden' }}>
        <svg
          width="104%"
          height="104%"
          style={{
            position: 'absolute',
            left: '-2%',
            top: '-2%',
            transform: `translate3d(${shiftX}px, ${shiftY}px, 0)`,
            opacity,
            mixBlendMode: 'screen',
          }}
        >
          <filter id={`filmGrain12_${seed}`}>
            <feTurbulence type="fractalNoise" baseFrequency="0.82" numOctaves="2" seed={seed} />
            <feColorMatrix type="saturate" values="0" />
          </filter>
          <rect width="100%" height="100%" filter={`url(#filmGrain12_${seed})`} />
          {/* Occasional subtle analog dust specks on 12fps clock */}
          {Array.from({ length: 14 }).map((_, i) => {
            const cx = ((steppedTick * 193 + i * 277) % 1880) + 20;
            const cy = ((steppedTick * 131 + i * 199) % 1040) + 20;
            const r = (i % 3) * 0.7 + 0.8;
            return <circle key={i} cx={cx} cy={cy} r={r} fill="rgba(255,248,235,0.45)" />;
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill style={{ pointerEvents: 'none', overflow: 'hidden' }}>
      <svg
        width="104%"
        height="104%"
        style={{
          position: 'absolute',
          left: '-2%',
          top: '-2%',
          transform: `translate3d(${shiftX}px, ${shiftY}px, 0)`,
          opacity,
          mixBlendMode: 'multiply',
        }}
      >
        <filter id={`paperCrumple12_${seed}`}>
          <feTurbulence type="fractalNoise" baseFrequency="0.018 0.022" numOctaves="4" seed={seed} result="crumple" />
          <feColorMatrix
            type="matrix"
            values="0.35 0 0 0 0.62  0 0.34 0 0 0.60  0 0 0.32 0 0.56  0 0 0 1 0"
          />
        </filter>
        <rect width="100%" height="100%" filter={`url(#paperCrumple12_${seed})`} />
      </svg>
    </AbsoluteFill>
  );
};

/**
 * Compute damped impact-only camera micro-shake (ZERO shake outside 220ms impact window!).
 * Always pair with 101–102% overscan on the outer wrapper so edges never show black gaps.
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
