/**
 * @file PhotoBurstStage.tsx
 * @description Framework v9.0 High-Energy Archival Photo-Collage Burst & Kinetic Evidence Montage.
 *
 * Directly solves "low-energy / slow documentary" WITHOUT cheap bouncy TikTok captions!
 * Modeled on MagnatesMedia (52 CPM), Johnny Harris (32 CPM), Dodford & Mustard:
 *   - Rapidly cycles through real archival / documentary photos (`items[]`, 0.35s–1.8s each!)
 *   - Per-beat tactile color-wash (`red`, `amber`, `cyan`, `emerald`, `bw-archive`, `warm-doc`)
 *   - 4-frame Focus-Rack entrance (`blur(8px -> 0px)`) + directional micro-whip push
 *   - Optional 16mm rounded film-gate mask (`filmGate: true`) + 12fps Dual-FPS film grain
 *   - Editorial integrated typography (low-opacity headline over moving photo OR full-bleed
 *     bold punch-word with damped impact micro-shake — NEVER bouncing karaoke captions!).
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay, FilmGateFrame, useImpactMicroShake } from './TactileFX';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

export interface PhotoBurstItem {
  atSec: number;
  mediaKey: string;
  colorWash?: 'warm-doc' | 'bw-archive' | 'red-alert' | 'amber-gold' | 'cyan-deep' | 'emerald-matrix';
  headline?: string;
  headlineStyle?: 'punch-center' | 'editorial-scrim' | 'corner-tag';
  zoomDir?: 'in' | 'out' | 'pan-left' | 'pan-right';
  impactShake?: boolean;
}

interface PhotoBurstStageProps {
  art: ArtDirectionTokens;
  items: PhotoBurstItem[];
  mediaUrls: Record<string, string>;
  filmGate?: boolean;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

const WASH_OVERLAYS: Record<string, { filter: string; tint: string; blend: React.CSSProperties['mixBlendMode'] }> = {
  'warm-doc': { filter: 'contrast(1.12) saturate(0.95)', tint: 'rgba(235, 195, 130, 0.16)', blend: 'multiply' },
  'bw-archive': { filter: 'grayscale(1) contrast(1.24) brightness(0.94)', tint: 'rgba(30, 26, 20, 0.14)', blend: 'multiply' },
  'red-alert': { filter: 'grayscale(0.75) contrast(1.25) brightness(0.86)', tint: 'rgba(217, 56, 41, 0.42)', blend: 'multiply' },
  'amber-gold': { filter: 'grayscale(0.45) contrast(1.18) brightness(0.92)', tint: 'rgba(229, 154, 26, 0.32)', blend: 'multiply' },
  'cyan-deep': { filter: 'grayscale(0.55) contrast(1.20) brightness(0.88)', tint: 'rgba(14, 116, 144, 0.40)', blend: 'multiply' },
  'emerald-matrix': { filter: 'grayscale(0.75) contrast(1.28) brightness(0.86)', tint: 'rgba(16, 163, 74, 0.42)', blend: 'multiply' },
};

export const PhotoBurstStage: React.FC<PhotoBurstStageProps> = ({
  art,
  items,
  mediaUrls,
  filmGate = false,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  if (!items || items.length === 0) {
    return <AbsoluteFill style={{ backgroundColor: art.darkSurface }} />;
  }

  let activeIdx = 0;
  for (let i = 0; i < items.length; i++) {
    if (t >= items[i].atSec) activeIdx = i;
  }

  const cur = items[activeIdx];
  const nextStart = activeIdx + 1 < items.length ? items[activeIdx + 1].atSec : durationInFrames / fps;
  const itemDur = Math.max(0.2, nextStart - cur.atSec);
  const dt = Math.max(0, t - cur.atSec);
  const lp = Math.min(1, dt / itemDur);

  const impactTimes = items.filter((it) => it.impactShake !== false).map((it) => it.atSec);
  const shake = useImpactMicroShake(impactTimes, 9.5);

  // Fast 4-frame focus-rack snap-in + continuous unidirectional velocity (never hits 0px/frame!)
  const focusBlur = interpolate(dt, [0, 0.14], [7.5, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const snapBoost = interpolate(dt, [0, 0.16], [1.09, 1.0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.exp),
  });

  let scale = 1.03;
  let tx = 0;
  if (cur.zoomDir === 'out') {
    scale = interpolate(lp, [0, 1], [1.11, 1.03]);
  } else if (cur.zoomDir === 'pan-left') {
    scale = 1.1;
    tx = interpolate(lp, [0, 1], [32, -32]);
  } else if (cur.zoomDir === 'pan-right') {
    scale = 1.1;
    tx = interpolate(lp, [0, 1], [-32, 32]);
  } else {
    scale = interpolate(lp, [0, 1], [1.03, 1.11]) * snapBoost;
  }

  const wash = WASH_OVERLAYS[cur.colorWash ?? 'warm-doc'] ?? WASH_OVERLAYS['warm-doc'];
  const url = mediaUrls[cur.mediaKey] ?? '';

  return (
    <AbsoluteFill style={{ backgroundColor: '#0A0B0E', overflow: 'hidden' }}>
      {/* 102% overscan container with impact-only micro-shake */}
      <AbsoluteFill
        style={{
          transform: `translate3d(${(tx + shake.x).toFixed(1)}px, ${shake.y.toFixed(1)}px, 0) scale(${(scale * 1.02).toFixed(4)}) rotate(${shake.rot.toFixed(2)}deg)`,
        }}
      >
        {url && (
          <Img
            src={url}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              filter: `${wash.filter} blur(${focusBlur.toFixed(1)}px)`,
            }}
          />
        )}
        <AbsoluteFill style={{ backgroundColor: wash.tint, mixBlendMode: wash.blend, pointerEvents: 'none' }} />
      </AbsoluteFill>

      {/* Subtle cinema lens vignette */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background: 'radial-gradient(ellipse 82% 76% at 50% 50%, transparent 48%, rgba(6,8,12,0.68) 100%)',
        }}
      />

      {/* Integrated Editorial Headline (Dodford / MagnatesMedia style — NO karaoke captions!) */}
      {cur.headline && (
        <AbsoluteFill style={{ pointerEvents: 'none', justifyContent: 'center', alignItems: 'center' }}>
          {cur.headlineStyle === 'corner-tag' ? (
            <div
              style={{
                position: 'absolute',
                left: 84,
                bottom: 78,
                backgroundColor: 'rgba(14,16,21,0.88)',
                borderLeft: `5px solid ${art.accentPrimary}`,
                padding: '14px 28px',
                fontFamily: art.fontMono,
                fontSize: 28,
                fontWeight: 800,
                letterSpacing: '0.14em',
                color: '#F5F2EB',
                textTransform: 'uppercase',
                boxShadow: '0 14px 36px rgba(0,0,0,0.55)',
              }}
            >
              {cur.headline}
            </div>
          ) : cur.headlineStyle === 'editorial-scrim' ? (
            /* Dodford / WSJ signature: translucent editorial serif headline right over moving footage */
            <div
              style={{
                padding: '28px 64px',
                backgroundColor: 'rgba(10,12,16,0.48)',
                borderTop: `2px solid ${art.accentPrimary}`,
                borderBottom: `2px solid ${art.accentPrimary}`,
                maxWidth: 1480,
                textAlign: 'center',
              }}
            >
              <div
                style={{
                  fontFamily: art.fontSerif,
                  fontSize: 64,
                  fontWeight: 700,
                  color: '#F5F2EB',
                  lineHeight: 1.12,
                  textShadow: '0 6px 26px rgba(0,0,0,0.75)',
                }}
              >
                {cur.headline}
              </div>
            </div>
          ) : (
            /* MagnatesMedia full-bleed bold center punch word (0.11s physical stamp -> 100% static!) */
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 132,
                fontWeight: 900,
                letterSpacing: '-0.03em',
                color: '#F5F2EB',
                textTransform: 'uppercase',
                textShadow: '0 14px 44px rgba(0,0,0,0.82)',
                transform: `scale(${interpolate(dt, [0, 0.11, 0.17], [1.38, 0.97, 1.0], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                  easing: Easing.out(Easing.cubic),
                }).toFixed(4)})`,
              }}
            >
              {cur.headline}
            </div>
          )}
        </AbsoluteFill>
      )}

      {/* Dual-FPS 12fps analog grain & dust */}
      <DualFpsCrumpleOverlay mode="film" opacity={0.14} stepFps={12} />
      <FilmGateFrame enabled={filmGate} />
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
