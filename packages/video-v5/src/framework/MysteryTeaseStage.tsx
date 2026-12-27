/**
 * @file MysteryTeaseStage.tsx
 * @description Framework v15.0 Restrained Editorial Redacted-Evidence Tease & Chapter Slate.
 *
 * Replaces gimmicky mobile-game `?` / padlock / LED bars with true documentary tension:
 *   1. `silhouette-tease`: Focus-racking archival SWIFT/bank dossier with physical black-ink
 *      redaction bars concealing the clues, a calm warm desk-lamp sweep, and clean editorial framing.
 *   2. `chapter-stinger`: Minimalist documentary chapter card (1.8-2.4s) with crisp serif/display
 *      hierarchy and subtle hairline divider (zero neon laser cords or hyperactive glitching).
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, Loop, Video, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { AmbientSignalField } from './LivingCanvasPrimitives';
import { TransitionOverlay, type ExplosiveTransitionKind } from './TransitionOverlay';
import type { ArtDirectionTokens } from './types';

function isVideoMedia(url: string): boolean {
  const low = url.toLowerCase();
  return low.endsWith('.mp4') || low.endsWith('.webm') || low.endsWith('.mov');
}

export interface MysteryDocRow {
  label: string;
  prefix?: string;
  redactedText?: string;
  suffix?: string;
  clueTag?: string;
  accent?: string;
}

export interface MysteryTeaseStageProps {
  art: ArtDirectionTokens;
  mode: 'silhouette-tease' | 'chapter-stinger';
  backdropUrl?: string;
  backdropPosterUrl?: string;
  silhouetteImageUrl?: string;
  chapterBadge?: string;
  kicker?: string;
  headline: string;
  subline?: string;
  redactedHint?: string;
  docHeaderLeft?: string;
  docHeaderRight?: string;
  docRows?: MysteryDocRow[];
  stampText?: string;
  unlockTag?: string;
  accentColor?: string;
  impactAtSec?: number[];
  transitionFx?: ExplosiveTransitionKind | string;
  durationInFrames: number;
}

export const MysteryTeaseStage: React.FC<MysteryTeaseStageProps> = ({
  art,
  mode,
  backdropUrl,
  backdropPosterUrl,
  chapterBadge = 'CHAPTER 01',
  kicker = 'ARCHIVAL CASE FILE',
  headline,
  subline,
  redactedHint = 'FILE EXCERPT • DETAILS REDACTED PENDING INVESTIGATION',
  docHeaderLeft = 'DECLASSIFIED ARCHIVAL CABLE',
  docHeaderRight = 'EXHIBIT A',
  docRows,
  stampText = 'CLASSIFIED',
  unlockTag,
  accentColor,
  transitionFx,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const accent = accentColor ?? art.accentPrimary;
  const paperTile = staticFile('textures/paper_grain_tile.png');

  const resolvedRows: MysteryDocRow[] =
    docRows && docRows.length > 0
      ? docRows
      : [
          { label: 'ITEM 01', prefix: 'VALUATION:', redactedText: 'REDACTED', suffix: '', clueTag: '← CLUE #1', accent },
          { label: 'ITEM 02', prefix: 'COUNTERPARTY:', redactedText: 'REDACTED', suffix: '', clueTag: '← CLUE #2', accent: art.accentAlert },
        ];

  const bgZoom = interpolate(frame, [0, Math.max(1, durationInFrames - 1)], [1.02, 1.07]);

  const enterP = interpolate(t, [0.04, 0.36], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const blurPx = (1 - enterP) * 7;

  // Calm desk-lamp beam gliding gently across the redacted archival slip
  const sweepPct = interpolate(frame, [0, Math.max(1, durationInFrames - 1)], [18, 82]);

  return (
    <AbsoluteFill style={{ overflow: 'hidden', background: '#070A11' }}>
      {/* Clean darkened cinematic photographic backdrop */}
      <AbsoluteFill style={{ transform: `scale(${bgZoom.toFixed(4)})` }}>
        {backdropUrl ? (
          isVideoMedia(backdropUrl) ? (
            <>
              {backdropPosterUrl && (
                <Img
                  src={backdropPosterUrl}
                  style={{
                    position: 'absolute',
                    inset: 0,
                    width: '100%',
                    height: '100%',
                    objectFit: 'cover',
                    filter: 'brightness(0.26) contrast(1.14) saturate(0.62)',
                  }}
                />
              )}
              <Loop durationInFrames={Math.max(1, Math.round(9.5 * fps))} layout="none">
                <Video
                  src={backdropUrl}
                  muted
                  startFrom={1}
                  style={{
                    position: 'relative',
                    width: '100%',
                    height: '100%',
                    objectFit: 'cover',
                    filter: 'brightness(0.26) contrast(1.14) saturate(0.62)',
                  }}
                />
              </Loop>
            </>
          ) : (
            <Img
              src={backdropUrl}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                filter: 'brightness(0.24) contrast(1.14) saturate(0.52)',
              }}
            />
          )
        ) : (
          <CinemaSurfaceBackdrop variant="cinema-grain" baseColor="#070A11" />
        )}
      </AbsoluteFill>

      <AmbientSignalField accentColor={accent} intensity={0.8} />

      {mode === 'silhouette-tease' ? (
        <AbsoluteFill
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '44px 120px 115px 120px',
            gap: 28,
          }}
        >
          {/* Editorial Kicker */}
          <div
            style={{
              opacity: enterP,
              fontFamily: art.fontMono,
              fontSize: 20,
              fontWeight: 800,
              letterSpacing: '0.24em',
              color: accent,
              textTransform: 'uppercase',
            }}
          >
            {kicker}
          </div>

          {/* Physical Archival Redacted Wire Slip (NO cartoon ? or padlock!) */}
          <div
            style={{
              position: 'relative',
              width: 1180,
              padding: '38px 48px',
              backgroundColor: '#EFE7D6',
              backgroundImage: `linear-gradient(160deg, rgba(255,253,246,0.92) 0%, rgba(232,221,197,0.96) 100%), url(${paperTile})`,
              backgroundBlendMode: 'multiply',
              backgroundSize: 'cover, 480px 480px',
              borderRadius: 4,
              boxShadow: '0 30px 68px rgba(0,0,0,0.72), 0 0 0 1px rgba(255,255,255,0.08)',
              opacity: enterP,
              filter: blurPx > 0.2 ? `blur(${blurPx.toFixed(1)}px)` : 'none',
              transform: `translateY(${((1 - enterP) * 18).toFixed(1)}px) rotate(-0.8deg)`,
              overflow: 'hidden',
            }}
          >
            {/* Subtle overhead reading light sweep */}
            <div
              style={{
                position: 'absolute',
                inset: 0,
                background: `radial-gradient(ellipse 38% 120% at ${sweepPct.toFixed(1)}% 50%, rgba(250,204,21,0.16) 0%, transparent 72%)`,
                pointerEvents: 'none',
              }}
            />

            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                borderBottom: '2.5px solid #0F172A',
                paddingBottom: 14,
                marginBottom: 22,
                fontFamily: art.fontMono,
                fontSize: 19,
                fontWeight: 900,
                color: '#0F172A',
                letterSpacing: '0.12em',
              }}
            >
              <span>{docHeaderLeft}</span>
              <span style={{ color: '#991B1B' }}>{docHeaderRight}</span>
            </div>

            {stampText && (
              <div
                style={{
                  position: 'absolute',
                  right: 34,
                  top: 66,
                  transform: 'rotate(7deg)',
                  border: '3px solid rgba(185, 28, 28, 0.72)',
                  color: 'rgba(185, 28, 28, 0.78)',
                  fontFamily: art.fontMono,
                  fontSize: 17,
                  fontWeight: 900,
                  letterSpacing: '0.2em',
                  padding: '4px 12px',
                  borderRadius: 3,
                  pointerEvents: 'none',
                }}
              >
                {stampText}
              </div>
            )}

            <div style={{ display: 'flex', flexDirection: 'column', gap: 18, fontFamily: art.fontMono, fontSize: 23, color: '#0F172A' }}>
              {resolvedRows.map((row, rIdx) => {
                const rowAcc = row.accent ?? accent;
                return (
                  <div key={`row-${rIdx}`} style={{ display: 'flex', alignItems: 'center', gap: 20 }}>
                    <span style={{ width: 220, color: '#475569', fontWeight: 800, fontSize: 18, flexShrink: 0 }}>
                      {row.label}
                    </span>
                    <span style={{ display: 'inline-flex', alignItems: 'center', flexWrap: 'wrap', gap: 12, fontWeight: 900 }}>
                      {row.prefix && <span>{row.prefix}</span>}
                      {row.redactedText && (
                        <span
                          style={{
                            display: 'inline-block',
                            backgroundColor: '#0B0F19',
                            color: '#0B0F19',
                            padding: '2px 26px',
                            borderRadius: 2,
                            boxShadow: `0 0 0 2px ${rowAcc}, 0 0 14px ${rowAcc}55`,
                            letterSpacing: '0.18em',
                            userSelect: 'none',
                          }}
                        >
                          {row.redactedText}
                        </span>
                      )}
                      {row.suffix && <span>{row.suffix}</span>}
                      {row.clueTag && (
                        <span style={{ fontSize: 17, color: '#991B1B', fontWeight: 900 }}>{row.clueTag}</span>
                      )}
                    </span>
                  </div>
                );
              })}
            </div>

            {redactedHint && (
              <div
                style={{
                  marginTop: 22,
                  paddingTop: 14,
                  borderTop: '1px dashed rgba(30,41,59,0.28)',
                  fontFamily: art.fontSerif,
                  fontSize: 22,
                  fontStyle: 'italic',
                  color: '#334155',
                }}
              >
                {subline || redactedHint}
              </div>
            )}
          </div>

          {/* Crisp Headline Under the Redacted Proof */}
          <div
            style={{
              opacity: enterP,
              textAlign: 'center',
              maxWidth: 1280,
            }}
          >
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 48,
                fontWeight: 900,
                color: '#F8FAFC',
                letterSpacing: '-0.02em',
                textShadow: '0 4px 20px rgba(0,0,0,0.8)',
              }}
            >
              {headline}
            </div>
            {unlockTag && (
              <div
                style={{
                  marginTop: 8,
                  fontFamily: art.fontMono,
                  fontSize: 19,
                  fontWeight: 700,
                  color: '#CBD5E1',
                  letterSpacing: '0.14em',
                }}
              >
                {unlockTag}
              </div>
            )}
          </div>
        </AbsoluteFill>
      ) : (
        /* Clean Minimalist Editorial Chapter Slate */
        <AbsoluteFill
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '0 140px 70px 140px',
            textAlign: 'center',
          }}
        >
          <div
            style={{
              opacity: enterP,
              transform: `translateY(${((1 - enterP) * 14).toFixed(1)}px)`,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: 16,
            }}
          >
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 22,
                fontWeight: 800,
                letterSpacing: '0.32em',
                color: accent,
                textTransform: 'uppercase',
              }}
            >
              {chapterBadge}
            </div>

            <div
              style={{
                width: Math.round(92 * enterP),
                height: 3,
                backgroundColor: accent,
                borderRadius: 2,
              }}
            />

            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 82,
                fontWeight: 900,
                color: '#F8FAFC',
                letterSpacing: '-0.025em',
                lineHeight: 1.04,
                textShadow: '0 10px 36px rgba(0,0,0,0.72)',
              }}
            >
              {headline}
            </div>

            {subline && (
              <div
                style={{
                  fontFamily: art.fontSerif,
                  fontSize: 28,
                  fontStyle: 'italic',
                  color: '#CBD5E1',
                  marginTop: 4,
                }}
              >
                {subline}
              </div>
            )}
          </div>
        </AbsoluteFill>
      )}

      <TransitionOverlay kind={transitionFx} />
    </AbsoluteFill>
  );
};
