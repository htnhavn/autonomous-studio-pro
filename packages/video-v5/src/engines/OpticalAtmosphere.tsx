/**
 * @file OpticalAtmosphere.tsx
 * @description Tactile "Anti-AI-Slop" cinema compositing backdrop & optical film grain overlay.
 *
 * Adds physical optical depth to every frame without fighting Three.js WebGL context limits:
 *   1. Volumetric slowly-drifting amber/cyan light field driven by `@remotion/noise`
 *   2. Architectural blueprint micro-grid with radial lens falloff
 *   3. Deterministic 12fps stepped 35mm optical grain + subtle scanline sheen + cinema vignette
 */

import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { noise2D } from '@remotion/noise';
import type { BrandTokens } from '../brand/tokens';

interface OpticalAtmosphereProps {
  brand: BrandTokens;
  intensity?: 'subtle' | 'dramatic' | 'valley';
  accentBias?: 'amber' | 'cyan' | 'crimson' | 'neutral';
  showGrid?: boolean;
}

export const OpticalAtmosphere: React.FC<OpticalAtmosphereProps> = ({
  brand,
  intensity = 'subtle',
  accentBias = 'neutral',
  showGrid = true,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  // Slow organic volumetric light drift
  const nx1 = noise2D('light-x1', t * 0.08, 0.2) * 14;
  const ny1 = noise2D('light-y1', 0.4, t * 0.07) * 12;
  const nx2 = noise2D('light-x2', t * 0.06, 1.7) * 16;
  const ny2 = noise2D('light-y2', 2.1, t * 0.05) * 10;

  // 12fps stepped film grain seed for physical celluloid texture
  const grainTick = Math.floor(frame / 2.5);
  const grainOffsetX = Math.round(noise2D('grain-x', grainTick * 0.73, 0.1) * 140);
  const grainOffsetY = Math.round(noise2D('grain-y', 0.9, grainTick * 0.61) * 140);

  const glowAlpha = intensity === 'valley' ? 0.05 : intensity === 'dramatic' ? 0.16 : 0.10;
  const primaryGlow =
    accentBias === 'crimson'
      ? `rgba(240, 68, 56, ${glowAlpha})`
      : accentBias === 'cyan'
        ? `rgba(56, 217, 245, ${glowAlpha})`
        : `rgba(245, 166, 35, ${glowAlpha})`;
  const secondaryGlow =
    accentBias === 'amber'
      ? `rgba(245, 166, 35, ${glowAlpha * 0.55})`
      : `rgba(56, 217, 245, ${glowAlpha * 0.65})`;

  return (
    <AbsoluteFill style={{ backgroundColor: brand.bgVoid, overflow: 'hidden', pointerEvents: 'none' }}>
      {/* Volumetric dual-key studio light field */}
      <AbsoluteFill
        style={{
          background: `
            radial-gradient(ellipse 68% 58% at ${22 + nx1}% ${24 + ny1}%, ${primaryGlow} 0%, transparent 66%),
            radial-gradient(ellipse 62% 54% at ${80 + nx2}% ${76 + ny2}%, ${secondaryGlow} 0%, transparent 68%)
          `,
        }}
      />

      {/* Precision architectural micro-grid with radial lens mask */}
      {showGrid && (
        <AbsoluteFill
          style={{
            opacity: intensity === 'valley' ? 0.18 : 0.34,
            backgroundImage: `
              linear-gradient(to right, rgba(237, 234, 226, 0.045) 1px, transparent 1px),
              linear-gradient(to bottom, rgba(237, 234, 226, 0.045) 1px, transparent 1px)
            `,
            backgroundSize: '64px 64px',
            backgroundPosition: `${(t * 4) % 64}px ${(t * 2) % 64}px`,
            maskImage: 'radial-gradient(ellipse 78% 72% at 50% 50%, black 28%, transparent 100%)',
            WebkitMaskImage: 'radial-gradient(ellipse 78% 72% at 50% 50%, black 28%, transparent 100%)',
          }}
        />
      )}

      {/* Subtle corner optical registration ticks (broadcast engineering monitor feel) */}
      <svg
        width="100%"
        height="100%"
        style={{ position: 'absolute', inset: 0, opacity: 0.22 }}
      >
        <g stroke={brand.inkPrimary} strokeWidth="1" fill="none">
          <path d="M 44 64 L 44 44 L 64 44" />
          <path d="M 1856 44 L 1876 44 L 1876 64" />
          <path d="M 44 1016 L 44 1036 L 64 1036" />
          <path d="M 1856 1036 L 1876 1036 L 1876 1016" />
        </g>
      </svg>

      {/* Stepped 12fps optical film grain — lightweight tiled halftone micro-grain (5x faster than feTurbulence) */}
      <AbsoluteFill
        style={{
          opacity: 0.045,
          backgroundImage:
            'radial-gradient(rgba(237,234,226,0.55) 0.6px, transparent 0.6px), radial-gradient(rgba(237,234,226,0.35) 0.5px, transparent 0.5px)',
          backgroundSize: '7px 7px, 11px 11px',
          backgroundPosition: `${grainOffsetX}px ${grainOffsetY}px, ${-grainOffsetY}px ${grainOffsetX}px`,
          mixBlendMode: 'overlay',
        }}
      />

      {/* Cinema lens vignette */}
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 84% 80% at 50% 50%, transparent 56%, rgba(3, 4, 6, 0.72) 100%)',
        }}
      />
    </AbsoluteFill>
  );
};
