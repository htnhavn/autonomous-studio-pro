/**
 * @file KineticBeatMontageStage.tsx
 * @description Framework v12.0 MagnatesMedia + Dodford High-Voltage Kinetic Beat Engine.
 *
 * Packs the exact high-retention moves seen in 6M–30M view viral essays into one reusable stage:
 * 1. Bold Per-Beat Color-Washes (`toxic-green`, `crimson-red`, `electric-blue`, `amber-gold`, `cyber-purple`, `noir-bw`)
 *    + subtle 14% scanline texture so text pops at >10:1 contrast and every beat feels electric.
 * 2. Live `<OffthreadVideo>` OR silky GPU subpixel `<Img>` per beat (0% zoompan jitter!).
 * 3. Four integrated typography-in-world modes (ZERO boring lower-thirds!):
 *    - `sweep-highlight-bar`: MagnatesMedia word-synced colored highlight bar across center footage
 *    - `giant-backdrop-word`: Oversized display word spanning screen with focus-rack & impact shake
 *    - `floating-headline-rack`: Dodford serif news headline focusing `blur(8px)->0px` over moving footage + `#FACC15` highlight wipe
 *    - `typo-spotlight`: Pure-black False Summit shock reveal where a crimson box/underline snaps onto the exact typo substring!
 * 4. Built-in per-beat explosive transitions (`rgb-glitch-tear`, `film-burn-flash`, `whip-pan-blur`, `torn-paper-rip`)
 */

import React from 'react';
import {
  AbsoluteFill,
  Easing,
  Img,
  Sequence,
  Video,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { MARKER_CLIP_PATH, useImpactMicroShake } from './TactileFX';
import { TransitionOverlay } from './TransitionOverlay';
import type { ArtDirectionTokens } from './types';

export type BeatColorWash =
  | 'clean'
  | 'toxic-green'
  | 'crimson-red'
  | 'electric-blue'
  | 'amber-gold'
  | 'cyber-purple'
  | 'noir-bw';

export type BeatTextMode =
  | 'none'
  | 'sweep-highlight-bar'
  | 'giant-backdrop-word'
  | 'floating-headline-rack'
  | 'typo-spotlight';

export interface KineticBeatItem {
  id: string;
  startSec: number;
  endSec: number;
  mediaKey?: string;
  isVideo?: boolean;
  sourceStartSec?: number;
  mediaFit?: 'cover' | 'contain';
  mediaPosition?: string;
  colorWash?: BeatColorWash;
  scanlines?: boolean;
  cameraPunch?: 'punch-in' | 'push-slow' | 'pull-out' | 'static';
  transitionIn?: string;
  transitionFx?: string;
  impactShake?: boolean;
  textMode?: BeatTextMode;
  kicker?: string;
  headline?: string;
  subline?: string;
  /** Exact substring to sweep-highlight or circle (e.g. "FANDATION" or "A") */
  highlightPhrase?: string;
  /** Optional relative seconds inside this beat when highlight/reveal triggers */
  highlightDelaySec?: number;
  /** Optional relative seconds inside this beat when punchline `subline` slams in */
  sublineDelaySec?: number;
  accentColor?: string;
  /** Optional word-level timestamps relative to beat start for sweep-highlight-bar */
  barSweepDurSec?: number;
}

export interface KineticBeatMontageStageProps {
  art: ArtDirectionTokens;
  beats: KineticBeatItem[];
  mediaUrls: Record<string, string>;
  transitionFx?: string;
  durationInFrames: number;
}

const WASH_CONFIG: Record<
  BeatColorWash,
  { filter: string; overlayBg: string; blend: React.CSSProperties['mixBlendMode']; accent: string }
> = {
  clean: {
    filter: 'contrast(1.12) saturate(1.10) brightness(1.02)',
    overlayBg: 'rgba(6, 10, 18, 0.14)',
    blend: 'normal',
    accent: '#FACC15',
  },
  'toxic-green': {
    filter: 'grayscale(100%) contrast(1.42) brightness(0.92)',
    overlayBg: 'linear-gradient(135deg, rgba(16, 185, 68, 0.66) 0%, rgba(4, 58, 22, 0.76) 100%)',
    blend: 'multiply',
    accent: '#22C55E',
  },
  'crimson-red': {
    filter: 'contrast(1.22) saturate(0.76) brightness(0.80)',
    overlayBg: 'linear-gradient(145deg, rgba(153, 27, 27, 0.34) 0%, rgba(12, 8, 12, 0.56) 100%)',
    blend: 'normal',
    accent: '#EF4444',
  },
  'electric-blue': {
    filter: 'contrast(1.18) saturate(0.86) brightness(0.84)',
    overlayBg: 'linear-gradient(145deg, rgba(15, 52, 106, 0.36) 0%, rgba(7, 12, 24, 0.56) 100%)',
    blend: 'normal',
    accent: '#38BDF8',
  },
  'amber-gold': {
    filter: 'contrast(1.18) saturate(0.88) brightness(0.82)',
    overlayBg: 'linear-gradient(145deg, rgba(56, 36, 10, 0.36) 0%, rgba(7, 9, 14, 0.56) 100%)',
    blend: 'normal',
    accent: '#FACC15',
  },
  'cyber-purple': {
    filter: 'grayscale(100%) contrast(1.38) brightness(0.90)',
    overlayBg: 'linear-gradient(135deg, rgba(168, 85, 247, 0.68) 0%, rgba(56, 12, 92, 0.80) 100%)',
    blend: 'multiply',
    accent: '#C084FC',
  },
  'noir-bw': {
    filter: 'grayscale(100%) contrast(1.48) brightness(0.86)',
    overlayBg: 'rgba(6, 8, 12, 0.24)',
    blend: 'normal',
    accent: '#FACC15',
  },
};

const isVideoPath = (url: string, explicit?: boolean): boolean => {
  if (explicit !== undefined) return explicit;
  return /\.(mp4|mov|webm|m4v)(\?|$)/i.test(url);
};

export const KineticBeatMontageStage: React.FC<KineticBeatMontageStageProps> = ({
  art,
  beats,
  mediaUrls,
  transitionFx,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const impactTimes = beats.filter((b) => b.impactShake).map((b) => b.startSec);
  const shake = useImpactMicroShake(impactTimes, 11);

  const activeBeat =
    beats.find((b) => t >= b.startSec && t < b.endSec) ??
    beats[beats.length - 1];

  if (!activeBeat) {
    return <AbsoluteFill style={{ backgroundColor: '#05070B' }} />;
  }

  const dt = Math.max(0, t - activeBeat.startSec);
  const beatDur = Math.max(0.25, activeBeat.endSec - activeBeat.startSec);
  const washKey: BeatColorWash = activeBeat.colorWash ?? 'clean';
  const wash = WASH_CONFIG[washKey] ?? WASH_CONFIG.clean;
  const accent = activeBeat.accentColor ?? wash.accent;

  const mediaUrl = activeBeat.mediaKey ? mediaUrls[activeBeat.mediaKey] ?? '' : '';
  const posterUrl = activeBeat.mediaKey ? mediaUrls[`${activeBeat.mediaKey}__poster`] ?? '' : '';
  const videoFlag = mediaUrl ? isVideoPath(mediaUrl, activeBeat.isVideo) : false;
  const isOpeningBeat = activeBeat.startSec <= 0.01;

  // Silky GPU subpixel scale: smooth forward glide on opening frame 0 (no violent reverse pop!), crisp punch on mid-shot cuts
  let scale = 1.03;
  if (activeBeat.cameraPunch === 'punch-in') {
    if (isOpeningBeat) {
      scale = interpolate(dt, [0, beatDur], [1.0, 1.06], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.quad),
      });
    } else {
      const punch = interpolate(dt, [0, 0.24], [1.08, 1.03], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      scale = punch + Math.min(0.03, dt * 0.008);
    }
  } else if (activeBeat.cameraPunch === 'pull-out') {
    scale = 1.11 - Math.min(0.06, (dt / beatDur) * 0.06);
  } else if (activeBeat.cameraPunch === 'push-slow') {
    scale = 1.02 + Math.min(0.055, dt * 0.011);
  }

  const grainIdx = Math.floor(frame / 2) % 4;
  const grainUrl = staticFile(`textures/film_grain_${grainIdx}.png`);

  // Render beat-internal transition overlay (re-centered to beat start)
  const renderBeatTransition = () => {
    const transition = activeBeat.transitionFx ?? activeBeat.transitionIn;
    if (!transition || transition === 'cut' || transition === 'none') {
      return null;
    }
    const f24 = dt * 24;
    if (transition === 'rgb-glitch-tear' && f24 <= 5.2) {
      const intensity = interpolate(f24, [0, 1.5, 4.8], [1, 0.85, 0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      const shift = Math.round(18 * intensity);
      return (
        <AbsoluteFill style={{ pointerEvents: 'none' }}>
          <div
            style={{
              position: 'absolute',
              left: -shift,
              right: shift,
              top: '32%',
              height: '24%',
              background:
                'linear-gradient(90deg, rgba(0,240,255,0.48) 0%, rgba(255,255,255,0.22) 50%, rgba(255,36,72,0.5) 100%)',
              mixBlendMode: 'screen',
              opacity: intensity,
            }}
          />
        </AbsoluteFill>
      );
    }
    if (transition === 'film-burn-flash' && f24 <= 6.2) {
      const peak = interpolate(f24, [0, 1.8, 3.0, 6.0], [0.4, 0.96, 0.65, 0], {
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
              'radial-gradient(ellipse 92% 88% at 54% 48%, rgba(255,250,235,0.95) 0%, rgba(255,152,48,0.82) 50%, rgba(220,58,20,0.5) 85%, rgba(0,0,0,0) 100%)',
          }}
        />
      );
    }
    if (transition === 'whip-pan-blur' && f24 <= 5.5) {
      const op = interpolate(f24, [0, 1.8, 5.2], [0.75, 0.45, 0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      return (
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            opacity: op,
            background:
              'linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.34) 48%, transparent 100%)',
            transform: `translateX(${((f24 / 5.5) * 90 - 45).toFixed(1)}%)`,
          }}
        />
      );
    }
    if (transition === 'torn-paper-rip' && f24 <= 6.5) {
      const p = interpolate(f24, [0, 6.2], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      return (
        <AbsoluteFill style={{ pointerEvents: 'none', overflow: 'hidden' }}>
          <div
            style={{
              position: 'absolute',
              inset: 0,
              backgroundColor: '#F3EBD8',
              transform: `translateX(${(p * 112).toFixed(1)}%)`,
              clipPath:
                'polygon(0% 0%, 92% 0%, 96% 12%, 90% 26%, 97% 41%, 91% 56%, 98% 72%, 92% 88%, 95% 100%, 0% 100%)',
              boxShadow: '18px 0 40px rgba(0,0,0,0.65)',
              opacity: 1 - p * 0.25,
            }}
          />
        </AbsoluteFill>
      );
    }
    if (['solid-matte-wipe', 'card-whip-slide', 'breath-cutout-slam'].includes(transition)) {
      return <TransitionOverlay kind={transition} startSec={activeBeat.startSec} />;
    }
    return null;
  };

  const renderTextOverlay = () => {
    const mode = activeBeat.textMode ?? 'none';
    if (mode === 'none') return null;

    if (mode === 'sweep-highlight-bar') {
      const sweepDur = activeBeat.barSweepDurSec ?? 0.42;
      const sweepP = interpolate(dt, [0.05, 0.05 + sweepDur], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      return (
        <AbsoluteFill
          style={{
            justifyContent: 'center',
            alignItems: 'center',
            padding: '0 120px 80px 120px',
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              position: 'relative',
              display: 'inline-block',
              padding: '16px 34px',
              overflow: 'hidden',
              borderRadius: 4,
            }}
          >
            {/* Clean restrained archival highlight sweep */}
            <div
              style={{
                position: 'absolute',
                left: 0,
                top: 0,
                bottom: 0,
                width: `${(sweepP * 100).toFixed(1)}%`,
                background: accent,
                boxShadow: `0 12px 32px rgba(0,0,0,0.45)`,
              }}
            />
            <div
              style={{
                position: 'relative',
                zIndex: 2,
                fontFamily: art.fontDisplay,
                fontSize: 64,
                fontWeight: 900,
                color: '#0A0D14',
                letterSpacing: '-0.02em',
                clipPath: `inset(0 ${((1 - sweepP) * 100).toFixed(1)}% 0 0)`,
              }}
            >
              {activeBeat.headline}
            </div>
          </div>
          {activeBeat.subline && dt > sweepDur * 0.65 && (
            <div
              style={{
                marginTop: 22,
                fontFamily: art.fontMono,
                fontSize: 26,
                fontWeight: 900,
                letterSpacing: '0.14em',
                color: '#F8FAFC',
                textTransform: 'uppercase',
                textShadow:
                  '0 0 2px #05070C, -2px -2px 0 #05070C, 2px -2px 0 #05070C, -2px 2px 0 #05070C, 2px 2px 0 #05070C, 0 8px 24px rgba(0,0,0,0.92)',
              }}
            >
              {activeBeat.subline}
            </div>
          )}
        </AbsoluteFill>
      );
    }

    if (mode === 'giant-backdrop-word') {
      const rackP = interpolate(dt, [0, 0.18], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const blurPx = (1 - rackP) * 12;
      const slamScale = 1.24 - 0.24 * rackP;
      const subDelay = activeBeat.sublineDelaySec ?? 0.22;
      const subP = interpolate(dt, [subDelay, subDelay + 0.18], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      return (
        <AbsoluteFill
          style={{
            justifyContent: 'center',
            alignItems: 'center',
            padding: '0 80px',
            textAlign: 'center',
            pointerEvents: 'none',
          }}
        >
          {activeBeat.kicker && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 24,
                fontWeight: 800,
                letterSpacing: '0.22em',
                color: accent,
                textTransform: 'uppercase',
                marginBottom: 14,
                textShadow:
                  '0 0 2px #05070C, -2px -2px 0 #05070C, 2px -2px 0 #05070C, -2px 2px 0 #05070C, 2px 2px 0 #05070C, 0 4px 16px rgba(0,0,0,0.95)',
              }}
            >
              {activeBeat.kicker}
            </div>
          )}
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: activeBeat.headline && activeBeat.headline.length > 14 ? 112 : 148,
              fontWeight: 900,
              lineHeight: 0.96,
              letterSpacing: '-0.03em',
              color: '#FFFFFF',
              textTransform: 'uppercase',
              transform: rackP < 1 ? `scale(${slamScale.toFixed(4)})` : undefined,
              filter: blurPx > 0.3 ? `blur(${blurPx.toFixed(1)}px)` : 'none',
              textShadow: `0 0 2px #05070C, -3px -3px 0 #05070C, 3px -3px 0 #05070C, -3px 3px 0 #05070C, 3px 3px 0 #05070C, 0 16px 44px rgba(0,0,0,0.92), 0 0 32px ${accent}44`,
            }}
          >
            {activeBeat.headline}
          </div>
          {activeBeat.subline && (
            <div
              style={{
                marginTop: 22,
                opacity: subP,
                transform: subP < 1 ? `translateY(${((1 - subP) * 16).toFixed(2)}px)` : undefined,
                color: accent,
                fontFamily: art.fontDisplay,
                fontSize: 36,
                fontWeight: 900,
                letterSpacing: '0.04em',
                textTransform: 'uppercase',
                textShadow:
                  '0 0 2px #05070C, -2px -2px 0 #05070C, 2px -2px 0 #05070C, -2px 2px 0 #05070C, 2px 2px 0 #05070C, 0 8px 24px rgba(0,0,0,0.92)',
              }}
            >
              {activeBeat.subline}
            </div>
          )}
        </AbsoluteFill>
      );
    }

    if (mode === 'floating-headline-rack') {
      const focusP = interpolate(dt, [0, 0.28], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      const blurPx = (1 - focusP) * 9;
      const hlDelay = activeBeat.highlightDelaySec ?? 0.45;
      const hlP = interpolate(dt, [hlDelay, hlDelay + 0.52], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });

      const text = activeBeat.headline ?? '';
      const phrase = activeBeat.highlightPhrase ?? '';
      const matchIdx = phrase ? text.toLowerCase().indexOf(phrase.toLowerCase()) : -1;

      return (
        <AbsoluteFill
          style={{
            justifyContent: 'center',
            alignItems: 'center',
            padding: '0 150px',
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              padding: '24px 36px',
              textAlign: 'center',
              filter: blurPx > 0.2 ? `blur(${blurPx.toFixed(1)}px)` : 'none',
              maxWidth: 1460,
            }}
          >
            {activeBeat.kicker && (
              <div
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 22,
                  fontWeight: 800,
                  letterSpacing: '0.18em',
                  color: '#FACC15',
                  textTransform: 'uppercase',
                  marginBottom: 14,
                  textShadow:
                    '0 0 2px #05070C, -2px -2px 0 #05070C, 2px -2px 0 #05070C, -2px 2px 0 #05070C, 2px 2px 0 #05070C, 0 6px 18px rgba(0,0,0,0.92)',
                }}
              >
                {activeBeat.kicker}
              </div>
            )}
            <div
              style={{
                fontFamily: art.fontSerif,
                fontSize: 72,
                fontWeight: 900,
                lineHeight: 1.14,
                color: '#F8FAFC',
                textShadow:
                  '0 0 3px #05070C, -3px -3px 0 #05070C, 3px -3px 0 #05070C, -3px 3px 0 #05070C, 3px 3px 0 #05070C, 0 12px 32px rgba(0,0,0,0.94)',
              }}
            >
              {matchIdx >= 0 ? (
                <>
                  <span>{text.slice(0, matchIdx)}</span>
                  <span style={{ position: 'relative', display: 'inline-block', padding: '0 10px' }}>
                    <span
                      style={{
                        position: 'absolute',
                        left: 0,
                        top: '8%',
                        height: '86%',
                        width: `${(hlP * 100).toFixed(1)}%`,
                        backgroundColor: accent,
                        clipPath: MARKER_CLIP_PATH,
                        zIndex: 0,
                      }}
                    />
                    <span
                      style={{
                        position: 'relative',
                        zIndex: 1,
                        color: hlP > 0.35 ? '#0B0E14' : '#F8FAFC',
                      }}
                    >
                      {text.slice(matchIdx, matchIdx + phrase.length)}
                    </span>
                  </span>
                  <span>{text.slice(matchIdx + phrase.length)}</span>
                </>
              ) : (
                text
              )}
            </div>
            {activeBeat.subline && (
              <div
                style={{
                  marginTop: 22,
                  fontFamily: art.fontMono,
                  fontSize: 22,
                  fontWeight: 700,
                  color: '#CBD5E1',
                  letterSpacing: '0.06em',
                }}
              >
                {activeBeat.subline}
              </div>
            )}
          </div>
        </AbsoluteFill>
      );
    }

    if (mode === 'typo-spotlight') {
      // Pure-black False Summit shock reveal highlighting the exact fatal typo!
      const hlDelay = activeBeat.highlightDelaySec ?? 1.1;
      const subDelay = activeBeat.sublineDelaySec ?? 2.1;
      const hlP = interpolate(dt, [hlDelay, hlDelay + 0.22], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.back(1.6)),
      });
      const subP = interpolate(dt, [subDelay, subDelay + 0.2], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });

      const headline = activeBeat.headline ?? '';
      const target = activeBeat.highlightPhrase ?? '';
      const idx = target ? headline.indexOf(target) : -1;

      return (
        <AbsoluteFill
          style={{
            backgroundColor: '#040507',
            justifyContent: 'center',
            alignItems: 'center',
            padding: '0 90px',
            textAlign: 'center',
          }}
        >
          {activeBeat.kicker && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 22,
                fontWeight: 700,
                letterSpacing: '0.24em',
                color: '#94A3B8',
                textTransform: 'uppercase',
                marginBottom: 28,
              }}
            >
              {activeBeat.kicker}
            </div>
          )}

          <div
            style={{
              fontFamily: art.fontMono,
              fontSize: 98,
              fontWeight: 900,
              letterSpacing: '0.06em',
              color: '#FFFFFF',
              lineHeight: 1.1,
            }}
          >
            {idx >= 0 ? (
              <>
                <span>{headline.slice(0, idx)}</span>
                <span
                  style={{
                    position: 'relative',
                    display: 'inline-block',
                    padding: '0 12px',
                    margin: '0 2px',
                    color: hlP > 0.2 ? '#FFFFFF' : '#FFFFFF',
                  }}
                >
                  <span
                    style={{
                      position: 'absolute',
                      inset: '-6px -4px',
                      backgroundColor: '#DC2626',
                      border: '4px solid #FCA5A5',
                      borderRadius: 10,
                      transform: `scale(${(0.4 + 0.6 * hlP).toFixed(4)})`,
                      opacity: hlP,
                      boxShadow: '0 0 44px rgba(220, 38, 38, 0.85)',
                      zIndex: 0,
                    }}
                  />
                  <span style={{ position: 'relative', zIndex: 1 }}>{target}</span>
                </span>
                <span>{headline.slice(idx + target.length)}</span>
              </>
            ) : (
              headline
            )}
          </div>

          {activeBeat.subline && (
            <div
              style={{
                marginTop: 46,
                opacity: subP,
                transform: `translateY(${((1 - subP) * 24).toFixed(1)}px) scale(${(0.94 + 0.06 * subP).toFixed(4)})`,
                fontFamily: art.fontDisplay,
                fontSize: 64,
                fontWeight: 900,
                color: '#FACC15',
                letterSpacing: '-0.01em',
                textTransform: 'uppercase',
              }}
            >
              {activeBeat.subline}
            </div>
          )}
        </AbsoluteFill>
      );
    }

    return null;
  };

  return (
    <AbsoluteFill
      style={{
        overflow: 'hidden',
        backgroundColor: '#05070B',
        transform: `translate3d(${shake.x.toFixed(1)}px, ${shake.y.toFixed(1)}px, 0)`,
      }}
    >
      {/* Active Beat Media Layer */}
      {mediaUrl && activeBeat.textMode !== 'typo-spotlight' && (
        <AbsoluteFill
          style={{
            transform: `scale(${scale.toFixed(4)})`,
            filter: wash.filter,
          }}
        >
          {videoFlag ? (
            <>
              {posterUrl && (
                <Img
                  src={posterUrl}
                  style={{
                    position: 'absolute',
                    inset: 0,
                    width: '100%',
                    height: '100%',
                    objectFit: activeBeat.mediaFit ?? 'cover',
                    objectPosition: activeBeat.mediaPosition ?? 'center',
                  }}
                />
              )}
              <Sequence from={Math.max(0, Math.round(activeBeat.startSec * fps))} layout="none">
                <Video
                  src={mediaUrl}
                  muted
                  startFrom={Math.max(1, Math.round((activeBeat.sourceStartSec ?? 0) * fps))}
                  style={{
                    position: 'relative',
                    width: '100%',
                    height: '100%',
                    objectFit: activeBeat.mediaFit ?? 'cover',
                    objectPosition: activeBeat.mediaPosition ?? 'center',
                  }}
                />
              </Sequence>
            </>
          ) : (
            <Img
              src={mediaUrl}
              style={{
                width: '100%',
                height: '100%',
                objectFit: activeBeat.mediaFit ?? 'cover',
                objectPosition: activeBeat.mediaPosition ?? 'center',
              }}
            />
          )}
        </AbsoluteFill>
      )}

      {/* MagnatesMedia Bold Color-Wash Duotone Layer */}
      {activeBeat.textMode !== 'typo-spotlight' && (
        <AbsoluteFill
          style={{
            background: wash.overlayBg,
            mixBlendMode: wash.blend,
            pointerEvents: 'none',
          }}
        />
      )}

      {/* Optional Scanlines ONLY when explicitly requested (`scanlines: true`), never forced on documentary footage */}
      {activeBeat.scanlines === true && activeBeat.textMode !== 'typo-spotlight' && (
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            backgroundImage:
              'repeating-linear-gradient(0deg, rgba(0,0,0,0.18) 0px, rgba(0,0,0,0.18) 2px, transparent 2px, transparent 5px)',
            opacity: 0.28,
          }}
        />
      )}

      {activeBeat.textMode !== 'typo-spotlight' && washKey !== 'clean' && (
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            backgroundImage: `url(${grainUrl})`,
            backgroundSize: '560px 560px',
            opacity: 0.03,
            mixBlendMode: 'overlay',
          }}
        />
      )}

      {/* Cinema Vignette */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background:
            'radial-gradient(ellipse 88% 84% at 50% 50%, rgba(0,0,0,0) 48%, rgba(0,0,0,0.62) 100%)',
        }}
      />

      {renderTextOverlay()}
      {renderBeatTransition()}
      <TransitionOverlay kind={transitionFx} />
    </AbsoluteFill>
  );
};
