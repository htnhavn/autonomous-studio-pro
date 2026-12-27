/**
 * @file CinemaSurfaceBackdrop.tsx
 * @description Tactile Editorial & Cinema Surface Layer (Kills Flat `#0C0F16` SaaS CSS Voids Forever!).
 *
 * Provides 3 film-grade physical surfaces reusable across EVERY Remotion v8.0 stage:
 *   1. `paper-grain`: Warm Vox / Johnny Harris drafting paper with directional studio desk lighting,
 *      subtle SVG fractalNoise paper fiber texture, faint editorial margin registration ticks, and soft vignette.
 *   2. `photo-blur`: Real documentary photograph/frame plate blurred with optical DOF + cinema tint
 *      so floating cutouts, devices, and charts live inside a REAL photographed world!
 *   3. `cinema-grain`: Matte LEMMiNO / Fern dark theater surface with subtle analog film grain & warm/cool lighting.
 */

import React from 'react';
import { AbsoluteFill, Img, staticFile } from 'remotion';

const PAPER_GRAIN_URL = staticFile('textures/paper_grain_tile.png');
const FILM_GRAIN_URL = staticFile('textures/film_grain_0.png');

interface CinemaSurfaceBackdropProps {
  variant: 'paper-grain' | 'photo-blur' | 'cinema-grain';
  baseColor?: string;
  backdropImageUrl?: string;
  blurPx?: number;
  dimOpacity?: number;
}

export const CinemaSurfaceBackdrop: React.FC<CinemaSurfaceBackdropProps> = ({
  variant,
  baseColor,
  backdropImageUrl,
  blurPx = 14,
  dimOpacity = 0.52,
}) => {
  if (variant === 'photo-blur' && backdropImageUrl) {
    return (
      <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: baseColor ?? '#121419' }}>
        <Img
          src={backdropImageUrl}
          style={{
            width: '108%',
            height: '108%',
            marginLeft: '-4%',
            marginTop: '-4%',
            objectFit: 'cover',
            filter: `blur(${blurPx}px) saturate(0.75) contrast(1.06)`,
          }}
        />
        <AbsoluteFill
          style={{
            background: `radial-gradient(ellipse 85% 80% at 50% 48%, rgba(12,14,18,${(dimOpacity * 0.72).toFixed(2)}) 0%, rgba(8,10,14,${Math.min(0.92, dimOpacity + 0.28).toFixed(2)}) 100%)`,
          }}
        />
      </AbsoluteFill>
    );
  }

  if (variant === 'paper-grain') {
    const paper = baseColor ?? '#EAE4D7';
    return (
      <AbsoluteFill style={{ backgroundColor: paper, overflow: 'hidden' }}>
        {/* Directional overhead studio desk lighting gradient */}
        <AbsoluteFill
          style={{
            background:
              'radial-gradient(ellipse 92% 84% at 46% 36%, rgba(255,252,245,0.58) 0%, rgba(234,228,215,0) 58%, rgba(92,82,66,0.26) 100%)',
          }}
        />
        {/* Pre-baked 512x512 seamless paper fiber grain (5x-10x faster than runtime SVG feTurbulence) */}
        <AbsoluteFill
          style={{
            backgroundImage: `url(${PAPER_GRAIN_URL})`,
            backgroundRepeat: 'repeat',
            backgroundSize: '512px 512px',
            opacity: 0.24,
            mixBlendMode: 'multiply',
            pointerEvents: 'none',
          }}
        />
        {/* Subtle fine drafting desk rules (never loud tech grids!) */}
        <AbsoluteFill
          style={{
            backgroundImage:
              'linear-gradient(rgba(30,28,24,0.032) 1px, transparent 1px), linear-gradient(90deg, rgba(30,28,24,0.032) 1px, transparent 1px)',
            backgroundSize: '80px 80px',
            pointerEvents: 'none',
          }}
        />
      </AbsoluteFill>
    );
  }

  // `cinema-grain` — Matte LEMMiNO / Fern theatrical dark backdrop with subtle analog grain
  return (
    <AbsoluteFill style={{ backgroundColor: baseColor ?? '#111318', overflow: 'hidden' }}>
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 80% 72% at 50% 42%, rgba(42,50,66,0.34) 0%, rgba(14,16,22,0.92) 72%, rgba(8,9,13,1) 100%)',
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: `url(${FILM_GRAIN_URL})`,
          backgroundRepeat: 'repeat',
          backgroundSize: '512px 512px',
          opacity: 0.08,
          mixBlendMode: 'screen',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
