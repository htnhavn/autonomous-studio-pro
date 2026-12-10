/**
 * @file MultiFrameCharacterStage.tsx
 * @description Generic Multi-Keyframe Animated Character & Environment Stage.
 *
 * Anti-Dizzy Discipline (Vox + Kurzgesagt + LEMMiNO):
 *   - Supports sequential keyframe plates (`frames[]`: e.g., drowsy/eyes-closed -> shocked/eyes-open)
 *     so characters ACTUALLY act instead of sitting as a single static JPEG.
 *   - Strictly UNIDIRECTIONAL smooth cinema dolly (`<= 1.5% scale/s`, ZERO sinusoidal camera shake!).
 *   - Optional diegetic subtle atmosphere (`rain`, `dust`, `screen_glow`, `data_pulse`, `none`).
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { StampTitle } from './StampTitle';
import type { ArtDirectionTokens, StampOverlaySpec, UnidirectionalCameraMove } from './types';

interface KeyframeSpec {
  mediaKey: string;
  atSec: number;
  fadeDurSec?: number;
}

interface MultiFrameCharacterStageProps {
  art: ArtDirectionTokens;
  frames: KeyframeSpec[];
  mediaUrls: Record<string, string>;
  cameraMove?: UnidirectionalCameraMove;
  atmosphere?: 'rain' | 'dust' | 'screen_glow' | 'data_pulse' | 'none';
  gradeMood?: 'warm-cinema' | 'cold-dystopia' | 'neutral-doc';
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const MultiFrameCharacterStage: React.FC<MultiFrameCharacterStageProps> = ({
  art,
  frames,
  mediaUrls,
  cameraMove = 'dolly-in',
  atmosphere = 'none',
  gradeMood = 'warm-cinema',
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  // Strictly unidirectional smooth camera move (ZERO dizzy sinusoidal sway!)
  let scale = 1.0;
  let tx = 0;
  if (cameraMove === 'dolly-in') {
    scale = interpolate(p, [0, 1], [1.0, 1.065]);
  } else if (cameraMove === 'dolly-out') {
    scale = interpolate(p, [0, 1], [1.07, 1.0]);
  } else if (cameraMove === 'pan-right') {
    scale = 1.06;
    tx = interpolate(p, [0, 1], [-28, 28]);
  } else if (cameraMove === 'pan-left') {
    scale = 1.06;
    tx = interpolate(p, [0, 1], [28, -28]);
  } else if (cameraMove === 'snap-in') {
    const snap = interpolate(t, [0, 0.24], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.exp),
    });
    scale = 1.0 + 0.06 * snap + 0.025 * p;
  }

  const gradeFilter =
    gradeMood === 'cold-dystopia'
      ? 'contrast(1.08) saturate(0.86) brightness(0.95)'
      : gradeMood === 'warm-cinema'
        ? 'contrast(1.05) saturate(1.06)'
        : 'none';

  return (
    <AbsoluteFill style={{ backgroundColor: art.darkSurface, overflow: 'hidden' }}>
      <AbsoluteFill
        style={{
          transform: `translate3d(${tx.toFixed(2)}px, 0, 0) scale(${scale.toFixed(4)})`,
          filter: gradeFilter,
        }}
      >
        {frames.map((kf, idx) => {
          const url = mediaUrls[kf.mediaKey];
          if (!url) return null;
          const fadeDur = kf.fadeDurSec ?? 0.14;
          const op =
            idx === 0
              ? 1
              : interpolate(t, [kf.atSec, kf.atSec + fadeDur], [0, 1], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                });
          if (op <= 0) return null;
          return (
            <Img
              key={`${kf.mediaKey}-${idx}`}
              src={url}
              style={{
                position: 'absolute',
                inset: 0,
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                opacity: op,
              }}
            />
          );
        })}

        {/* Diegetic subtle secondary motion inside the world (never camera jitter!) */}
        {atmosphere === 'rain' && (
          <svg width={1920} height={1080} style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
            {Array.from({ length: 140 }).map((_, i) => {
              const fg = i < 45;
              const x = (((i * 313 + 71) - t * (fg ? 220 : 120)) % 2100 + 2100) % 2100 - 90;
              const y = (((i * 197 + 43) + t * (fg ? 1450 : 880)) % 1240 + 1240) % 1240 - 80;
              const len = fg ? 52 : 26;
              return (
                <line
                  key={i}
                  x1={x}
                  y1={y}
                  x2={x - (fg ? 9 : 4)}
                  y2={y + len}
                  stroke={fg ? 'rgba(205,230,255,0.42)' : 'rgba(190,215,245,0.22)'}
                  strokeWidth={fg ? 1.8 : 1}
                />
              );
            })}
          </svg>
        )}

        {atmosphere === 'dust' && (
          <svg width={1920} height={1080} style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
            {Array.from({ length: 65 }).map((_, i) => {
              const x = ((i * 251 + 19) % 1920) + Math.sin(t * 0.55 + i) * 24;
              const y = (((i * 163 + 89) - t * (14 + (i % 4) * 4)) % 1080 + 1080) % 1080;
              const r = 1.6 + (i % 3) * 0.9;
              const a = 0.25 + 0.35 * Math.sin(t * 1.8 + i);
              return <circle key={i} cx={x} cy={y} r={r} fill={`rgba(255,226,158,${a.toFixed(2)})`} />;
            })}
          </svg>
        )}

        {atmosphere === 'screen_glow' && (
          <div
            style={{
              position: 'absolute',
              left: '46%',
              top: '34%',
              width: '34%',
              height: '48%',
              borderRadius: '50%',
              background: 'radial-gradient(circle, rgba(56,217,245,0.22) 0%, transparent 70%)',
              opacity: 0.65 + 0.35 * Math.sin(t * 5.2),
              mixBlendMode: 'screen',
              pointerEvents: 'none',
            }}
          />
        )}
      </AbsoluteFill>

      {/* Subtle cinema lens vignette */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background: 'radial-gradient(ellipse 84% 78% at 50% 50%, transparent 56%, rgba(5,7,11,0.55) 100%)',
        }}
      />

      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
