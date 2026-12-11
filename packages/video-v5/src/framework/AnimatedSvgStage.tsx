/**
 * @file AnimatedSvgStage.tsx
 * @description Framework v8.0 Pre-Animated SVG & 60fps Lottie Motion Showcase Stage.
 *
 * Leverages thousands of free pre-animated open-source SVGs (Iconify `line-md`, `meteocons`,
 * `svg-spinners`) & Apache-2.0 Lottie JSONs (Google Noto Animated Emoji, LottieFiles), scrubbed
 * 100% deterministically frame-by-frame in Remotion with zero AI-image slop!
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { StampTitle } from './StampTitle';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

interface AnimatedSvgItem {
  svgKey?: string;
  lottieKey?: string;
  label?: string;
  sublabel?: string;
  appearAtSec?: number;
  size?: number;
}

interface AnimatedSvgStageProps {
  art: ArtDirectionTokens;
  items: AnimatedSvgItem[];
  svgMarkups?: Record<string, string>;
  lottieAssets?: Record<string, Record<string, unknown>>;
  headerKicker?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const AnimatedSvgStage: React.FC<AnimatedSvgStageProps> = ({
  art,
  items,
  svgMarkups = {},
  lottieAssets = {},
  headerKicker,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  const camScale = interpolate(p, [0, 1], [1.0, 1.04]);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: art.darkSurface,
        backgroundImage:
          'radial-gradient(circle at 50% 46%, rgba(56,217,245,0.12) 0%, rgba(12,15,22,0.96) 64%)',
        overflow: 'hidden',
      }}
    >
      {/* Subtle architectural dot grid */}
      <AbsoluteFill
        style={{
          backgroundImage: 'radial-gradient(rgba(255,255,255,0.08) 1px, transparent 1px)',
          backgroundSize: '42px 42px',
          opacity: 0.45,
        }}
      />

      <AbsoluteFill
        style={{
          justifyContent: 'center',
          alignItems: 'center',
          transform: `scale(${camScale.toFixed(4)})`,
          padding: '80px 120px',
          flexDirection: 'column',
          gap: 44,
        }}
      >
        {headerKicker && (
          <div
            style={{
              fontFamily: art.fontMono,
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '0.26em',
              color: art.accentPrimary,
              textTransform: 'uppercase',
            }}
          >
            {headerKicker}
          </div>
        )}

        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 72 }}>
          {items.map((item, idx) => {
            const st = item.appearAtSec ?? idx * 0.25;
            const localFrame = Math.max(0, frame - Math.round(st * fps));
            const visible = t >= st;
            const sp = visible
              ? spring({ frame: localFrame, fps, config: { damping: 16, stiffness: 150, mass: 0.8 } })
              : 0;
            const ty = interpolate(sp, [0, 1], [34, 0], { easing: Easing.out(Easing.cubic) });
            const svgMarkup = item.svgKey ? svgMarkups[item.svgKey] : undefined;
            const lottieData = item.lottieKey ? lottieAssets[item.lottieKey] : undefined;

            return (
              <div
                key={idx}
                style={{
                  opacity: sp,
                  transform: `translate3d(0, ${ty.toFixed(1)}px, 0) scale(${interpolate(sp, [0, 1], [0.85, 1.0]).toFixed(3)})`,
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  textAlign: 'center',
                  width: items.length === 1 ? 560 : 380,
                  padding: '44px 36px',
                  backgroundColor: 'rgba(255,255,255,0.035)',
                  borderTop: `3px solid ${art.accentPrimary}`,
                  boxShadow: '0 24px 60px rgba(0,0,0,0.45)',
                }}
              >
                <AnimatedSvgIcon
                  svgMarkup={svgMarkup}
                  lottieData={lottieData}
                  size={item.size ?? (items.length === 1 ? 220 : 148)}
                  startSec={st}
                />
                {item.label && (
                  <div
                    style={{
                      marginTop: 26,
                      fontFamily: art.fontDisplay,
                      fontSize: items.length === 1 ? 48 : 34,
                      fontWeight: 900,
                      color: art.inkPrimary,
                      letterSpacing: '-0.02em',
                    }}
                  >
                    {item.label}
                  </div>
                )}
                {item.sublabel && (
                  <div
                    style={{
                      marginTop: 10,
                      fontFamily: art.fontMono,
                      fontSize: 15,
                      letterSpacing: '0.12em',
                      color: art.inkMuted,
                      textTransform: 'uppercase',
                    }}
                  >
                    {item.sublabel}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </AbsoluteFill>

      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
