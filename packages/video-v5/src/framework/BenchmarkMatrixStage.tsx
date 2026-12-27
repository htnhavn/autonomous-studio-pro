/**
 * @file BenchmarkMatrixStage.tsx
 * @description Framework v17 — Citation-Locked Latency / Cost / Margin Benchmark Matrix Stage.
 *
 * Built for high-RPM Tech, AI & B2B/SaaS explainers:
 *   - Mandatory `sourceLabel` citation anchored top-right (auto-exported to marketing_handoff citations)
 *   - Progressive row entrance + automatic Focus Isolation spotlight on `highlightRowIndex` / `winner`
 *   - Tabular monospace metrics with optional proportional micro-bars and per-cell semantic tones
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import { TransitionOverlay } from './TransitionOverlay';
import type {
  ArtDirectionTokens,
  BenchmarkColumnSpec,
  BenchmarkRowSpec,
  StampOverlaySpec,
} from './types';

export interface BenchmarkMatrixStageProps {
  art: ArtDirectionTokens;
  eyebrow?: string;
  title: string;
  subtitle?: string;
  sourceLabel: string;
  asOfDate?: string;
  columns: BenchmarkColumnSpec[];
  rows: BenchmarkRowSpec[];
  highlightRowIndex?: number;
  highlightAtSec?: number;
  summaryCallout?: {
    label: string;
    value: string;
    tone?: 'amber' | 'cyan' | 'success' | 'alert';
  };
  theme?: 'dark-editorial' | 'paper-editorial';
  backdropImageUrl?: string;
  transitionFx?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

function parseNumericValue(v: string | number | undefined): number | null {
  if (typeof v === 'number' && Number.isFinite(v)) return v;
  if (typeof v !== 'string') return null;
  const cleaned = v.replace(/[,$%xXms\s]/g, '');
  const n = Number(cleaned);
  return cleaned !== '' && Number.isFinite(n) ? n : null;
}

export const BenchmarkMatrixStage: React.FC<BenchmarkMatrixStageProps> = ({
  art,
  eyebrow = 'EMPIRICAL BENCHMARK MATRIX // VERIFIED METRICS',
  title,
  subtitle,
  sourceLabel,
  asOfDate,
  columns,
  rows,
  highlightRowIndex,
  highlightAtSec = 1.25,
  summaryCallout,
  theme = 'dark-editorial',
  backdropImageUrl,
  transitionFx,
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
  const cyanCol = isPaper ? '#0E7490' : '#38D9F5';
  const successCol = isPaper ? '#0F766E' : '#2DD4BF';
  const hairline = isPaper ? 'rgba(24,27,34,0.14)' : 'rgba(255,255,255,0.11)';
  const panelBg = isPaper ? 'rgba(250,247,240,0.94)' : 'rgba(13,17,26,0.92)';

  const toneColor = (tone?: string) =>
    tone === 'alert'
      ? art.accentAlert
      : tone === 'cyan'
        ? cyanCol
        : tone === 'success'
          ? successCol
          : tone === 'muted'
            ? mutedCol
            : tone === 'primary' || tone === 'amber'
              ? art.accentPrimary
              : textCol;

  const resolvedHighlightIdx =
    highlightRowIndex !== undefined
      ? highlightRowIndex
      : rows.findIndex((r) => r.highlight || r.winner);

  const focusP =
    resolvedHighlightIdx >= 0
      ? interpolate(t, [highlightAtSec, highlightAtSec + 0.32], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        })
      : 0;

  // Precompute max numeric value per column for subtle proportional bar indicators
  const colMaxMap: Record<string, number> = {};
  for (const col of columns) {
    let maxVal = 0;
    for (const row of rows) {
      const n = parseNumericValue(row.values?.[col.key]);
      if (n !== null && n > maxVal) maxVal = n;
    }
    colMaxMap[col.key] = maxVal;
  }

  const camScale = interpolate(p, [0, 1], [1.0, 1.02]);
  const gridCols = `minmax(360px, 1.45fr) ${columns.map(() => 'minmax(180px, 1fr)').join(' ')}`;

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <CinemaSurfaceBackdrop
        variant={backdropImageUrl ? 'photo-blur' : isPaper ? 'paper-grain' : 'cinema-grain'}
        baseColor={isPaper ? art.paperSurface : art.darkSurface}
        backdropImageUrl={backdropImageUrl}
      />

      <AbsoluteFill
        style={{
          padding: '72px 104px 112px 104px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          transform: `scale(${camScale.toFixed(4)})`,
        }}
      >
        {/* Header + Mandatory Source Citation */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 36 }}>
          <div>
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 15,
                fontWeight: 700,
                letterSpacing: '0.2em',
                color: cyanCol,
                textTransform: 'uppercase',
                marginBottom: 8,
              }}
            >
              {eyebrow}
            </div>
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 50,
                fontWeight: 800,
                letterSpacing: '-0.03em',
                color: textCol,
                lineHeight: 1.06,
              }}
            >
              {title}
            </div>
            {subtitle && (
              <div
                style={{
                  fontFamily: art.fontDisplay,
                  fontSize: 21,
                  color: mutedCol,
                  marginTop: 8,
                }}
              >
                {subtitle}
              </div>
            )}
          </div>

          <div
            style={{
              flexShrink: 0,
              maxWidth: 460,
              textAlign: 'right',
              borderTop: `3px solid ${art.accentPrimary}`,
              paddingTop: 10,
            }}
          >
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 12,
                fontWeight: 700,
                letterSpacing: '0.18em',
                color: art.accentPrimary,
                textTransform: 'uppercase',
                marginBottom: 4,
              }}
            >
              PRIMARY SOURCE{asOfDate ? ` · ${asOfDate}` : ''}
            </div>
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 15,
                fontWeight: 600,
                color: textCol,
                letterSpacing: '0.04em',
              }}
            >
              {sourceLabel}
            </div>
          </div>
        </div>

        {/* Benchmark Matrix Table */}
        <div
          style={{
            marginTop: 28,
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
          }}
        >
          <div
            style={{
              backgroundColor: panelBg,
              borderTop: `3px solid ${cyanCol}`,
              borderBottom: `1px solid ${hairline}`,
              borderLeft: `1px solid ${hairline}`,
              borderRight: `1px solid ${hairline}`,
              boxShadow: isPaper
                ? '0 22px 54px rgba(20, 18, 14, 0.14)'
                : '0 28px 72px rgba(0, 0, 0, 0.55)',
            }}
          >
            {/* Column Headers */}
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: gridCols,
                padding: '18px 32px',
                borderBottom: `1px solid ${hairline}`,
                backgroundColor: isPaper ? 'rgba(24,27,34,0.04)' : 'rgba(255,255,255,0.03)',
              }}
            >
              <div
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 14,
                  fontWeight: 700,
                  letterSpacing: '0.16em',
                  color: mutedCol,
                  textTransform: 'uppercase',
                }}
              >
                SYSTEM / ARCHITECTURE
              </div>
              {columns.map((col) => (
                <div
                  key={col.key}
                  style={{
                    fontFamily: art.fontMono,
                    fontSize: 14,
                    fontWeight: 700,
                    letterSpacing: '0.14em',
                    color: mutedCol,
                    textTransform: 'uppercase',
                    textAlign: col.align ?? 'right',
                  }}
                >
                  {col.label}
                  {col.unit ? ` (${col.unit})` : ''}
                </div>
              ))}
            </div>

            {/* Data Rows */}
            {rows.map((row, rIdx) => {
              const rowStart = rIdx === 0 ? 0 : 0.12 + rIdx * 0.15;
              const enterP =
                rIdx === 0
                  ? interpolate(frame, [0, 8], [0.85, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
                  : interpolate(t, [rowStart, rowStart + 0.28], [0, 1], {
                      extrapolateLeft: 'clamp',
                      extrapolateRight: 'clamp',
                      easing: Easing.out(Easing.cubic),
                    });

              const isFocus = resolvedHighlightIdx === rIdx;
              const dimOp =
                resolvedHighlightIdx >= 0 && !isFocus
                  ? interpolate(focusP, [0, 1], [1.0, 0.3])
                  : 1.0;

              const rowAccent = row.winner ? successCol : art.accentPrimary;
              const rowBg =
                isFocus && focusP > 0.05
                  ? isPaper
                    ? `rgba(245, 166, 35, ${(0.14 * focusP).toFixed(3)})`
                    : `rgba(56, 217, 245, ${(0.11 * focusP).toFixed(3)})`
                  : rIdx % 2 === 1
                    ? isPaper
                      ? 'rgba(24,27,34,0.025)'
                      : 'rgba(255,255,255,0.018)'
                    : 'transparent';

              return (
                <div
                  key={row.id ?? `${row.label}-${rIdx}`}
                  style={{
                    display: 'grid',
                    gridTemplateColumns: gridCols,
                    alignItems: 'center',
                    padding: rows.length > 5 ? '18px 32px' : '24px 32px',
                    borderBottom: rIdx < rows.length - 1 ? `1px solid ${hairline}` : 'none',
                    borderLeft: isFocus
                      ? `5px solid ${rowAccent}`
                      : '5px solid transparent',
                    backgroundColor: rowBg,
                    opacity: enterP * dimOp,
                    transform: `translateY(${((1 - enterP) * 14).toFixed(1)}px)`,
                  }}
                >
                  {/* System Name + Optional Badge */}
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4, paddingRight: 16 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                      <span
                        style={{
                          fontFamily: art.fontDisplay,
                          fontSize: isFocus ? 28 : 25,
                          fontWeight: isFocus ? 800 : 700,
                          color: textCol,
                        }}
                      >
                        {row.label}
                      </span>
                      {(row.badge || (isFocus && row.winner)) && (
                        <span
                          style={{
                            padding: '3px 10px',
                            backgroundColor: rowAccent,
                            color: '#090C12',
                            fontFamily: art.fontMono,
                            fontSize: 12,
                            fontWeight: 800,
                            letterSpacing: '0.08em',
                            textTransform: 'uppercase',
                            whiteSpace: 'nowrap',
                            flexShrink: 0,
                          }}
                        >
                          {row.badge ?? 'WINNER'}
                        </span>
                      )}
                    </div>
                    {row.sublabel && (
                      <span
                        style={{
                          fontFamily: art.fontMono,
                          fontSize: 14,
                          color: mutedCol,
                        }}
                      >
                        {row.sublabel}
                      </span>
                    )}
                  </div>

                  {/* Metric Cells */}
                  {columns.map((col) => {
                    const rawVal = row.values?.[col.key];
                    const cellText = rawVal !== undefined && rawVal !== null ? String(rawVal) : '—';
                    const cellTone = row.tones?.[col.key] ?? (isFocus ? (row.winner ? 'success' : 'primary') : undefined);
                    const cellCol = toneColor(cellTone);
                    const numVal = parseNumericValue(rawVal);
                    const maxVal = colMaxMap[col.key] || 0;
                    const barPct =
                      numVal !== null && maxVal > 0
                        ? Math.max(8, Math.min(100, (numVal / maxVal) * 100 * enterP))
                        : 0;

                    return (
                      <div
                        key={col.key}
                        style={{
                          display: 'flex',
                          flexDirection: 'column',
                          alignItems: col.align === 'left' ? 'flex-start' : col.align === 'center' ? 'center' : 'flex-end',
                          gap: 6,
                          paddingLeft: 12,
                        }}
                      >
                        <span
                          style={{
                            fontFamily: art.fontMono,
                            fontSize: isFocus ? 30 : 26,
                            fontWeight: isFocus ? 800 : 700,
                            color: cellCol,
                            fontVariantNumeric: 'tabular-nums',
                          }}
                        >
                          {cellText}
                        </span>
                        {barPct > 0 && (
                          <div
                            style={{
                              width: '78%',
                              height: 5,
                              backgroundColor: isPaper ? 'rgba(24,27,34,0.1)' : 'rgba(255,255,255,0.08)',
                              overflow: 'hidden',
                            }}
                          >
                            <div
                              style={{
                                width: `${barPct.toFixed(1)}%`,
                                height: '100%',
                                backgroundColor: cellTone ? cellCol : cyanCol,
                                marginLeft: col.align === 'left' ? 0 : 'auto',
                              }}
                            />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>

          {/* Optional Bottom Delta / Summary Callout */}
          {summaryCallout && (
            <div
              style={{
                marginTop: 20,
                display: 'flex',
                justifyContent: 'flex-end',
                alignItems: 'center',
                gap: 20,
                opacity: interpolate(focusP, [0.15, 1], [0.25, 1], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                }),
              }}
            >
              <span
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 15,
                  letterSpacing: '0.16em',
                  color: mutedCol,
                  textTransform: 'uppercase',
                }}
              >
                {summaryCallout.label}
              </span>
              <span
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 32,
                  fontWeight: 800,
                  color: toneColor(summaryCallout.tone ?? 'success'),
                  padding: '6px 18px',
                  borderLeft: `4px solid ${toneColor(summaryCallout.tone ?? 'success')}`,
                  backgroundColor: isPaper ? 'rgba(24,27,34,0.05)' : 'rgba(255,255,255,0.04)',
                }}
              >
                {summaryCallout.value}
              </span>
            </div>
          )}
        </div>
      </AbsoluteFill>

      <DualFpsCrumpleOverlay mode={isPaper ? 'paper' : 'film'} opacity={isPaper ? 0.16 : 0.09} stepFps={12} />
      {transitionFx && <TransitionOverlay kind={transitionFx} />}
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
