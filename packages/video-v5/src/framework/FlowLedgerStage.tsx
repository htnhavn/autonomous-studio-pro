/**
 * @file FlowLedgerStage.tsx
 * @description Framework v15.0 Restrained Explanatory Data Stage (Vox / Johnny Harris / Fern grade).
 *
 * Eliminates tiny floating PowerPoint cards & hyperactive 8-box animations:
 *   - `dual-clock-timeline`: Large, mobile-legible archival schedule filling the canvas;
 *     non-focus days sit quietly while ONLY the blindspot clash illuminates cleanly at the spoken beat.
 *   - `unit-grid`: Clean visual scale matrix with steady reveal & clear hierarchy.
 *   - `money-split-tree`: Balanced full-frame forensic ledger tree with calm purposeful money-flow lines.
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import {
  AmbientSignalField,
  LiveGlowFrame,
  LivingSignalCord,
  TornPaperCard,
} from './LivingCanvasPrimitives';
import { StampTitle } from './StampTitle';
import { TransitionOverlay, type ExplosiveTransitionKind } from './TransitionOverlay';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

export interface DualClockRow {
  city: string;
  tzLabel: string;
  days: Array<{
    day: string;
    status: 'open' | 'closed' | 'blindspot';
    label: string;
  }>;
}

export interface UnitGridGroup {
  label: string;
  count: number;
  color: string;
  sublabel?: string;
  revealAtSec?: number;
}

export interface SplitTreeNode {
  id: string;
  label: string;
  amount: string;
  sublabel?: string;
  color: string;
  xPct: number;
  yPct: number;
  appearAtSec?: number;
  paperStyle?: boolean;
}

export interface SplitTreeEdge {
  fromId: string;
  toId: string;
  color: string;
  appearAtSec?: number;
}

export interface FlowLedgerStageProps {
  art: ArtDirectionTokens;
  mode: 'dual-clock-timeline' | 'unit-grid' | 'money-split-tree';
  kicker?: string;
  title: string;
  footerNote?: string;
  clockRows?: DualClockRow[];
  highlightWindowText?: string;
  highlightAppearAtSec?: number;
  totalUnits?: number;
  unitLabel?: string;
  unitGroups?: UnitGridGroup[];
  nodes?: SplitTreeNode[];
  edges?: SplitTreeEdge[];
  transitionFx?: ExplosiveTransitionKind | string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const FlowLedgerStage: React.FC<FlowLedgerStageProps> = ({
  art,
  mode,
  kicker,
  title,
  footerNote,
  clockRows = [],
  highlightWindowText,
  highlightAppearAtSec = 2.4,
  totalUnits = 35,
  unitLabel = 'TRANSFER ORDERS',
  unitGroups = [],
  nodes = [],
  edges = [],
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;

  const headerIn = interpolate(t, [0, 0.3], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  const renderDualClock = () => {
    const hlAlpha = interpolate(t, [highlightAppearAtSec, highlightAppearAtSec + 0.35], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });

    return (
      <div style={{ position: 'relative', display: 'flex', flexDirection: 'column', gap: 28, width: '100%', maxWidth: 1680 }}>
        {/* Single clean trajectory cord linking Dhaka Thu-Night -> NY Friday ONLY when blindspot triggers */}
        <svg width={1680} height={460} style={{ position: 'absolute', left: 0, top: 0, pointerEvents: 'none', zIndex: 1 }}>
          <LivingSignalCord
            x1={520}
            y1={142}
            x2={835}
            y2={275}
            color={art.accentAlert}
            appearAtSec={Math.max(0.8, highlightAppearAtSec - 0.5)}
            drawDurSec={0.55}
            pulseCount={1}
            pulseSpeed={0.38}
          />
        </svg>

        {clockRows.map((row, rIdx) => (
          <div key={row.city} style={{ position: 'relative', zIndex: 2, display: 'flex', alignItems: 'stretch', gap: 22 }}>
            {/* Archival City Plate */}
            <TornPaperCard
              rotateDeg={rIdx === 0 ? -0.5 : 0.4}
              padding="26px 28px"
              style={{ width: 320, flexShrink: 0, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}
            >
              <div style={{ fontFamily: art.fontDisplay, fontSize: 36, fontWeight: 900, color: '#0F172A', letterSpacing: '-0.02em' }}>
                {row.city}
              </div>
              <div style={{ fontFamily: art.fontMono, fontSize: 19, fontWeight: 800, color: '#334155', marginTop: 8 }}>
                {row.tzLabel}
              </div>
            </TornPaperCard>

            {/* Large Mobile-Legible Day Columns — ONLY blindspot illuminates! */}
            <div style={{ display: 'grid', gridTemplateColumns: `repeat(${row.days.length}, 1fr)`, gap: 18, flex: 1 }}>
              {row.days.map((d, dIdx) => {
                const st = 0.14 + rIdx * 0.18 + dIdx * 0.1;
                const p = interpolate(t, [st, st + 0.25], [0, 1], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                  easing: Easing.out(Easing.cubic),
                });
                const isBlind = d.status === 'blindspot';
                const isOpen = d.status === 'open';
                const blindLit = isBlind && t >= highlightAppearAtSec - 0.6;
                const col = blindLit ? art.accentAlert : isOpen ? '#10B981' : '#334155';
                const textCol = blindLit ? '#FCA5A5' : isOpen ? '#6EE7B7' : '#94A3B8';

                return (
                  <div key={d.day} style={{ opacity: p, transform: `translateY(${((1 - p) * 10).toFixed(1)}px)` }}>
                    <LiveGlowFrame
                      color={col}
                      active={blindLit}
                      pulseSpeed={1.6}
                      padding="28px 24px"
                      style={{ height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'center' }}
                    >
                      <div style={{ fontFamily: art.fontMono, fontSize: 20, fontWeight: 800, color: '#CBD5E1', letterSpacing: '0.12em' }}>
                        {d.day}
                      </div>
                      <div style={{ fontFamily: art.fontDisplay, fontSize: 34, fontWeight: 900, color: textCol, marginTop: 12, letterSpacing: '-0.01em' }}>
                        {d.label}
                      </div>
                    </LiveGlowFrame>
                  </div>
                );
              })}
            </div>
          </div>
        ))}

        {/* Restrained Editorial Annotation Bar (replaces goofy lightning-bolt hype pill) */}
        {highlightWindowText && (
          <div
            style={{
              alignSelf: 'center',
              opacity: hlAlpha,
              transform: `translateY(${((1 - hlAlpha) * 10).toFixed(1)}px)`,
              marginTop: 10,
              padding: '14px 34px',
              borderRadius: 8,
              backgroundColor: 'rgba(127, 29, 29, 0.28)',
              border: `1.5px solid ${art.accentAlert}`,
              fontFamily: art.fontMono,
              fontSize: 24,
              fontWeight: 800,
              color: '#FECACA',
              letterSpacing: '0.1em',
              textTransform: 'uppercase',
            }}
          >
            {highlightWindowText}
          </div>
        )}
      </div>
    );
  };

  const renderUnitGrid = () => {
    const tiles: Array<{ color: string; revealAtSec: number }> = [];
    unitGroups.forEach((g) => {
      for (let i = 0; i < g.count; i++) {
        tiles.push({
          color: g.color,
          revealAtSec: (g.revealAtSec ?? 0.25) + i * 0.032,
        });
      }
    });
    while (tiles.length < totalUnits) {
      tiles.push({ color: '#475569', revealAtSec: 0.2 });
    }
    const cols = totalUnits <= 20 ? 5 : totalUnits <= 36 ? 7 : 10;

    return (
      <div style={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 58, width: '100%', maxWidth: 1640 }}>
        <div style={{ flex: 1.2, position: 'relative', zIndex: 2 }}>
          <div style={{ fontFamily: art.fontMono, fontSize: 22, fontWeight: 800, color: art.accentPrimary, letterSpacing: '0.14em', marginBottom: 18 }}>
            {totalUnits} {unitLabel}
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 12 }}>
            {tiles.slice(0, totalUnits).map((tile, idx) => {
              const p = interpolate(t, [tile.revealAtSec, tile.revealAtSec + 0.16], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.out(Easing.cubic),
              });
              return (
                <div
                  key={idx}
                  style={{
                    height: 62,
                    borderRadius: 6,
                    background: p > 0.02 ? tile.color : 'rgba(148,163,184,0.12)',
                    opacity: p > 0.02 ? 0.32 + p * 0.68 : 0.22,
                    transform: `scale(${(0.88 + p * 0.12).toFixed(3)})`,
                    border: p > 0.02 ? '1px solid rgba(255,255,255,0.3)' : '1px solid rgba(148,163,184,0.16)',
                  }}
                />
              );
            })}
          </div>
        </div>

        <div style={{ flex: 0.85, display: 'flex', flexDirection: 'column', gap: 24, position: 'relative', zIndex: 2 }}>
          {unitGroups.map((g, idx) => {
            const st = g.revealAtSec ?? 0.3 + idx * 0.4;
            const p = interpolate(t, [st, st + 0.3], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
            return (
              <div key={idx} style={{ opacity: p, transform: `translateX(${((1 - p) * 20).toFixed(1)}px)` }}>
                <LiveGlowFrame color={g.color} active padding="24px 28px">
                  <div style={{ fontFamily: art.fontDisplay, fontSize: 44, fontWeight: 900, color: g.color }}>
                    {g.count} — {g.label}
                  </div>
                  {g.sublabel && (
                    <div style={{ fontFamily: art.fontMono, fontSize: 22, color: '#E2E8F0', marginTop: 8 }}>
                      {g.sublabel}
                    </div>
                  )}
                </LiveGlowFrame>
              </div>
            );
          })}
        </div>
      </div>
    );
  };

  const renderMoneySplitTree = () => {
    const nodeMap = new Map(nodes.map((n) => [n.id, n]));
    const canvasW = width - 160;
    const canvasH = height - 300;

    return (
      <div style={{ position: 'relative', width: canvasW, height: canvasH }}>
        <svg width={canvasW} height={canvasH} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
          {edges.map((e, idx) => {
            const a = nodeMap.get(e.fromId);
            const b = nodeMap.get(e.toId);
            if (!a || !b) return null;
            const x1 = (a.xPct / 100) * canvasW;
            const y1 = (a.yPct / 100) * canvasH + 56;
            const x2 = (b.xPct / 100) * canvasW;
            const y2 = (b.yPct / 100) * canvasH - 56;
            return (
              <LivingSignalCord
                key={`${e.fromId}-${e.toId}-${idx}`}
                x1={x1}
                y1={y1}
                x2={x2}
                y2={y2}
                color={e.color}
                appearAtSec={e.appearAtSec ?? 0.35 + idx * 0.25}
                drawDurSec={0.45}
                pulseCount={3}
                pulseSpeed={0.62}
                curveStyle="vertical-s"
              />
            );
          })}
        </svg>

        {nodes.map((n, idx) => {
          const st = n.appearAtSec ?? 0.1 + idx * 0.25;
          const p = interpolate(t, [st, st + 0.3], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.cubic),
          });
          const x = (n.xPct / 100) * canvasW;
          const y = (n.yPct / 100) * canvasH;

          return (
            <div
              key={n.id}
              style={{
                position: 'absolute',
                left: x,
                top: y,
                transform: `translate(-50%, -50%) scale(${(0.92 + 0.08 * p).toFixed(3)})`,
                opacity: p,
              }}
            >
              {n.paperStyle ? (
                <TornPaperCard rotateDeg={-0.6} padding="20px 30px" style={{ minWidth: 300, textAlign: 'center' }}>
                  <div style={{ fontFamily: art.fontDisplay, fontSize: 50, fontWeight: 900, color: '#0F172A', lineHeight: 1.0 }}>
                    {n.amount}
                  </div>
                  <div style={{ fontFamily: art.fontMono, fontSize: 22, fontWeight: 900, color: '#991B1B', marginTop: 8, letterSpacing: '0.06em' }}>
                    {n.label}
                  </div>
                  {n.sublabel && (
                    <div style={{ fontFamily: art.fontDisplay, fontSize: 20, fontWeight: 700, color: '#334155', marginTop: 4 }}>
                      {n.sublabel}
                    </div>
                  )}
                </TornPaperCard>
              ) : (
                <LiveGlowFrame color={n.color} active minWidth={290} padding="20px 28px" style={{ textAlign: 'center' }}>
                  <div style={{ fontFamily: art.fontDisplay, fontSize: 48, fontWeight: 900, color: n.color, lineHeight: 1.0 }}>
                    {n.amount}
                  </div>
                  <div style={{ fontFamily: art.fontMono, fontSize: 21, fontWeight: 800, color: '#F8FAFC', marginTop: 8, letterSpacing: '0.06em' }}>
                    {n.label}
                  </div>
                  {n.sublabel && (
                    <div style={{ fontFamily: art.fontDisplay, fontSize: 20, color: '#CBD5E1', marginTop: 4 }}>
                      {n.sublabel}
                    </div>
                  )}
                </LiveGlowFrame>
              )}
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <AbsoluteFill style={{ overflow: 'hidden', background: '#070A11' }}>
      <CinemaSurfaceBackdrop variant="cinema-grain" baseColor="#070A11" />
      <AmbientSignalField accentColor={art.accentPrimary} intensity={0.75} />

      <AbsoluteFill
        style={{
          padding: '54px 96px 120px 96px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
        }}
      >
        <div style={{ opacity: headerIn, transform: `translateY(${((1 - headerIn) * 10).toFixed(1)}px)` }}>
          {kicker && (
            <div style={{ fontFamily: art.fontMono, fontSize: 21, fontWeight: 800, color: art.accentPrimary, letterSpacing: '0.18em', textTransform: 'uppercase' }}>
              {kicker}
            </div>
          )}
          <div style={{ fontFamily: art.fontDisplay, fontSize: 54, fontWeight: 900, color: '#F8FAFC', marginTop: 8, letterSpacing: '-0.02em' }}>
            {title}
          </div>
        </div>

        <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          {mode === 'dual-clock-timeline' && renderDualClock()}
          {mode === 'unit-grid' && renderUnitGrid()}
          {mode === 'money-split-tree' && renderMoneySplitTree()}
        </div>

        {footerNote && (
          <div style={{ fontFamily: art.fontMono, fontSize: 20, color: '#94A3B8', textAlign: 'center', letterSpacing: '0.06em' }}>
            {footerNote}
          </div>
        )}
      </AbsoluteFill>

      {overlay && <StampTitle spec={overlay} art={art} durationInFrames={durationInFrames} />}
      <TransitionOverlay kind={transitionFx} />
    </AbsoluteFill>
  );
};
