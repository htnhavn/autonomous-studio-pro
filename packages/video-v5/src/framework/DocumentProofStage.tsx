/**
 * @file DocumentProofStage.tsx
 * @description Framework v13.0 Tactile Primary-Source Document Reconstruction & Character-Diff Stage.
 *
 * Eliminates dead pitch-black `#000` text voids by placing evidence on a realistic desk-lit wire slip /
 * archival document with directional overhead lighting, smooth rack-focus push-in onto the flagged field,
 * and a prefix+suffix aligned `charDiffCompare` (e.g. `FOUNDATION` vs `FANDATION` highlighting ONLY `OU` vs `A`).
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import { TransitionOverlay, type ExplosiveTransitionKind } from './TransitionOverlay';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

export interface DocumentFieldRow {
  code: string;
  label: string;
  value: string;
  flagged?: boolean;
  highlightToken?: string;
}

export interface CharDiffCompareSpec {
  expectedLabel?: string;
  expected: string;
  actualLabel?: string;
  actual: string;
  appearAtSec: number;
  punchline?: string;
  punchlineAtSec?: number;
}

export interface DocumentProofStageProps {
  art: ArtDirectionTokens;
  documentTitle: string;
  documentMeta?: string;
  stampBadge?: string;
  stampAppearAtSec?: number;
  fields: DocumentFieldRow[];
  focusZoomAtSec?: number;
  charDiffCompare?: CharDiffCompareSpec;
  isReconstruction?: boolean;
  transitionFx?: ExplosiveTransitionKind | string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

function alignCharDiff(expected: string, actual: string) {
  let pre = 0;
  while (pre < expected.length && pre < actual.length && expected[pre] === actual[pre]) {
    pre++;
  }
  let suf = 0;
  while (
    suf < expected.length - pre &&
    suf < actual.length - pre &&
    expected[expected.length - 1 - suf] === actual[actual.length - 1 - suf]
  ) {
    suf++;
  }
  const expFlags = expected.split('').map((ch, i) => ({
    ch,
    mismatch: i >= pre && i < expected.length - suf,
  }));
  const actFlags = actual.split('').map((ch, i) => ({
    ch,
    mismatch: i >= pre && i < actual.length - suf,
  }));
  return { expFlags, actFlags };
}

export const DocumentProofStage: React.FC<DocumentProofStageProps> = ({
  art,
  documentTitle,
  documentMeta,
  stampBadge,
  stampAppearAtSec = 1.6,
  fields,
  focusZoomAtSec = 1.1,
  charDiffCompare,
  isReconstruction = true,
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const totalSec = Math.max(0.5, durationInFrames / fps);

  const camZoom = interpolate(t, [0, focusZoomAtSec, totalSec], [0.96, 1.08, 1.13], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });
  const camTiltX = interpolate(t, [0, focusZoomAtSec], [7, 2.5], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const diffActive = Boolean(charDiffCompare && t >= charDiffCompare.appearAtSec);
  const diffP = charDiffCompare
    ? interpolate(t, [charDiffCompare.appearAtSec, charDiffCompare.appearAtSec + 0.35], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      })
    : 0;

  const punchP =
    charDiffCompare && charDiffCompare.punchline
      ? interpolate(
          t,
          [
            charDiffCompare.punchlineAtSec ?? charDiffCompare.appearAtSec + 1.0,
            (charDiffCompare.punchlineAtSec ?? charDiffCompare.appearAtSec + 1.0) + 0.25,
          ],
          [0, 1],
          { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' },
        )
      : 0;

  const stampP = stampBadge
    ? interpolate(t, [stampAppearAtSec, stampAppearAtSec + 0.2], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.back(1.8)),
      })
    : 0;

  const diffAligned = charDiffCompare
    ? alignCharDiff(charDiffCompare.expected, charDiffCompare.actual)
    : null;

  return (
    <AbsoluteFill style={{ overflow: 'hidden', background: '#11100E', perspective: 1600 }}>
      <CinemaSurfaceBackdrop variant="cinema-grain" baseColor="#121110" />
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 68% 64% at 48% 44%, rgba(255,224,160,0.16) 0%, rgba(16,14,12,0.55) 62%, rgba(4,4,6,0.92) 100%)',
          pointerEvents: 'none',
        }}
      />

      {/* Physical Desk-Lit Wire Transfer Document */}
      <AbsoluteFill
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transform: `scale(${camZoom.toFixed(4)}) rotateX(${camTiltX.toFixed(2)}deg) rotateZ(-1.1deg)`,
          filter: diffActive ? `blur(${(diffP * 3.5).toFixed(2)}px) brightness(${(1 - diffP * 0.42).toFixed(2)})` : 'none',
        }}
      >
        <div
          style={{
            width: 1180,
            background: 'linear-gradient(168deg, #F5EFE3 0%, #EAE1CE 100%)',
            borderRadius: 6,
            padding: '44px 54px',
            boxShadow: '0 36px 85px rgba(0,0,0,0.72), 0 4px 12px rgba(0,0,0,0.45)',
            border: '1px solid rgba(110,96,76,0.35)',
            position: 'relative',
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'baseline',
              borderBottom: '3px solid #1E293B',
              paddingBottom: 16,
              marginBottom: 24,
            }}
          >
            <div style={{ fontFamily: art.fontMono, fontSize: 28, fontWeight: 900, color: '#0F172A', letterSpacing: 1.4 }}>
              {documentTitle}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
              {isReconstruction && (
                <span
                  style={{
                    fontFamily: art.fontMono,
                    fontSize: 13,
                    fontWeight: 800,
                    color: '#64748B',
                    border: '1px solid rgba(100,116,139,0.45)',
                    borderRadius: 4,
                    padding: '2px 8px',
                    letterSpacing: 1.2,
                  }}
                >
                  DOCUMENT RECONSTRUCTION
                </span>
              )}
              {documentMeta && (
                <div style={{ fontFamily: art.fontMono, fontSize: 17, fontWeight: 700, color: '#475569' }}>
                  {documentMeta}
                </div>
              )}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {fields.map((row, idx) => {
              const rowAlpha = interpolate(t, [0.12 + idx * 0.14, 0.36 + idx * 0.14], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });
              const flagPulse = row.flagged
                ? interpolate(t, [focusZoomAtSec, focusZoomAtSec + 0.35], [0, 1], {
                    extrapolateLeft: 'clamp',
                    extrapolateRight: 'clamp',
                  })
                : 0;
              return (
                <div
                  key={row.code}
                  style={{
                    opacity: rowAlpha,
                    display: 'flex',
                    alignItems: 'baseline',
                    gap: 20,
                    padding: '12px 16px',
                    borderRadius: 6,
                    background: row.flagged ? `rgba(239,68,68,${(0.14 * flagPulse).toFixed(3)})` : 'rgba(15,23,42,0.035)',
                    border: row.flagged ? `2px solid rgba(220,38,38,${(0.85 * flagPulse).toFixed(3)})` : '1px solid rgba(15,23,42,0.09)',
                  }}
                >
                  <div style={{ width: 92, fontFamily: art.fontMono, fontSize: 19, fontWeight: 800, color: '#64748B', flexShrink: 0 }}>
                    {row.code}
                  </div>
                  <div style={{ width: 220, fontFamily: art.fontMono, fontSize: 18, fontWeight: 700, color: '#334155', flexShrink: 0 }}>
                    {row.label}
                  </div>
                  <div style={{ flex: 1, fontFamily: art.fontMono, fontSize: 24, fontWeight: 900, color: row.flagged ? '#991B1B' : '#0F172A' }}>
                    {row.value}
                  </div>
                </div>
              );
            })}
          </div>

          {stampBadge && stampP > 0.01 && (
            <div
              style={{
                position: 'absolute',
                right: 54,
                bottom: 34,
                transform: `rotate(-7deg) scale(${(1.25 - 0.25 * stampP).toFixed(3)})`,
                opacity: stampP * 0.9,
                border: '4px solid #B91C1C',
                color: '#B91C1C',
                padding: '8px 20px',
                borderRadius: 6,
                fontFamily: art.fontMono,
                fontSize: 22,
                fontWeight: 900,
                letterSpacing: 2.5,
              }}
            >
              {stampBadge}
            </div>
          )}
        </div>
      </AbsoluteFill>

      {/* Prefix+Suffix Aligned Character-Diff Magnifier */}
      {charDiffCompare && diffAligned && diffP > 0.01 && (
        <AbsoluteFill
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            opacity: diffP,
            padding: 60,
          }}
        >
          <div
            style={{
              background: 'rgba(11,15,24,0.94)',
              border: `2px solid ${art.accentAlert}`,
              borderRadius: 14,
              padding: '38px 56px',
              boxShadow: '0 32px 90px rgba(0,0,0,0.82)',
              transform: `scale(${(0.92 + 0.08 * diffP).toFixed(3)})`,
              display: 'flex',
              flexDirection: 'column',
              gap: 20,
              minWidth: 920,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 32 }}>
              <span style={{ fontFamily: art.fontMono, fontSize: 20, fontWeight: 700, color: '#94A3B8', letterSpacing: 1.8 }}>
                {charDiffCompare.expectedLabel ?? 'EXPECTED'}
              </span>
              <div style={{ display: 'flex', gap: 8 }}>
                {diffAligned.expFlags.map(({ ch, mismatch }, idx) => (
                  <span
                    key={`exp-${idx}`}
                    style={{
                      width: 54,
                      height: 68,
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      borderRadius: 8,
                      fontFamily: art.fontMono,
                      fontSize: 44,
                      fontWeight: 900,
                      background: mismatch ? 'rgba(34,197,94,0.18)' : 'rgba(255,255,255,0.06)',
                      color: mismatch ? '#86EFAC' : '#CBD5E1',
                      border: mismatch ? '2px solid #22C55E' : '1px solid rgba(255,255,255,0.12)',
                    }}
                  >
                    {ch}
                  </span>
                ))}
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 32 }}>
              <span style={{ fontFamily: art.fontMono, fontSize: 20, fontWeight: 800, color: '#FCA5A5', letterSpacing: 1.8 }}>
                {charDiffCompare.actualLabel ?? 'ON WIRE SLIP'}
              </span>
              <div style={{ display: 'flex', gap: 8 }}>
                {diffAligned.actFlags.map(({ ch, mismatch }, idx) => (
                  <span
                    key={`act-${idx}`}
                    style={{
                      width: 54,
                      height: 68,
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      borderRadius: 8,
                      fontFamily: art.fontMono,
                      fontSize: 44,
                      fontWeight: 900,
                      background: mismatch ? art.accentAlert : 'rgba(255,255,255,0.06)',
                      color: mismatch ? '#FFFFFF' : '#F8FAFC',
                      border: mismatch ? '2px solid #FCA5A5' : '1px solid rgba(255,255,255,0.12)',
                      boxShadow: mismatch ? `0 0 24px ${art.accentAlert}` : 'none',
                    }}
                  >
                    {ch}
                  </span>
                ))}
              </div>
            </div>

            {charDiffCompare.punchline && punchP > 0.01 && (
              <div
                style={{
                  marginTop: 8,
                  paddingTop: 18,
                  borderTop: '1px solid rgba(148,163,184,0.22)',
                  textAlign: 'center',
                  opacity: punchP,
                  fontFamily: art.fontDisplay,
                  fontSize: 34,
                  fontWeight: 900,
                  color: art.accentPrimary,
                  letterSpacing: 1.1,
                }}
              >
                {charDiffCompare.punchline}
              </div>
            )}
          </div>
        </AbsoluteFill>
      )}

      <DualFpsCrumpleOverlay mode="paper" opacity={0.05} />
      {overlay && <StampTitle spec={overlay} art={art} durationInFrames={durationInFrames} />}
      <TransitionOverlay kind={transitionFx} />
    </AbsoluteFill>
  );
};
