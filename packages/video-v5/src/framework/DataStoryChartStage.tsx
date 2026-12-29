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
  eyebrow?: string;
  title: string;
  subtitle?: string;
  sourceLabel?: string;
  unit?: string;
  maxValue?: number;
  points: DataChartPoint[];
  focusIndex?: number;
  highlightIndex?: number;
  highlightAtSec?: number;
  chartStyle?: 'bars' | 'waffle-grid';
  totalCells?: number;
  activeCells?: number;
  activeLabel?: string;
  idleLabel?: string;
  heroMetric?: string;
  heroCaption?: string;
  dimAtSec?: number;
  svgMarkups?: Record<string, string>;
  theme?: 'dark-editorial' | 'paper-editorial';
  backdropImageUrl?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const DataStoryChartStage: React.FC<DataStoryChartStageProps> = ({
  art,
  eyebrow,
  title,
  subtitle,
  sourceLabel,
  unit = '%',
  maxValue,
  points,
  focusIndex,
  highlightIndex,
  highlightAtSec = 1.2,
  chartStyle = 'bars',
  totalCells = 100,
  activeCells = 12,
  activeLabel = '12% ACTIVE',
  idleLabel = '88% IDLE',
  heroMetric,
  heroCaption,
  dimAtSec = 0.85,
  svgMarkups = {},
  theme = 'paper-editorial',
  backdropImageUrl,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const isPaper = theme === 'paper-editorial';
  const textCol = isPaper ? '#181B22' : art.inkPrimary;
  const mutedCol = isPaper ? '#5A6270' : art.inkMuted;
  const outlineShadow = isPaper
    ? 'none'
    : '-2px -2px 0 #070A10, 2px -2px 0 #070A10, -2px 2px 0 #070A10, 2px 2px 0 #070A10, 0 8px 24px rgba(0,0,0,0.65)';

  const effectiveFocus = focusIndex ?? highlightIndex;
  const computedMax = maxValue ?? Math.max(1, ...points.map((pt) => Math.abs(pt.value))) * 1.12;
  const focusP =
    effectiveFocus !== undefined && effectiveFocus >= 0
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

  const renderWaffleGrid = () => {
    const safeTotal = Math.max(10, Math.min(200, Math.round(totalCells)));
    const safeActive = Math.max(0, Math.min(safeTotal, Math.round(activeCells)));
    const idleCount = safeTotal - safeActive;
    const cols = safeTotal === 100 ? 10 : Math.ceil(Math.sqrt(safeTotal));
    const dimP = interpolate(t, [dimAtSec, dimAtSec + 0.65], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    const metricReveal = interpolate(t, [dimAtSec + 0.2, dimAtSec + 0.65], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    const activeCol = '#38D9F5';
    const idleCol = isPaper ? 'rgba(24,27,34,0.12)' : 'rgba(148,163,184,0.11)';
    const idleBorder = isPaper ? 'rgba(24,27,34,0.18)' : 'rgba(148,163,184,0.18)';

    return (
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 96,
          flex: 1,
          marginTop: 28,
        }}
      >
        {/* Crisp flat NYT/Vox 10x10 Silicon Matrix — zero 3D slop, zero opaque boxes */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: `repeat(${cols}, 54px)`,
            gap: 10,
            padding: 6,
          }}
        >
          {Array.from({ length: safeTotal }).map((_, idx) => {
            const isActive = idx < safeActive;
            const entryP = interpolate(t, [0.05 + (idx % cols) * 0.025, 0.25 + (idx % cols) * 0.025], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.cubic),
            });
            // Smooth wave dim-out across the 88 idle cores starting at dimAtSec
            const cellDimOffset = ((idx - safeActive) / Math.max(1, idleCount)) * 0.45;
            const cellDim = isActive
              ? 0
              : interpolate(t, [dimAtSec + cellDimOffset, dimAtSec + cellDimOffset + 0.22], [0, 1], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                  easing: Easing.out(Easing.quad),
                });
            const bg = isActive
              ? activeCol
              : cellDim > 0.5
                ? idleCol
                : 'rgba(56,217,245,0.42)';
            const border = isActive
              ? '2px solid #E0F9FF'
              : cellDim > 0.5
                ? `1px solid ${idleBorder}`
                : '1px solid rgba(56,217,245,0.55)';
            const glow = isActive
              ? `0 0 ${14 + Math.round(dimP * 12)}px rgba(56,217,245,0.58)`
              : 'none';

            return (
              <div
                key={idx}
                style={{
                  width: 54,
                  height: 54,
                  borderRadius: 6,
                  backgroundColor: bg,
                  border,
                  boxShadow: glow,
                  opacity: entryP * (isActive ? 1 : 1 - cellDim * 0.52),
                }}
              />
            );
          })}
        </div>

        {/* Pure Outlined Editorial Callout Column (NO opaque card box!) */}
        <div
          style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
            gap: 28,
          }}
        >
          <div style={{ opacity: 0.25 + metricReveal * 0.75 }}>
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 152,
                fontWeight: 900,
                lineHeight: 0.92,
                letterSpacing: '-0.04em',
                color: art.accentAlert,
                textShadow: outlineShadow,
              }}
            >
              {heroMetric ?? `${Math.round((idleCount / safeTotal) * 100)}%`}
            </div>
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 36,
                fontWeight: 800,
                letterSpacing: '0.02em',
                color: textCol,
                textTransform: 'uppercase',
                marginTop: 12,
                textShadow: outlineShadow,
              }}
            >
              {heroCaption ?? idleLabel}
            </div>
          </div>

          <div
            style={{
              height: 2,
              width: '82%',
              backgroundColor: isPaper ? 'rgba(24,27,34,0.18)' : 'rgba(255,255,255,0.18)',
            }}
          />

          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
              <div
                style={{
                  width: 26,
                  height: 26,
                  borderRadius: 5,
                  backgroundColor: activeCol,
                  boxShadow: '0 0 14px rgba(56,217,245,0.65)',
                }}
              />
              <span
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 28,
                  fontWeight: 800,
                  color: activeCol,
                  textShadow: outlineShadow,
                }}
              >
                {activeLabel}
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
              <div
                style={{
                  width: 26,
                  height: 26,
                  borderRadius: 5,
                  backgroundColor: idleCol,
                  border: `2px solid ${idleBorder}`,
                }}
              />
              <span
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 28,
                  fontWeight: 700,
                  color: mutedCol,
                  textShadow: outlineShadow,
                }}
              >
                {idleLabel}
              </span>
            </div>
          </div>
        </div>
      </div>
    );
  };

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <CinemaSurfaceBackdrop
        variant={backdropImageUrl ? 'photo-blur' : isPaper ? 'paper-grain' : 'cinema-grain'}
        baseColor={isPaper ? art.paperSurface : art.darkSurface}
        backdropImageUrl={backdropImageUrl}
      />
      {/* Pin chart typography to native 1:1 pixel grid (never CSS-scale live DOM text -> zero zoom jitter!) */}
      <AbsoluteFill
        style={{
          padding: '84px 128px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
        }}
      >
        {/* Header Row */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 36 }}>
          <div style={{ maxWidth: '76%' }}>
            {(eyebrow || subtitle) && (
              <div
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 17,
                  fontWeight: 700,
                  letterSpacing: '0.18em',
                  color: art.accentPrimary,
                  textTransform: 'uppercase',
                  marginBottom: 8,
                }}
              >
                {eyebrow ?? subtitle}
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
                textShadow: outlineShadow,
              }}
            >
              {title}
            </div>
            {eyebrow && subtitle && (
              <div
                style={{
                  fontFamily: art.fontDisplay,
                  fontSize: 24,
                  fontWeight: 500,
                  color: mutedCol,
                  marginTop: 10,
                  lineHeight: 1.3,
                }}
              >
                {subtitle}
              </div>
            )}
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

        {/* Body: either NYT/Vox Waffle Grid OR Horizontal Bar Storytelling Canvas */}
        {chartStyle === 'waffle-grid' ? (
          renderWaffleGrid()
        ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 34, marginTop: 40, flex: 1, justifyContent: 'center' }}>
          {points.map((pt, idx) => {
            const barStart = 0.14 + idx * 0.16;
            const grow = interpolate(t, [barStart, barStart + 0.55], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.exp),
            });
            const widthPct = Math.max(0, Math.min(100, (Math.abs(pt.value) / computedMax) * 100 * grow));
            const isFocus = effectiveFocus === idx;
            const dimOpacity =
              effectiveFocus !== undefined && effectiveFocus >= 0 && !isFocus
                ? interpolate(focusP, [0, 1], [1.0, 0.56])
                : 1.0;
            const resolvedTone =
              pt.tone ??
              (effectiveFocus !== undefined && effectiveFocus >= 0
                ? isFocus
                  ? 'alert'
                  : 'muted'
                : 'primary');
            const barCol = toneColor(resolvedTone);
            const rawStr = String(pt.value);
            const decimals = rawStr.includes('.') ? Math.min(2, rawStr.split('.')[1].length) : 0;
            const animatedNum = pt.value * grow;
            const formattedVal = decimals > 0 ? animatedNum.toFixed(decimals) : String(Math.round(animatedNum));
            const finalLabel = pt.callout ?? pt.displayValue;
            const displayStr = grow > 0.92 && finalLabel ? finalLabel : `${formattedVal}${unit}`;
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
        )}
      </AbsoluteFill>

      <DualFpsCrumpleOverlay mode={isPaper ? 'paper' : 'film'} opacity={isPaper ? 0.18 : 0.12} stepFps={12} />
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
