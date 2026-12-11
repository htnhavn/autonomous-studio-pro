/**
 * @file EscalationChainStage.tsx
 * @description Framework v9.0 Long-Form Retention Stage (Veritasium Node Escalation + Kurzgesagt Diegetic Scrub Re-Hook).
 *
 * Directly implements the two highest-retention mid-video mechanics observed by Hydrogen Scout 2:
 *   1. `chain-nodes` (Veritasium `0:30–1:05`): Live color-coded escalating causal/metric nodes
 *      popping in on exact spoken beats with smooth camera tracking across the horizontal spine!
 *   2. `diegetic-scrub` (Kurzgesagt `1:55–2:30`): Diegetic timeline scrub bar accelerating across
 *      historical milestones -> slamming into a climax -> VIOLENTLY REWINDING backward at `rewindAtSec`
 *      for the `2:00` Re-Hook Paradox Reset!
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay, RoughenEdgesDefs, useImpactMicroShake } from './TactileFX';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

export interface EscalationNode {
  atSec: number;
  kicker: string;
  metric: string;
  detail: string;
  tone?: 'primary' | 'alert' | 'cyan' | 'neutral';
}

interface EscalationChainStageProps {
  art: ArtDirectionTokens;
  mode?: 'chain-nodes' | 'diegetic-scrub';
  title: string;
  subtitle?: string;
  nodes: EscalationNode[];
  rewindAtSec?: number;
  rewindHeadline?: string;
  rewindSubline?: string;
  theme?: 'paper-editorial' | 'cinema-dark';
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const EscalationChainStage: React.FC<EscalationChainStageProps> = ({
  art,
  mode = 'chain-nodes',
  title,
  subtitle,
  nodes,
  rewindAtSec,
  rewindHeadline = 'BUT HERE IS THE PROBLEM.',
  rewindSubline = 'REPAIRS TAKE WEEKS',
  theme = 'paper-editorial',
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const isPaper = theme === 'paper-editorial';
  const ink = isPaper ? '#161920' : '#F4F5F7';
  const muted = isPaper ? '#5B6270' : '#98A2B3';

  const toneColor = (tone?: string) =>
    tone === 'alert'
      ? art.accentAlert
      : tone === 'cyan'
        ? isPaper
          ? '#0E7490'
          : '#38D9F5'
        : tone === 'neutral'
          ? muted
          : art.accentPrimary;

  let activeIdx = 0;
  for (let i = 0; i < nodes.length; i++) {
    if (t >= nodes[i].atSec) activeIdx = i;
  }

  const impactTimes = [...nodes.map((n) => n.atSec), ...(rewindAtSec ? [rewindAtSec] : [])];
  const shake = useImpactMicroShake(impactTimes, 6.5);

  // Smooth horizontal camera pan tracking the currently revealing node!
  const cardStride = 470;
  const targetPanX = -activeIdx * cardStride;
  let smoothPanX = 0;
  for (let i = 1; i < nodes.length; i++) {
    const p = interpolate(t, [nodes[i].atSec, nodes[i].atSec + 0.34], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.exp),
    });
    smoothPanX -= p * cardStride;
  }

  // Diegetic scrub playhead progress (forward across nodes, then violent rewind at `rewindAtSec`!)
  const totalSec = durationInFrames / fps;
  let scrubPct = interpolate(t, [0, Math.max(0.5, rewindAtSec ?? totalSec)], [6, 92], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });
  let isRewinding = false;
  if (rewindAtSec !== undefined && t >= rewindAtSec) {
    isRewinding = true;
    const rw = interpolate(t, [rewindAtSec, rewindAtSec + 0.42], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.exp),
    });
    scrubPct = interpolate(rw, [0, 1], [92, 16]);
    smoothPanX = interpolate(rw, [0, 1], [targetPanX, 0]);
  }

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <RoughenEdgesDefs />
      <CinemaSurfaceBackdrop
        variant={isPaper ? 'paper-grain' : 'cinema-grain'}
        baseColor={isPaper ? art.paperSurface : art.darkSurface}
      />

      {/* 102% overscan stage with subtle impact micro-shake */}
      <AbsoluteFill
        style={{
          transform: `translate3d(${shake.x.toFixed(1)}px, ${shake.y.toFixed(1)}px, 0) scale(1.015)`,
          padding: '74px 104px',
        }}
      >
        {/* Top Editorial Masthead */}
        <div style={{ borderLeft: `5px solid ${art.accentAlert}`, paddingLeft: 24 }}>
          {subtitle && (
            <div style={{ fontFamily: art.fontMono, fontSize: 16, fontWeight: 800, letterSpacing: '0.22em', color: art.accentAlert, textTransform: 'uppercase' }}>
              {subtitle}
            </div>
          )}
          <div style={{ fontFamily: art.fontDisplay, fontSize: 48, fontWeight: 900, color: ink, letterSpacing: '-0.025em', marginTop: 4 }}>
            {title}
          </div>
        </div>

        {/* Horizontal Escalation Track with Camera Pan */}
        <div
          style={{
            position: 'absolute',
            left: 560,
            top: '51%',
            transform: `translate3d(${smoothPanX.toFixed(1)}px, -50%, 0)`,
            display: 'flex',
            alignItems: 'center',
            gap: 70,
          }}
        >
          {nodes.map((nd, idx) => {
            const visible = t >= nd.atSec;
            const localFrame = Math.max(0, frame - Math.round(nd.atSec * fps));
            const sp = visible
              ? spring({ frame: localFrame, fps, config: { damping: 16, stiffness: 170, mass: 0.75 } })
              : 0;
            const col = toneColor(nd.tone);
            const isCurrent = idx === activeIdx && !isRewinding;
            const cardBlur = visible ? interpolate(t - nd.atSec, [0, 0.14], [6, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) : 6;
            const cardOp = isRewinding ? 0.18 : isCurrent ? 1.0 : 0.45;

            return (
              <React.Fragment key={idx}>
                {idx > 0 && (
                  <div
                    style={{
                      width: 66,
                      height: 4,
                      backgroundColor: visible ? col : 'rgba(120,120,120,0.2)',
                      transform: `scaleX(${sp.toFixed(3)})`,
                      transformOrigin: 'left center',
                    }}
                  />
                )}
                <div
                  style={{
                    width: 400,
                    minHeight: 310,
                    padding: '34px 36px',
                    backgroundColor: isPaper ? '#FAF7F0' : '#161B26',
                    borderTop: `6px solid ${col}`,
                    boxShadow: isPaper
                      ? '0 26px 64px rgba(32,26,18,0.20), 0 0 0 1px rgba(24,27,34,0.12)'
                      : '0 26px 64px rgba(0,0,0,0.58), 0 0 0 1px rgba(255,255,255,0.1)',
                    transform: `scale(${(interpolate(sp, [0, 1], [0.86, 1.0]) * (isCurrent ? 1.05 : 0.95)).toFixed(4)}) rotate(${idx % 2 === 0 ? -0.7 : 0.6}deg)`,
                    opacity: sp * cardOp,
                    filter: `blur(${cardBlur.toFixed(1)}px)`,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                  }}
                >
                  <div style={{ fontFamily: art.fontMono, fontSize: 15, fontWeight: 800, letterSpacing: '0.18em', color: col, textTransform: 'uppercase' }}>
                    {String(idx + 1).padStart(2, '0')} · {nd.kicker}
                  </div>
                  <div
                    style={{
                      fontFamily: art.fontDisplay,
                      fontSize: 64,
                      fontWeight: 900,
                      letterSpacing: '-0.03em',
                      color: col,
                      lineHeight: 1.0,
                      margin: '14px 0',
                    }}
                  >
                    {nd.metric}
                  </div>
                  <div style={{ fontFamily: art.fontSerif, fontSize: 23, lineHeight: 1.38, color: isPaper ? '#2A303D' : '#D0D5DD' }}>
                    {nd.detail}
                  </div>
                </div>
              </React.Fragment>
            );
          })}
        </div>

        {/* Diegetic Timeline Scrub Bar (Kurzgesagt Retention Re-Hook Mechanic) */}
        {mode === 'diegetic-scrub' && (
          <div
            style={{
              position: 'absolute',
              left: 104,
              right: 104,
              bottom: 68,
              display: 'flex',
              flexDirection: 'column',
              gap: 14,
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: art.fontMono, fontSize: 16, fontWeight: 800, color: isRewinding ? art.accentAlert : muted }}>
              <span>{isRewinding ? '◀◀ REWINDING · CRITICAL FAILURE' : 'TIMELINE · HISTORICAL OUTAGES'}</span>
              <span>{Math.round(scrubPct)}%</span>
            </div>
            <div style={{ height: 10, backgroundColor: isPaper ? 'rgba(22,25,32,0.16)' : 'rgba(255,255,255,0.16)', borderRadius: 99, position: 'relative' }}>
              <div
                style={{
                  width: `${scrubPct.toFixed(1)}%`,
                  height: '100%',
                  backgroundColor: art.accentAlert,
                  borderRadius: 99,
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  left: `${scrubPct.toFixed(1)}%`,
                  top: '50%',
                  transform: 'translate(-50%, -50%)',
                  width: 24,
                  height: 24,
                  borderRadius: 99,
                  backgroundColor: art.accentAlert,
                  border: '3px solid #FAF7F0',
                  boxShadow: '0 4px 14px rgba(0,0,0,0.45)',
                }}
              />
            </div>
          </div>
        )}
      </AbsoluteFill>

      {/* Re-Hook Stamp Slam when diegetic rewind fires! */}
      {isRewinding && rewindAtSec !== undefined && (
        <StampTitle
          art={art}
          durationInFrames={durationInFrames}
          spec={{
            style: 'stamp-slam',
            headline: rewindHeadline,
            subline: rewindSubline,
            accentColor: art.accentAlert,
            appearAtSec: rewindAtSec + 0.18,
            blurBackground: true,
            fontSizePx: 108,
          }}
        />
      )}

      <DualFpsCrumpleOverlay mode={isPaper ? 'paper' : 'film'} opacity={isPaper ? 0.2 : 0.12} stepFps={12} />
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
