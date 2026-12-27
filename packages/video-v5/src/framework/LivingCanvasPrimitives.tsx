/**
 * @file LivingCanvasPrimitives.tsx
 * @description Framework v15.0 Restrained Editorial & Archival Cinema Primitives.
 *
 * Replaces gimmicky HUD / broken orbiting white border streaks with tactile, restrained craft:
 *   - `TornPaperCard`: Clean hand-torn archival paper card with zero clipped edge color-slivers or bobbing.
 *   - `LiveGlowFrame`: Refined matte archival container with crisp uniform border and calm directional depth.
 *   - `LivingSignalCord`: Purposeful smooth curved trace with gentle steady data/money flow pulse (zero strobe).
 *   - `AmbientSignalField`: Quiet overhead desk-lamp key light + subtle drifting dust motes.
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

/** Evaluate a point on a cubic Bezier curve at parameter u in [0, 1]. */
export function evalCubicBezier(
  x1: number,
  y1: number,
  cx1: number,
  cy1: number,
  cx2: number,
  cy2: number,
  x2: number,
  y2: number,
  u: number,
): [number, number] {
  const m = 1 - u;
  const x = m * m * m * x1 + 3 * m * m * u * cx1 + 3 * m * u * u * cx2 + u * u * u * x2;
  const y = m * m * m * y1 + 3 * m * m * u * cy1 + 3 * m * u * u * cy2 + u * u * u * y2;
  return [x, y];
}

export interface LivingSignalCordProps {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  color: string;
  appearAtSec?: number;
  drawDurSec?: number;
  pulseCount?: number;
  pulseSpeed?: number;
  curveStyle?: 'vertical-s' | 'horizontal-s' | 'arc';
}

/**
 * Clean editorial SVG trajectory cord that draws smoothly and carries subtle,
 * purposeful light packets from source -> destination (zero chaotic flickering).
 */
export const LivingSignalCord: React.FC<LivingSignalCordProps> = ({
  x1,
  y1,
  x2,
  y2,
  color,
  appearAtSec = 0.2,
  drawDurSec = 0.55,
  pulseCount = 2,
  pulseSpeed = 0.42,
  curveStyle = 'vertical-s',
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const prog = interpolate(t, [appearAtSec, appearAtSec + drawDurSec], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  if (prog <= 0.01) return null;

  let cx1 = x1;
  let cy1 = (y1 + y2) * 0.5;
  let cx2 = x2;
  let cy2 = (y1 + y2) * 0.5;
  if (curveStyle === 'horizontal-s') {
    cx1 = (x1 + x2) * 0.5;
    cy1 = y1;
    cx2 = (x1 + x2) * 0.5;
    cy2 = y2;
  } else if (curveStyle === 'arc') {
    const midX = (x1 + x2) * 0.5;
    const midY = Math.min(y1, y2) - Math.max(48, Math.abs(x2 - x1) * 0.16);
    cx1 = midX;
    cy1 = midY;
    cx2 = midX;
    cy2 = midY;
  }

  const pathD = `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${cx1.toFixed(1)} ${cy1.toFixed(1)}, ${cx2.toFixed(1)} ${cy2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`;

  return (
    <g opacity={prog}>
      {/* Crisp glowing ambient under-beam */}
      <path
        d={pathD}
        fill="none"
        stroke={color}
        strokeWidth={11}
        strokeOpacity={0.22}
        strokeLinecap="round"
        pathLength={100}
        strokeDasharray={100}
        strokeDashoffset={100 * (1 - prog)}
      />
      {/* Razor-sharp core signal wire */}
      <path
        d={pathD}
        fill="none"
        stroke={color}
        strokeWidth={3.2}
        strokeOpacity={0.94}
        strokeLinecap="round"
        pathLength={100}
        strokeDasharray={100}
        strokeDashoffset={100 * (1 - prog)}
      />
      {/* Live flowing electric signal packets with tapered light trail + destination ping */}
      {prog > 0.82 &&
        Array.from({ length: Math.max(2, Math.min(4, pulseCount)) }).map((_, pIdx, arr) => {
          const phase = ((t * Math.max(0.48, pulseSpeed) + pIdx / arr.length) % 1 + 1) % 1;
          const [px, py] = evalCubicBezier(x1, y1, cx1, cy1, cx2, cy2, x2, y2, phase);
          const [tx1, ty1] = evalCubicBezier(x1, y1, cx1, cy1, cx2, cy2, x2, y2, Math.max(0, phase - 0.055));
          const [tx2, ty2] = evalCubicBezier(x1, y1, cx1, cy1, cx2, cy2, x2, y2, Math.max(0, phase - 0.11));
          const edgeAlpha = Math.sin(phase * Math.PI) * 0.96;
          return (
            <g key={`orb-${pIdx}`} opacity={edgeAlpha}>
              <line x1={tx2} y1={ty2} x2={px} y2={py} stroke={color} strokeWidth={5.5} strokeOpacity={0.55} strokeLinecap="round" />
              <line x1={tx1} y1={ty1} x2={px} y2={py} stroke="#FFFFFF" strokeWidth={2.6} strokeOpacity={0.85} strokeLinecap="round" />
              <circle cx={px} cy={py} r={11} fill={color} fillOpacity={0.34} />
              <circle cx={px} cy={py} r={4.4} fill="#FFFFFF" stroke={color} strokeWidth={1.8} />
            </g>
          );
        })}
      {prog >= 0.96 && (
        <circle
          cx={x2}
          cy={y2}
          r={5 + ((t * 1.4) % 1) * 14}
          fill="none"
          stroke={color}
          strokeWidth={2}
          strokeOpacity={(1 - ((t * 1.4) % 1)) * 0.72}
        />
      )}
    </g>
  );
};

export interface LiveGlowFrameProps {
  color: string;
  width?: number | string;
  minWidth?: number;
  padding?: string;
  children: React.ReactNode;
  style?: React.CSSProperties;
  pulseSpeed?: number;
  active?: boolean;
}

/**
 * Restrained archival editorial frame (NO broken orbiting SVG white dashes, NO hyperactive bobbing).
 */
export const LiveGlowFrame: React.FC<LiveGlowFrameProps> = ({
  color,
  width,
  minWidth,
  padding = '22px 26px',
  children,
  style,
  pulseSpeed = 1.6,
  active = true,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const breath = active ? 0.72 + 0.28 * Math.sin(t * Math.min(2.2, pulseSpeed)) : 0;

  return (
    <div
      style={{
        position: 'relative',
        width,
        minWidth,
        padding,
        borderRadius: 10,
        background: active
          ? `linear-gradient(162deg, rgba(22, 32, 52, 0.98) 0%, rgba(10, 14, 24, 0.99) 100%)`
          : 'linear-gradient(165deg, rgba(15, 21, 34, 0.92) 0%, rgba(9, 13, 22, 0.96) 100%)',
        border: active
          ? `2px solid ${color}`
          : '1px solid rgba(148, 163, 184, 0.24)',
        boxShadow: active
          ? `0 22px 46px rgba(0,0,0,0.68), 0 0 ${(20 + breath * 18).toFixed(0)}px ${color}4D, inset 0 1px 0 rgba(255,255,255,0.24), inset 0 0 18px ${color}1F`
          : '0 10px 26px rgba(0,0,0,0.45), inset 0 1px 0 rgba(255,255,255,0.08)',
        overflow: 'hidden',
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export interface TornPaperCardProps {
  accentColor?: string;
  rotateDeg?: number;
  padding?: string;
  children: React.ReactNode;
  style?: React.CSSProperties;
}

/**
 * Tactile hand-torn archival paper card — clean continuous paper surface with zero
 * clipped-border triangle artifacts and zero artificial bobbing.
 */
export const TornPaperCard: React.FC<TornPaperCardProps> = ({
  accentColor,
  rotateDeg = -0.6,
  padding = '22px 28px',
  children,
  style,
}) => {
  const paperTile = staticFile('textures/paper_grain_tile.png');

  return (
    <div
      style={{
        position: 'relative',
        filter: 'drop-shadow(0 1px 0 rgba(255,255,255,0.38)) drop-shadow(0 22px 36px rgba(0,0,0,0.72))',
        transform: `rotate(${rotateDeg}deg)`,
        ...style,
      }}
    >
      <div
        style={{
          position: 'relative',
          padding,
          backgroundColor: '#F2EBD9',
          backgroundImage: `linear-gradient(164deg, rgba(255,253,246,0.9) 0%, rgba(235,224,200,0.95) 100%), url(${paperTile})`,
          backgroundBlendMode: 'multiply',
          backgroundSize: 'cover, 460px 460px',
          clipPath:
            'polygon(0.6% 1.4%, 9% 0.2%, 22% 1.3%, 37% 0.3%, 54% 1.2%, 71% 0.2%, 86% 1.3%, 99.2% 0.6%, 99.8% 18%, 99.1% 42%, 99.8% 68%, 99.2% 98.4%, 87% 99.6%, 72% 98.5%, 56% 99.7%, 39% 98.6%, 22% 99.5%, 7% 98.5%, 0.5% 99.2%, 0.1% 74%, 0.8% 48%, 0.2% 24%)',
        }}
      >
        {accentColor && (
          <div
            style={{
              width: 44,
              height: 4,
              borderRadius: 2,
              backgroundColor: accentColor,
              marginBottom: 10,
            }}
          />
        )}
        {children}
      </div>
    </div>
  );
};

/**
 * Quiet overhead directional studio lamp + very subtle ambient depth (zero flashy motes).
 */
export const AmbientSignalField: React.FC<{ accentColor?: string; intensity?: number }> = ({
  accentColor = '#F59E0B',
  intensity = 0.75,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  return (
    <AbsoluteFill style={{ pointerEvents: 'none', overflow: 'hidden' }}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 68% 60% at ${(36 + Math.sin(t * 0.25) * 2).toFixed(1)}% 28%, ${accentColor}16 0%, transparent 64%)`,
          opacity: intensity,
        }}
      />
      <AbsoluteFill
        style={{
          background: 'radial-gradient(ellipse 92% 90% at 50% 48%, transparent 56%, rgba(3,5,10,0.68) 100%)',
        }}
      />
    </AbsoluteFill>
  );
};
