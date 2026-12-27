/**
 * @file TwoClockCardStage.tsx
 * @description Framework v11.0 2-Clock Macro/Micro Documentary Stage (Bee Sự Thật + MagnatesMedia + Johnny Harris).
 *
 * Solves viewer cognitive overload ("chưa kịp process thông tin đã chuyển cảnh"):
 *   - MACRO CLOCK (5-10s): Locks ONE calm blurred/darkened/grid environment so the eye never re-orients.
 *   - MICRO CLOCK (1.5-2.8s): Slides, swaps, or progressively stacks (1 -> 2 -> 3) crisp white-bordered
 *     evidence cards with 6-frame ease-out motion-blurred entry + 5-8 word `#FACC15` Yellow Highlight
 *     Wipe plaques (0.55s left-to-right wipe -> 100% static read window).
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { MARKER_CLIP_PATH } from './TactileFX';
import { TransitionOverlay, type ExplosiveTransitionKind } from './TransitionOverlay';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';
import { StampTitle } from './StampTitle';

export interface TwoClockCardItem {
  id: string;
  imageKey: string;
  /** Short 5-8 word distilled takeaway plaque (NEVER a 10-line paragraph!) */
  plaqueText: string;
  /** Optional eyebrow/date tag (e.g., "FEB 10, 2009" or "#1") */
  kicker?: string;
  /** Yellow highlight plaque (#FACC15) | crimson alert (#DC2626) | dark editorial */
  plaqueTone?: 'yellow' | 'crimson' | 'dark';
  atSec: number;
  highlightBoxes?: Array<{ x: number; y: number; w: number; h: number }>;
  highlightAtSec?: number;
  mediaFit?: 'contain' | 'cover';
  isDocument?: boolean;
}

interface TwoClockCardStageProps {
  art: ArtDirectionTokens;
  layout: 'swap' | 'stack-3' | 'split-2';
  backdropImageUrl?: string;
  backdropVariant?: 'photo-blur' | 'blueprint-grid' | 'cinema-grain';
  topicHeader?: string;
  cards: TwoClockCardItem[];
  mediaUrls: Record<string, string>;
  transitionFx?: ExplosiveTransitionKind | string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const TwoClockCardStage: React.FC<TwoClockCardStageProps> = ({
  art,
  layout = 'swap',
  backdropImageUrl,
  backdropVariant = 'photo-blur',
  topicHeader,
  cards = [],
  mediaUrls = {},
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  const renderPlaque = (card: TwoClockCardItem, dt: number) => {
    const wipeP = interpolate(dt, [0.16, 0.72], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    const tone = card.plaqueTone ?? 'yellow';
    const bg = tone === 'yellow' ? '#FACC15' : tone === 'crimson' ? '#B91C1C' : '#111520';
    const fg = tone === 'yellow' ? '#0F1116' : '#F8FAFC';

    return (
      <div style={{ padding: '14px 18px 16px 18px', backgroundColor: '#FFFFFF' }}>
        {card.kicker && (
          <div
            style={{
              fontFamily: art.fontMono,
              fontSize: 15,
              fontWeight: 700,
              letterSpacing: '0.14em',
              color: '#475569',
              textTransform: 'uppercase',
              marginBottom: 6,
            }}
          >
            {card.kicker}
          </div>
        )}
        <div
          style={{
            display: 'inline-block',
            position: 'relative',
            overflow: 'hidden',
            maxWidth: '100%',
          }}
        >
          {/* Left-anchored yellow/crimson wipe bar -> 100% static once revealed! */}
          <div
            style={{
              backgroundColor: bg,
              color: fg,
              padding: '7px 14px',
              fontFamily: art.fontDisplay,
              fontSize: layout === 'stack-3' ? 24 : 30,
              fontWeight: 900,
              letterSpacing: '-0.01em',
              textTransform: 'uppercase',
              lineHeight: 1.15,
              clipPath: `inset(0 ${((1 - wipeP) * 100).toFixed(1)}% 0 0)`,
              whiteSpace: 'nowrap',
            }}
          >
            {card.plaqueText}
          </div>
        </div>
      </div>
    );
  };

  const renderCardFrame = (
    card: TwoClockCardItem,
    dt: number,
    widthPx: number,
    imgHeightPx: number,
    styleExtra: React.CSSProperties,
  ) => {
    const imgUrl = mediaUrls[card.imageKey] ?? '';
    const hlStart = card.highlightAtSec ?? card.atSec + 0.45;
    const hlSweep = interpolate(t, [hlStart, hlStart + 0.42], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });

    return (
      <div
        key={card.id}
        style={{
          position: 'absolute',
          width: widthPx,
          backgroundColor: '#FFFFFF',
          borderRadius: 14,
          padding: 8,
          boxShadow: '0 28px 68px rgba(0,0,0,0.62)',
          overflow: 'hidden',
          ...styleExtra,
        }}
      >
        <div
          style={{
            position: 'relative',
            width: '100%',
            height: imgHeightPx,
            overflow: 'hidden',
            borderRadius: 8,
            backgroundColor:
              card.mediaFit === 'contain' || card.isDocument || (card.highlightBoxes && card.highlightBoxes.length > 0)
                ? '#F8F9FA'
                : '#12151E',
          }}
        >
          {imgUrl && (
            <Img
              src={imgUrl}
              style={{
                width: '100%',
                height: '100%',
                objectFit:
                  card.mediaFit ??
                  (card.isDocument || (card.highlightBoxes && card.highlightBoxes.length > 0) ? 'contain' : 'cover'),
              }}
            />
          )}
          {t >= hlStart &&
            (card.highlightBoxes ?? []).map((b, i) => (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: `${b.x * 100 - 0.4}%`,
                  top: `${b.y * 100 - 0.4}%`,
                  width: `${(b.w * 100 + 0.8) * hlSweep}%`,
                  height: `${b.h * 100 + 0.8}%`,
                  backgroundColor: 'rgba(250, 204, 21, 0.74)',
                  mixBlendMode: 'darken',
                  clipPath: MARKER_CLIP_PATH,
                  pointerEvents: 'none',
                }}
              />
            ))}
        </div>
        {renderPlaque(card, dt)}
      </div>
    );
  };

  // Determine active/visible cards by layout mode
  const renderCards = () => {
    if (layout === 'swap') {
      // One crisp centered card at a time; incoming slides up smoothly over the exact same locked Macro BG!
      return cards.map((card, idx) => {
        const nextStart = idx + 1 < cards.length ? cards[idx + 1].atSec : 9999;
        if (t < card.atSec - 0.02 || t > nextStart + 0.28) return null;
        const dt = Math.max(0, t - card.atSec);
        const enterP = interpolate(dt, [0, 0.25], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        });
        const exitP =
          t >= nextStart
            ? interpolate(t, [nextStart, nextStart + 0.24], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.in(Easing.cubic),
              })
            : 0;
        const ty = (1 - enterP) * 260 - exitP * 320;
        const driftScale = 1.0 + Math.min(0.032, dt * 0.007);
        const motionBlur = (enterP > 0.05 && enterP < 0.85) || (exitP > 0.05 && exitP < 0.9) ? 'blur(3.5px)' : 'none';

        return renderCardFrame(card, dt, 1080, 560, {
          left: '50%',
          top: '51%',
          opacity: Math.min(1, enterP * 1.4) * (1 - exitP),
          transform: `translate(-50%, -50%) translate3d(0, ${ty.toFixed(1)}px, 0) scale(${driftScale.toFixed(4)})`,
          filter: motionBlur,
        });
      });
    }

    if (layout === 'split-2') {
      const visible = cards.slice(0, 2);
      return visible.map((card, idx) => {
        if (t < card.atSec) return null;
        const dt = t - card.atSec;
        const enterP = interpolate(dt, [0, 0.24], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        });
        const cx = idx === 0 ? '27.5%' : '72.5%';
        const ty = (1 - enterP) * 220;
        return renderCardFrame(card, dt, 780, 470, {
          left: cx,
          top: '52%',
          opacity: enterP,
          transform: `translate(-50%, -50%) translate3d(0, ${ty.toFixed(1)}px, 0)`,
        });
      });
    }

    // `stack-3`: Progressive 1 -> 2 -> 3 Bee Sự Thật horizontal build (existing cards shift left cleanly!)
    const activeCount = cards.filter((c) => t >= c.atSec).length;
    return cards.slice(0, 3).map((card, idx) => {
      if (t < card.atSec) return null;
      const dt = t - card.atSec;
      const enterP = interpolate(dt, [0, 0.24], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });

      // Target X positions smoothly shift left as card 2 and card 3 arrive!
      let targetX = 50;
      if (activeCount === 2) {
        targetX = idx === 0 ? 31 : 69;
      } else if (activeCount >= 3) {
        targetX = idx === 0 ? 19.5 : idx === 1 ? 50 : 80.5;
      }
      // Smooth shift transition when next card enters
      const nextCard = cards[idx + 1];
      let xPct = targetX;
      if (activeCount === 2 && idx === 0 && nextCard) {
        const sh = interpolate(t, [nextCard.atSec, nextCard.atSec + 0.22], [50, 31], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        });
        xPct = sh;
      } else if (activeCount >= 3 && idx < 2 && cards[2]) {
        const fromX = idx === 0 ? 31 : 69;
        const toX = idx === 0 ? 19.5 : 50;
        xPct = interpolate(t, [cards[2].atSec, cards[2].atSec + 0.22], [fromX, toX], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        });
      }

      const ty = (1 - enterP) * 260;
      const cardW = activeCount >= 3 ? 540 : 620;
      return renderCardFrame(card, dt, cardW, 380, {
        left: `${xPct.toFixed(2)}%`,
        top: '53%',
        opacity: enterP,
        transform: `translate(-50%, -50%) translate3d(0, ${ty.toFixed(1)}px, 0)`,
      });
    });
  };

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#0C0E14' }}>
      {/* LOCKED MACRO ENVIRONMENT (5-10s steady spatial anchor -> zero eye re-orientation!) */}
      {backdropVariant === 'blueprint-grid' ? (
        <AbsoluteFill style={{ backgroundColor: '#0A0D14' }}>
          <AbsoluteFill
            style={{
              backgroundImage:
                'linear-gradient(rgba(255,255,255,0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.06) 1px, transparent 1px)',
              backgroundSize: '48px 48px',
              transform: `scale(${(1.0 + p * 0.03).toFixed(4)})`,
            }}
          />
          <AbsoluteFill
            style={{
              background: 'radial-gradient(ellipse 80% 75% at 50% 50%, transparent 38%, rgba(5,7,11,0.82) 100%)',
            }}
          />
        </AbsoluteFill>
      ) : (
        <CinemaSurfaceBackdrop
          variant={backdropImageUrl ? 'photo-blur' : 'cinema-grain'}
          backdropImageUrl={backdropImageUrl}
          blurPx={20}
          dimOpacity={0.62}
        />
      )}

      {/* Optional Screen-Locked Top-Left Topic Pill (Bee Sự Thật spatial anchor) */}
      {topicHeader && (
        <div
          style={{
            position: 'absolute',
            left: 56,
            top: 40,
            backgroundColor: 'rgba(10, 12, 18, 0.78)',
            padding: '8px 18px',
            fontFamily: art.fontMono,
            fontSize: 16,
            fontWeight: 700,
            letterSpacing: '0.14em',
            color: '#F1F5F9',
            textTransform: 'uppercase',
          }}
        >
          {topicHeader}
        </div>
      )}

      {renderCards()}

      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
      <TransitionOverlay kind={transitionFx} />
    </AbsoluteFill>
  );
};
