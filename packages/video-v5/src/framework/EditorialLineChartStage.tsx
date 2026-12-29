/**
 * @file EditorialLineChartStage.tsx
 * @description Framework v26.0 Vox-Style Animated Editorial Line Chart Stage
 * (directly modeled on Vox 2.5M "Why can't prices just stay the same?" 0:08-0:36).
 *
 * Smooth vector line draw-on with crisp horizontal gridlines, animated highlight zone box
 * spotlighting peak/crash inflection points, exact decimal/unit formatting, and zero chart junk.
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { KineticImpactFX } from './KineticImpactFX';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import type { ArtDirectionTokens, ImpactFxSpec, StampOverlaySpec } from './types';

export interface LineChartPoint {
  xLabel: string;
  value: number;
  callout?: string;
}

export interface LineChartSeries {
  name: string;
  color: string;
  points: LineChartPoint[];
}

export interface EditorialLineChartPayload {
  theme?: 'vox-paper' | 'dark-newsroom';
  eyebrow?: string;
  title: string;
  subtitle?: string;
  sourceLabel?: string;
  yPrefix?: string;
  ySuffix?: string;
  yMin?: number;
  yMax?: number;
  /** Highlight a specific point index range with a Vox-style yellow/crimson band */
  highlightStartIndex?: number;
  highlightEndIndex?: number;
  highlightLabel?: string;
  highlightTone?: 'amber' | 'red';
  drawDurationSec?: number;
  series: LineChartSeries[];
  impactFx?: ImpactFxSpec;
}

interface EditorialLineChartStageProps {
  art: ArtDirectionTokens;
  payload: EditorialLineChartPayload;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const EditorialLineChartStage: React.FC<EditorialLineChartStageProps> = ({
  art,
  payload,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const isPaper = (payload.theme ?? 'vox-paper') === 'vox-paper';
  const bg = isPaper ? '#E9E4D8' : '#11151E';
  const ink = isPaper ? '#181B22' : '#F8FAFC';
  const muted = isPaper ? '#57534E' : '#94A3B8';
  const gridCol = isPaper ? 'rgba(20, 83, 45, 0.24)' : 'rgba(148, 163, 184, 0.22)';

  const seriesList = payload.series ?? [];
  const allVals = seriesList.flatMap((s) => s.points.map((p) => p.value));
  const rawMin = payload.yMin ?? Math.min(0, ...allVals);
  const rawMax = payload.yMax ?? Math.max(1, ...allVals) * 1.12;
  const spanY = Math.max(0.01, rawMax - rawMin);

  const chartX = 150;
  const chartY = 265;
  const chartW = 1580;
  const chartH = 590;
  const primaryPts = seriesList[0]?.points ?? [];
  const nPts = Math.max(2, primaryPts.length);

  const mapX = (idx: number, total: number) =>
    chartX + (total <= 1 ? 0 : (idx / (total - 1)) * chartW);
  const mapY = (val: number) => chartY + chartH - ((val - rawMin) / spanY) * chartH;

  const drawDur = Math.max(0.8, payload.drawDurationSec ?? 2.6);
  const drawP = interpolate(t, [0.25, 0.25 + drawDur], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });

  const hlP = interpolate(t, [0.25 + drawDur * 0.65, 0.25 + drawDur * 0.95], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const yTicks = [0, 0.25, 0.5, 0.75, 1.0].map((r) => rawMin + spanY * r);
  const fmtTick = (v: number) => {
    const s = Math.abs(v) < 10 && !Number.isInteger(v) ? v.toFixed(1) : String(Math.round(v));
    return `${payload.yPrefix ?? ''}${s}${payload.ySuffix ?? ''}`;
  };

  return (
    <KineticImpactFX art={art} spec={payload.impactFx}>
      <AbsoluteFill style={{ backgroundColor: bg, overflow: 'hidden' }}>
        {/* Header */}
        <div style={{ position: 'absolute', top: 68, left: 130, right: 130, display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <div>
            {payload.eyebrow && (
              <div
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 17,
                  fontWeight: 800,
                  letterSpacing: '0.16em',
                  color: isPaper ? '#047857' : '#38D9F5',
                  textTransform: 'uppercase',
                  marginBottom: 8,
                }}
              >
                {payload.eyebrow}
              </div>
            )}
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 54,
                fontWeight: 900,
                letterSpacing: '-0.025em',
                color: ink,
                lineHeight: 1.06,
              }}
            >
              {payload.title}
            </div>
            {payload.subtitle && (
              <div style={{ fontFamily: art.fontDisplay, fontSize: 24, fontWeight: 500, color: muted, marginTop: 8 }}>
                {payload.subtitle}
              </div>
            )}
          </div>
          {payload.sourceLabel && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 15,
                fontWeight: 700,
                letterSpacing: '0.09em',
                color: muted,
                textTransform: 'uppercase',
                borderTop: `2px solid ${gridCol}`,
                paddingTop: 8,
              }}
            >
              {payload.sourceLabel}
            </div>
          )}
        </div>

        {/* SVG Chart Canvas */}
        <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: 'absolute', inset: 0 }}>
          {/* Horizontal Gridlines & Y Labels */}
          {yTicks.map((tv, ti) => {
            const y = mapY(tv);
            return (
              <g key={`yt-${ti}`}>
                <line
                  x1={chartX}
                  y1={y}
                  x2={chartX + chartW}
                  y2={y}
                  stroke={gridCol}
                  strokeWidth={ti === 0 ? 3 : 2}
                  strokeDasharray={ti === 0 ? undefined : '6 6'}
                />
                <text
                  x={chartX + chartW + 22}
                  y={y + 8}
                  fill={isPaper ? '#065F46' : '#CBD5E1'}
                  fontFamily={art.fontMono}
                  fontSize={22}
                  fontWeight={800}
                >
                  {fmtTick(tv)}
                </text>
              </g>
            );
          })}

          {/* Highlight Inflection Band (Vox Yellow / Crimson Box) */}
          {payload.highlightStartIndex !== undefined && payload.highlightEndIndex !== undefined && hlP > 0.01 && (() => {
            const x1 = mapX(payload.highlightStartIndex, nPts);
            const x2 = mapX(payload.highlightEndIndex, nPts);
            const bandCol = payload.highlightTone === 'red' ? 'rgba(239,68,68,0.22)' : 'rgba(250,204,21,0.34)';
            const strokeCol = payload.highlightTone === 'red' ? '#EF4444' : '#D97706';
            return (
              <g opacity={hlP}>
                <rect
                  x={Math.min(x1, x2) - 18}
                  y={chartY - 12}
                  width={Math.abs(x2 - x1) + 36}
                  height={chartH + 24}
                  fill={bandCol}
                  stroke={strokeCol}
                  strokeWidth={3}
                  strokeDasharray="10 8"
                  rx={6}
                />
                {payload.highlightLabel && (
                  <text
                    x={(x1 + x2) / 2}
                    y={chartY - 24}
                    textAnchor="middle"
                    fill={strokeCol}
                    fontFamily={art.fontMono}
                    fontSize={22}
                    fontWeight={900}
                  >
                    {payload.highlightLabel}
                  </text>
                )}
              </g>
            );
          })()}

          {/* Series Lines Drawn Smoothly via Clip-Path */}
          <defs>
            <clipPath id="line-reveal-clip">
              <rect x={chartX - 24} y={chartY - 80} width={chartW * drawP + 48} height={chartH + 160} />
            </clipPath>
          </defs>

          {seriesList.map((ser, si) => {
            const pts = ser.points;
            if (pts.length < 2) return null;
            const pathD = pts
              .map((p, pi) => `${pi === 0 ? 'M' : 'L'} ${mapX(pi, pts.length).toFixed(1)} ${mapY(p.value).toFixed(1)}`)
              .join(' ');
            const areaD = `${pathD} L ${mapX(pts.length - 1, pts.length).toFixed(1)} ${(chartY + chartH).toFixed(1)} L ${chartX} ${(chartY + chartH).toFixed(1)} Z`;
            return (
              <g key={`ser-${si}`} clipPath="url(#line-reveal-clip)">
                {si === 0 && (
                  <path d={areaD} fill={ser.color} opacity={isPaper ? 0.12 : 0.16} />
                )}
                <path
                  d={pathD}
                  fill="none"
                  stroke={ser.color}
                  strokeWidth={si === 0 ? 8 : 5}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                {pts.map((p, pi) => {
                  const px = mapX(pi, pts.length);
                  const py = mapY(p.value);
                  return (
                    <g key={`pt-${pi}`}>
                      <circle cx={px} cy={py} r={p.callout ? 11 : 6} fill={ser.color} stroke={bg} strokeWidth={3} />
                      {p.callout && (() => {
                        const clampedX = Math.max(chartX + 104, Math.min(chartX + chartW - 104, px));
                        const calloutY = Math.max(chartY + 22, py - 28);
                        return (
                          <g transform={`translate(${clampedX.toFixed(1)}, ${calloutY.toFixed(1)})`}>
                            <rect
                              x={-100}
                              y={-30}
                              width={200}
                              height={38}
                              rx={6}
                              fill={isPaper ? '#181B22' : '#FAF6EE'}
                            />
                            <text
                              x={0}
                              y={-5}
                              textAnchor="middle"
                              fill={isPaper ? '#FAF6EE' : '#181B22'}
                              fontFamily={art.fontMono}
                              fontSize={20}
                              fontWeight={900}
                            >
                              {p.callout}
                            </text>
                          </g>
                        );
                      })()}
                    </g>
                  );
                })}
              </g>
            );
          })}

          {/* X-Axis Labels */}
          {primaryPts.map((p, pi) => (
            <text
              key={`xl-${pi}`}
              x={mapX(pi, primaryPts.length)}
              y={chartY + chartH + 46}
              textAnchor="middle"
              fill={muted}
              fontFamily={art.fontMono}
              fontSize={22}
              fontWeight={800}
            >
              {p.xLabel}
            </text>
          ))}
        </svg>

        <DualFpsCrumpleOverlay mode="paper" opacity={isPaper ? 0.15 : 0.08} stepFps={12} />
        {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
      </AbsoluteFill>
    </KineticImpactFX>
  );
};
