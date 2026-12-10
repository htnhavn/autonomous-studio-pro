/**
 * @file EditorialChrome.tsx
 * @description Locked 30% Brand Chrome — Hostless, MLA-Clean, Zero Clutter.
 *
 * Includes:
 *   - Subtle corner Citation Index (`SRC-01 · ...`) for primary-source authority
 *   - Chapter Divider Card (`CHAPTER 02 // ...`) with deliberate 1.0s mid-roll pause
 *   - Cold Open Kinetic Thesis stage (in-media-res hook, zero channel logo)
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import type { BrandTokens } from './tokens';
import type { CitationItem } from '../types/v5-brief';

export const SourceIndexBadge: React.FC<{
  brand: BrandTokens;
  citation?: CitationItem;
  chapterLabel?: string;
}> = ({ brand, citation, chapterLabel }) => {
  const frame = useCurrentFrame();
  const op = interpolate(frame, [4, 16], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  return (
    <AbsoluteFill style={{ pointerEvents: 'none', opacity: op }}>
      {chapterLabel && (
        <div
          style={{
            position: 'absolute',
            top: 44,
            left: 78,
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            fontFamily: brand.fontMono,
            fontSize: 13,
            letterSpacing: '0.16em',
            textTransform: 'uppercase',
            color: brand.inkMuted,
          }}
        >
          <span
            style={{
              width: 7,
              height: 7,
              backgroundColor: brand.accentPrimary,
              display: 'inline-block',
            }}
          />
          <span>{chapterLabel}</span>
        </div>
      )}

      {citation && (
        <div
          style={{
            position: 'absolute',
            bottom: 42,
            right: 78,
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            fontFamily: brand.fontMono,
            fontSize: 13,
            letterSpacing: '0.06em',
            color: brand.inkMuted,
            borderTop: `1px solid ${brand.hairline}`,
            paddingTop: 8,
          }}
        >
          <span style={{ color: brand.accentSecondary, fontWeight: 600 }}>{citation.id.toUpperCase()}</span>
          <span>·</span>
          <span>{citation.sourceLabel}</span>
        </div>
      )}
    </AbsoluteFill>
  );
};

export const ChapterDividerCard: React.FC<{
  brand: BrandTokens;
  chapterNumber: number;
  title: string;
  subtitle?: string;
  openLoopQuestion?: string;
  durationInFrames: number;
}> = ({ brand, chapterNumber, title, subtitle, openLoopQuestion, durationInFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({ frame, fps, config: brand.springConfig });
  const ruleW = interpolate(enter, [0, 1], [0, 680]);
  const titleY = interpolate(enter, [0, 1], [34, 0]);
  const exitOp = interpolate(frame, [Math.max(1, durationInFrames - 12), durationInFrames], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const numStr = String(chapterNumber).padStart(2, '0');

  return (
    <AbsoluteFill
      style={{
        justifyContent: 'center',
        padding: '0 140px',
        opacity: exitOp,
      }}
    >
      {/* Massive architectural ghost chapter numeral in background */}
      <div
        style={{
          position: 'absolute',
          right: 110,
          top: '50%',
          transform: `translateY(-54%) translateX(${interpolate(enter, [0, 1], [40, 0])}px)`,
          fontFamily: brand.fontDisplay,
          fontSize: 420,
          fontWeight: 700,
          letterSpacing: '-0.06em',
          color: 'rgba(237, 234, 226, 0.035)',
          lineHeight: 0.9,
          userSelect: 'none',
        }}
      >
        {numStr}
      </div>

      <div style={{ maxWidth: 1180, position: 'relative' }}>
        <div
          style={{
            fontFamily: brand.fontMono,
            fontSize: 17,
            letterSpacing: '0.24em',
            color: brand.accentPrimary,
            textTransform: 'uppercase',
            marginBottom: 22,
            opacity: enter,
          }}
        >
          CHAPTER {numStr} // ARCHITECTURE BRIEF
        </div>

        <div
          style={{
            fontFamily: brand.fontDisplay,
            fontSize: 82,
            fontWeight: 700,
            letterSpacing: '-0.035em',
            lineHeight: 1.04,
            color: brand.inkPrimary,
            transform: `translateY(${titleY}px)`,
            opacity: enter,
          }}
        >
          {title}
        </div>

        <div
          style={{
            height: 2,
            width: ruleW,
            background: `linear-gradient(90deg, ${brand.accentPrimary} 0%, ${brand.accentSecondary} 65%, transparent 100%)`,
            margin: '30px 0 26px 0',
          }}
        />

        {subtitle && (
          <div
            style={{
              fontFamily: brand.fontBody,
              fontSize: 28,
              color: brand.inkSecondary,
              lineHeight: 1.4,
              maxWidth: 920,
              opacity: interpolate(frame, [10, 24], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
            }}
          >
            {subtitle}
          </div>
        )}

        {openLoopQuestion && (
          <div
            style={{
              marginTop: 34,
              fontFamily: brand.fontMono,
              fontSize: 19,
              color: brand.accentSecondary,
              letterSpacing: '0.02em',
              opacity: interpolate(frame, [16, 30], [0, 0.92], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
            }}
          >
            &gt; {openLoopQuestion}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

export const ColdOpenThesisStage: React.FC<{
  brand: BrandTokens;
  payload: Record<string, unknown>;
  durationInFrames: number;
}> = ({ brand, payload, durationInFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const statNumber = String(payload.heroStat ?? '92%');
  const statUnit = String(payload.heroUnit ?? 'GPU SILICON IDLE');
  const headline = String(payload.headline ?? 'THE MEMORY WALL');
  const subline = String(payload.subline ?? '');
  const telemetry = (payload.telemetry as Array<{ label: string; value: string; tone?: string }>) ?? [];

  const punch = spring({ frame, fps, config: { damping: 18, stiffness: 150, mass: 0.7 } });
  const statScale = interpolate(punch, [0, 1], [1.18, 1.0]);
  const sweepW = interpolate(frame, [6, 32], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  // Animated count-up if heroStat starts with a number
  const numMatch = statNumber.match(/^([^0-9]*)(\d+(?:\.\d+)?)(.*)$/);
  let displayStat = statNumber;
  if (numMatch) {
    const [, prefix, rawNum, suffix] = numMatch;
    const target = parseFloat(rawNum);
    const cur = interpolate(frame, [2, 26], [0, target], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.exp),
    });
    const decimals = rawNum.includes('.') ? rawNum.split('.')[1].length : 0;
    displayStat = `${prefix}${cur.toFixed(decimals)}${suffix}`;
  }

  return (
    <AbsoluteFill style={{ justifyContent: 'center', padding: '0 120px' }}>
      {/* Asymmetric editorial layout: giant numeric thesis on left, surgical architectural breakdown on right */}
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: 80 }}>
        <div style={{ flex: '1.15' }}>
          <div
            style={{
              fontFamily: brand.fontMono,
              fontSize: 15,
              letterSpacing: '0.24em',
              color: brand.accentDanger,
              textTransform: 'uppercase',
              marginBottom: 16,
              opacity: punch,
            }}
          >
            // {statUnit}
          </div>

          <div
            style={{
              fontFamily: brand.fontDisplay,
              fontSize: 210,
              fontWeight: 800,
              letterSpacing: '-0.06em',
              lineHeight: 0.88,
              color: brand.inkPrimary,
              fontVariantNumeric: 'tabular-nums',
              transform: `scale(${statScale.toFixed(4)})`,
              transformOrigin: 'left bottom',
              opacity: punch,
            }}
          >
            {displayStat}
          </div>

          <div
            style={{
              height: 3,
              width: `${sweepW}%`,
              maxWidth: 640,
              backgroundColor: brand.accentPrimary,
              margin: '28px 0 24px 0',
            }}
          />

          <div
            style={{
              fontFamily: brand.fontDisplay,
              fontSize: 54,
              fontWeight: 700,
              letterSpacing: '-0.03em',
              lineHeight: 1.08,
              color: brand.inkPrimary,
              maxWidth: 820,
              opacity: interpolate(frame, [8, 22], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
            }}
          >
            {headline}
          </div>

          {subline && (
            <div
              style={{
                marginTop: 18,
                fontFamily: brand.fontBody,
                fontSize: 25,
                color: brand.inkSecondary,
                lineHeight: 1.45,
                maxWidth: 760,
                opacity: interpolate(frame, [14, 28], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
              }}
            >
              {subline}
            </div>
          )}
        </div>

        {/* Right vertical hairline telemetry stack — NOT boxed cards! */}
        {telemetry.length > 0 && (
          <div
            style={{
              flex: '0.68',
              borderLeft: `1px solid ${brand.hairlineStrong}`,
              paddingLeft: 42,
              display: 'flex',
              flexDirection: 'column',
              gap: 34,
              paddingBottom: 12,
            }}
          >
            {telemetry.map((item, idx) => {
              const itemOp = interpolate(frame, [14 + idx * 8, 26 + idx * 8], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });
              const itemX = interpolate(frame, [14 + idx * 8, 28 + idx * 8], [22, 0], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.out(Easing.cubic),
              });
              const accentColor =
                item.tone === 'danger'
                  ? brand.accentDanger
                  : item.tone === 'cyan'
                    ? brand.accentSecondary
                    : brand.accentPrimary;
              return (
                <div
                  key={item.label}
                  style={{
                    opacity: itemOp,
                    transform: `translateX(${itemX}px)`,
                  }}
                >
                  <div
                    style={{
                      fontFamily: brand.fontMono,
                      fontSize: 13,
                      letterSpacing: '0.16em',
                      textTransform: 'uppercase',
                      color: brand.inkMuted,
                      marginBottom: 6,
                    }}
                  >
                    {item.label}
                  </div>
                  <div
                    style={{
                      fontFamily: brand.fontMono,
                      fontSize: 40,
                      fontWeight: 700,
                      fontVariantNumeric: 'tabular-nums',
                      color: accentColor,
                      lineHeight: 1.05,
                    }}
                  >
                    {item.value}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Subtle timecode ticker bottom-left */}
      <div
        style={{
          position: 'absolute',
          bottom: 42,
          left: 78,
          fontFamily: brand.fontMono,
          fontSize: 13,
          color: brand.inkMuted,
          letterSpacing: '0.12em',
        }}
      >
        FRAME {String(frame).padStart(4, '0')} / {String(durationInFrames).padStart(4, '0')}
      </div>
    </AbsoluteFill>
  );
};
