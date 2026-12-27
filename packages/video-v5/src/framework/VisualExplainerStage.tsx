import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { KineticImpactFX } from './KineticImpactFX';
import { StampTitle } from './StampTitle';
import { TransitionOverlay } from './TransitionOverlay';
import type { ArtDirectionTokens, CharacterActingMotion, ImpactFxSpec, StampOverlaySpec } from './types';

export type VisualExplainerMotion = 'pop' | 'pulse' | 'shake' | 'float' | 'burn';

export interface VisualExplainerItem {
  svgKey?: string;
  lottieKey?: string;
  label: string;
  sublabel?: string;
  badge?: string;
  tone?: 'ink' | 'accent';
  count?: number;
  overlaySvgKey?: string;
  revealAtSec?: number;
  motion?: VisualExplainerMotion;
}

export interface VisualExplainerPayload {
  mode: 'equation' | 'multiply-compare' | 'metaphor-steps' | 'verdict-stamp' | 'highlight-grid';
  headline: string;
  accentWords?: string[];
  /** @diepykien twist: strike through original headline at `strikeHeadlineAtSec` and snap in `twistHeadline` */
  strikeHeadlineAtSec?: number;
  twistHeadline?: string;
  twistAccentWords?: string[];
  items: VisualExplainerItem[];
  operator?: '→' | '->' | '=';
  metric?: string;
  stamp?: string;
  stampAtSec?: number;
  stampTone?: 'red' | 'amber';
  revealAtSec?: number;
  /** `highlight-grid` mode (@diepykien ratio grid): e.g. 10 silhouettes, 3 ignite coral-orange at `highlightAtSec` */
  totalCount?: number;
  highlightCount?: number;
  highlightIndices?: number[];
  highlightAtSec?: number;
  highlightBadge?: string;
  sourceLabel?: string;
  impactFx?: ImpactFxSpec;
  surfaceVariant?: 'cinema-grain' | 'editorial-paper' | 'slate-blueprint' | 'warm-noir';
  actorMediaKey?: string;
  actorSide?: 'left' | 'right';
  actorMotion?: CharacterActingMotion;
  actorSpeech?: string;
  backdropPhotoKey?: string;
  backdropPhotoOpacity?: number;
}

interface VisualExplainerProps {
  art: ArtDirectionTokens;
  payload: VisualExplainerPayload;
  svgMarkups: Record<string, string>;
  lottieAssets?: Record<string, Record<string, unknown>>;
  mediaUrls?: Record<string, string>;
  transitionFx?: string;
  overlay?: StampOverlaySpec;
}

const snap = (t: number, start: number, duration = 0.2) =>
  interpolate(t, [start, start + duration], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

const FlowingArrow: React.FC<{ progress: number; t: number; color: string }> = ({ progress, t, color }) => {
  const dashFlow = -(t * 54);
  return (
    <svg width="144" height="64" viewBox="0 0 144 64" aria-hidden="true" style={{ flexShrink: 0, overflow: 'visible' }}>
      <path
        d="M10 32 H126"
        fill="none"
        stroke={color}
        strokeWidth="5"
        strokeLinecap="round"
        strokeDasharray="13 9"
        strokeDashoffset={dashFlow}
        opacity={progress}
      />
      <path
        d="M108 14 L130 32 L108 50"
        fill="none"
        stroke={color}
        strokeWidth="5.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        pathLength="1"
        strokeDasharray="1"
        strokeDashoffset={1 - progress}
      />
    </svg>
  );
};

const computeMicroMotion = (motion: VisualExplainerMotion | undefined, t: number, reveal: number) => {
  const dt = Math.max(0, t - reveal);
  if (motion === 'burn') {
    return {
      tx: Math.sin(dt * 34) * 2.5,
      ty: Math.cos(dt * 28) * 2.5 - Math.abs(Math.sin(dt * 6)) * 5,
      scale: 1 + Math.sin(dt * 11) * 0.045,
      rot: Math.sin(dt * 22) * 2.2,
    };
  }
  if (motion === 'shake') {
    const decay = Math.max(0.25, 1 - dt * 0.25);
    return {
      tx: Math.sin(dt * 38) * 5 * decay,
      ty: Math.cos(dt * 32) * 2 * decay,
      scale: 1,
      rot: Math.sin(dt * 30) * 3.2 * decay,
    };
  }
  if (motion === 'pulse') {
    return { tx: 0, ty: 0, scale: 1 + Math.sin(dt * 5.2) * 0.055, rot: 0 };
  }
  if (motion === 'float') {
    return { tx: 0, ty: Math.sin(dt * 3.4) * 7, scale: 1, rot: Math.sin(dt * 2.1) * 1.6 };
  }
  return { tx: 0, ty: 0, scale: 1, rot: 0 };
};

const IconGroup: React.FC<{
  item: VisualExplainerItem;
  markup?: string;
  overlayMarkup?: string;
  lottieData?: Record<string, unknown>;
  color: string;
  accent: string;
  ink: string;
  frame: number;
  fps: number;
  t: number;
  reveal: number;
  multiple: boolean;
}> = ({ item, markup, overlayMarkup, lottieData, color, accent, ink, frame, fps, t, reveal, multiple }) => {
  const count = multiple ? (item.count ?? 1) : 1;
  const size = count > 6 ? 88 : count > 3 ? 116 : 164;
  const columns = count > 6 ? Math.ceil(count / Math.ceil(count / 5)) : Math.min(count, 3);
  const localFrame = Math.max(0, frame - Math.round(reveal * fps));
  const visible = t >= reveal - 0.01;
  const sp = visible
    ? spring({ frame: localFrame, fps, config: { damping: 13, stiffness: 220, mass: 0.68 } })
    : 0;
  const micro = computeMicroMotion(item.motion, t, reveal);

  return (
    <div style={{
      width: multiple ? 540 : 350,
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      color,
      opacity: Math.min(1, sp * 1.4),
      transform: `translate3d(${micro.tx.toFixed(1)}px, ${((1 - sp) * 26 + micro.ty).toFixed(1)}px, 0) scale(${((0.82 + sp * 0.18) * micro.scale).toFixed(3)}) rotate(${micro.rot.toFixed(2)}deg)`,
    }}>
      {item.badge && (
        <div style={{
          marginBottom: 14,
          padding: '4px 16px',
          borderRadius: 6,
          backgroundColor: item.tone === 'accent' ? accent : 'rgba(56,217,245,0.16)',
          border: `2px solid ${item.tone === 'accent' ? accent : '#38D9F5'}`,
          color: item.tone === 'accent' ? '#0B0D12' : '#38D9F5',
          fontSize: 20,
          fontWeight: 900,
          letterSpacing: '0.12em',
          textTransform: 'uppercase',
        }}>
          {item.badge}
        </div>
      )}
      <div style={{
        minHeight: multiple ? 290 : 186,
        display: 'grid',
        gridTemplateColumns: `repeat(${columns}, ${size}px)`,
        justifyContent: 'center',
        alignContent: 'center',
        gap: 12,
      }}>
        {Array.from({ length: count }, (_, index) => {
          const cellStart = reveal + Math.min(index * 0.045, 0.55);
          const cellFrame = Math.max(0, frame - Math.round(cellStart * fps));
          const cellSp = t >= cellStart - 0.01
            ? spring({ frame: cellFrame, fps, config: { damping: 14, stiffness: 250, mass: 0.6 } })
            : 0;
          return (
            <div key={index} style={{
              position: 'relative',
              opacity: Math.min(1, cellSp * 1.5),
              transform: `scale(${(0.75 + 0.25 * cellSp).toFixed(3)})`,
            }}>
              <AnimatedSvgIcon
                svgMarkup={lottieData ? undefined : markup}
                lottieData={lottieData}
                size={size}
                startSec={cellStart}
                playbackRate={1.0}
                style={{ color }}
              />
              {overlayMarkup && (
                <AnimatedSvgIcon
                  svgMarkup={overlayMarkup}
                  size={size * 0.46}
                  startSec={cellStart + 0.1}
                  playbackRate={1.0}
                  style={{ position: 'absolute', top: -8, right: -4, color: accent }}
                />
              )}
            </div>
          );
        })}
      </div>
      <div style={{ marginTop: 22, fontSize: 42, fontWeight: 850, textAlign: 'center', lineHeight: 1.12, color: ink }}>
        {item.label}
      </div>
      {item.sublabel && (
        <div style={{ marginTop: 8, fontSize: 22, fontWeight: 700, color: accent, letterSpacing: '0.04em', textAlign: 'center' }}>
          {item.sublabel}
        </div>
      )}
    </div>
  );
};

const renderHighlightedLine = (
  text: string,
  accentWords: string[] | undefined,
  highlightP: number,
  accent: string,
  ink: string,
  isLight: boolean,
) => {
  const words = text.split(' ');
  return words.map((word, index) => {
    const clean = word.replace(/[^a-zA-Z0-9$%+-]/g, '').toLowerCase();
    const active = accentWords?.some((w) => {
      const target = w.replace(/[^a-zA-Z0-9$%+-]/g, '').toLowerCase();
      return target && (w.toLowerCase() === word.toLowerCase() || target === clean);
    });
    if (!active) {
      return (
        <React.Fragment key={index}>
          {index > 0 ? ' ' : ''}
          <span style={{ color: ink }}>{word}</span>
        </React.Fragment>
      );
    }
    return (
      <React.Fragment key={index}>
        {index > 0 ? ' ' : ''}
        <span style={{ position: 'relative', display: 'inline-block', padding: '0 14px', margin: '0 2px' }}>
          <span
            style={{
              position: 'absolute',
              left: 0,
              top: '6%',
              bottom: '4%',
              width: `${(highlightP * 100).toFixed(1)}%`,
              backgroundColor: accent,
              borderRadius: 8,
              zIndex: 0,
            }}
          />
          <span style={{ position: 'relative', zIndex: 1, color: isLight ? '#FFFFFF' : '#FFFFFF', textShadow: 'none' }}>
            {word}
          </span>
        </span>
      </React.Fragment>
    );
  });
};

export const VisualExplainerStage: React.FC<VisualExplainerProps> = ({
  art, payload, svgMarkups, lottieAssets = {}, mediaUrls = {}, transitionFx, overlay,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = frame / fps;
  const surface = payload.surfaceVariant ?? 'cinema-grain';
  const isLight = surface === 'editorial-paper';
  const ink = isLight ? '#141821' : (art.inkPrimary || '#F4F5F7');
  const accent = art.accentPrimary || '#FF5A1F';
  const { items, mode } = payload;
  const reveal = payload.revealAtSec ?? 0;
  const itemReveal = (item: VisualExplainerItem, index: number) =>
    item.revealAtSec ?? (mode === 'metaphor-steps' ? reveal + index * 0.65 : reveal + index * 0.14);
  const highlightP = snap(t, 0.06, 0.24);
  const colorFor = (item: VisualExplainerItem) => (item.tone === 'accent' ? accent : ink);
  const multiple = mode === 'multiply-compare';
  const stampTime = payload.stampAtSec ?? 0.65;
  const stampLocalFrame = Math.max(0, frame - Math.round(stampTime * fps));
  const stampSpring = t >= stampTime
    ? spring({ frame: stampLocalFrame, fps, config: { damping: 11, stiffness: 280, mass: 0.6 } })
    : 0;

  const strikeAt = payload.strikeHeadlineAtSec;
  const strikeP = strikeAt !== undefined ? snap(t, strikeAt, 0.2) : 0;
  const twistP = strikeAt !== undefined ? snap(t, strikeAt + 0.14, 0.22) : 0;

  // Prevent drop-slam badge from colliding with verdict-stamp center icons/metrics when centerY is omitted.
  const effectiveImpactFx: ImpactFxSpec | undefined =
    payload.impactFx?.kind === 'drop-slam' && payload.impactFx.centerY === undefined && mode === 'verdict-stamp'
      ? { ...payload.impactFx, centerY: 745 }
      : payload.impactFx;

  const stampRenderedByImpact = effectiveImpactFx?.kind === 'drop-slam' &&
    effectiveImpactFx.targetText === payload.stamp;
  const stampImpacts = [
    ...(payload.stamp ? [stampTime] : []),
    ...(overlay?.style === 'stamp-slam' && overlay.headline ? [overlay.appearAtSec ?? 0.08] : []),
  ];

  const backdropBase =
    surface === 'editorial-paper'
      ? (art.paperSurface || '#E8E3D9')
      : surface === 'slate-blueprint'
        ? '#0E1929'
        : surface === 'warm-noir'
          ? '#1A1412'
          : '#111214';
  const gridColor = isLight
    ? 'rgba(18,24,36,.065)'
    : surface === 'slate-blueprint'
      ? 'rgba(56,217,245,.075)'
      : 'rgba(255,255,255,.045)';
  const actorUrl = payload.actorMediaKey ? mediaUrls[payload.actorMediaKey] : undefined;
  const photoUrl = payload.backdropPhotoKey ? mediaUrls[payload.backdropPhotoKey] : undefined;
  const actorSide = payload.actorSide ?? 'left';

  const actorMotion = payload.actorMotion ?? 'idle-breathe';
  const actorTy =
    actorMotion === 'laugh-bounce' || actorMotion === 'hop-excited'
      ? Math.abs(Math.sin(t * 9.5)) * -18
      : actorMotion === 'panic-shake'
        ? Math.cos(t * 28) * 4
        : Math.sin(t * 2.2) * 5;
  const actorTx = actorMotion === 'panic-shake' ? Math.sin(t * 32) * 6 : 0;
  const actorRot =
    actorMotion === 'laugh-bounce'
      ? Math.sin(t * 9.5) * 4
      : actorMotion === 'panic-shake'
        ? Math.sin(t * 29) * 3
        : Math.sin(t * 1.6) * 1.8;

  const stampColor = payload.stampTone === 'amber' ? '#F5A623' : '#FF4D3D';

  const renderRubberStamp = (label: string, positionStyle: React.CSSProperties) => {
    if (t < stampTime) return null;
    const slamScale = interpolate(stampSpring, [0, 1], [1.85, 1.0]);
    return (
      <div
        style={{
          ...positionStyle,
          display: 'inline-block',
          padding: '10px 30px',
          border: `5px solid ${stampColor}`,
          borderRadius: 14,
          backgroundColor: payload.stampTone === 'amber' ? 'rgba(245,166,35,0.12)' : 'rgba(255,77,61,0.14)',
          boxShadow: `0 0 0 2px rgba(10,12,16,0.85), 0 14px 36px rgba(0,0,0,0.65)`,
          color: stampColor,
          fontSize: 54,
          fontWeight: 900,
          letterSpacing: '0.04em',
          textTransform: 'uppercase',
          whiteSpace: 'nowrap',
          opacity: Math.min(1, stampSpring * 1.5),
          transform: `translate(-50%, 0) rotate(-6deg) scale(${slamScale.toFixed(3)})`,
        }}
      >
        {label}
      </div>
    );
  };

  const renderHighlightGrid = () => {
    const item = items[0];
    if (!item) return null;
    const total = Math.max(4, Math.min(30, payload.totalCount ?? 10));
    const hlCount = Math.max(1, Math.min(total, payload.highlightCount ?? 3));
    const cols = total <= 8 ? 4 : total <= 15 ? 5 : 6;
    const hlAt = payload.highlightAtSec ?? 1.15;
    const iconSize = total <= 10 ? 116 : total <= 15 ? 96 : 78;
    const markup = item.svgKey ? svgMarkups[item.svgKey] : undefined;
    const lottieData = item.lottieKey ? lottieAssets[item.lottieKey] : undefined;

    const hlSet = new Set<number>(
      payload.highlightIndices && payload.highlightIndices.length > 0
        ? payload.highlightIndices
        : Array.from({ length: hlCount }, (_, k) =>
            Math.min(total - 1, Math.round(((k + 0.5) * total) / hlCount)),
          ),
    );
    const hlOrder = Array.from(hlSet).sort((a, b) => a - b);

    return (
      <div
        style={{
          position: 'absolute',
          top: 270,
          bottom: 185,
          left: 160,
          right: 160,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 34,
        }}
      >
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: `repeat(${cols}, ${iconSize}px)`,
            gap: total <= 10 ? 34 : 24,
            justifyContent: 'center',
            alignItems: 'center',
          }}
        >
          {Array.from({ length: total }, (_, idx) => {
            const entryStart = reveal + idx * 0.032;
            const entryFrame = Math.max(0, frame - Math.round(entryStart * fps));
            const entrySp = t >= entryStart - 0.01
              ? spring({ frame: entryFrame, fps, config: { damping: 14, stiffness: 240, mass: 0.6 } })
              : 0;

            const isHl = hlSet.has(idx);
            const hlRank = isHl ? hlOrder.indexOf(idx) : -1;
            const cellHlAt = hlAt + Math.max(0, hlRank) * 0.12;
            const hlFrame = Math.max(0, frame - Math.round(cellHlAt * fps));
            const hlSp = isHl && t >= cellHlAt
              ? spring({ frame: hlFrame, fps, config: { damping: 10, stiffness: 260, mass: 0.55 } })
              : 0;
            const lit = isHl && t >= cellHlAt;
            const cellColor = lit ? accent : '#64748B';
            const cellScale = (0.78 + 0.22 * entrySp) * (lit ? 1.0 + hlSp * 0.16 + Math.sin((t - cellHlAt) * 10) * 0.03 : 1.0);
            const cellShake = lit ? Math.sin((t - cellHlAt) * 30) * 2.2 : 0;

            return (
              <div
                key={idx}
                style={{
                  opacity: Math.min(1, entrySp * 1.4) * (lit ? 1 : t >= hlAt ? 0.45 : 0.85),
                  transform: `translate3d(${cellShake.toFixed(1)}px, 0, 0) scale(${cellScale.toFixed(3)})`,
                  filter: lit ? `drop-shadow(0 0 18px ${accent}88)` : 'none',
                  display: 'flex',
                  justifyContent: 'center',
                  alignItems: 'center',
                }}
              >
                <AnimatedSvgIcon
                  svgMarkup={lottieData ? undefined : markup}
                  lottieData={lottieData}
                  size={iconSize}
                  startSec={entryStart}
                  playbackRate={1.0}
                  style={{ color: cellColor }}
                />
              </div>
            );
          })}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 28, marginTop: 8 }}>
          <div style={{ fontSize: 38, fontWeight: 850, color: ink, opacity: snap(t, reveal + 0.15, 0.2) }}>
            {item.label}
          </div>
          {payload.highlightBadge && t >= hlAt && (
            <div
              style={{
                padding: '8px 24px',
                borderRadius: 10,
                backgroundColor: accent,
                color: '#FFFFFF',
                fontSize: 34,
                fontWeight: 900,
                letterSpacing: '0.02em',
                opacity: snap(t, hlAt, 0.18),
                transform: `scale(${(0.88 + 0.12 * snap(t, hlAt, 0.18)).toFixed(3)})`,
              }}
            >
              {payload.highlightBadge}
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <KineticImpactFX art={art} spec={effectiveImpactFx} stampAtSec={stampImpacts}>
      <AbsoluteFill style={{ color: ink, fontFamily: art.fontDisplay, overflow: 'hidden' }}>
        <CinemaSurfaceBackdrop variant={isLight ? 'paper-grain' : 'cinema-grain'} baseColor={backdropBase} />
        {photoUrl && (
          <AbsoluteFill style={{ pointerEvents: 'none' }}>
            <Img
              src={photoUrl}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                opacity: payload.backdropPhotoOpacity ?? 0.28,
                filter: isLight ? 'grayscale(0.45) contrast(1.06)' : 'contrast(1.12) saturate(0.85) brightness(0.75)',
                transform: `scale(${(1.02 + (frame / Math.max(1, durationInFrames)) * 0.045).toFixed(4)})`,
              }}
            />
            <AbsoluteFill
              style={{
                background: isLight
                  ? 'radial-gradient(ellipse 84% 78% at 50% 50%, rgba(232,227,217,0.52) 0%, rgba(232,227,217,0.88) 100%)'
                  : 'radial-gradient(ellipse 84% 78% at 50% 50%, rgba(14,16,22,0.45) 0%, rgba(10,12,16,0.84) 100%)',
              }}
            />
          </AbsoluteFill>
        )}
        {/* Crisp @diepykien drafting grid */}
        <AbsoluteFill style={{
          backgroundImage: `linear-gradient(${gridColor} 1px, transparent 1px), linear-gradient(90deg, ${gridColor} 1px, transparent 1px)`,
          backgroundSize: '72px 72px',
          pointerEvents: 'none',
        }} />

        {/* Headline + @diepykien orange highlight wipe + optional red strikethrough twist */}
        <div style={{
          position: 'absolute',
          top: payload.twistHeadline ? 76 : 98,
          left: 140,
          right: 140,
          textAlign: 'center',
        }}>
          <div style={{
            position: 'relative',
            display: 'inline-block',
            fontSize: 76,
            fontWeight: 900,
            lineHeight: 1.08,
            letterSpacing: '-0.035em',
            opacity: strikeAt !== undefined ? interpolate(strikeP, [0, 1], [1, 0.48]) : 1,
          }}>
            {renderHighlightedLine(payload.headline, payload.accentWords, highlightP, accent, ink, isLight)}
            {strikeAt !== undefined && strikeP > 0.01 && (
              <div
                style={{
                  position: 'absolute',
                  left: '-2%',
                  top: '52%',
                  height: 8,
                  width: `${(strikeP * 104).toFixed(1)}%`,
                  backgroundColor: '#FF3B30',
                  borderRadius: 4,
                  transform: 'rotate(-1.2deg)',
                  boxShadow: '0 0 18px rgba(255,59,48,0.65)',
                }}
              />
            )}
          </div>
          {payload.twistHeadline && strikeAt !== undefined && t >= strikeAt + 0.1 && (
            <div style={{
              marginTop: 14,
              fontSize: 64,
              fontWeight: 900,
              letterSpacing: '-0.03em',
              opacity: twistP,
              transform: `translateY(${((1 - twistP) * 18).toFixed(1)}px)`,
            }}>
              {renderHighlightedLine(
                payload.twistHeadline,
                payload.twistAccentWords ?? [payload.twistHeadline.split(' ')[0]],
                twistP,
                accent,
                ink,
                isLight,
              )}
            </div>
          )}
        </div>

        {mode === 'highlight-grid' ? (
          renderHighlightGrid()
        ) : mode === 'verdict-stamp' ? (
          <div style={{
            position: 'absolute',
            left: actorUrl && actorSide === 'left' ? 390 : 180,
            right: actorUrl && actorSide === 'right' ? 390 : 180,
            top: payload.twistHeadline ? 330 : 290,
            height: 450,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 92,
          }}>
            {items[0] && (
              <IconGroup
                item={items[0]}
                markup={items[0].svgKey ? svgMarkups[items[0].svgKey] : undefined}
                overlayMarkup={items[0].overlaySvgKey ? svgMarkups[items[0].overlaySvgKey] : undefined}
                lottieData={items[0].lottieKey ? lottieAssets[items[0].lottieKey] : undefined}
                color={colorFor(items[0])}
                accent={accent}
                ink={ink}
                frame={frame}
                fps={fps}
                t={t}
                reveal={itemReveal(items[0], 0)}
                multiple={false}
              />
            )}
            <div style={{ position: 'relative', minWidth: 500, textAlign: 'center', paddingBottom: 104 }}>
              <div style={{
                fontSize: 136,
                fontWeight: 900,
                letterSpacing: '-0.055em',
                lineHeight: 1,
                opacity: snap(t, reveal),
              }}>
                {payload.metric}
              </div>
              {payload.stamp && !stampRenderedByImpact && renderRubberStamp(payload.stamp, {
                position: 'absolute',
                top: 'calc(100% - 62px)',
                left: '50%',
              })}
            </div>
          </div>
        ) : (
          <div style={{
            position: 'absolute',
            top: payload.twistHeadline ? 325 : 290,
            bottom: 205,
            left: actorUrl && actorSide === 'left' ? 360 : 140,
            right: actorUrl && actorSide === 'right' ? 360 : 140,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: multiple ? 68 : 28,
          }}>
            {items.map((item, index) => {
              const at = itemReveal(item, index);
              return (
                <React.Fragment key={index}>
                  {index > 0 && (multiple ? (
                    <div style={{ width: 2, height: 330, background: isLight ? 'rgba(18,24,36,.22)' : 'rgba(255,255,255,.18)' }} />
                  ) : payload.operator === '=' && mode === 'equation' ? (
                    <div style={{ width: 144, textAlign: 'center', fontSize: 92, fontWeight: 900, color: accent, opacity: snap(t, at) }}>=</div>
                  ) : (
                    <FlowingArrow progress={snap(t, at, 0.22)} t={t} color={accent} />
                  ))}
                  <IconGroup
                    item={item}
                    markup={item.svgKey ? svgMarkups[item.svgKey] : undefined}
                    overlayMarkup={item.overlaySvgKey ? svgMarkups[item.overlaySvgKey] : undefined}
                    lottieData={item.lottieKey ? lottieAssets[item.lottieKey] : undefined}
                    color={colorFor(item)}
                    accent={accent}
                    ink={ink}
                    frame={frame}
                    fps={fps}
                    t={t}
                    reveal={at}
                    multiple={multiple}
                  />
                </React.Fragment>
              );
            })}
            {payload.stamp && !stampRenderedByImpact && renderRubberStamp(payload.stamp, {
              position: 'absolute',
              bottom: -24,
              left: '50%',
            })}
          </div>
        )}

        {/* Optional legacy actor co-star */}
        {actorUrl && (
          <div
            style={{
              position: 'absolute',
              bottom: 118,
              ...(actorSide === 'left' ? { left: 48 } : { right: 48 }),
              width: 310,
              height: 310,
              transform: `translate3d(${actorTx.toFixed(1)}px, ${actorTy.toFixed(1)}px, 0) rotate(${actorRot.toFixed(2)}deg)`,
              filter: isLight ? 'drop-shadow(0 14px 28px rgba(15,20,30,0.22))' : 'drop-shadow(0 18px 36px rgba(0,0,0,0.62))',
              pointerEvents: 'none',
            }}
          >
            {payload.actorSpeech && (
              <div
                style={{
                  position: 'absolute',
                  top: -54,
                  left: '50%',
                  transform: 'translateX(-50%)',
                  color: accent,
                  fontSize: 32,
                  fontWeight: 900,
                  whiteSpace: 'nowrap',
                  opacity: snap(t, 0.15, 0.18),
                }}
              >
                “{payload.actorSpeech}”
              </div>
            )}
            <Img src={actorUrl} style={{ width: '100%', height: '100%', objectFit: 'contain' }} />
          </div>
        )}

        {payload.sourceLabel && (
          <div style={{
            position: 'absolute',
            ...(actorUrl && actorSide === 'left' ? { right: 90, textAlign: 'right' as const } : { left: 90 }),
            top: 857,
            color: isLight ? '#475569' : art.inkMuted,
            fontSize: 24,
            fontFamily: art.fontMono,
            fontWeight: 500,
          }}>{payload.sourceLabel}</div>
        )}
        {transitionFx && <TransitionOverlay kind={transitionFx} />}
        {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
      </AbsoluteFill>
    </KineticImpactFX>
  );
};
