/**
 * @file TornPaperCollageStage.tsx
 * @description Framework v26.0 Million-View Paper-Collage Diorama Stage
 * (inspired by Collage Motion 2.1M, TED-Ed Dystopia 6.7M, and Vox Paper Collage).
 *
 * Key craft laws learned from million-view teardowns:
 *   - Clean cinematic frame: ZERO permanent top banners, ZERO floating Twemoji stickers.
 *   - Layered 2.5D paper-cutout assembly: elements slide/rise cleanly from edges or behind a
 *     jagged torn-paper horizon ridge (`enterFrom: 'rise-mask'`).
 *   - Tactile paper-rip wipe entrance (`paperRipIn`) + smooth camera push/pan.
 *   - Diegetic kinetic emphasis words (`emphasisText`) pop for 1.4-2.5s on key beats then vanish.
 *   - Lightweight DOM transforms (zero expensive CSS drop-shadow/mix-blend-mode) -> 2-3x faster render!
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { KineticImpactFX } from './KineticImpactFX';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import type { ArtDirectionTokens, ImpactFxSpec, StampOverlaySpec } from './types';

export interface CollageLayerSpec {
  id: string;
  mediaKey: string;
  xPct: number;
  bottomPx?: number;
  topPx?: number;
  heightPx?: number;
  widthPx?: number;
  zIndex?: number;
  enterAtSec?: number;
  enterFrom?: 'left' | 'right' | 'bottom' | 'top' | 'rise-mask' | 'scale' | 'none';
  flipX?: boolean;
  rotDeg?: number;
  opacity?: number;
  /** Subtle stop-motion life (NEVER jarring AI pose flickering!) */
  motion?: 'gentle-drift' | 'talk-bob' | 'sway' | 'tremble' | 'march' | 'rise' | 'none';
  /** Optional torn-paper backing card behind archival/editorial cutouts */
  tornCard?: boolean;
  /** Render crisp floor shadow ellipse under grounded subjects */
  groundShadow?: boolean;
}

export interface CollageEmphasisText {
  text: string;
  accentWords?: string[];
  atSec?: number;
  durationSec?: number;
  yPct?: number;
  align?: 'center' | 'left' | 'right';
}

export interface CollageHorizonMask {
  heightPx?: number;
  color?: string;
  zIndex?: number;
}

export interface TornPaperCollagePayload {
  surface?: 'dark-velvet' | 'warm-paper' | 'painted-scene';
  backdropImageKey?: string;
  backdropDim?: number;
  cameraMove?: 'slow-zoom-in' | 'slow-zoom-out' | 'pan-right' | 'pan-left' | 'crisis-tilt' | 'static';
  cameraEndZoom?: number;
  weather?: 'none' | 'rain-storm' | 'snow-drift';
  lightningAtSec?: number[];
  /** Ragged kraft-paper wipe reveal on shot entry (exact Collage Motion 0:15 feel!) */
  paperRipIn?: boolean;
  /** Jagged torn-paper ridge so suns/buildings/characters rise from BEHIND the horizon */
  horizonMask?: CollageHorizonMask;
  /** Short-lived kinetic emphasis phrase (1.4-2.6s) — never a 16s frozen header! */
  emphasisText?: CollageEmphasisText;
  /** Optional brief headline (auto-fades after headlineDurationSec, default 2.8s) */
  headline?: string;
  headlineDurationSec?: number;
  sourceLabel?: string;
  layers: CollageLayerSpec[];
  impactFx?: ImpactFxSpec;
}

interface TornPaperCollageStageProps {
  art: ArtDirectionTokens;
  payload: TornPaperCollagePayload;
  mediaUrls: Record<string, string>;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

const TORN_RIDGE_PATH =
  'M0,58 L42,40 L88,52 L134,28 L188,46 L240,22 L298,42 L352,18 L414,38 L472,24 L535,44 L594,16 L658,36 L718,22 L780,45 L844,20 L908,40 L972,18 L1035,38 L1098,25 L1162,46 L1224,20 L1288,42 L1352,24 L1418,44 L1480,18 L1545,38 L1610,22 L1675,44 L1740,20 L1805,38 L1868,26 L1920,46 L1920,360 L0,360 Z';

export const TornPaperCollageStage: React.FC<TornPaperCollageStageProps> = ({
  art,
  payload,
  mediaUrls,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const durSec = Math.max(0.5, durationInFrames / fps);
  // Tactile 12fps stop-motion clock for subtle hand-crafted collage motion
  const t12 = Math.floor(t * 12) / 12;

  const surface = payload.surface ?? (payload.backdropImageKey ? 'painted-scene' : 'dark-velvet');
  const isLight = surface === 'warm-paper';
  const bgUrl = payload.backdropImageKey ? mediaUrls[payload.backdropImageKey] : undefined;
  const bgColor = isLight ? '#ECE5D6' : '#0E1117';

  // Smooth cinematic camera rig (subtle & authoritative — never dizzy)
  const prog = Math.min(1, t / durSec);
  const camMove = payload.cameraMove ?? 'slow-zoom-in';
  const endZoom = payload.cameraEndZoom ?? (camMove === 'slow-zoom-out' ? 1.0 : 1.09);
  const camScale =
    camMove === 'slow-zoom-out'
      ? interpolate(prog, [0, 1], [1.1, endZoom])
      : camMove === 'static'
        ? 1.0
        : interpolate(prog, [0, 1], [1.0, endZoom]);
  const camTx =
    camMove === 'pan-right'
      ? interpolate(prog, [0, 1], [28, -28])
      : camMove === 'pan-left'
        ? interpolate(prog, [0, 1], [-28, 28])
        : 0;
  const camTilt = camMove === 'crisis-tilt' ? interpolate(prog, [0, 1], [-0.4, -2.0]) : 0;

  let lightningFlash = 0;
  for (const lt of payload.lightningAtSec ?? []) {
    const dt = t - lt;
    if (dt >= 0 && dt <= 0.24) {
      lightningFlash = Math.max(lightningFlash, dt < 0.08 ? 1.0 : Math.max(0, 1 - (dt - 0.08) / 0.16));
    }
  }

  const ripP = payload.paperRipIn
    ? interpolate(t, [0, 0.36], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      })
    : 1;

  const emph = payload.emphasisText;
  const emphAt = emph?.atSec ?? 0.25;
  const emphDur = emph?.durationSec ?? 2.3;

  return (
    <KineticImpactFX art={art} spec={payload.impactFx}>
      <AbsoluteFill style={{ backgroundColor: bgColor, overflow: 'hidden' }}>
        {/* Layer 1: Scenic / Paper Canvas with Camera Rig */}
        <AbsoluteFill
          style={{
            transform: `translate3d(${camTx.toFixed(1)}px, 0, 0) scale(${camScale.toFixed(4)}) rotate(${camTilt.toFixed(2)}deg)`,
            transformOrigin: '50% 52%',
          }}
        >
          {bgUrl ? (
            <Img
              src={bgUrl}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                filter:
                  payload.weather === 'rain-storm'
                    ? 'brightness(0.76) saturate(0.72) hue-rotate(-10deg)'
                    : undefined,
              }}
            />
          ) : (
            <div
              style={{
                width: '100%',
                height: '100%',
                background: isLight
                  ? 'radial-gradient(circle at 50% 42%, #F6F0E2 0%, #E3D9C5 100%)'
                  : 'radial-gradient(circle at 50% 38%, #1A202C 0%, #0B0E14 100%)',
              }}
            />
          )}

          {/* Subtle vignette / dim veil so cutouts pop cleanly */}
          {(payload.backdropDim ?? 0) > 0 && (
            <div
              style={{
                position: 'absolute',
                inset: 0,
                backgroundColor: `rgba(10, 14, 22, ${(payload.backdropDim ?? 0).toFixed(2)})`,
              }}
            />
          )}

          {/* Atmospheric Weather (Rain / Snow) */}
          {payload.weather === 'rain-storm' && (
            <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: 'absolute', inset: 0, opacity: 0.45, zIndex: 12 }}>
              {Array.from({ length: 28 }).map((_, i) => {
                const rx = ((i * 97 + Math.floor(t12 * 180) * 19) % 2040) - 60;
                const ry = ((i * 143 + t12 * 1020) % 1160) - 60;
                return (
                  <line key={i} x1={rx} y1={ry} x2={rx - 16} y2={ry + 52} stroke="#DBEAFE" strokeWidth="2.4" strokeLinecap="round" />
                );
              })}
            </svg>
          )}

          {lightningFlash > 0.02 && (
            <div
              style={{
                position: 'absolute',
                inset: 0,
                backgroundColor: `rgba(224, 242, 254, ${(lightningFlash * 0.36).toFixed(2)})`,
                zIndex: 13,
              }}
            />
          )}

          {/* Layer 2: Choreographed Cutout Layers */}
          {(payload.layers ?? []).map((layer) => {
            const enterAt = layer.enterAtSec ?? 0;
            if (t < enterAt - 0.02) return null;
            const url = mediaUrls[layer.mediaKey];
            if (!url) return null;

            const localF = Math.max(0, frame - Math.round(enterAt * fps));
            const sp = spring({ frame: localF, fps, config: { damping: 15, stiffness: 185, mass: 0.8 } });
            const from = layer.enterFrom ?? 'bottom';
            const dx = from === 'left' ? (1 - sp) * -320 : from === 'right' ? (1 - sp) * 320 : 0;
            const dy =
              from === 'bottom' || from === 'rise-mask'
                ? (1 - sp) * 260
                : from === 'top'
                  ? (1 - sp) * -260
                  : 0;
            const sc = from === 'scale' ? 0.65 + sp * 0.35 : 0.94 + sp * 0.06;

            const m = layer.motion ?? 'gentle-drift';
            let mTx = 0;
            let mTy = 0;
            let mRot = 0;
            let mSx = 1;
            let mSy = 1;
            if (m === 'talk-bob') {
              const b = Math.abs(Math.sin(t12 * 8.5));
              mTy = -b * 10;
              mRot = Math.sin(t12 * 8.5) * 2.8;
              mSy = 1 + b * 0.025;
            } else if (m === 'march') {
              const b = Math.abs(Math.sin(t12 * 11));
              mTy = -b * 22;
              mRot = Math.sin(t12 * 11) * 5.2;
              mTx = Math.sin(t12 * 2.5) * 14;
            } else if (m === 'sway') {
              mRot = Math.sin(t12 * 3.0) * 3.4;
              mTy = Math.sin(t12 * 3.0) * 5;
            } else if (m === 'tremble') {
              mTx = Math.sin(t12 * 42) * 7;
              mRot = Math.sin(t12 * 34) * 3.6;
            } else if (m === 'rise') {
              mTy = -(t - enterAt) * 14;
            } else if (m === 'gentle-drift') {
              mTy = Math.sin(t12 * 2.4) * 4.5;
              mRot = Math.sin(t12 * 1.7) * 1.2;
            }

            const posStyle: React.CSSProperties =
              layer.topPx !== undefined
                ? { top: layer.topPx }
                : { bottom: layer.bottomPx ?? 72 };
            const totalRot = (layer.rotDeg ?? 0) + mRot;
            const op = Math.min(1, sp * 1.6) * (layer.opacity ?? 1);

            return (
              <div
                key={layer.id}
                style={{
                  position: 'absolute',
                  left: `${layer.xPct}%`,
                  ...posStyle,
                  height: layer.heightPx,
                  width: layer.widthPx,
                  zIndex: layer.zIndex ?? 6,
                  opacity: op,
                  transformOrigin: '50% 88%',
                  transform: `translate3d(calc(-50% + ${(dx + mTx).toFixed(1)}px), ${(dy + mTy).toFixed(1)}px, 0) rotate(${totalRot.toFixed(2)}deg) scale(${(sc * mSx * (layer.flipX ? -1 : 1)).toFixed(3)}, ${(sc * mSy).toFixed(3)})`,
                  display: 'flex',
                  alignItems: 'flex-end',
                  justifyContent: 'center',
                }}
              >
                {layer.groundShadow && (
                  <div
                    style={{
                      position: 'absolute',
                      bottom: -8,
                      left: '50%',
                      width: '72%',
                      height: 24,
                      borderRadius: '50%',
                      background: 'radial-gradient(ellipse at center, rgba(10,12,16,0.44) 0%, rgba(10,12,16,0) 75%)',
                      transform: 'translateX(-50%)',
                    }}
                  />
                )}
                {layer.tornCard ? (
                  <div
                    style={{
                      padding: 12,
                      backgroundColor: '#FAF6EE',
                      borderRadius: 4,
                      boxShadow: '0 18px 42px rgba(0,0,0,0.45)',
                    }}
                  >
                    <Img
                      src={url}
                      style={{
                        height: layer.heightPx ? layer.heightPx - 24 : 380,
                        width: 'auto',
                        objectFit: 'contain',
                        display: 'block',
                      }}
                    />
                  </div>
                ) : (
                  <Img
                    src={url}
                    style={{
                      height: layer.heightPx ? '100%' : 520,
                      width: layer.widthPx ? '100%' : 'auto',
                      maxWidth: 1200,
                      objectFit: 'contain',
                    }}
                  />
                )}
              </div>
            );
          })}

          {/* Optional Torn-Paper Horizon Mask (lets suns/buildings/characters rise from BEHIND the torn ridge!) */}
          {payload.horizonMask && (
            <svg
              width={1920}
              height={payload.horizonMask.heightPx ?? 240}
              viewBox="0 0 1920 360"
              preserveAspectRatio="none"
              style={{
                position: 'absolute',
                left: 0,
                bottom: 0,
                zIndex: payload.horizonMask.zIndex ?? 9,
                pointerEvents: 'none',
              }}
            >
              <path d={TORN_RIDGE_PATH} fill="#FAF6EE" transform="translate(0,-6)" opacity="0.88" />
              <path d={TORN_RIDGE_PATH} fill={payload.horizonMask.color ?? '#1E2723'} />
            </svg>
          )}
        </AbsoluteFill>

        {/* Diegetic Kinetic Emphasis Text (appears ONLY on punchline 1.4-2.6s, then vanishes!) */}
        {emph && t >= emphAt && t <= emphAt + emphDur && (() => {
          const lf = Math.max(0, frame - Math.round(emphAt * fps));
          const sp = spring({ frame: lf, fps, config: { damping: 14, stiffness: 260, mass: 0.6 } });
          const fadeOut = interpolate(t, [emphAt + emphDur - 0.25, emphAt + emphDur], [1, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          });
          const accents = new Set((emph.accentWords ?? []).map((w) => w.toUpperCase()));
          const words = emph.text.split(/\s+/).filter(Boolean);
          return (
            <div
              style={{
                position: 'absolute',
                top: `${emph.yPct ?? 14}%`,
                left: 100,
                right: 100,
                textAlign: emph.align ?? 'center',
                zIndex: 16,
                opacity: Math.min(1, sp * 1.5) * fadeOut,
                transform: `translateY(${((1 - sp) * 18).toFixed(1)}px) scale(${(0.92 + sp * 0.08).toFixed(3)})`,
                pointerEvents: 'none',
              }}
            >
              <div
                style={{
                  display: 'inline-block',
                  padding: '10px 26px',
                  backgroundColor: 'rgba(12, 15, 22, 0.72)',
                  borderRadius: 8,
                  fontFamily: art.fontDisplay,
                  fontSize: 64,
                  fontWeight: 900,
                  letterSpacing: '-0.025em',
                  lineHeight: 1.06,
                  color: '#FAF6EE',
                }}
              >
                {words.map((w, i) => {
                  const clean = w.replace(/[^A-Z0-9$%.-]/gi, '').toUpperCase();
                  const hit = accents.has(clean) || accents.has(w.toUpperCase());
                  return (
                    <span
                      key={i}
                      style={{
                        color: hit ? '#FDE047' : '#FAF6EE',
                        marginRight: i < words.length - 1 ? 14 : 0,
                      }}
                    >
                      {w}
                    </span>
                  );
                })}
              </div>
            </div>
          );
        })()}

        {/* Optional Auto-Fading Short Headline (never permanently stuck for 16s!) */}
        {!emph && payload.headline && t <= (payload.headlineDurationSec ?? 2.8) && (() => {
          const hd = payload.headlineDurationSec ?? 2.8;
          const fadeOut = interpolate(t, [hd - 0.3, hd], [1, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          });
          return (
            <div
              style={{
                position: 'absolute',
                top: 44,
                left: 100,
                right: 100,
                textAlign: 'center',
                zIndex: 16,
                opacity: fadeOut,
                pointerEvents: 'none',
              }}
            >
              <span
                style={{
                  display: 'inline-block',
                  padding: '8px 24px',
                  backgroundColor: 'rgba(12,15,22,0.74)',
                  color: '#FAF6EE',
                  fontFamily: art.fontDisplay,
                  fontSize: 52,
                  fontWeight: 900,
                  letterSpacing: '-0.02em',
                  borderRadius: 6,
                }}
              >
                {payload.headline}
              </span>
            </div>
          );
        })()}

        {/* Paper-Rip Wipe Curtain (first 0.36s tactile collage entry!) */}
        {payload.paperRipIn && ripP < 0.99 && (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              zIndex: 18,
              transform: `translateX(${(ripP * 2040).toFixed(1)}px)`,
              pointerEvents: 'none',
            }}
          >
            <div style={{ position: 'absolute', inset: 0, backgroundColor: '#DDD3BE' }} />
            <svg
              width={90}
              height={1080}
              viewBox="0 0 90 1080"
              style={{ position: 'absolute', left: -72, top: 0 }}
            >
              <path
                d="M90,0 L42,65 L68,140 L22,235 L60,330 L18,430 L56,520 L26,625 L66,730 L20,835 L58,940 L30,1080 L90,1080 Z"
                fill="#FAF6EE"
              />
            </svg>
          </div>
        )}

        {payload.sourceLabel && (
          <div
            style={{
              position: 'absolute',
              left: 56,
              bottom: 32,
              fontFamily: art.fontMono,
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '0.09em',
              color: isLight ? '#57534E' : 'rgba(226,232,240,0.82)',
              textTransform: 'uppercase',
              zIndex: 15,
            }}
          >
            {payload.sourceLabel}
          </div>
        )}

        <DualFpsCrumpleOverlay mode="paper" opacity={0.1} stepFps={12} />
        {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
      </AbsoluteFill>
    </KineticImpactFX>
  );
};
