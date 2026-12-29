/**
 * @file CuttingMatEvidenceStage.tsx
 * @description Framework v26.0 Editorial Cutting-Mat & Torn Newspaper Clippings Stage
 * (directly modeled on How Money Works 2.0M `0:06-0:24` and Vox 2.5M `0:19-0:40`).
 *
 * Slaps torn-edge newspaper/SEC-filing clippings sequentially onto a green drafting cutting mat
 * (or warm kraft desk) with realistic spring landing + animated yellow/coral highlighter sweep!
 * Also supports an optional arithmetic equation strip (Vox Homer `0:36` style).
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { KineticImpactFX } from './KineticImpactFX';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import type { ArtDirectionTokens, ImpactFxSpec, StampOverlaySpec } from './types';

export interface TornClippingSpec {
  outlet: string;
  date?: string;
  headline: string;
  subtext?: string;
  highlightPhrase?: string;
  highlightColor?: string;
  outletBg?: string;
  atSec: number;
  xPct: number;
  yPct: number;
  widthPx?: number;
  rotDeg?: number;
}

export interface CuttingMatEquationSpec {
  items: Array<{ label: string; value: string; tone?: 'neutral' | 'amber' | 'red' | 'green' }>;
  atSec?: number;
}

export interface CuttingMatEvidencePayload {
  surface?: 'cutting-mat' | 'kraft-desk' | 'dark-desk';
  eyebrow?: string;
  title?: string;
  sourceLabel?: string;
  clippings: TornClippingSpec[];
  equationStrip?: CuttingMatEquationSpec;
  stamp?: string;
  stampAtSec?: number;
  stampTone?: 'red' | 'amber';
  impactFx?: ImpactFxSpec;
}

interface CuttingMatEvidenceStageProps {
  art: ArtDirectionTokens;
  payload: CuttingMatEvidencePayload;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const CuttingMatEvidenceStage: React.FC<CuttingMatEvidenceStageProps> = ({
  art,
  payload,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const surface = payload.surface ?? 'cutting-mat';
  const bg =
    surface === 'kraft-desk'
      ? '#E5DCC8'
      : surface === 'dark-desk'
        ? '#141821'
        : '#235A43';
  const gridStroke =
    surface === 'kraft-desk'
      ? 'rgba(24,27,34,0.08)'
      : surface === 'dark-desk'
        ? 'rgba(255,255,255,0.06)'
        : 'rgba(255,255,255,0.14)';

  const renderHighlightedText = (text: string, phrase: string | undefined, hlProg: number, hlCol: string) => {
    if (!phrase) return text;
    const idx = text.toLowerCase().indexOf(phrase.toLowerCase());
    if (idx < 0) return text;
    const before = text.slice(0, idx);
    const match = text.slice(idx, idx + phrase.length);
    const after = text.slice(idx + phrase.length);
    return (
      <>
        {before}
        <span style={{ position: 'relative', display: 'inline-block', padding: '0 4px' }}>
          <span
            style={{
              position: 'absolute',
              left: 0,
              top: '8%',
              bottom: '4%',
              width: `${(hlProg * 100).toFixed(1)}%`,
              backgroundColor: hlCol,
              borderRadius: 3,
              zIndex: 0,
            }}
          />
          <span style={{ position: 'relative', zIndex: 1 }}>{match}</span>
        </span>
        {after}
      </>
    );
  };

  const stampAt = payload.stampAtSec ?? 9999;
  const stampSp =
    payload.stamp && t >= stampAt
      ? spring({ frame: Math.max(0, frame - Math.round(stampAt * fps)), fps, config: { damping: 12, stiffness: 260, mass: 0.6 } })
      : 0;

  return (
    <KineticImpactFX art={art} spec={payload.impactFx}>
      <AbsoluteFill style={{ backgroundColor: bg, overflow: 'hidden' }}>
        {/* Authentic Cutting Mat Metric Grid & Border */}
        <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: 'absolute', inset: 0 }}>
          {Array.from({ length: 33 }).map((_, i) => (
            <line
              key={`vx-${i}`}
              x1={i * 60}
              y1={0}
              x2={i * 60}
              y2={1080}
              stroke={gridStroke}
              strokeWidth={i % 4 === 0 ? 2 : 1}
            />
          ))}
          {Array.from({ length: 19 }).map((_, i) => (
            <line
              key={`hy-${i}`}
              x1={0}
              y1={i * 60}
              x2={1920}
              y2={i * 60}
              stroke={gridStroke}
              strokeWidth={i % 4 === 0 ? 2 : 1}
            />
          ))}
          {surface === 'cutting-mat' && (
            <rect
              x={36}
              y={36}
              width={1848}
              height={1008}
              fill="none"
              stroke="rgba(255,255,255,0.28)"
              strokeWidth={3}
            />
          )}
        </svg>

        {/* Optional Editorial Header */}
        {(payload.eyebrow || payload.title) && (
          <div style={{ position: 'absolute', top: 56, left: 86, right: 86, zIndex: 4 }}>
            {payload.eyebrow && (
              <div
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 18,
                  fontWeight: 800,
                  letterSpacing: '0.16em',
                  color: surface === 'kraft-desk' ? '#B91C1C' : '#FDE047',
                  textTransform: 'uppercase',
                  marginBottom: 6,
                }}
              >
                {payload.eyebrow}
              </div>
            )}
            {payload.title && (
              <div
                style={{
                  fontFamily: art.fontDisplay,
                  fontSize: 48,
                  fontWeight: 900,
                  letterSpacing: '-0.02em',
                  color: surface === 'kraft-desk' ? '#181B22' : '#FAF6EE',
                }}
              >
                {payload.title}
              </div>
            )}
          </div>
        )}

        {/* Slapping Torn-Paper Newspaper / SEC Filing Clippings */}
        {(payload.clippings ?? []).map((clip, idx) => {
          if (t < clip.atSec - 0.02) return null;
          const lf = Math.max(0, frame - Math.round(clip.atSec * fps));
          const sp = spring({ frame: lf, fps, config: { damping: 13, stiffness: 260, mass: 0.62 } });
          const dropY = interpolate(sp, [0, 1], [-140, 0]);
          const dropScale = interpolate(sp, [0, 1], [1.14, 1.0]);
          const hlP = interpolate(t, [clip.atSec + 0.3, clip.atSec + 0.78], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.cubic),
          });
          const w = clip.widthPx ?? 880;
          const headerBg = clip.outletBg ?? (idx % 2 === 0 ? '#111827' : '#7C2D12');
          const hlCol = clip.highlightColor ?? '#FDE047';

          return (
            <div
              key={`clip-${idx}`}
              style={{
                position: 'absolute',
                left: `${clip.xPct}%`,
                top: `${clip.yPct}%`,
                width: w,
                zIndex: 6 + idx,
                opacity: Math.min(1, sp * 1.8),
                transform: `translate(-50%, -50%) translateY(${dropY.toFixed(1)}px) rotate(${(clip.rotDeg ?? 0).toFixed(1)}deg) scale(${dropScale.toFixed(3)})`,
                backgroundColor: '#FAF6EE',
                color: '#14171F',
                borderRadius: 3,
                borderBottom: '4px dashed rgba(20,23,31,0.18)',
                boxShadow: '0 22px 44px rgba(0,0,0,0.42)',
                overflow: 'hidden',
              }}
            >
              {/* Newspaper Masthead Strip */}
              <div
                style={{
                  backgroundColor: headerBg,
                  color: '#FAF6EE',
                  padding: '10px 26px',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  fontFamily: art.fontMono,
                  fontSize: 18,
                  fontWeight: 900,
                  letterSpacing: '0.12em',
                  textTransform: 'uppercase',
                }}
              >
                <span>{clip.outlet}</span>
                {clip.date && <span style={{ opacity: 0.78, fontSize: 15 }}>{clip.date}</span>}
              </div>

              {/* Headline + Subtext */}
              <div style={{ padding: '22px 28px 26px' }}>
                <div
                  style={{
                    fontFamily: art.fontSerif,
                    fontSize: 36,
                    fontWeight: 900,
                    lineHeight: 1.16,
                    color: '#111318',
                  }}
                >
                  {renderHighlightedText(clip.headline, clip.highlightPhrase, hlP, hlCol)}
                </div>
                {clip.subtext && (
                  <div
                    style={{
                      marginTop: 10,
                      fontFamily: art.fontDisplay,
                      fontSize: 22,
                      fontWeight: 500,
                      color: '#4B5563',
                      lineHeight: 1.32,
                    }}
                  >
                    {clip.subtext}
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {/* Optional Arithmetic / Ledger Equation Strip at Bottom */}
        {payload.equationStrip && t >= (payload.equationStrip.atSec ?? 0.6) && (() => {
          const at = payload.equationStrip.atSec ?? 0.6;
          const sp = spring({
            frame: Math.max(0, frame - Math.round(at * fps)),
            fps,
            config: { damping: 14, stiffness: 220, mass: 0.7 },
          });
          return (
            <div
              style={{
                position: 'absolute',
                bottom: 84,
                left: 86,
                right: 86,
                display: 'flex',
                justifyContent: 'center',
                gap: 28,
                zIndex: 14,
                opacity: Math.min(1, sp * 1.6),
                transform: `translateY(${((1 - sp) * 28).toFixed(1)}px)`,
              }}
            >
              {payload.equationStrip.items.map((it, idx) => {
                const col =
                  it.tone === 'red'
                    ? '#EF4444'
                    : it.tone === 'amber'
                      ? '#F59E0B'
                      : it.tone === 'green'
                        ? '#10B981'
                        : '#FAF6EE';
                return (
                  <div
                    key={idx}
                    style={{
                      backgroundColor: 'rgba(12, 16, 24, 0.88)',
                      border: `3px solid ${col}`,
                      borderRadius: 10,
                      padding: '16px 32px',
                      textAlign: 'center',
                      minWidth: 260,
                      boxShadow: '0 14px 30px rgba(0,0,0,0.4)',
                    }}
                  >
                    <div
                      style={{
                        fontFamily: art.fontMono,
                        fontSize: 16,
                        fontWeight: 700,
                        letterSpacing: '0.12em',
                        color: '#CBD5E1',
                        textTransform: 'uppercase',
                      }}
                    >
                      {it.label}
                    </div>
                    <div
                      style={{
                        fontFamily: art.fontDisplay,
                        fontSize: 44,
                        fontWeight: 900,
                        color: col,
                        marginTop: 4,
                      }}
                    >
                      {it.value}
                    </div>
                  </div>
                );
              })}
            </div>
          );
        })()}

        {/* Optional Rubber Verdict Stamp */}
        {payload.stamp && t >= stampAt && (
          <div
            style={{
              position: 'absolute',
              left: '50%',
              top: '50%',
              zIndex: 16,
              padding: '14px 38px',
              border: `7px solid ${payload.stampTone === 'amber' ? '#FBBF24' : '#EF4444'}`,
              borderRadius: 12,
              backgroundColor: 'rgba(12, 16, 24, 0.84)',
              color: payload.stampTone === 'amber' ? '#FDE047' : '#FCA5A5',
              fontFamily: art.fontDisplay,
              fontSize: 64,
              fontWeight: 900,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              whiteSpace: 'nowrap',
              boxShadow: '0 20px 48px rgba(0,0,0,0.6)',
              opacity: Math.min(1, stampSp * 1.6),
              transform: `translate(-50%, -50%) rotate(-7deg) scale(${interpolate(stampSp, [0, 1], [1.8, 1.0]).toFixed(3)})`,
            }}
          >
            {payload.stamp}
          </div>
        )}

        {payload.sourceLabel && (
          <div
            style={{
              position: 'absolute',
              left: 64,
              bottom: 30,
              fontFamily: art.fontMono,
              fontSize: 16,
              fontWeight: 700,
              letterSpacing: '0.1em',
              color: surface === 'kraft-desk' ? '#57534E' : 'rgba(241,245,249,0.78)',
              textTransform: 'uppercase',
              zIndex: 15,
            }}
          >
            {payload.sourceLabel}
          </div>
        )}

        <DualFpsCrumpleOverlay mode="paper" opacity={0.11} stepFps={12} />
        {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
      </AbsoluteFill>
    </KineticImpactFX>
  );
};
