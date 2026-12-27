/**
 * @file AlphaOverlayStage.tsx
 * @description Framework v10.0 True 2-Track Transparent Overlay Primitive.
 *
 * Composites broadcast-grade typography, kinetic counters, real captured evidence cutouts,
 * and live-drawing sparklines DIRECTLY OVER moving video / 2.5D archival footage (Base Spine),
 * eliminating the `[footage] -> [opaque HTML slide] -> [footage]` slide-deck whiplash forever.
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { StampTitle } from './StampTitle';
import { MARKER_CLIP_PATH, TORN_PAPER_CLIP_PATH } from './TactileFX';
import { TransitionOverlay, type ExplosiveTransitionKind } from './TransitionOverlay';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

export interface FloatingStatSpec {
  kind: 'floating-stat';
  kicker?: string;
  targetNumber: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  label: string;
  sourceLabel?: string;
  appearAtSec?: number;
  position?: 'center' | 'bottom-left' | 'right-third';
  accentColor?: string;
}

export interface FloatingCalloutSpec {
  kind: 'floating-callout';
  kicker?: string;
  headline: string;
  subline?: string;
  appearAtSec?: number;
  position?: 'bottom-left' | 'top-left' | 'right-third';
  accentColor?: string;
}

export interface FloatingEvidenceSpec {
  kind: 'floating-evidence';
  imageKey: string;
  caption?: string;
  sourceLabel?: string;
  appearAtSec?: number;
  position?: 'right' | 'left' | 'center';
  tiltDeg?: number;
  highlightBoxes?: Array<{ x: number; y: number; w: number; h: number }>;
  highlightAtSec?: number;
  highlightDurSec?: number;
}

export interface SparklineOverlaySpec {
  kind: 'sparkline-overlay';
  title: string;
  subtitle?: string;
  values: number[];
  endLabel: string;
  sourceLabel?: string;
  appearAtSec?: number;
  accentColor?: string;
  position?: 'bottom-right' | 'bottom-left';
}

export interface StaggeredHookSpec {
  kind: 'staggered-hook';
  line1: string;
  line2: string;
  kicker?: string;
  appearAtSec?: number;
  staggerSec?: number;
  line2Color?: string;
  position?: 'top-third' | 'center' | 'bottom-third';
}

export interface SpeakerCaptionSpec {
  kind: 'speaker-caption';
  text: string;
  role?: 'narrator' | 'quote';
  appearAtSec?: number;
}

export interface EvidencePlaqueSpec {
  kind: 'evidence-plaque';
  imageKey: string;
  plaqueText: string;
  kicker?: string;
  plaqueTone?: 'yellow' | 'crimson' | 'dark';
  appearAtSec?: number;
  highlightBoxes?: Array<{ x: number; y: number; w: number; h: number }>;
  highlightAtSec?: number;
}

export type AlphaOverlayPayload =
  | FloatingStatSpec
  | FloatingCalloutSpec
  | FloatingEvidenceSpec
  | SparklineOverlaySpec
  | StaggeredHookSpec
  | SpeakerCaptionSpec
  | EvidencePlaqueSpec;

interface AlphaOverlayStageProps {
  art: ArtDirectionTokens;
  alphaOverlay?: AlphaOverlayPayload;
  mediaUrls?: Record<string, string>;
  overlay?: StampOverlaySpec;
  transitionFx?: ExplosiveTransitionKind | string;
  durationInFrames: number;
}

export const AlphaOverlayStage: React.FC<AlphaOverlayStageProps> = ({
  art,
  alphaOverlay,
  mediaUrls = {},
  overlay,
  transitionFx,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const renderElement = () => {
    if (!alphaOverlay) return null;

    if (alphaOverlay.kind === 'floating-stat') {
      const start = alphaOverlay.appearAtSec ?? 0.12;
      const enter = interpolate(t, [start, start + 0.18], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const rawCountP =
        t >= start + 0.58
          ? 1
          : interpolate(t, [start, start + 0.58], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.exp),
            });
      const countP = rawCountP >= 0.992 ? 1 : rawCountP;
      const dec = alphaOverlay.decimals ?? 0;
      const numVal = alphaOverlay.targetNumber * countP;
      const curVal =
        dec === 0
          ? Math.round(numVal).toLocaleString('en-US')
          : numVal.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
      const accent = alphaOverlay.accentColor ?? art.accentPrimary;
      const pos = alphaOverlay.position ?? 'bottom-left';

      const posStyle: React.CSSProperties =
        pos === 'center'
          ? { left: '50%', top: '50%', transform: `translate(-50%, -50%) translateY(${(1 - enter) * 26}px)` }
          : pos === 'right-third'
            ? { right: 96, bottom: 140, transform: `translateY(${(1 - enter) * 24}px)` }
            : { left: 96, bottom: 124, transform: `translateY(${(1 - enter) * 24}px)` };

      return (
        <div
          style={{
            position: 'absolute',
            ...posStyle,
            opacity: enter,
            padding: '26px 38px',
            background: 'linear-gradient(105deg, rgba(10,12,18,0.82) 0%, rgba(10,12,18,0.52) 100%)',
            boxShadow: '0 22px 54px rgba(0,0,0,0.48)',
            maxWidth: 780,
          }}
        >
          {alphaOverlay.kicker && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 18,
                fontWeight: 700,
                letterSpacing: '0.16em',
                textTransform: 'uppercase',
                color: accent,
                marginBottom: 6,
              }}
            >
              {alphaOverlay.kicker}
            </div>
          )}
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: pos === 'center' ? 132 : 104,
              fontWeight: 900,
              lineHeight: 0.96,
              letterSpacing: '-0.03em',
              color: '#F8FAFC',
              textShadow: '0 6px 24px rgba(0,0,0,0.65)',
            }}
          >
            {alphaOverlay.prefix ?? ''}
            {curVal}
            {alphaOverlay.suffix ?? ''}
          </div>
          <div
            style={{
              fontFamily: art.fontSerif,
              fontSize: 28,
              fontWeight: 600,
              color: 'rgba(241,245,249,0.92)',
              marginTop: 10,
            }}
          >
            {alphaOverlay.label}
          </div>
          {alphaOverlay.sourceLabel && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 14,
                letterSpacing: '0.08em',
                color: 'rgba(203,213,225,0.72)',
                marginTop: 10,
              }}
            >
              SOURCE: {alphaOverlay.sourceLabel}
            </div>
          )}
        </div>
      );
    }

    if (alphaOverlay.kind === 'floating-callout') {
      const start = alphaOverlay.appearAtSec ?? 0.14;
      const enter = interpolate(t, [start, start + 0.18], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const accent = alphaOverlay.accentColor ?? art.accentPrimary;
      const pos = alphaOverlay.position ?? 'bottom-left';
      const posStyle: React.CSSProperties =
        pos === 'top-left'
          ? { left: 84, top: 76 }
          : pos === 'right-third'
            ? { right: 84, bottom: 112 }
            : { left: 84, bottom: 106 };

      return (
        <div
          style={{
            position: 'absolute',
            ...posStyle,
            opacity: enter,
            transform: `translateY(${((1 - enter) * 20).toFixed(1)}px)`,
            backgroundColor: 'rgba(11,14,20,0.80)',
            padding: '20px 30px',
            boxShadow: '0 18px 44px rgba(0,0,0,0.45)',
            maxWidth: 740,
          }}
        >
          {alphaOverlay.kicker && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 16,
                fontWeight: 700,
                letterSpacing: '0.16em',
                textTransform: 'uppercase',
                color: accent,
                marginBottom: 6,
              }}
            >
              {alphaOverlay.kicker}
            </div>
          )}
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: 44,
              fontWeight: 900,
              lineHeight: 1.06,
              color: '#F8FAFC',
              letterSpacing: '-0.02em',
            }}
          >
            {alphaOverlay.headline}
          </div>
          {alphaOverlay.subline && (
            <div
              style={{
                fontFamily: art.fontSerif,
                fontSize: 23,
                color: 'rgba(226,232,240,0.88)',
                marginTop: 8,
                lineHeight: 1.32,
              }}
            >
              {alphaOverlay.subline}
            </div>
          )}
        </div>
      );
    }

    if (alphaOverlay.kind === 'floating-evidence') {
      const start = alphaOverlay.appearAtSec ?? 0.16;
      const enter = interpolate(t, [start, start + 0.24], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.exp),
      });
      const imgUrl = mediaUrls[alphaOverlay.imageKey] ?? '';
      const pos = alphaOverlay.position ?? 'right';
      const tilt = alphaOverlay.tiltDeg ?? (pos === 'left' ? -1.4 : 1.4);
      const hlStart = alphaOverlay.highlightAtSec ?? start + 0.35;
      const hlDur = Math.max(0.16, alphaOverlay.highlightDurSec ?? 0.42);
      const tStepped = Math.floor(Math.max(0, t - hlStart) * 12) / 12;
      const sweep = Math.max(0, Math.min(1, tStepped / hlDur));

      const frameW = pos === 'center' ? 1160 : 940;
      const driftScale = interpolate(t, [start, Math.max(start + 0.5, durationInFrames / fps)], [1.0, 1.038], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      const posStyle: React.CSSProperties =
        pos === 'center'
          ? { left: '50%', top: '50%', transform: `translate(-50%, -50%) translateY(${(1 - enter) * 44}px) rotate(${tilt}deg) scale(${driftScale.toFixed(4)})` }
          : pos === 'left'
            ? { left: 74, top: '50%', transform: `translateY(-50%) translateX(${-(1 - enter) * 70}px) rotate(${tilt}deg) scale(${driftScale.toFixed(4)})` }
            : { right: 74, top: '50%', transform: `translateY(-50%) translateX(${(1 - enter) * 70}px) rotate(${tilt}deg) scale(${driftScale.toFixed(4)})` };

      return (
        <div
          style={{
            position: 'absolute',
            ...posStyle,
            width: frameW,
            opacity: enter,
            filter: 'drop-shadow(0 30px 60px rgba(0,0,0,0.62))',
          }}
        >
          <div
            style={{
              backgroundColor: '#F5F1E8',
              padding: 16,
              clipPath: TORN_PAPER_CLIP_PATH,
              position: 'relative',
            }}
          >
            <div style={{ position: 'relative', width: '100%', overflow: 'hidden' }}>
              {imgUrl && (
                <Img
                  src={imgUrl}
                  style={{ width: '100%', height: 'auto', display: 'block', borderRadius: 2 }}
                />
              )}
              {t >= hlStart &&
                (alphaOverlay.highlightBoxes ?? []).map((b, i) => (
                  <div
                    key={i}
                    style={{
                      position: 'absolute',
                      left: `${b.x * 100 - 0.3}%`,
                      top: `${b.y * 100 - 0.3}%`,
                      width: `${(b.w * 100 + 0.6) * sweep}%`,
                      height: `${b.h * 100 + 0.6}%`,
                      backgroundColor: 'rgba(255, 212, 42, 0.72)',
                      mixBlendMode: 'darken',
                      clipPath: MARKER_CLIP_PATH,
                      pointerEvents: 'none',
                    }}
                  />
                ))}
            </div>
            {(alphaOverlay.caption || alphaOverlay.sourceLabel) && (
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  paddingTop: 10,
                  paddingLeft: 4,
                  paddingRight: 4,
                  color: '#1E2430',
                }}
              >
                <span style={{ fontFamily: art.fontSerif, fontSize: 19, fontWeight: 700 }}>
                  {alphaOverlay.caption ?? ''}
                </span>
                {alphaOverlay.sourceLabel && (
                  <span style={{ fontFamily: art.fontMono, fontSize: 14, opacity: 0.72 }}>
                    {alphaOverlay.sourceLabel}
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
      );
    }

    if (alphaOverlay.kind === 'sparkline-overlay') {
      const start = alphaOverlay.appearAtSec ?? 0.14;
      const enter = interpolate(t, [start, start + 0.22], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const drawP = interpolate(t, [start + 0.1, start + 0.95], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const vals = alphaOverlay.values.length >= 2 ? alphaOverlay.values : [10, 40, 85];
      const minV = Math.min(...vals);
      const maxV = Math.max(...vals);
      const span = Math.max(1e-5, maxV - minV);
      const W = 480;
      const H = 150;
      const pts = vals.map((v, i) => {
        const x = 16 + (i / (vals.length - 1)) * (W - 32);
        const y = H - 20 - ((v - minV) / span) * (H - 40);
        return [x, y] as const;
      });
      const pathD = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`).join(' ');
      const approxLen = 1100;
      const accent = alphaOverlay.accentColor ?? art.accentAlert;
      const lastPt = pts[pts.length - 1];
      const posStyle: React.CSSProperties =
        alphaOverlay.position === 'bottom-left' ? { left: 84, bottom: 94 } : { right: 84, bottom: 94 };

      return (
        <div
          style={{
            position: 'absolute',
            ...posStyle,
            width: W + 52,
            padding: '22px 26px',
            backgroundColor: 'rgba(11,14,20,0.84)',
            boxShadow: '0 22px 54px rgba(0,0,0,0.52)',
            opacity: enter,
            transform: `translateY(${((1 - enter) * 24).toFixed(1)}px)`,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 8 }}>
            <span style={{ fontFamily: art.fontDisplay, fontSize: 26, fontWeight: 800, color: '#F8FAFC' }}>
              {alphaOverlay.title}
            </span>
            <span style={{ fontFamily: art.fontMono, fontSize: 28, fontWeight: 800, color: accent }}>
              {alphaOverlay.endLabel}
            </span>
          </div>
          {alphaOverlay.subtitle && (
            <div style={{ fontFamily: art.fontMono, fontSize: 14, color: 'rgba(203,213,225,0.75)', marginBottom: 8 }}>
              {alphaOverlay.subtitle}
            </div>
          )}
          <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`}>
            <line x1={16} y1={H - 20} x2={W - 16} y2={H - 20} stroke="rgba(148,163,184,0.3)" strokeWidth={1.5} />
            <path
              d={pathD}
              fill="none"
              stroke={accent}
              strokeWidth={4.5}
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeDasharray={approxLen}
              strokeDashoffset={(1 - drawP) * approxLen}
            />
            {drawP > 0.92 && (
              <circle cx={lastPt[0]} cy={lastPt[1]} r={7} fill={accent} stroke="#F8FAFC" strokeWidth={2.5} />
            )}
          </svg>
          {alphaOverlay.sourceLabel && (
            <div style={{ fontFamily: art.fontMono, fontSize: 13, color: 'rgba(148,163,184,0.8)', marginTop: 4 }}>
              {alphaOverlay.sourceLabel}
            </div>
          )}
        </div>
      );
    }

    if (alphaOverlay.kind === 'staggered-hook') {
      const start = alphaOverlay.appearAtSec ?? 0.08;
      const stag = alphaOverlay.staggerSec ?? 0.17; // 4 frames @ 24fps (Bee Sự Thật / MagnatesMedia)
      const p1 = interpolate(t, [start, start + 0.16], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const p2 = interpolate(t, [start + stag, start + stag + 0.16], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const topPct = alphaOverlay.position === 'top-third' ? '22%' : alphaOverlay.position === 'bottom-third' ? '76%' : '48%';
      const accent = alphaOverlay.line2Color ?? '#FACC15';
      return (
        <div
          style={{
            position: 'absolute',
            left: 96,
            right: 96,
            top: topPct,
            transform: 'translateY(-50%)',
            textAlign: 'center',
            pointerEvents: 'none',
          }}
        >
          {alphaOverlay.kicker && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 18,
                fontWeight: 700,
                letterSpacing: '0.22em',
                color: accent,
                textTransform: 'uppercase',
                marginBottom: 10,
                opacity: p1,
                textShadow: '0 4px 16px rgba(0,0,0,0.9)',
              }}
            >
              {alphaOverlay.kicker}
            </div>
          )}
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: 76,
              fontWeight: 900,
              letterSpacing: '-0.02em',
              lineHeight: 1.04,
              color: '#F8FAFC',
              textTransform: 'uppercase',
              textShadow: '0 8px 30px rgba(0,0,0,0.92)',
              opacity: p1,
              transform: `translate3d(0, ${((1 - p1) * 18).toFixed(1)}px, 0) scale(${(0.94 + p1 * 0.06).toFixed(4)})`,
            }}
          >
            {alphaOverlay.line1}
          </div>
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: 82,
              fontWeight: 900,
              letterSpacing: '-0.02em',
              lineHeight: 1.06,
              color: accent,
              textTransform: 'uppercase',
              textShadow: '0 10px 34px rgba(0,0,0,0.95)',
              marginTop: 6,
              opacity: p2,
              transform: `translate3d(0, ${((1 - p2) * 20).toFixed(1)}px, 0) scale(${(1.12 - p2 * 0.12).toFixed(4)})`,
            }}
          >
            {alphaOverlay.line2}
          </div>
        </div>
      );
    }

    if (alphaOverlay.kind === 'speaker-caption') {
      // James Jani anti-nausea 1-line static condensed caption (White = Narrator, Amber = Quote)
      const start = alphaOverlay.appearAtSec ?? 0.04;
      const op = interpolate(t, [start, start + 0.10], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      const color = alphaOverlay.role === 'quote' ? '#F5A623' : '#FFFFFF';
      return (
        <div
          style={{
            position: 'absolute',
            left: 110,
            right: 110,
            bottom: 58,
            textAlign: 'center',
            opacity: op,
            pointerEvents: 'none',
          }}
        >
          <span
            style={{
              display: 'inline-block',
              backgroundColor: 'rgba(8, 10, 15, 0.78)',
              padding: '10px 24px',
              borderRadius: 6,
              fontFamily: art.fontDisplay,
              fontSize: 38,
              fontWeight: 800,
              letterSpacing: '0.03em',
              textTransform: 'uppercase',
              color,
              textShadow: '0 3px 14px rgba(0,0,0,0.9)',
            }}
          >
            {alphaOverlay.text}
          </span>
        </div>
      );
    }

    if (alphaOverlay.kind === 'evidence-plaque') {
      // Crisp white-bordered real document + 5-8 word `#FACC15` left-to-right wipe summary plaque!
      const start = alphaOverlay.appearAtSec ?? 0.08;
      const enter = interpolate(t, [start, start + 0.24], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const wipeP = interpolate(t, [start + 0.22, start + 0.78], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const hlStart = alphaOverlay.highlightAtSec ?? start + 0.42;
      const hlSweep = interpolate(t, [hlStart, hlStart + 0.42], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      const drift = 1.0 + Math.min(0.032, Math.max(0, t - start) * 0.007);
      const imgUrl = mediaUrls[alphaOverlay.imageKey] ?? '';
      const tone = alphaOverlay.plaqueTone ?? 'yellow';
      const bg = tone === 'yellow' ? '#FACC15' : tone === 'crimson' ? '#B91C1C' : '#111520';
      const fg = tone === 'yellow' ? '#0F1116' : '#F8FAFC';

      return (
        <div
          style={{
            position: 'absolute',
            left: '50%',
            top: '50%',
            width: 1060,
            opacity: enter,
            transform: `translate(-50%, -50%) translate3d(0, ${((1 - enter) * 180).toFixed(1)}px, 0) scale(${drift.toFixed(4)})`,
            backgroundColor: '#FFFFFF',
            borderRadius: 14,
            padding: 10,
            boxShadow: '0 32px 72px rgba(0,0,0,0.68)',
          }}
        >
          <div style={{ position: 'relative', width: '100%', height: 500, overflow: 'hidden', borderRadius: 8 }}>
            {imgUrl && <Img src={imgUrl} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />}
            {t >= hlStart &&
              (alphaOverlay.highlightBoxes ?? []).map((b, i) => (
                <div
                  key={i}
                  style={{
                    position: 'absolute',
                    left: `${b.x * 100 - 0.3}%`,
                    top: `${b.y * 100 - 0.3}%`,
                    width: `${(b.w * 100 + 0.6) * hlSweep}%`,
                    height: `${b.h * 100 + 0.6}%`,
                    backgroundColor: 'rgba(250, 204, 21, 0.74)',
                    mixBlendMode: 'darken',
                    clipPath: MARKER_CLIP_PATH,
                  }}
                />
              ))}
          </div>
          <div style={{ padding: '14px 18px 12px 18px', backgroundColor: '#FFFFFF' }}>
            {alphaOverlay.kicker && (
              <div style={{ fontFamily: art.fontMono, fontSize: 15, fontWeight: 700, letterSpacing: '0.14em', color: '#475569', textTransform: 'uppercase', marginBottom: 6 }}>
                {alphaOverlay.kicker}
              </div>
            )}
            <div style={{ display: 'inline-block', overflow: 'hidden', maxWidth: '100%' }}>
              <div
                style={{
                  backgroundColor: bg,
                  color: fg,
                  padding: '7px 14px',
                  fontFamily: art.fontDisplay,
                  fontSize: 30,
                  fontWeight: 900,
                  textTransform: 'uppercase',
                  lineHeight: 1.15,
                  clipPath: `inset(0 ${((1 - wipeP) * 100).toFixed(1)}% 0 0)`,
                }}
              >
                {alphaOverlay.plaqueText}
              </div>
            </div>
          </div>
        </div>
      );
    }

    return null;
  };

  return (
    <AbsoluteFill style={{ backgroundColor: 'transparent', overflow: 'hidden' }}>
      {renderElement()}
      {overlay && (
        <StampTitle
          art={art}
          spec={{ ...overlay, blurBackground: false }}
          durationInFrames={durationInFrames}
        />
      )}
      <TransitionOverlay kind={transitionFx} />
    </AbsoluteFill>
  );
};
