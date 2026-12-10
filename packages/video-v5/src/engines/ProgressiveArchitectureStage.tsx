/**
 * @file ProgressiveArchitectureStage.tsx
 * @description ByteByteGo-inspired Progressive Disclosure Systems Architecture Graph.
 *
 * Never dumps a finished diagram at frame 0: nodes, SVG spline connectors (`@remotion/paths`),
 * and glowing live data packets activate sequentially synced to narration beats.
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from 'remotion';
import { evolvePath } from '@remotion/paths';
import type { BrandTokens } from '../brand/tokens';

interface ArchNode {
  id: string;
  label: string;
  sublabel?: string;
  x: number; // 0..1680 coordinate
  y: number; // 0..640 coordinate
  w?: number;
  h?: number;
  tone?: 'amber' | 'cyan' | 'danger' | 'neutral';
  revealAt?: number; // [0..1]
}

interface ArchEdge {
  from: string;
  to: string;
  label?: string;
  tone?: 'amber' | 'cyan' | 'danger';
  revealAt?: number;
}

export const ProgressiveArchitectureStage: React.FC<{
  brand: BrandTokens;
  payload: Record<string, unknown>;
  durationInFrames: number;
}> = ({ brand, payload, durationInFrames }) => {
  const frame = useCurrentFrame();
  const p = frame / Math.max(1, durationInFrames - 1);

  const eyebrow = String(payload.eyebrow ?? 'SYSTEMS ARCHITECTURE // PROGRESSIVE FLOW');
  const title = String(payload.title ?? 'HOW PRODUCTION INFERENCE BREAKS THE MEMORY WALL');
  const nodes = (payload.nodes as ArchNode[] | undefined) ?? [];
  const edges = (payload.edges as ArchEdge[] | undefined) ?? [];

  const nodeMap = new Map(nodes.map((n) => [n.id, n]));

  const toneColor = (tone?: string) =>
    tone === 'danger'
      ? brand.accentDanger
      : tone === 'cyan'
        ? brand.accentSecondary
        : tone === 'amber'
          ? brand.accentPrimary
          : brand.hairlineStrong;

  return (
    <AbsoluteFill style={{ padding: '92px 104px 72px 104px' }}>
      <div style={{ marginBottom: 32 }}>
        <div
          style={{
            fontFamily: brand.fontMono,
            fontSize: 14,
            letterSpacing: '0.2em',
            color: brand.accentSecondary,
            textTransform: 'uppercase',
            marginBottom: 8,
          }}
        >
          {eyebrow}
        </div>
        <div
          style={{
            fontFamily: brand.fontDisplay,
            fontSize: 46,
            fontWeight: 700,
            letterSpacing: '-0.03em',
            color: brand.inkPrimary,
          }}
        >
          {title}
        </div>
      </div>

      <svg width={1712} height={680} style={{ overflow: 'visible' }}>
        <defs>
          <marker id="arrowCyan" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M 0 1 L 10 5 L 0 9 z" fill={brand.accentSecondary} />
          </marker>
          <marker id="arrowAmber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M 0 1 L 10 5 L 0 9 z" fill={brand.accentPrimary} />
          </marker>
          <marker id="arrowDanger" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M 0 1 L 10 5 L 0 9 z" fill={brand.accentDanger} />
          </marker>
        </defs>

        {/* Progressive edges with evolving SVG stroke + live travelling signal dot */}
        {edges.map((e, idx) => {
          const a = nodeMap.get(e.from);
          const b = nodeMap.get(e.to);
          if (!a || !b) return null;
          const aw = a.w ?? 260;
          const ah = a.h ?? 108;
          const bh = b.h ?? 108;

          const x1 = a.x + aw;
          const y1 = a.y + ah / 2;
          const x2 = b.x;
          const y2 = b.y + bh / 2;
          const midX = (x1 + x2) / 2;
          const d = `M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`;

          const startAt = e.revealAt ?? idx * 0.14;
          const edgeP = interpolate(p, [startAt, Math.min(1, startAt + 0.18)], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.cubic),
          });
          const ev = evolvePath(edgeP, d);
          const col = toneColor(e.tone ?? 'cyan');
          const marker =
            e.tone === 'danger' ? 'url(#arrowDanger)' : e.tone === 'amber' ? 'url(#arrowAmber)' : 'url(#arrowCyan)';

          return (
            <g key={`${e.from}-${e.to}-${idx}`}>
              <path
                d={d}
                fill="none"
                stroke={col}
                strokeWidth={2.5}
                strokeDasharray={ev.strokeDasharray}
                strokeDashoffset={ev.strokeDashoffset}
                markerEnd={edgeP > 0.85 ? marker : undefined}
              />
              {e.label && edgeP > 0.5 && (
                <text
                  x={midX}
                  y={(y1 + y2) / 2 - 12}
                  textAnchor="middle"
                  fill={col}
                  fontFamily={brand.fontMono}
                  fontSize={13}
                  letterSpacing="0.08em"
                  opacity={interpolate(edgeP, [0.5, 1], [0, 1])}
                >
                  {e.label}
                </text>
              )}
            </g>
          );
        })}

        {/* Progressive architectural nodes (sharp blueprint blocks with top signal rail) */}
        {nodes.map((n, idx) => {
          const nw = n.w ?? 260;
          const nh = n.h ?? 108;
          const startAt = n.revealAt ?? idx * 0.12;
          const nodeP = interpolate(p, [startAt, Math.min(1, startAt + 0.14)], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.cubic),
          });
          const col = toneColor(n.tone);
          const dy = interpolate(nodeP, [0, 1], [18, 0]);

          return (
            <g key={n.id} transform={`translate(${n.x}, ${n.y + dy})`} opacity={nodeP}>
              <rect
                width={nw}
                height={nh}
                fill="#0D1017"
                stroke={col}
                strokeWidth={1.5}
              />
              <rect width={nw} height={4} fill={col} />
              <text
                x={20}
                y={44}
                fill={brand.inkPrimary}
                fontFamily={brand.fontDisplay}
                fontSize={22}
                fontWeight={700}
              >
                {n.label}
              </text>
              {n.sublabel && (
                <text
                  x={20}
                  y={76}
                  fill={brand.inkMuted}
                  fontFamily={brand.fontMono}
                  fontSize={14}
                >
                  {n.sublabel}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};
