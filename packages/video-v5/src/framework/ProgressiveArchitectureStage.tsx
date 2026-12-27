/**
 * @file ProgressiveArchitectureStage.tsx
 * @description Framework v17 — ByteByteGo-inspired Progressive Disclosure Systems Architecture Stage.
 *
 * Pure-data architecture graph with:
 *   - Beat-synced node & spline edge reveals (`revealAtSec` or normalized `revealAt`)
 *   - `@remotion/paths` `evolvePath` stroke draw + live glowing data packets travelling along exact Bezier curves
 *   - Bottleneck detection pulse & choking packet highlight (`bottleneck` / `bottleneckAtSec`)
 *   - Optional Focus Isolation (`focusNodeId` + `focusAtSec`) & optional pre-animated SVG icons
 *   - Matte obsidian `CinemaSurfaceBackdrop` (or `paper-editorial`), hairline source citation, and transitions
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { evolvePath, getLength, getPointAtLength } from '@remotion/paths';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import { TransitionOverlay } from './TransitionOverlay';
import type {
  ArchitectureEdgeSpec,
  ArchitectureNodeSpec,
  ArtDirectionTokens,
  StampOverlaySpec,
} from './types';

export interface ProgressiveArchitectureStageProps {
  art: ArtDirectionTokens;
  eyebrow?: string;
  title: string;
  subtitle?: string;
  sourceLabel?: string;
  nodes: ArchitectureNodeSpec[];
  edges: ArchitectureEdgeSpec[];
  focusNodeId?: string;
  focusAtSec?: number;
  theme?: 'dark-editorial' | 'paper-editorial';
  backdropImageUrl?: string;
  svgMarkups?: Record<string, string>;
  transitionFx?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

function buildEdgePath(a: ArchitectureNodeSpec, b: ArchitectureNodeSpec): { d: string; labelX: number; labelY: number } {
  const aw = a.w ?? 272;
  const ah = a.h ?? 116;
  const bw = b.w ?? 272;
  const bh = b.h ?? 116;

  const acx = a.x + aw / 2;
  const acy = a.y + ah / 2;
  const bcx = b.x + bw / 2;
  const bcy = b.y + bh / 2;

  // Horizontal left -> right
  if (b.x >= a.x + aw - 12) {
    const x1 = a.x + aw;
    const y1 = acy;
    const x2 = b.x;
    const y2 = bcy;
    const midX = (x1 + x2) / 2;
    return {
      d: `M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`,
      labelX: midX,
      labelY: (y1 + y2) / 2 - 14,
    };
  }

  // Horizontal right -> left (feedback / return path)
  if (a.x >= b.x + bw - 12) {
    const x1 = a.x;
    const y1 = acy;
    const x2 = b.x + bw;
    const y2 = bcy;
    const midX = (x1 + x2) / 2;
    return {
      d: `M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`,
      labelX: midX,
      labelY: (y1 + y2) / 2 - 14,
    };
  }

  // Vertical top -> bottom or bottom -> top
  const goingDown = bcy >= acy;
  const x1 = acx;
  const y1 = goingDown ? a.y + ah : a.y;
  const x2 = bcx;
  const y2 = goingDown ? b.y : b.y + bh;
  const midY = (y1 + y2) / 2;
  return {
    d: `M ${x1} ${y1} C ${x1} ${midY}, ${x2} ${midY}, ${x2} ${y2}`,
    labelX: (x1 + x2) / 2 + 16,
    labelY: midY,
  };
}

export const ProgressiveArchitectureStage: React.FC<ProgressiveArchitectureStageProps> = ({
  art,
  eyebrow = 'SYSTEMS ARCHITECTURE // PROGRESSIVE FLOW',
  title,
  subtitle,
  sourceLabel,
  nodes,
  edges,
  focusNodeId,
  focusAtSec = 1.8,
  theme = 'dark-editorial',
  backdropImageUrl,
  svgMarkups = {},
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const totalSec = Math.max(0.5, (durationInFrames - 1) / fps);
  const p = frame / Math.max(1, durationInFrames - 1);

  const isPaper = theme === 'paper-editorial';
  const textCol = isPaper ? '#181B22' : art.inkPrimary;
  const mutedCol = isPaper ? '#5A6270' : art.inkMuted;
  const surfaceCard = isPaper ? '#F7F3EA' : '#111622';
  const cyanCol = isPaper ? '#0E7490' : '#38D9F5';
  const successCol = isPaper ? '#0F766E' : '#2DD4BF';
  const neutralBorder = isPaper ? 'rgba(24,27,34,0.28)' : 'rgba(244,245,247,0.22)';

  const toneColor = (tone?: string) =>
    tone === 'danger'
      ? art.accentAlert
      : tone === 'cyan'
        ? cyanCol
        : tone === 'success'
          ? successCol
          : tone === 'amber'
            ? art.accentPrimary
            : neutralBorder;

  const nodeMap = new Map(nodes.map((n) => [n.id, n]));

  const focusStrength = focusNodeId
    ? interpolate(t, [focusAtSec, focusAtSec + 0.3], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      })
    : 0;

  // Gentle unidirectional camera push so the diagram feels optically alive
  const camScale = interpolate(p, [0, 1], [1.0, 1.022]);
  const headerOp = interpolate(frame, [0, 8], [0.86, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Compute safe SVG viewBox fitting all nodes cleanly with breathing room
  const canvasW = 1712;
  const canvasH = 660;

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <CinemaSurfaceBackdrop
        variant={backdropImageUrl ? 'photo-blur' : isPaper ? 'paper-grain' : 'cinema-grain'}
        baseColor={isPaper ? art.paperSurface : art.darkSurface}
        backdropImageUrl={backdropImageUrl}
      />

      {/* Subtle architectural dot/blueprint register */}
      <AbsoluteFill
        style={{
          backgroundImage: isPaper
            ? 'radial-gradient(rgba(24,27,34,0.08) 1px, transparent 1px)'
            : 'radial-gradient(rgba(56,217,245,0.11) 1px, transparent 1px)',
          backgroundSize: '36px 36px',
          opacity: 0.55,
          pointerEvents: 'none',
        }}
      />

      <AbsoluteFill
        style={{
          padding: '72px 104px 104px 104px',
          display: 'flex',
          flexDirection: 'column',
        }}
      >
        {/* Header Bar */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            marginBottom: 24,
            opacity: headerOp,
          }}
        >
          <div style={{ maxWidth: 1220 }}>
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 16,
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
                  fontSize: 22,
                  color: mutedCol,
                  marginTop: 8,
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
                fontSize: 14,
                letterSpacing: '0.1em',
                color: mutedCol,
                textTransform: 'uppercase',
                borderTop: `2px solid ${isPaper ? 'rgba(24,27,34,0.2)' : 'rgba(255,255,255,0.18)'}`,
                paddingTop: 8,
                maxWidth: 420,
                textAlign: 'right',
              }}
            >
              {sourceLabel}
            </div>
          )}
        </div>

        {/* Diagram Stage Container */}
        <div style={{ position: 'relative', flex: 1, width: canvasW, height: canvasH }}>
          <svg
            width={canvasW}
            height={canvasH}
            viewBox={`0 0 ${canvasW} ${canvasH}`}
            style={{ position: 'absolute', inset: 0, overflow: 'visible' }}
          >
            <defs>
              <marker id="archArrowCyan" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M 0 1 L 10 5 L 0 9 z" fill={cyanCol} />
              </marker>
              <marker id="archArrowAmber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M 0 1 L 10 5 L 0 9 z" fill={art.accentPrimary} />
              </marker>
              <marker id="archArrowDanger" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M 0 1 L 10 5 L 0 9 z" fill={art.accentAlert} />
              </marker>
              <marker id="archArrowSuccess" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M 0 1 L 10 5 L 0 9 z" fill={successCol} />
              </marker>
            </defs>

            {/* Progressive SVG Edges + Travelling Data Packets */}
            {edges.map((e, idx) => {
              const a = nodeMap.get(e.from);
              const b = nodeMap.get(e.to);
              if (!a || !b) return null;

              const { d, labelX, labelY } = buildEdgePath(a, b);
              const startSec =
                e.revealAtSec !== undefined
                  ? e.revealAtSec
                  : e.revealAt !== undefined
                    ? e.revealAt * totalSec
                    : 0.25 + idx * 0.35;
              const edgeP = interpolate(t, [startSec, startSec + 0.42], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.out(Easing.cubic),
              });
              if (edgeP <= 0.005) return null;

              const ev = evolvePath(edgeP, d);
              const targetBottleneck = Boolean(
                e.bottleneck ||
                  b.bottleneck ||
                  (b.bottleneckAtSec !== undefined && t >= b.bottleneckAtSec),
              );
              const effectiveTone = targetBottleneck ? 'danger' : e.tone ?? 'cyan';
              const col = toneColor(effectiveTone);
              const marker =
                effectiveTone === 'danger'
                  ? 'url(#archArrowDanger)'
                  : effectiveTone === 'amber'
                    ? 'url(#archArrowAmber)'
                    : effectiveTone === 'success'
                      ? 'url(#archArrowSuccess)'
                      : 'url(#archArrowCyan)';

              const edgeDim =
                focusNodeId && e.from !== focusNodeId && e.to !== focusNodeId
                  ? interpolate(focusStrength, [0, 1], [1, 0.22])
                  : 1;

              // Deterministic travelling data packets along the exact SVG spline
              const packetCount = e.packets ?? 2;
              const baseSpeed = targetBottleneck ? 0.22 : (e.speed ?? 0.62);
              const pathLen = edgeP > 0.8 ? getLength(d) : 0;

              return (
                <g key={`${e.from}-${e.to}-${idx}`} opacity={edgeDim}>
                  {/* Soft ambient glow rail */}
                  <path
                    d={d}
                    fill="none"
                    stroke={col}
                    strokeWidth={7}
                    strokeOpacity={0.14 * edgeP}
                    strokeDasharray={ev.strokeDasharray}
                    strokeDashoffset={ev.strokeDashoffset}
                  />
                  {/* Crisp signal spline */}
                  <path
                    d={d}
                    fill="none"
                    stroke={col}
                    strokeWidth={2.8}
                    strokeDasharray={ev.strokeDasharray}
                    strokeDashoffset={ev.strokeDashoffset}
                    markerEnd={edgeP > 0.85 ? marker : undefined}
                  />

                  {/* Live travelling packets */}
                  {edgeP > 0.8 &&
                    pathLen > 1 &&
                    Array.from({ length: packetCount }).map((_, pIdx) => {
                      const rawU = (t * baseSpeed + pIdx / packetCount + idx * 0.13) % 1.0;
                      // In bottleneck mode, packets bunch up near the end of the pipe!
                      const u = targetBottleneck ? Math.pow(rawU, 0.55) * 0.92 : rawU;
                      const pt = getPointAtLength(d, u * pathLen);
                      if (!pt) return null;
                      return (
                        <g key={pIdx}>
                          <circle cx={pt.x} cy={pt.y} r={8.5} fill={col} opacity={0.28} />
                          <circle cx={pt.x} cy={pt.y} r={4.2} fill={isPaper ? col : '#FFFFFF'} stroke={col} strokeWidth={1.8} />
                        </g>
                      );
                    })}

                  {/* Edge label pill */}
                  {e.label && edgeP > 0.55 && (
                    <g opacity={interpolate(edgeP, [0.55, 1], [0, 1])}>
                      <rect
                        x={labelX - Math.max(46, e.label.length * 4.7)}
                        y={labelY - 15}
                        width={Math.max(92, e.label.length * 9.4)}
                        height={24}
                        rx={3}
                        fill={isPaper ? '#F7F3EA' : '#0B0F18'}
                        stroke={col}
                        strokeOpacity={0.55}
                        strokeWidth={1}
                      />
                      <text
                        x={labelX}
                        y={labelY + 2}
                        textAnchor="middle"
                        fill={col}
                        fontFamily={art.fontMono}
                        fontSize={13}
                        fontWeight={700}
                        letterSpacing="0.06em"
                      >
                        {e.label}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}

            {/* Progressive Architecture Nodes */}
            {nodes.map((n, idx) => {
              const nw = n.w ?? 272;
              const nh = n.h ?? 116;
              const startSec =
                n.revealAtSec !== undefined
                  ? n.revealAtSec
                  : n.revealAt !== undefined
                    ? n.revealAt * totalSec
                    : idx === 0
                      ? 0
                      : 0.14 + idx * 0.24;

              const nodeP =
                idx === 0 && startSec === 0
                  ? interpolate(frame, [0, 8], [0.85, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
                  : interpolate(t, [startSec, startSec + 0.3], [0, 1], {
                      extrapolateLeft: 'clamp',
                      extrapolateRight: 'clamp',
                      easing: Easing.out(Easing.cubic),
                    });

              const isBottleneck = Boolean(n.bottleneck || (n.bottleneckAtSec !== undefined && t >= n.bottleneckAtSec));
              const pulse = isBottleneck ? 0.55 + 0.45 * Math.sin(t * 7.5) : 0;
              const effectiveTone = isBottleneck ? 'danger' : n.tone;
              const col = toneColor(effectiveTone);
              const dy = interpolate(nodeP, [0, 1], [16, 0]);
              const isFocus = !focusNodeId || focusNodeId === n.id;
              const focusDim = isFocus ? 1 : interpolate(focusStrength, [0, 1], [1, 0.24]);
              const hasIcon = Boolean(n.iconSvgKey && svgMarkups[n.iconSvgKey]);
              const textOffsetX = hasIcon ? 62 : 20;

              return (
                <g key={n.id} transform={`translate(${n.x}, ${n.y + dy})`} opacity={nodeP * focusDim}>
                  {isBottleneck && (
                    <rect
                      x={-6}
                      y={-6}
                      width={nw + 12}
                      height={nh + 12}
                      rx={4}
                      fill="none"
                      stroke={art.accentAlert}
                      strokeWidth={2.5}
                      strokeOpacity={0.35 + 0.55 * pulse}
                    />
                  )}
                  <rect
                    width={nw}
                    height={nh}
                    rx={3}
                    fill={surfaceCard}
                    stroke={col}
                    strokeWidth={isBottleneck ? 2.4 : 1.6}
                  />
                  <rect width={nw} height={5} fill={col} />

                  {/* Optional Bottleneck / Status Badge */}
                  {(n.badge || isBottleneck) && (
                    <g transform={`translate(${nw - 116}, -13)`}>
                      <rect
                        width={108}
                        height={24}
                        rx={2}
                        fill={isBottleneck ? art.accentAlert : col}
                      />
                      <text
                        x={54}
                        y={16}
                        textAnchor="middle"
                        fill="#0A0D14"
                        fontFamily={art.fontMono}
                        fontSize={12}
                        fontWeight={800}
                        letterSpacing="0.08em"
                      >
                        {n.badge ?? 'BOTTLENECK'}
                      </text>
                    </g>
                  )}

                  <text
                    x={textOffsetX}
                    y={44}
                    fill={textCol}
                    fontFamily={art.fontDisplay}
                    fontSize={23}
                    fontWeight={800}
                  >
                    {n.label}
                  </text>
                  {n.sublabel && (
                    <text
                      x={textOffsetX}
                      y={72}
                      fill={mutedCol}
                      fontFamily={art.fontMono}
                      fontSize={15}
                    >
                      {n.sublabel}
                    </text>
                  )}
                  {n.metric && (
                    <text
                      x={textOffsetX}
                      y={100}
                      fill={col}
                      fontFamily={art.fontMono}
                      fontSize={17}
                      fontWeight={700}
                    >
                      {n.metric}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>

          {/* Optional pre-animated Iconify SVG overlays aligned to nodes */}
          {nodes.map((n, idx) => {
            if (!n.iconSvgKey || !svgMarkups[n.iconSvgKey]) return null;
            const startSec =
              n.revealAtSec !== undefined
                ? n.revealAtSec
                : n.revealAt !== undefined
                  ? n.revealAt * totalSec
                  : idx === 0
                    ? 0
                    : 0.14 + idx * 0.24;
            const nodeP = interpolate(t, [startSec, startSec + 0.3], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            });
            const isFocus = !focusNodeId || focusNodeId === n.id;
            const focusDim = isFocus ? 1 : interpolate(focusStrength, [0, 1], [1, 0.24]);
            return (
              <div
                key={`icon-${n.id}`}
                style={{
                  position: 'absolute',
                  left: n.x + 16,
                  top: n.y + 24,
                  opacity: nodeP * focusDim,
                  pointerEvents: 'none',
                }}
              >
                <AnimatedSvgIcon svgMarkup={svgMarkups[n.iconSvgKey]} size={36} startSec={startSec} />
              </div>
            );
          })}
        </div>
      </AbsoluteFill>

      <DualFpsCrumpleOverlay mode={isPaper ? 'paper' : 'film'} opacity={isPaper ? 0.16 : 0.1} stepFps={12} />
      {transitionFx && <TransitionOverlay kind={transitionFx} />}
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
