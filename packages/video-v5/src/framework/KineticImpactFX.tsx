import React, { useId } from 'react';
import { AbsoluteFill, random, useCurrentFrame, useVideoConfig } from 'remotion';
import { useImpactMicroShake } from './TactileFX';
import type { ArtDirectionTokens, ImpactFxSpec } from './types';

export const DEFAULT_IMPACT_AT_SEC = 0.45;
const CENTER = { x: 960, y: 540 };
const PANEL = { width: 920, height: 180 };
const COLORS = ['#FF5A1F', '#FACC15', '#38D9F5', '#F4F5F7'];
const clamp = (value: number) => Math.max(0, Math.min(1, value));

interface ImpactProps {
  art: ArtDirectionTokens;
  spec?: ImpactFxSpec;
  stampAtSec?: number[];
  children?: React.ReactNode;
}

/**
 * Pure outlined kinetic impact typography (ZERO opaque square box covering scene content).
 * Uses SVG `paintOrder="stroke"` with thick dark outline + crisp fill so text pops cleanly over any footage.
 */
const ImpactText: React.FC<{ text?: string; art: ArtDirectionTokens }> = ({ text, art }) => {
  const label = text || 'IMPACT';
  const fontSize = Math.min(92, Math.max(54, Math.floor(1180 / Math.max(6, label.length))));
  return (
    <g>
      <text
        textAnchor="middle"
        dominantBaseline="central"
        y={8}
        fill="rgba(0,0,0,0.52)"
        stroke="rgba(0,0,0,0.52)"
        strokeWidth={28}
        strokeLinejoin="round"
        paintOrder="stroke"
        fontFamily={art.fontDisplay}
        fontWeight={900}
        letterSpacing="-0.02em"
        fontSize={fontSize}
      >
        {label}
      </text>
      <text
        textAnchor="middle"
        dominantBaseline="central"
        fill={art.accentPrimary || COLORS[0]}
        stroke="#080A0F"
        strokeWidth={22}
        strokeLinejoin="round"
        paintOrder="stroke"
        fontFamily={art.fontDisplay}
        fontWeight={900}
        letterSpacing="-0.02em"
        fontSize={fontSize}
      >
        {label}
      </text>
    </g>
  );
};

const DropSlam: React.FC<{ time: number; at: number; spec: ImpactFxSpec; art: ArtDirectionTokens }> = ({ time, at, spec, art }) => {
  const fallStart = Math.max(0, at - 0.34);
  const dt = time - at;
  if (time < fallStart) return null;
  const fall = clamp((time - fallStart) / Math.max(0.001, at - fallStart));
  const bounce = dt >= 0 && dt < 0.48 ? -24 * Math.exp(-dt * 10) * Math.abs(Math.sin(dt * 24)) : 0;
  const y = dt < 0 ? -190 * (1 - fall ** 2) : bounce;
  const ring = clamp(dt / 0.44);
  const centerY = spec.centerY ?? 760;
  return (
    <g>
      {spec.shockwave !== false && dt >= 0 && dt < 0.44 && (
        <ellipse
          cx={CENTER.x}
          cy={centerY + 46}
          rx={90 + 560 * ring}
          ry={10 + 68 * ring}
          stroke={art.accentPrimary || COLORS[0]}
          strokeWidth={7 * (1 - ring) + 1}
          fill="none"
          opacity={(1 - ring) ** 2}
        />
      )}
      <g transform={`translate(${CENTER.x} ${(centerY + y).toFixed(2)})`}>
        <ImpactText text={spec.targetText} art={art} />
      </g>
    </g>
  );
};

// Shared grid vertices make the 10 shards tessellate cleanly over outlined text only (zero opaque black tiles).
const vertices = Array.from({ length: 3 }, (_, row) =>
  Array.from({ length: 6 }, (_, col) => ({
    x: -PANEL.width / 2 + (col * PANEL.width) / 5 + (col > 0 && col < 5 ? (random(`x-${row}-${col}`) - 0.5) * 44 : 0),
    y: -PANEL.height / 2 + (row * PANEL.height) / 2 + (row === 1 ? (random(`y-${col}`) - 0.5) * 32 : 0),
  })),
);
const shards = Array.from({ length: 10 }, (_, index) => {
  const row = Math.floor(index / 5);
  const col = index % 5;
  const points = [vertices[row][col], vertices[row][col + 1], vertices[row + 1][col + 1], vertices[row + 1][col]];
  return {
    polygon: points.map(({ x, y }) => `${x},${y}`).join(' '),
    x: points.reduce((sum, p) => sum + p.x, 0) / 4,
    y: points.reduce((sum, p) => sum + p.y, 0) / 4,
    spin: (random(`spin-${index}`) - 0.5) * 520,
  };
});

const ShatterBreak: React.FC<{ time: number; at: number; spec: ImpactFxSpec; art: ArtDirectionTokens }> = ({ time, at, spec, art }) => {
  const id = useId();
  const dt = time - at;
  if (dt < -0.32 || dt >= 0.85) return null;
  const centerY = spec.centerY ?? 300;
  return (
    <g transform={`translate(${CENTER.x} ${centerY})`}>
      {dt < 0 ? (
        <ImpactText text={spec.targetText} art={art} />
      ) : (
        <>
          <defs>
            {shards.map((shard, index) => (
              <clipPath key={index} id={`${id}-shard-${index}`}>
                <polygon points={shard.polygon} />
              </clipPath>
            ))}
          </defs>
          {shards.map((shard, index) => {
            const dx = (shard.x * 2.1 + (random(`vx-${index}`) - 0.5) * 140) * dt;
            const dy = (shard.y * 2.8 - 220 - random(`vy-${index}`) * 150) * dt + 680 * dt ** 2;
            const opacity = 1 - clamp((dt - 0.25) / 0.58);
            return (
              <g
                key={index}
                opacity={opacity}
                transform={`translate(${dx.toFixed(2)} ${dy.toFixed(2)}) rotate(${(shard.spin * dt).toFixed(2)} ${shard.x} ${shard.y})`}
              >
                <g clipPath={`url(#${id}-shard-${index})`}>
                  <ImpactText text={spec.targetText} art={art} />
                </g>
              </g>
            );
          })}
        </>
      )}
    </g>
  );
};

const BURSTS = [{ x: 620, y: 400 }, { x: 1300, y: 390 }, { x: 960, y: 290 }];
const FireworkConfetti: React.FC<{ dt: number }> = ({ dt }) => (
  <>
    {BURSTS.map((center, burst) => {
      const t = dt - burst * 0.15;
      if (t < 0 || t >= 2.15) return null;
      return (
        <g key={burst} transform={`translate(${center.x} ${center.y})`}>
          {Array.from({ length: 48 }, (_, index) => {
            const seed = `${burst}-${index}`;
            const ribbon = index >= 28;
            const angle = index * 2.399963 + random(`${seed}-angle`) * 0.28;
            const speed = 310 + random(`${seed}-speed`) * 560;
            const vx = Math.cos(angle) * speed;
            const vy = Math.sin(angle) * speed - (ribbon ? 180 : 0);
            const drag = ribbon ? 1.4 : 2.8;
            const travel = (1 - Math.exp(-drag * t)) / drag;
            const x = vx * travel;
            const y = vy * travel + (ribbon ? 660 : 440) * (t - travel) / drag;
            const fade = 1 - clamp((t - (ribbon ? 1.0 : 0.24)) / (ribbon ? 1.15 : 0.73));
            const color = COLORS[(index + burst) % COLORS.length];
            if (fade <= 0) return null;
            return ribbon ? (
              <rect
                key={index}
                width={8 + random(`${seed}-width`) * 12}
                height={22}
                x={-6}
                y={-11}
                fill={color}
                opacity={fade}
                transform={`translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${(index * 31 + t * (230 + index * 17)).toFixed(1)}) scale(${Math.cos(t * 13 + index).toFixed(3)},1)`}
              />
            ) : (
              <line
                key={index}
                x1={x.toFixed(2)}
                y1={y.toFixed(2)}
                x2={(x - vx * 0.035 * Math.exp(-drag * t)).toFixed(2)}
                y2={(y - vy * 0.035 * Math.exp(-drag * t)).toFixed(2)}
                stroke={color}
                strokeWidth={5}
                opacity={fade}
                strokeLinecap="round"
              />
            );
          })}
        </g>
      );
    })}
  </>
);

/** Frame-scrubbable outlined impact overlays and short damped recoil (no text-scaling blur when idle). */
export const KineticImpactFX: React.FC<ImpactProps> = ({ art, spec, stampAtSec = [], children }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const time = frame / fps;
  const at = spec?.atSec ?? DEFAULT_IMPACT_AT_SEC;
  const impacts = spec?.kind === 'drop-slam' || spec?.kind === 'shatter-break' ? [...stampAtSec, at] : stampAtSec;
  const shake = useImpactMicroShake([...new Set(impacts)], 8);
  const shaking = Math.abs(shake.x) > 0.15 || Math.abs(shake.y) > 0.15 || Math.abs(shake.rot) > 0.05;
  if (!spec && stampAtSec.length === 0) return <>{children}</>;

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <AbsoluteFill
        style={
          shaking
            ? { transform: `translate3d(${shake.x.toFixed(2)}px, ${shake.y.toFixed(2)}px, 0) rotate(${shake.rot.toFixed(3)}deg) scale(1.018)` }
            : undefined
        }
      >
        {children}
        {spec && (
          <svg
            viewBox="0 0 1920 1080"
            width="100%"
            height="100%"
            aria-hidden="true"
            style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}
          >
            {spec.kind === 'drop-slam' && <DropSlam time={time} at={at} spec={spec} art={art} />}
            {spec.kind === 'shatter-break' && <ShatterBreak time={time} at={at} spec={spec} art={art} />}
            {spec.kind === 'firework-confetti' && <FireworkConfetti dt={time - at} />}
          </svg>
        )}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
