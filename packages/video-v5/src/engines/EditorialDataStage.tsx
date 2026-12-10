/**
 * @file EditorialDataStage.tsx
 * @description Engine D1 — D3 Mathematical Broadcast Data Visualization + `@remotion/paths`
 * animated path evolution + Rough.js hand-inked divergence callouts.
 *
 * Supports:
 *   - `multi-line-divergence`: Exponential scaling curves with animated divergence area fill
 *     (e.g., GPU FLOPS 60x vs HBM Memory Bandwidth 2.5x — "The Memory Wall")
 *   - `waterfall-breakdown`: Horizontal unit-economics / latency breakdown with exact tabular-nums
 */

import React, { useMemo } from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from 'remotion';
import { evolvePath } from '@remotion/paths';
import * as d3 from 'd3';
import type { BrandTokens } from '../brand/tokens';

interface LineSeries {
  label: string;
  color: string;
  points: Array<{ x: number; y: number }>;
  endTag?: string;
}

interface WaterfallRow {
  label: string;
  value: number;
  unit?: string;
  color?: string;
  note?: string;
}

export const EditorialDataStage: React.FC<{
  brand: BrandTokens;
  payload: Record<string, unknown>;
  durationInFrames: number;
}> = ({ brand, payload, durationInFrames }) => {
  const frame = useCurrentFrame();
  const chartKind = String(payload.chartKind ?? 'multi-line-divergence');
  const eyebrow = String(payload.eyebrow ?? 'QUANTITATIVE EVIDENCE // SCALING DIVERGENCE');
  const title = String(payload.title ?? 'COMPUTE SCALED 60x. MEMORY BANDWIDTH BARELY MOVED.');
  const yLabel = String(payload.yLabel ?? 'RELATIVE SCALING (INDEX 2018 = 1.0x)');
  const gapCallout = String(payload.gapCallout ?? '24x HARDWARE BOTTLENECK GAP');

  const drawP = interpolate(frame, [10, Math.min(72, durationInFrames - 20)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const series = (payload.series as LineSeries[] | undefined) ?? [];
  const waterfall = (payload.waterfall as WaterfallRow[] | undefined) ?? [];

  // D3 geometry for multi-line divergence chart
  const chartW = 1660;
  const chartH = 620;
  const m = { top: 44, right: 240, bottom: 72, left: 100 };
  const innerW = chartW - m.left - m.right;
  const innerH = chartH - m.top - m.bottom;

  const lineGeom = useMemo(() => {
    if (chartKind !== 'multi-line-divergence' || series.length === 0) return null;
    const allPts = series.flatMap((s) => s.points);
    const xExtent = d3.extent(allPts, (d) => d.x) as [number, number];
    const yMax = d3.max(allPts, (d) => d.y) ?? 100;

    const xScale = d3.scaleLinear().domain(xExtent).range([0, innerW]);
    const yScale = d3.scaleLinear().domain([0, yMax * 1.08]).nice().range([innerH, 0]);

    const lineGen = d3
      .line<{ x: number; y: number }>()
      .x((d) => xScale(d.x))
      .y((d) => yScale(d.y))
      .curve(d3.curveMonotoneX);

    const paths = series.map((s) => ({
      ...s,
      d: lineGen(s.points) ?? '',
      last: s.points[s.points.length - 1],
    }));

    // Shaded divergence area between series[0] and series[1] if 2+ series exist
    let areaD = '';
    if (series.length >= 2 && series[0].points.length === series[1].points.length) {
      const zipped = series[0].points.map((p0, i) => ({
        x: p0.x,
        y0: series[1].points[i].y,
        y1: p0.y,
      }));
      const areaGen = d3
        .area<{ x: number; y0: number; y1: number }>()
        .x((d) => xScale(d.x))
        .y0((d) => yScale(d.y0))
        .y1((d) => yScale(d.y1))
        .curve(d3.curveMonotoneX);
      areaD = areaGen(zipped) ?? '';
    }

    return {
      xScale,
      yScale,
      xTicks: xScale.ticks(6),
      yTicks: yScale.ticks(5),
      paths,
      areaD,
    };
  }, [chartKind, innerH, innerW, series]);

  return (
    <AbsoluteFill style={{ padding: '94px 110px 76px 110px', justifyContent: 'space-between' }}>
      {/* Editorial header */}
      <div>
        <div
          style={{
            fontFamily: brand.fontMono,
            fontSize: 14,
            letterSpacing: '0.2em',
            color: brand.accentSecondary,
            textTransform: 'uppercase',
            marginBottom: 10,
          }}
        >
          {eyebrow}
        </div>
        <div
          style={{
            fontFamily: brand.fontDisplay,
            fontSize: 48,
            fontWeight: 700,
            letterSpacing: '-0.03em',
            color: brand.inkPrimary,
            maxWidth: 1480,
            lineHeight: 1.08,
          }}
        >
          {title}
        </div>
      </div>

      {/* Main D3 Chart Viewport */}
      {chartKind === 'multi-line-divergence' && lineGeom ? (
        <svg width={chartW} height={chartH} style={{ overflow: 'visible' }}>
          <defs>
            <linearGradient id="gapGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={brand.accentDanger} stopOpacity="0.28" />
              <stop offset="100%" stopColor={brand.accentDanger} stopOpacity="0.02" />
            </linearGradient>
            <clipPath id="revealClip">
              <rect x={0} y={-20} width={innerW * drawP} height={innerH + 40} />
            </clipPath>
          </defs>

          <g transform={`translate(${m.left}, ${m.top})`}>
            {/* Horizontal hairline grid & Y-axis ticks */}
            {lineGeom.yTicks.map((tick) => {
              const ty = lineGeom.yScale(tick);
              return (
                <g key={tick}>
                  <line
                    x1={0}
                    x2={innerW}
                    y1={ty}
                    y2={ty}
                    stroke={brand.hairline}
                    strokeDasharray={tick === 0 ? undefined : '4 6'}
                  />
                  <text
                    x={-18}
                    y={ty + 5}
                    textAnchor="end"
                    fill={brand.inkMuted}
                    fontFamily={brand.fontMono}
                    fontSize={15}
                  >
                    {tick}x
                  </text>
                </g>
              );
            })}

            {/* X-axis year ticks */}
            {lineGeom.xTicks.map((tick) => {
              const tx = lineGeom.xScale(tick);
              return (
                <g key={tick} transform={`translate(${tx}, ${innerH})`}>
                  <line y1={0} y2={8} stroke={brand.hairlineStrong} />
                  <text
                    y={32}
                    textAnchor="middle"
                    fill={brand.inkSecondary}
                    fontFamily={brand.fontMono}
                    fontSize={16}
                  >
                    {Math.round(tick)}
                  </text>
                </g>
              );
            })}

            {/* Y-axis label */}
            <text
              x={0}
              y={-18}
              fill={brand.inkMuted}
              fontFamily={brand.fontMono}
              fontSize={13}
              letterSpacing="0.14em"
            >
              {yLabel}
            </text>

            {/* Divergence gap fill */}
            {lineGeom.areaD && (
              <path d={lineGeom.areaD} fill="url(#gapGrad)" clipPath="url(#revealClip)" />
            )}

            {/* Animated D3 curves via @remotion/paths evolvePath */}
            {lineGeom.paths.map((s) => {
              const ev = evolvePath(drawP, s.d);
              const lx = lineGeom.xScale(s.last.x);
              const ly = lineGeom.yScale(s.last.y);
              const tagOp = interpolate(drawP, [0.78, 1.0], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });
              return (
                <g key={s.label}>
                  <path
                    d={s.d}
                    fill="none"
                    stroke={s.color}
                    strokeWidth={4}
                    strokeLinecap="round"
                    strokeDasharray={ev.strokeDasharray}
                    strokeDashoffset={ev.strokeDashoffset}
                  />
                  <g opacity={tagOp}>
                    <circle cx={lx} cy={ly} r={6} fill={s.color} />
                    <text
                      x={lx + 18}
                      y={ly - 4}
                      fill={s.color}
                      fontFamily={brand.fontMono}
                      fontSize={22}
                      fontWeight={700}
                    >
                      {s.endTag ?? `${s.last.y}x`}
                    </text>
                    <text
                      x={lx + 18}
                      y={ly + 19}
                      fill={brand.inkSecondary}
                      fontFamily={brand.fontBody}
                      fontSize={15}
                    >
                      {s.label}
                    </text>
                  </g>
                </g>
              );
            })}

            {/* Vertical divergence bracket annotation between the two endpoints */}
            {lineGeom.paths.length >= 2 && (
              <g
                opacity={interpolate(drawP, [0.82, 1.0], [0, 1], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                })}
              >
                {(() => {
                  const pTop = lineGeom.paths[0].last;
                  const pBot = lineGeom.paths[1].last;
                  const x = lineGeom.xScale(pTop.x) - 24;
                  const y1 = lineGeom.yScale(pTop.y) + 10;
                  const y2 = lineGeom.yScale(pBot.y) - 10;
                  const midY = (y1 + y2) / 2;
                  return (
                    <>
                      <line x1={x} y1={y1} x2={x} y2={y2} stroke={brand.accentDanger} strokeWidth={2} strokeDasharray="5 4" />
                      <text
                        x={x - 16}
                        y={midY}
                        textAnchor="end"
                        fill={brand.accentDanger}
                        fontFamily={brand.fontMono}
                        fontSize={16}
                        fontWeight={700}
                        letterSpacing="0.08em"
                      >
                        {gapCallout}
                      </text>
                    </>
                  );
                })()}
              </g>
            )}
          </g>
        </svg>
      ) : (
        /* Horizontal Broadcast Waterfall / Latency Breakdown */
        <div style={{ display: 'flex', flexDirection: 'column', gap: 28, marginTop: 24, marginBottom: 40 }}>
          {(() => {
            const maxVal = Math.max(1, ...waterfall.map((r) => r.value));
            return waterfall.map((row, idx) => {
              const rowP = interpolate(frame, [10 + idx * 10, 34 + idx * 10], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.out(Easing.cubic),
              });
              const pct = (row.value / maxVal) * 100 * rowP;
              const col = row.color ?? (idx === 0 ? brand.accentDanger : brand.accentSecondary);
              return (
                <div key={row.label} style={{ opacity: Math.min(1, rowP * 1.4) }}>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      marginBottom: 10,
                      fontFamily: brand.fontMono,
                    }}
                  >
                    <span style={{ fontSize: 18, color: brand.inkPrimary, fontWeight: 600 }}>{row.label}</span>
                    <span style={{ fontSize: 22, color: col, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
                      {(row.value * rowP).toFixed(row.value % 1 === 0 ? 0 : 1)}
                      {row.unit ?? ''}
                    </span>
                  </div>
                  <div
                    style={{
                      width: '100%',
                      height: 30,
                      backgroundColor: 'rgba(237, 234, 226, 0.05)',
                      position: 'relative',
                    }}
                  >
                    <div
                      style={{
                        width: `${pct}%`,
                        height: '100%',
                        backgroundColor: col,
                      }}
                    />
                  </div>
                  {row.note && (
                    <div style={{ marginTop: 6, fontFamily: brand.fontBody, fontSize: 15, color: brand.inkMuted }}>
                      {row.note}
                    </div>
                  )}
                </div>
              );
            });
          })()}
        </div>
      )}
    </AbsoluteFill>
  );
};
