/**
 * @file TransitionOverlay.tsx
 * @description Framework v11.0 CapCut Pro / AE Explosive Transition FX (4-12 frames @ 24/30fps).
 *
 * Empirically derived from Dodford (3.8M), Kallaway (3.2M), MagnatesMedia (6.1M),
 * LEMMiNO (30.4M) & Bee Sự Thật:
 *   - `rgb-glitch-tear` (5 frames): Slit-scan horizontal RGB split (±14px cyan/crimson) -> razor-sharp snap.
 *   - `film-burn-flash` (6 frames): 16mm warm amber/white light-burn screen flash peaking at frame 2-3.
 *   - `solid-matte-wipe` (10 frames): LEMMiNO diagonal/horizontal sharp matte wipe with hairline edge.
 *   - `breath-cutout-slam` (6 frames): 2-frame dark visual breath -> explosive snap open.
 *   - `card-whip-slide` (6 frames): High-velocity lateral whip-blur streak on frames 1-4.
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';

export type ExplosiveTransitionKind =
  | 'none'
  | 'cut'
  | 'rgb-glitch-tear'
  | 'film-burn-flash'
  | 'solid-matte-wipe'
  | 'card-whip-slide'
  | 'breath-cutout-slam'
  | 'torn-paper-rip'
  | 'whip-pan-blur';

interface TransitionOverlayProps {
  kind?: ExplosiveTransitionKind | string;
  startSec?: number;
}

export const TransitionOverlay: React.FC<TransitionOverlayProps> = ({ kind, startSec = 0 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  if (!kind || kind === 'none' || kind === 'cut' || kind === 'fade') return null;

  // Normalize frame to 24fps clock so durations feel identical at 24fps draft & 30fps master
  const f24 = (frame / fps - startSec) * 24;
  if (f24 < 0) return null;

  if (kind === 'rgb-glitch-tear') {
    if (f24 > 5.2) return null;
    const intensity = interpolate(f24, [0, 1.5, 4.8], [1.0, 0.9, 0.0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    const shift = Math.round(16 * intensity);
    const bandTop = f24 < 2.2 ? 40 : 24;
    const bandH = f24 < 2.2 ? 18 : 34;

    return (
      <AbsoluteFill style={{ pointerEvents: 'none', overflow: 'hidden' }}>
        {/* Cyan & Crimson horizontal RGB channel strips (Dodford / Bee Sự Thật 4-5f glitch) */}
        <div
          style={{
            position: 'absolute',
            left: -shift,
            right: shift,
            top: `${bandTop}%`,
            height: `${bandH}%`,
            background:
              'linear-gradient(90deg, rgba(0,240,255,0.42) 0%, rgba(255,255,255,0.22) 50%, rgba(255,42,75,0.46) 100%)',
            mixBlendMode: 'screen',
            opacity: intensity,
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: shift,
            right: -shift,
            top: `${(bandTop + 26) % 78}%`,
            height: '8%',
            backgroundColor: 'rgba(0, 240, 255, 0.38)',
            mixBlendMode: 'screen',
            opacity: intensity * 0.85,
          }}
        />
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundImage:
              'repeating-linear-gradient(0deg, rgba(0,0,0,0.42) 0px, rgba(0,0,0,0.42) 2px, transparent 2px, transparent 6px)',
            opacity: intensity * 0.65,
          }}
        />
      </AbsoluteFill>
    );
  }

  if (kind === 'film-burn-flash') {
    if (f24 > 6.5) return null;
    const peak = interpolate(f24, [0, 1.8, 3.2, 6.2], [0.35, 0.96, 0.72, 0.0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    return (
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: peak,
          mixBlendMode: 'screen',
          background:
            'radial-gradient(ellipse 92% 88% at 56% 48%, rgba(255,250,235,0.95) 0%, rgba(255,152,48,0.82) 48%, rgba(220,58,20,0.52) 85%, rgba(0,0,0,0) 100%)',
        }}
      />
    );
  }

  if (kind === 'solid-matte-wipe') {
    if (f24 > 11.0) return null;
    const p = interpolate(f24, [0, 10.5], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    const xPct = (p * 118).toFixed(2);
    const slantPct = (p * 118 - 14).toFixed(2);
    return (
      <AbsoluteFill style={{ pointerEvents: 'none', overflow: 'hidden' }}>
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundColor: '#0A0C12',
            clipPath: `polygon(${xPct}% 0%, 100% 0%, 100% 100%, ${slantPct}% 100%)`,
          }}
        />
      </AbsoluteFill>
    );
  }

  if (kind === 'breath-cutout-slam') {
    if (f24 > 4.0) return null;
    const darkOp = interpolate(f24, [0, 1.8, 3.6], [0.88, 0.72, 0.0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    return (
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          backgroundColor: `rgba(7, 9, 14, ${darkOp.toFixed(3)})`,
        }}
      />
    );
  }

  if (kind === 'card-whip-slide') {
    if (f24 > 5.0) return null;
    const op = interpolate(f24, [0, 2.0, 4.8], [0.55, 0.35, 0.0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    return (
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: op,
          background:
            'linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.22) 48%, rgba(255,255,255,0) 100%)',
          transform: `translateX(${((f24 / 5) * 60 - 30).toFixed(1)}%)`,
        }}
      />
    );
  }

  if (kind === 'torn-paper-rip') {
    // Dodford 0:27 iconic physical vertical paper tear splitting outward to reveal incoming shot
    if (f24 > 12.5) return null;
    const p = interpolate(f24, [0, 2.0, 12.0], [0, 0.08, 1.0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.in(Easing.cubic),
    });
    const splitPx = p * 1120;
    const tiltDeg = p * 7.5;
    const leftClip =
      'polygon(0% 0%, 51.4% 0%, 49.2% 8%, 51.8% 16%, 48.6% 25%, 51.2% 33%, 49.0% 42%, 52.0% 51%, 48.8% 60%, 51.4% 69%, 49.1% 78%, 51.6% 88%, 49.5% 100%, 0% 100%)';
    const rightClip =
      'polygon(51.4% 0%, 100% 0%, 100% 100%, 49.5% 100%, 51.6% 88%, 49.1% 78%, 51.4% 69%, 48.8% 60%, 52.0% 51%, 49.0% 42%, 51.2% 33%, 48.6% 25%, 51.8% 16%, 49.2% 8%)';
    const paperBg =
      'linear-gradient(135deg, #F4EFE4 0%, #E7DFCE 55%, #DDD2BD 100%)';

    return (
      <AbsoluteFill style={{ pointerEvents: 'none', overflow: 'hidden' }}>
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: paperBg,
            clipPath: leftClip,
            transform: `translate3d(${(-splitPx).toFixed(1)}px, ${(p * 26).toFixed(1)}px, 0) rotate(${(-tiltDeg).toFixed(2)}deg)`,
            filter: 'drop-shadow(10px 0 18px rgba(0,0,0,0.68))',
          }}
        />
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: paperBg,
            clipPath: rightClip,
            transform: `translate3d(${splitPx.toFixed(1)}px, ${(p * 26).toFixed(1)}px, 0) rotate(${tiltDeg.toFixed(2)}deg)`,
            filter: 'drop-shadow(-10px 0 18px rgba(0,0,0,0.68))',
          }}
        />
      </AbsoluteFill>
    );
  }

  if (kind === 'whip-pan-blur') {
    if (f24 > 6.0) return null;
    const op = interpolate(f24, [0, 1.8, 5.8], [0.8, 0.45, 0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    return (
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: op,
          background:
            'linear-gradient(90deg, rgba(10,12,18,0) 0%, rgba(255,255,255,0.34) 45%, rgba(250,204,21,0.18) 55%, rgba(10,12,18,0) 100%)',
          transform: `translateX(${((f24 / 6) * 110 - 55).toFixed(1)}%)`,
        }}
      />
    );
  }

  return null;
};
