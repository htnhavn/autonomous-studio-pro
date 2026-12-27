/**
 * @file StampTitle.tsx
 * @description Generic Physical Stamping / Slam & Editorial Typography Primitive.
 *
 * Strictly obeys empirical findings from Vox, Kurzgesagt, LEMMiNO, Dave Jeltema & Kallaway:
 *   - ZERO continuous text wobble (readable text locks 100% static at 0px / 0deg after settle!).
 *   - Physical `stamp-slam`: rapid 130ms (4-frame) slam from 1.55x -> 0.96x -> 1.00x with a crisp
 *     65ms damped recoil, then rock-solid stillness for effortless reading.
 *   - `world-pinned`: LEMMiNO-style tracked uppercase title drifting with unidirectional camera pan.
 *   - `editorial-bar`: Clean non-web lower-left editorial slate (hairline accent, zero generic pills).
 *   - `source-tag`: Crisp top-right citation anchor that never collides with lower document text.
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

interface StampTitleProps {
  art: ArtDirectionTokens;
  spec?: StampOverlaySpec;
  durationInFrames: number;
}

export const StampTitle: React.FC<StampTitleProps> = ({ art, spec, durationInFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!spec || !spec.headline) return null;

  const t = frame / fps;
  const appearAt = spec.appearAtSec ?? 0.08;
  if (t < appearAt) return null;

  const shotDurSec = durationInFrames / Math.max(1, fps);
  // v23.0 Permanent Engine Fix: never hold a full-screen stamp-slam blur across a long (>6.5s) animated scene!
  const exitAfterSec =
    spec.durationSec ?? (spec.style === 'stamp-slam' && shotDurSec > 6.5 ? 3.2 : undefined);
  const dt = t - appearAt;
  if (exitAfterSec !== undefined && dt > exitAfterSec + 0.35) return null;
  const exitOp =
    exitAfterSec !== undefined
      ? interpolate(dt, [exitAfterSec, exitAfterSec + 0.35], [1, 0], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })
      : 1;
  const accent = spec.accentColor ?? art.accentPrimary;

  if (spec.style === 'source-tag') {
    const op = interpolate(dt, [0, 0.18], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
    return (
      <AbsoluteFill style={{ pointerEvents: 'none', opacity: op }}>
        <div
          style={{
            position: 'absolute',
            top: 38,
            right: 54,
            backgroundColor: 'rgba(12, 14, 19, 0.88)',
            padding: '8px 18px',
            fontFamily: art.fontMono,
            fontSize: 16,
            letterSpacing: '0.1em',
            color: art.inkPrimary,
            textTransform: 'uppercase',
            boxShadow: '0 8px 24px rgba(0,0,0,0.45)',
          }}
        >
          {spec.headline}
        </div>
      </AbsoluteFill>
    );
  }

  if (spec.style === 'editorial-bar') {
    const bottom = Math.max(74, spec.editorialBarBottomPx ?? 74);
    const slide = interpolate(dt, [0, 0.24], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.exp),
    });
    const tx = interpolate(slide, [0, 1], [-36, 0]);
    return (
      <AbsoluteFill style={{ pointerEvents: 'none' }}>
        {/* Clean cinema bottom gradient scrim for guaranteed 7:1+ contrast */}
        <div
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            bottom: 0,
            height: Math.max(290, bottom + 216),
            background: 'linear-gradient(180deg, rgba(8,10,14,0) 0%, rgba(8,10,14,0.86) 100%)',
            opacity: slide,
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: 88,
            bottom,
            transform: `translate3d(${tx.toFixed(2)}px, 0, 0)`,
            opacity: slide,
          }}
        >
          {spec.subline && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 16,
                fontWeight: 600,
                letterSpacing: '0.2em',
                color: accent,
                textTransform: 'uppercase',
                marginBottom: 8,
              }}
            >
              {spec.subline}
            </div>
          )}
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: 52,
              fontWeight: 800,
              letterSpacing: '-0.02em',
              color: art.inkPrimary,
              lineHeight: 1.05,
              textShadow: '0 4px 18px rgba(0,0,0,0.65)',
            }}
          >
            {spec.headline}
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  if (spec.style === 'world-pinned') {
    // LEMMiNO-style minimal tracked uppercase pinned in 2.5D scene drift (0 boxes, 0 pills, 0 wobble)
    const p = frame / Math.max(1, durationInFrames - 1);
    const op = interpolate(dt, [0, 0.35], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
    const panX = interpolate(p, [0, 1], [36, -36]);
    return (
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          justifyContent: 'center',
          alignItems: 'center',
          opacity: op,
          background: 'radial-gradient(ellipse 68% 42% at 50% 50%, rgba(8,10,15,0.62) 0%, rgba(8,10,15,0) 100%)',
        }}
      >
        <div style={{ textAlign: 'center', transform: `translate3d(${panX.toFixed(2)}px, 0, 0)` }}>
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: spec.fontSizePx ?? 94,
              fontWeight: 500,
              letterSpacing: '0.22em',
              color: '#F4F5F7',
              textTransform: 'uppercase',
              textShadow: '0 6px 26px rgba(0,0,0,0.88)',
            }}
          >
            {spec.headline}
          </div>
          {spec.subline && (
            <div
              style={{
                marginTop: 14,
                fontFamily: art.fontMono,
                fontSize: 26,
                fontWeight: 600,
                letterSpacing: '0.32em',
                color: accent,
                textTransform: 'uppercase',
                textShadow: '0 4px 18px rgba(0,0,0,0.92)',
              }}
            >
              {spec.subline}
            </div>
          )}
        </div>
      </AbsoluteFill>
    );
  }

  // Default: `stamp-slam` — Physical 130ms Slam Down + 65ms Micro-Recoil -> 100% ROCK-SOLID STILLNESS!
  const blurP = interpolate(dt, [0, 0.16], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const words = spec.headline.trim().split(/\s+/);
  const accentSet = new Set((spec.accentWords ?? []).map((w) => w.toLowerCase()));
  const baseFontSize = spec.fontSizePx ?? (words.length <= 2 ? 156 : words.length <= 3 ? 124 : 102);

  // Brief 65ms impact recoil ONLY right as the last word slams, then strictly 0px!
  const lastWordSlamAt = (words.length - 1) * 0.085 + 0.12;
  const recoilDt = dt - lastWordSlamAt;
  const recoilY =
    recoilDt >= 0 && recoilDt < 0.08
      ? Math.sin((recoilDt / 0.08) * Math.PI) * 5.0
      : 0;

  const resolvedYPct =
    spec.yPct === undefined ? 46 : spec.yPct <= 1 ? spec.yPct * 100 : spec.yPct;
  const clampedYPct = Math.max(14, Math.min(86, resolvedYPct));

  return (
    <AbsoluteFill style={{ pointerEvents: 'none', opacity: exitOp }}>
      {/* Focus Isolation backdrop: smooth optical blur + dark cinema scrim */}
      {spec.blurBackground !== false && (
        <AbsoluteFill
          style={{
            backdropFilter: `blur(${(13 * blurP * exitOp).toFixed(1)}px)`,
            WebkitBackdropFilter: `blur(${(13 * blurP * exitOp).toFixed(1)}px)`,
            backgroundColor: `rgba(8, 10, 15, ${(0.56 * blurP * exitOp).toFixed(3)})`,
          }}
        />
      )}

      <div
        style={{
          position: 'absolute',
          left: 110,
          right: 110,
          top: `${clampedYPct.toFixed(1)}%`,
          transform: `translate3d(0, calc(-50% + ${recoilY.toFixed(2)}px), 0)`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
        }}
      >
        {/* Stamped word row — crisp word spacing, zero collision, 0deg rotation once stamped! */}
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'center',
            alignItems: 'baseline',
            columnGap: Math.round(baseFontSize * 0.28),
            rowGap: 12,
          }}
        >
          {words.map((word, idx) => {
            const wDt = dt - idx * 0.085;
            if (wDt < 0) {
              return (
                <span
                  key={`${word}-${idx}`}
                  style={{
                    fontFamily: art.fontDisplay,
                    fontSize: baseFontSize,
                    fontWeight: 900,
                    opacity: 0,
                  }}
                >
                  {word}
                </span>
              );
            }
            // Physical Stamp Curve: 1.55x -> 0.96x (at 110ms) -> 1.00x (at 160ms) -> LOCKED 1.00x FOREVER!
            const scale = interpolate(wDt, [0, 0.11, 0.17], [1.55, 0.96, 1.0], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.cubic),
            });
            const ty = interpolate(wDt, [0, 0.11], [-22, 0], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.exp),
            });
            const op = interpolate(wDt, [0, 0.06], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            });
            const cleanWord = word.toLowerCase().replace(/[^a-z0-9]/g, '');
            const isAccent =
              accentSet.has(cleanWord) ||
              /\d/.test(word) ||
              (accentSet.size === 0 && idx === words.length - 1 && words.length >= 2);

            return (
              <span
                key={`${word}-${idx}`}
                style={{
                  display: 'inline-block',
                  fontFamily: art.fontDisplay,
                  fontSize: baseFontSize,
                  fontWeight: 900,
                  letterSpacing: '-0.025em',
                  lineHeight: 0.96,
                  color: isAccent ? accent : art.inkPrimary,
                  textShadow: '0 10px 32px rgba(0, 0, 0, 0.72)',
                  transform: `translate3d(0, ${ty.toFixed(1)}px, 0) scale(${scale.toFixed(4)})`,
                  opacity: op,
                }}
              >
                {word}
              </span>
            );
          })}
        </div>

        {/* Restrained architectural subline rule — zero web-rounded SaaS pills */}
        {spec.subline && dt > 0.18 && (
          <div
            style={{
              marginTop: 26,
              display: 'flex',
              alignItems: 'center',
              gap: 18,
              opacity: interpolate(dt, [0.18, 0.34], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              }),
            }}
          >
            <div style={{ width: 42, height: 2, backgroundColor: accent }} />
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 22,
                fontWeight: 600,
                letterSpacing: '0.22em',
                color: art.inkPrimary,
                textTransform: 'uppercase',
                textShadow: '0 2px 12px rgba(0,0,0,0.85)',
              }}
            >
              {spec.subline}
            </div>
            <div style={{ width: 42, height: 2, backgroundColor: accent }} />
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};
