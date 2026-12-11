/**
 * @file DataStoryChartStage.tsx
 * @description Framework v8.0 Smooth Spring Data Storytelling Chart Stage (Vox / Economist Style).
 *
 * Purely data-driven (`points[]`) animated horizontal/vertical bar & inflection-point chart:
 *   - Crisp exponential bar/line grow staggered across items.
 *   - Automatic Focus Isolation at `highlightAtSec`: dims non-focus bars to `0.28` opacity
 *     and spotlights the `focusIndex` bar with a bold metric callout & optional pre-animated SVG badge!
 *   - Clean editorial source tag anchored top-right.
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import type { ArtDirectionTokens, DataChartPoint, StampOverlaySpec } from './types';

interface DataStoryChartStageProps {
  art: ArtDirectionTokens;
  title: string;
  subtitle?: string;
  sourceLabel?: string;
  unit?: string;
  maxValue?: number;
  points: DataChartPoint[];
  focusIndex?: number;
  highlightAtSec?: number;
  svgMarkups?: Record<string, string>;
  theme?: 'dark-editorial' | 'paper-editorial';
  backdropImageUrl?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const DataStoryChartStage: React.FC<DataStoryChartStageProps> = ({
  art,
  title,
  subtitle,
  sourceLabel,
  unit = '%',
  maxValue,
  points,
  focusIndex,
  highlightAtSec = 1.2,
  svgMarkups = {},
  theme = 'paper-editorial',
  backdropImageUrl,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  const isPaper = theme === 'paper-editorial';
  const textCol = isPaper ? '#181B22' : art.inkPrimary;
  const mutedCol = isPaper ? '#5A6270' : art.inkMuted;

  const computedMax = maxValue ?? Math.max(1, ...points.map((pt) => pt.value)) * 1.12;
  const focusP =
    focusIndex !== undefined && focusIndex >= 0
      ? interpolate(t, [highlightAtSec, highlightAtSec + 0.28], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        })
      : 0;

  const toneColor = (tone?: string) =>
    tone === 'alert'
      ? art.accentAlert
      : tone === 'cyan'
        ? isPaper
          ? '#0E7490'
          : '#38D9F5'
        : tone === 'muted'
          ? isPaper
            ? '#8E887D'
            : '#475467'
          : art.accentPrimary;

  // Subtle unidirectional slow push-in
  const camScale = interpolate(p, [0, 1], [1.0, 1.03]);

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <CinemaSurfaceBackdrop
        variant={backdropImageUrl ? 'photo-blur' : isPaper ? 'paper-grain' : 'cinema-grain'}
        baseColor={isPaper ? art.paperSurface : art.darkSurface}
        backdropImageUrl={backdropImageUrl}
      />
      <AbsoluteFill
        style={{
          padding: '84px 128px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          transform: `scale(${camScale.toFixed(4)})`,
        }}
      >
        {/* Header Row */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <div style={{ borderLeft: `5px solid ${art.accentPrimary}`, paddingLeft: 26 }}>
            {subtitle && (
              <div
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 17,
                  fontWeight: 700,
                  letterSpacing: '0.2em',
                  color: art.accentPrimary,
                  textTransform: 'uppercase',
                  marginBottom: 8,
                }}
              >
                {subtitle}
              </div>
            )}
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 58,
                fontWeight: 900,
                letterSpacing: '-0.025em',
                color: textCol,
                lineHeight: 1.04,
              }}
            >
              {title}
            </div>
          </div>

          {sourceLabel && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 15,
                letterSpacing: '0.1em',
                color: mutedCol,
                textTransform: 'uppercase',
                borderTop: `2px solid ${isPaper ? 'rgba(20,24,34,0.18)' : 'rgba(255,255,255,0.16)'}`,
                paddingTop: 8,
              }}
            >
              {sourceLabel}
            </div>
          )}
        </div>

        {/* Animated Horizontal Bar Storytelling Canvas */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 34, marginTop: 40, flex: 1, justifyContent: 'center' }}>
          {points.map((pt, idx) => {
            const barStart = 0.14 + idx * 0.16;
            const grow = interpolate(t, [barStart, barStart + 0.55], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.exp),
            });
            const widthPct = Math.max(0, Math.min(100, (pt.value / computedMax) * 100 * grow));
            const isFocus = focusIndex === idx;
            const dimOpacity =
              focusIndex !== undefined && focusIndex >= 0 && !isFocus ? interpolate(focusP, [0, 1], [1.0, 0.26]) : 1.0;
            const barCol = toneColor(pt.tone);
            const animatedVal = Math.round(pt.value * grow);
            const displayStr = grow > 0.96 && pt.displayValue ? pt.displayValue : `${animatedVal}${unit}`;
            const svgMarkup = pt.iconSvgKey ? svgMarkups[pt.iconSvgKey] : undefined;

            return (
              <div key={idx} style={{ opacity: dimOpacity, display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                    {svgMarkup && <AnimatedSvgIcon svgMarkup={svgMarkup} size={42} startSec={barStart} />}
                    <span
                      style={{
                        fontFamily: art.fontDisplay,
                        fontSize: isFocus ? 34 : 28,
                        fontWeight: isFocus ? 800 : 700,
                        color: textCol,
                      }}
                    >
                      {pt.label}
                    </span>
                  </div>
                  <span
                    style={{
                      fontFamily: art.fontMono,
                      fontSize: isFocus ? 46 : 36,
                      fontWeight: 900,
                      color: barCol,
                    }}
                  >
                    {displayStr}
                  </span>
                </div>

                {/* Track + Bar */}
                <div
                  style={{
                    width: '100%',
                    height: isFocus ? 52 : 42,
                    backgroundColor: isPaper ? 'rgba(20,24,34,0.09)' : 'rgba(255,255,255,0.06)',
                    borderRadius: 6,
                    overflow: 'hidden',
                    position: 'relative',
                  }}
                >
                  <div
                    style={{
                      width: `${widthPct.toFixed(2)}%`,
                      height: '100%',
                      background: `linear-gradient(90deg, ${barCol}CC 0%, ${barCol} 100%)`,
                      boxShadow: isFocus ? `0 0 28px ${barCol}66` : 'none',
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>

      <DualFpsCrumpleOverlay mode={isPaper ? 'paper' : 'film'} opacity={isPaper ? 0.18 : 0.12} stepFps={12} />
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
