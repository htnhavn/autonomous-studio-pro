/**
 * @file PaperCutoutPuppetStage.tsx
 * @description Stack-3 Full Animated Paper-Cutout Puppet Theater Stage (v23.0).
 *
 * Full puppet storytelling on top of scenic/documentary backgrounds:
 *   - 3-Layer 2.5D Diorama Parallax:
 *       Layer 1 (Background @ 0.55x pan) + Layer 2 (Midground Puppets/Houses @ 1.0x)
 *       + Layer 3 (Foreground Framing Cutouts `foregroundLayers` @ 1.65x)!
 *   - Cinematic In-Scene Camera Rig (`cameraKeyframes`: zoom, focusXPct, focusYPct, tiltDeg,
 *     transition: 'glide' | 'cut') so a single scene cuts from wide -> wolf close-up -> crisis wide
 *     while headlines/stamps/captions remain pinned 1:1 to native pixels (ZERO zoom text-jitter!).
 *   - Dynamic Weather & Dramatic Lighting (`weather`: sunny-clouds | storm-clouds | rain-storm,
 *     `stormDarkenAtSec`, `lightningAtSec` forked sky flash).
 *   - Progressive Setpiece Build-Up (`buildAtSec`, `buildDurSec`) with 12fps bottom-to-top
 *     foundation reveal + automatic construction dust puffs!
 *   - Speech-Synced Puppet Motion (`speakSync: true` driven by real WhisperX/Gemini `captionWords`).
 *   - Articulated Attached Props (`attachedProp`: swinging cutout tool/prop or crisp paper placard).
 *   - Physical Story FX (`wind-gust`, `flying-straw`, `flying-sticks`, `brick-clang`, `smoke-puff`,
 *     `money-rain`, `spark-burst`) + comic onomatopoeia popups (`sfxPops`).
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { KineticImpactFX } from './KineticImpactFX';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import { TransitionOverlay } from './TransitionOverlay';
import type { ArtDirectionTokens, CaptionWordItem, ImpactFxSpec, StampOverlaySpec } from './types';

export type PuppetMicroMotion =
  | 'calm-breathe'
  | 'talk-nod'
  | 'shock-jolt'
  | 'smug-lean'
  | 'float-prop'
  | 'walk-hop'
  | 'huff-puff'
  | 'tremble-collapse'
  | 'excited-bounce'
  | 'dramatic-point'
  | 'musical-jam';

export interface PuppetExpressionBeat {
  atSec: number;
  mediaKey: string;
  /** v25.0 Multi-pose flipbook cycling (e.g. 2-6 Perchance poses swapped at 2-6 fps for fluid puppet life!) */
  poseCycleKeys?: string[];
  poseCycleFps?: number;
  /** When true, poseCycleKeys cycles actively during speech and rests on frame 0 in pauses */
  cycleOnSpeakOnly?: boolean;
  motion?: PuppetMicroMotion;
  /** When true, puppet talks/nods ONLY while spoken captionWords are active (calms on pauses!) */
  speakSync?: boolean;
  tag?: string;
  tagTone?: 'ink' | 'accent' | 'amber';
  /** Auto-dismiss floating badge after N seconds (v24.0 default 2.2s — intro-only, zero clutter!) */
  tagDurationSec?: number;
  /** Opt-in only if a concept tag genuinely must stay visible past introduction */
  persistTag?: boolean;
}

export interface PuppetMotionKeyframe {
  atSec: number;
  xPct?: number;
  bottomPx?: number;
  rotDeg?: number;
  scale?: number;
  flipX?: boolean;
  opacity?: number;
}

export interface PuppetAttachedPropSpec {
  mediaKey?: string;
  /** Free Iconify/SMIL animated SVG key from svgAutoHydrate */
  svgKey?: string;
  /** Free 60fps Lottie JSON key from lottieAutoHydrate */
  lottieKey?: string;
  /** Crisp paper placard held beside the puppet (never mangled by image AI!) */
  placardText?: string;
  placardTone?: 'cream' | 'red' | 'amber' | 'dark';
  xOffsetPx: number;
  yOffsetPx: number;
  sizePx?: number;
  swingDeg?: number;
  swingSpeed?: number;
  activeFromSec?: number;
  activeUntilSec?: number;
  pivotOrigin?: string;
}

export interface PuppetFloatingPropSpec {
  svgKey?: string;
  lottieKey?: string;
  mediaKey?: string;
  xPct: number;
  yPx: number;
  sizePx?: number;
  atSec?: number;
  durationSec?: number;
  motion?: 'float' | 'rise' | 'pop-spin' | 'orbit';
  rotateDeg?: number;
}

export interface PuppetActorSpec {
  id: string;
  role?: 'character' | 'prop' | 'setpiece';
  xPct: number;
  bottomPx?: number;
  heightPx?: number;
  restTiltDeg?: number;
  flipX?: boolean;
  zIndex?: number;
  enterAtSec?: number;
  enterFrom?: 'bottom' | 'left' | 'right' | 'pop';
  /** Progressive bottom-to-top build-up reveal for houses/setpieces with construction dust! */
  buildAtSec?: number;
  buildDurSec?: number;
  nameTag?: string;
  /** Auto-dismiss nameTag after intro window (v24.0 default 2.4s so screen stays clean!) */
  nameTagDurationSec?: number;
  persistNameTag?: boolean;
  /** Optional articulated swinging prop or crisp paper placard */
  attachedProp?: PuppetAttachedPropSpec;
  /** Optional multi-point stage choreography (walks, lunges, collapses, fly-aways!) */
  keyframes?: PuppetMotionKeyframe[];
  expressions: PuppetExpressionBeat[];
}

export interface PuppetCameraKeyframe {
  atSec: number;
  /** 1.0 = full wide stage, 1.35 = medium focus, 1.65 = dramatic close-up */
  zoom?: number;
  /** Horizontal stage focus point in % (50 = center, 25 = left, 75 = right) */
  focusXPct?: number;
  /** Vertical stage focus point in % (50 = center, 62 = lower puppet faces) */
  focusYPct?: number;
  /** Subtle Dutch tilt in degrees (e.g. -2.5 during storm/crisis) */
  tiltDeg?: number;
  /** 'cut' = crisp instant angle change, 'glide' = smooth cubic camera move */
  transition?: 'glide' | 'cut';
}

export interface PuppetForegroundLayerSpec {
  mediaKey: string;
  xPct: number;
  bottomPx?: number;
  heightPx?: number;
  /** Parallax speed multiplier vs midground (default 1.65 for rich 2.5D diorama depth) */
  parallaxFactor?: number;
  flipX?: boolean;
  opacity?: number;
  blurPx?: number;
}

export interface PuppetStoryFxSpec {
  kind:
    | 'wind-gust'
    | 'flying-straw'
    | 'flying-sticks'
    | 'brick-clang'
    | 'smoke-puff'
    | 'money-rain'
    | 'spark-burst';
  atSec: number;
  durationSec?: number;
  originXPct?: number;
  originYPx?: number;
  direction?: 'right' | 'left';
}

export interface PuppetSfxPopSpec {
  text: string;
  atSec: number;
  durationSec?: number;
  xPct: number;
  yPx: number;
  tone?: 'red' | 'amber' | 'cyan';
  rotateDeg?: number;
}

export interface PaperCutoutPuppetPayload {
  backdrop?: 'warm-craft' | 'velvet-theater' | 'blueprint-paper';
  /** Full scenic/documentary background image behind the paper-cutout puppet stage */
  backdropImageKey?: string;
  backdropCamera?: 'slow-zoom' | 'pan-right' | 'pan-left' | 'static';
  /** Subtle dark/warm veil over documentary backdrop so white-rimmed paper puppets pop cleanly */
  backdropDim?: number;
  /** v23.0 Dynamic atmospheric weather layer */
  weather?: 'none' | 'sunny-clouds' | 'storm-clouds' | 'rain-storm';
  /** Smoothly darken the sky into a menacing storm starting at this second */
  stormDarkenAtSec?: number;
  /** Trigger crisp forked sky lightning flashes at these timestamps */
  lightningAtSec?: number[];
  /** v23.0 3-Layer 2.5D foreground framing cutouts (grass, fence, desk edges) */
  foregroundLayers?: PuppetForegroundLayerSpec[];
  /** v23.0 Cinematic in-scene camera cuts & zooms (wide -> closeup -> tilt -> wide) */
  cameraKeyframes?: PuppetCameraKeyframe[];
  /** Shake the entire stage camera at these seconds (e.g. house blown away or brick impact) */
  cameraShakeAtSec?: number[];
  headline?: string;
  accentWords?: string[];
  strikeHeadlineAtSec?: number;
  twistHeadline?: string;
  twistAccentWords?: string[];
  stamp?: string;
  stampAtSec?: number;
  stampTone?: 'red' | 'amber';
  stampXPct?: number;
  stampYPct?: number;
  connector?: {
    fromXPct: number;
    toXPct: number;
    yPx?: number;
    label?: string;
    appearAtSec?: number;
  };
  storyFx?: PuppetStoryFxSpec[];
  floatingProps?: PuppetFloatingPropSpec[];
  sfxPops?: PuppetSfxPopSpec[];
  sourceLabel?: string;
  actors: PuppetActorSpec[];
  impactFx?: ImpactFxSpec;
}

interface PaperCutoutPuppetStageProps {
  art: ArtDirectionTokens;
  payload: PaperCutoutPuppetPayload;
  mediaUrls: Record<string, string>;
  svgMarkups?: Record<string, string>;
  lottieAssets?: Record<string, Record<string, unknown>>;
  captionWords?: CaptionWordItem[];
  transitionFx?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

const snap = (t: number, start: number, duration = 0.2) =>
  interpolate(t, [start, start + duration], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

const evalKeyframes = (
  actor: PuppetActorSpec,
  t: number,
): { xPct: number; bottomPx: number; rotDeg: number; scale: number; flipX: boolean; opacity: number; speedX: number } => {
  const base = {
    xPct: actor.xPct,
    bottomPx: actor.bottomPx ?? (actor.role === 'prop' ? 215 : actor.role === 'setpiece' ? 132 : 138),
    rotDeg: actor.restTiltDeg ?? 0,
    scale: 1.0,
    flipX: Boolean(actor.flipX),
    opacity: 1.0,
    speedX: 0,
  };
  const kfs = actor.keyframes;
  if (!kfs || kfs.length === 0) return base;

  const sorted = [...kfs].sort((a, b) => a.atSec - b.atSec);
  // Build resolved cumulative states
  const resolved: Array<{ atSec: number; xPct: number; bottomPx: number; rotDeg: number; scale: number; flipX: boolean; opacity: number }> = [];
  let cur = { ...base };
  for (const kf of sorted) {
    cur = {
      xPct: kf.xPct ?? cur.xPct,
      bottomPx: kf.bottomPx ?? cur.bottomPx,
      rotDeg: kf.rotDeg ?? cur.rotDeg,
      scale: kf.scale ?? cur.scale,
      flipX: kf.flipX ?? cur.flipX,
      opacity: kf.opacity ?? cur.opacity,
      speedX: 0,
    };
    resolved.push({ atSec: kf.atSec, ...cur });
  }

  if (t <= resolved[0].atSec) {
    return { ...resolved[0], speedX: 0 };
  }
  const last = resolved[resolved.length - 1];
  if (t >= last.atSec) {
    return { ...last, speedX: 0 };
  }

  for (let i = 0; i < resolved.length - 1; i++) {
    const a = resolved[i];
    const b = resolved[i + 1];
    if (t >= a.atSec && t <= b.atSec) {
      const span = Math.max(0.001, b.atSec - a.atSec);
      const rawP = (t - a.atSec) / span;
      const p = Easing.inOut(Easing.cubic)(rawP);
      const dx = Math.abs(b.xPct - a.xPct);
      return {
        xPct: a.xPct + (b.xPct - a.xPct) * p,
        bottomPx: a.bottomPx + (b.bottomPx - a.bottomPx) * p,
        rotDeg: a.rotDeg + (b.rotDeg - a.rotDeg) * p,
        scale: a.scale + (b.scale - a.scale) * p,
        flipX: rawP < 0.5 ? a.flipX : b.flipX,
        opacity: a.opacity + (b.opacity - a.opacity) * p,
        speedX: dx / span,
      };
    }
  }
  return { ...last, speedX: 0 };
};

const evalCamera = (
  kfs: PuppetCameraKeyframe[] | undefined,
  t: number,
): { zoom: number; panXPx: number; panYPx: number; tiltDeg: number } => {
  if (!kfs || kfs.length === 0) {
    return { zoom: 1.0, panXPx: 0, panYPx: 0, tiltDeg: 0 };
  }
  const sorted = [...kfs].sort((a, b) => a.atSec - b.atSec);
  const resolved: Array<{
    atSec: number;
    zoom: number;
    focusXPct: number;
    focusYPct: number;
    tiltDeg: number;
    transition: 'glide' | 'cut';
  }> = [];
  let cur = { zoom: 1.0, focusXPct: 50, focusYPct: 52, tiltDeg: 0 };
  for (const kf of sorted) {
    cur = {
      zoom: kf.zoom ?? cur.zoom,
      focusXPct: kf.focusXPct ?? cur.focusXPct,
      focusYPct: kf.focusYPct ?? cur.focusYPct,
      tiltDeg: kf.tiltDeg ?? cur.tiltDeg,
    };
    resolved.push({
      atSec: kf.atSec,
      ...cur,
      transition: kf.transition ?? 'glide',
    });
  }

  const toPan = (zoom: number, fx: number, fy: number, tiltDeg: number) => ({
    zoom,
    panXPx: ((50 - fx) / 100) * 1920 * (zoom > 1.01 ? zoom * 0.65 : 0.45),
    panYPx: ((52 - fy) / 100) * 1080 * (zoom > 1.01 ? zoom * 0.55 : 0.35),
    tiltDeg,
  });

  if (t <= resolved[0].atSec) {
    const r = resolved[0];
    return toPan(r.zoom, r.focusXPct, r.focusYPct, r.tiltDeg);
  }
  const last = resolved[resolved.length - 1];
  if (t >= last.atSec) {
    return toPan(last.zoom, last.focusXPct, last.focusYPct, last.tiltDeg);
  }
  for (let i = 0; i < resolved.length - 1; i++) {
    const a = resolved[i];
    const b = resolved[i + 1];
    if (t >= a.atSec && t <= b.atSec) {
      if (b.transition === 'cut') {
        return toPan(a.zoom, a.focusXPct, a.focusYPct, a.tiltDeg);
      }
      const rawP = (t - a.atSec) / Math.max(0.001, b.atSec - a.atSec);
      const p = Easing.inOut(Easing.cubic)(rawP);
      return toPan(
        a.zoom + (b.zoom - a.zoom) * p,
        a.focusXPct + (b.focusXPct - a.focusXPct) * p,
        a.focusYPct + (b.focusYPct - a.focusYPct) * p,
        a.tiltDeg + (b.tiltDeg - a.tiltDeg) * p,
      );
    }
  }
  return toPan(last.zoom, last.focusXPct, last.focusYPct, last.tiltDeg);
};

export const PaperCutoutPuppetStage: React.FC<PaperCutoutPuppetStageProps> = ({
  art,
  payload,
  mediaUrls,
  svgMarkups = {},
  lottieAssets = {},
  captionWords,
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const pShot = frame / Math.max(1, durationInFrames - 1);
  // Tactile 12fps stop-motion clock for authentic hand-crafted paper puppet feel
  const t12 = Math.floor(t * 12) / 12;

  // Speech-sync detector from real caption word timestamps (puppets talk ONLY on spoken syllables!)
  const hasWords = Array.isArray(captionWords) && captionWords.length > 0;
  const isSpeakingNow = hasWords
    ? captionWords.some((w) => t >= w.startSec - 0.04 && t <= w.endSec + 0.06)
    : true;

  // v23.0 Cinematic camera rig (cut/glide zoom + focus pan + Dutch tilt)
  const cam = evalCamera(payload.cameraKeyframes, t);

  // Storm darkening progression & forked lightning flashes
  const stormDarkP =
    payload.stormDarkenAtSec !== undefined
      ? interpolate(t, [payload.stormDarkenAtSec, payload.stormDarkenAtSec + 1.15], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })
      : 0;
  let lightningFlash = 0;
  for (const lAt of payload.lightningAtSec ?? []) {
    const dt = t - lAt;
    if (dt >= 0 && dt < 0.06) lightningFlash = Math.max(lightningFlash, 0.85);
    else if (dt >= 0.1 && dt < 0.2) lightningFlash = Math.max(lightningFlash, 0.55 * (1 - (dt - 0.1) / 0.1));
  }

  const backdrop = payload.backdrop ?? 'warm-craft';
  const bgImgUrl = payload.backdropImageKey ? mediaUrls[payload.backdropImageKey] : undefined;
  const isLight = !bgImgUrl && backdrop === 'warm-craft';
  const baseColor =
    backdrop === 'warm-craft'
      ? '#E8E0D2'
      : backdrop === 'blueprint-paper'
        ? '#122033'
        : '#15171E';
  const ink = isLight ? '#181B22' : '#FAF6EE';
  const accent = art.accentPrimary || '#E54D2E';
  const stageFloorColor = isLight
    ? 'rgba(24, 27, 34, 0.08)'
    : backdrop === 'blueprint-paper'
      ? 'rgba(56, 217, 245, 0.08)'
      : 'rgba(255, 255, 255, 0.05)';
  const outlineShadow = isLight
    ? '0 2px 0 rgba(255,255,255,0.65)'
    : '-3px -3px 0 #0A0C10, 3px -3px 0 #0A0C10, -3px 3px 0 #0A0C10, 3px 3px 0 #0A0C10, 0 10px 26px rgba(0,0,0,0.85)';

  // Camera shake on dramatic story beats (e.g. house blown away / brick collision)
  let camShakeX = 0;
  let camShakeY = 0;
  for (const sAt of payload.cameraShakeAtSec ?? []) {
    const dt = t - sAt;
    if (dt >= 0 && dt < 0.75) {
      const env = Math.max(0, 1 - dt / 0.75);
      camShakeX += Math.sin(dt * 52) * 14 * env;
      camShakeY += Math.cos(dt * 44) * 10 * env;
    }
  }

  // Smooth scenic/documentary background camera motion (decoupled from 1:1 text!)
  const bgCam = payload.backdropCamera ?? 'slow-zoom';
  const bgScale = bgCam === 'slow-zoom' ? 1.03 + pShot * 0.055 : 1.08;
  const bgTx =
    bgCam === 'pan-right'
      ? interpolate(pShot, [0, 1], [-32, 32])
      : bgCam === 'pan-left'
        ? interpolate(pShot, [0, 1], [32, -32])
        : 0;

  const highlightP = snap(t, 0.08, 0.25);
  const strikeAt = payload.strikeHeadlineAtSec;
  const strikeP = strikeAt !== undefined ? snap(t, strikeAt, 0.22) : 0;
  const twistP = strikeAt !== undefined ? snap(t, strikeAt + 0.14, 0.24) : 0;

  const stampAt = payload.stampAtSec ?? 1.2;
  const stampLocalFrame = Math.max(0, frame - Math.round(stampAt * fps));
  const stampSpring =
    payload.stamp && t >= stampAt
      ? spring({ frame: stampLocalFrame, fps, config: { damping: 12, stiffness: 260, mass: 0.65 } })
      : 0;
  const stampImpacts = [
    ...(payload.stamp ? [stampAt] : []),
    ...(overlay?.style === 'stamp-slam' && overlay.headline ? [overlay.appearAtSec ?? 0.08] : []),
  ];

  const renderHeadlineWords = (text: string, accents: string[] | undefined, hlP: number) =>
    text.split(' ').map((word, idx) => {
      const clean = word.replace(/[^a-zA-Z0-9\u00C0-\u1EF9$%+-]/g, '').toLowerCase();
      const isAcc = accents?.some((w) => {
        const tw = w.replace(/[^a-zA-Z0-9\u00C0-\u1EF9$%+-]/g, '').toLowerCase();
        return tw && (w.toLowerCase() === word.toLowerCase() || tw === clean);
      });
      if (!isAcc) {
        return (
          <React.Fragment key={idx}>
            {idx > 0 ? ' ' : ''}
            <span style={{ color: ink }}>{word}</span>
          </React.Fragment>
        );
      }
      return (
        <React.Fragment key={idx}>
          {idx > 0 ? ' ' : ''}
          <span style={{ position: 'relative', display: 'inline-block', padding: '0 14px', margin: '0 2px' }}>
            <span
              style={{
                position: 'absolute',
                left: 0,
                top: '8%',
                bottom: '4%',
                width: `${(hlP * 100).toFixed(1)}%`,
                backgroundColor: accent,
                borderRadius: 6,
                zIndex: 0,
              }}
            />
            <span style={{ position: 'relative', zIndex: 1, color: '#FFFFFF', textShadow: 'none' }}>{word}</span>
          </span>
        </React.Fragment>
      );
    });

  const renderStoryFx = (fx: PuppetStoryFxSpec, fxIdx: number) => {
    const dur = fx.durationSec ?? 1.4;
    const dt = t - fx.atSec;
    if (dt < 0 || dt > dur) return null;
    const p = dt / dur;
    const dir = fx.direction === 'left' ? -1 : 1;
    const ox = ((fx.originXPct ?? 38) / 100) * 1920;
    const oy = fx.originYPx ?? 540;

    if (fx.kind === 'wind-gust') {
      const fade = Math.sin(Math.min(1, p) * Math.PI);
      return (
        <svg
          key={`fx-${fxIdx}`}
          width="1920"
          height="1080"
          viewBox="0 0 1920 1080"
          style={{ position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 9 }}
        >
          {[0, 1, 2, 3].map((lane) => {
            const yOff = (lane - 1.5) * 62;
            const travel = p * 920 * dir;
            const len = 240 + lane * 45;
            const xStart = ox + travel * (0.7 + lane * 0.12);
            const y0 = oy + yOff;
            const pathD = `M ${xStart} ${y0} Q ${xStart + len * 0.5 * dir} ${y0 - 26} ${xStart + len * dir} ${y0 + 10} T ${xStart + len * 1.35 * dir} ${y0 - 18}`;
            return (
              <path
                key={lane}
                d={pathD}
                fill="none"
                stroke="#FAF6EE"
                strokeWidth={9 - lane}
                strokeLinecap="round"
                opacity={fade * (0.85 - lane * 0.12)}
                style={{ filter: 'drop-shadow(0 4px 8px rgba(0,0,0,0.45))' }}
              />
            );
          })}
        </svg>
      );
    }

    if (fx.kind === 'flying-straw' || fx.kind === 'flying-sticks') {
      const isStraw = fx.kind === 'flying-straw';
      const pieceCol = isStraw ? '#EAB308' : '#92400E';
      const pieceStroke = isStraw ? '#713F12' : '#451A03';
      return (
        <AbsoluteFill key={`fx-${fxIdx}`} style={{ pointerEvents: 'none', zIndex: 9 }}>
          {Array.from({ length: 14 }, (_, k) => {
            const seed = (k * 37 + 13) % 100;
            const delay = (k % 5) * 0.06;
            const lp = Math.max(0, Math.min(1, (dt - delay) / Math.max(0.2, dur - delay)));
            if (lp <= 0) return null;
            const x = ox + lp * (680 + seed * 6) * dir;
            const y = oy + (seed - 50) * 5.2 - Math.sin(lp * Math.PI) * (90 + (seed % 40) * 3);
            const rot = (seed * 7 + lp * 540) * dir;
            const op = lp < 0.8 ? 1 : (1 - lp) * 5;
            return (
              <div
                key={k}
                style={{
                  position: 'absolute',
                  left: x,
                  top: y,
                  width: isStraw ? 46 : 64,
                  height: isStraw ? 9 : 14,
                  borderRadius: 4,
                  backgroundColor: pieceCol,
                  border: `2.5px solid ${pieceStroke}`,
                  boxShadow: '0 4px 10px rgba(0,0,0,0.35)',
                  opacity: op,
                  transform: `rotate(${rot.toFixed(0)}deg)`,
                }}
              />
            );
          })}
        </AbsoluteFill>
      );
    }

    if (fx.kind === 'brick-clang') {
      const ringScale = 0.4 + p * 1.9;
      const op = Math.max(0, 1 - p * 1.15);
      return (
        <AbsoluteFill key={`fx-${fxIdx}`} style={{ pointerEvents: 'none', zIndex: 11 }}>
          <div
            style={{
              position: 'absolute',
              left: ox,
              top: oy,
              width: 240,
              height: 240,
              borderRadius: '50%',
              border: '8px solid #FACC15',
              opacity: op,
              transform: `translate(-50%, -50%) scale(${ringScale.toFixed(3)})`,
              boxShadow: '0 0 28px rgba(250,204,21,0.65)',
            }}
          />
        </AbsoluteFill>
      );
    }

    if (fx.kind === 'money-rain') {
      // v24.0 Restrained editorial bills: max 4 subtle low-opacity bills along outer margins (behind characters, zero clutter!)
      return (
        <AbsoluteFill key={`fx-${fxIdx}`} style={{ pointerEvents: 'none', zIndex: 3 }}>
          {[0, 1, 2, 3].map((i) => {
            const delay = (i * 0.19) % 0.58;
            const localP = Math.max(0, Math.min(1, (p - delay * 0.5) / (1 - delay * 0.35)));
            if (localP <= 0 || localP >= 1) return null;
            const laneOffset = i < 2 ? -520 + i * 210 : 310 + (i - 2) * 210;
            const bx = ox + laneOffset + Math.sin(localP * 5.5 + i) * 24;
            const by = -45 + localP * 1060;
            const rot = Math.sin(localP * 6 + i * 2) * 24;
            return (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: bx,
                  top: by,
                  width: 60,
                  height: 28,
                  backgroundColor: 'rgba(54, 102, 62, 0.82)',
                  border: '2px solid rgba(235, 229, 214, 0.72)',
                  borderRadius: 3,
                  color: '#E7F3E8',
                  fontFamily: art.fontMono,
                  fontSize: 14,
                  fontWeight: 800,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  opacity: Math.sin(localP * Math.PI) * 0.62,
                  transform: `rotate(${rot.toFixed(1)}deg)`,
                }}
              >
                $100
              </div>
            );
          })}
        </AbsoluteFill>
      );
    }

    if (fx.kind === 'spark-burst') {
      return (
        <AbsoluteFill key={`fx-${fxIdx}`} style={{ pointerEvents: 'none', zIndex: 12 }}>
          {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => {
            const ang = (i / 8) * Math.PI * 2 + 0.25;
            const dist = 28 + p * 145;
            const sx = ox + Math.cos(ang) * dist;
            const sy = oy + Math.sin(ang) * dist;
            return (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: sx,
                  top: sy,
                  width: 24,
                  height: 7,
                  borderRadius: 4,
                  backgroundColor: i % 2 === 0 ? '#FDE047' : '#FB923C',
                  border: '1.5px solid #181B22',
                  opacity: Math.max(0, 1 - p * 1.1),
                  transform: `translate(-50%, -50%) rotate(${((ang * 180) / Math.PI).toFixed(1)}deg)`,
                }}
              />
            );
          })}
        </AbsoluteFill>
      );
    }

    if (fx.kind === 'smoke-puff') {
      return (
        <AbsoluteFill key={`fx-${fxIdx}`} style={{ pointerEvents: 'none', zIndex: 9 }}>
          {[0, 1, 2, 3, 4].map((k) => {
            const lp = Math.max(0, Math.min(1, (dt - k * 0.08) / Math.max(0.3, dur - k * 0.08)));
            if (lp <= 0) return null;
            const x = ox + (k - 2) * 38 + Math.sin(lp * 5 + k) * 20;
            const y = oy - lp * 220;
            const sz = 54 + lp * 72;
            return (
              <div
                key={k}
                style={{
                  position: 'absolute',
                  left: x,
                  top: y,
                  width: sz,
                  height: sz,
                  borderRadius: '50%',
                  backgroundColor: 'rgba(241, 245, 249, 0.85)',
                  border: '3px solid #64748B',
                  opacity: Math.max(0, 1 - lp * 1.1),
                  transform: 'translate(-50%, -50%)',
                }}
              />
            );
          })}
        </AbsoluteFill>
      );
    }
    return null;
  };

  const weatherKind = payload.weather ?? 'none';

  return (
    <KineticImpactFX art={art} spec={payload.impactFx} stampAtSec={stampImpacts}>
      <AbsoluteFill style={{ overflow: 'hidden', fontFamily: art.fontDisplay, color: ink }}>
        {/* Layer 1: Scenic / Documentary Background Plate (0.55x 2.5D Parallax!) */}
        <AbsoluteFill
          style={{
            transform: `translate3d(${(cam.panXPx * 0.55 + camShakeX * 0.55).toFixed(1)}px, ${(cam.panYPx * 0.55 + camShakeY * 0.55).toFixed(1)}px, 0) scale(${(1 + (cam.zoom - 1) * 0.68).toFixed(4)}) rotate(${(cam.tiltDeg * 0.6).toFixed(2)}deg)`,
            transformOrigin: '50% 52%',
          }}
        >
          {bgImgUrl ? (
            <>
              <Img
                src={bgImgUrl}
                style={{
                  width: '100%',
                  height: '100%',
                  objectFit: 'cover',
                  transform: `translate3d(${bgTx.toFixed(1)}px, 0, 0) scale(${bgScale.toFixed(4)})`,
                  filter: `contrast(${(1.04 + stormDarkP * 0.14).toFixed(2)}) saturate(${(0.94 - stormDarkP * 0.34).toFixed(2)}) brightness(${(1 - stormDarkP * 0.32).toFixed(2)})`,
                }}
              />
              {/* Soft depth veil + storm sky mood + bottom theater vignette */}
              <AbsoluteFill
                style={{
                  background: `linear-gradient(180deg, rgba(12,16,28,${((payload.backdropDim ?? 0.34) + stormDarkP * 0.34).toFixed(2)}) 0%, rgba(12,14,20,${(0.08 + stormDarkP * 0.18).toFixed(2)}) 48%, rgba(10,12,18,${(0.50 + stormDarkP * 0.18).toFixed(2)}) 100%)`,
                  pointerEvents: 'none',
                }}
              />
            </>
          ) : (
            <>
              <CinemaSurfaceBackdrop variant={isLight ? 'paper-grain' : 'cinema-grain'} baseColor={baseColor} />
              <AbsoluteFill
                style={{
                  pointerEvents: 'none',
                  background: isLight
                    ? 'radial-gradient(ellipse 75% 65% at 50% 48%, rgba(255,252,245,0.45) 0%, rgba(168,150,124,0.22) 100%)'
                    : 'radial-gradient(ellipse 72% 64% at 50% 48%, rgba(245,190,120,0.08) 0%, rgba(8,10,14,0.58) 100%)',
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  left: 0,
                  right: 0,
                  bottom: 0,
                  height: 158,
                  backgroundColor: stageFloorColor,
                  borderTop: `2px dashed ${isLight ? 'rgba(24,27,34,0.16)' : 'rgba(255,255,255,0.12)'}`,
                  pointerEvents: 'none',
                }}
              />
            </>
          )}

          {/* Dynamic Atmospheric Weather Layer (Drifting Paper Clouds, Storm Rain & Forked Lightning) */}
          {weatherKind !== 'none' && (
            <AbsoluteFill style={{ pointerEvents: 'none', zIndex: 2 }}>
              {[0, 1, 2].map((ci) => {
                const baseLeft = -180 + ((ci * 680 + t * (weatherKind === 'sunny-clouds' ? 22 : 48)) % 2250);
                const topPx = 68 + ci * 56;
                const cloudFill =
                  weatherKind === 'sunny-clouds'
                    ? 'rgba(255, 250, 240, 0.72)'
                    : `rgba(30, 38, 56, ${(0.58 + stormDarkP * 0.25).toFixed(2)})`;
                return (
                  <svg
                    key={`cloud-${ci}`}
                    width={320}
                    height={110}
                    viewBox="0 0 320 110"
                    style={{
                      position: 'absolute',
                      left: baseLeft,
                      top: topPx,
                      opacity: weatherKind === 'sunny-clouds' ? 0.65 : 0.85,
                    }}
                  >
                    <path
                      d="M42 86 Q22 86 22 68 Q22 50 44 48 Q56 22 98 22 Q132 10 172 28 Q210 18 238 42 Q278 44 278 68 Q278 86 254 86 Z"
                      fill={cloudFill}
                      stroke={weatherKind === 'sunny-clouds' ? '#FAF6EE' : 'rgba(148,163,184,0.35)'}
                      strokeWidth="3"
                    />
                  </svg>
                );
              })}

              {weatherKind === 'rain-storm' && (
                <>
                  {/* Cold slate-blue cinema storm veil so storms genuinely feel freezing even on warm terrain */}
                  <div
                    style={{
                      position: 'absolute',
                      inset: 0,
                      background:
                        'linear-gradient(180deg, rgba(12, 26, 48, 0.48) 0%, rgba(18, 36, 62, 0.34) 60%, rgba(10, 20, 36, 0.44) 100%)',
                      mixBlendMode: 'multiply',
                    }}
                  />
                  <svg
                    width={1920}
                    height={1080}
                    viewBox="0 0 1920 1080"
                    style={{ position: 'absolute', inset: 0, opacity: 0.54 }}
                  >
                    {Array.from({ length: 34 }).map((_, ri) => {
                      const rx = ((ri * 89 + Math.floor(t12 * 175) * 19) % 2080) - 80;
                      const ry = ((ri * 137 + t12 * 1040) % 1180) - 80;
                      return (
                        <line
                          key={ri}
                          x1={rx}
                          y1={ry}
                          x2={rx - 18}
                          y2={ry + 54}
                          stroke="#DBEAFE"
                          strokeWidth={ri % 3 === 0 ? '3.5' : '2.2'}
                          strokeLinecap="round"
                        />
                      );
                    })}
                  </svg>
                </>
              )}
            </AbsoluteFill>
          )}

          {/* Forked Sky Lightning Flash */}
          {lightningFlash > 0.02 && (
            <AbsoluteFill style={{ pointerEvents: 'none', zIndex: 3 }}>
              <div
                style={{
                  position: 'absolute',
                  inset: 0,
                  backgroundColor: `rgba(224, 242, 254, ${(lightningFlash * 0.42).toFixed(2)})`,
                }}
              />
              <svg
                width={260}
                height={420}
                viewBox="0 0 260 420"
                style={{
                  position: 'absolute',
                  left: '66%',
                  top: 0,
                  opacity: lightningFlash,
                  filter: 'drop-shadow(0 0 22px #BAE6FD)',
                }}
              >
                <polyline
                  points="145,0 105,135 155,145 85,290 130,295 62,415"
                  fill="none"
                  stroke="#F8FAFC"
                  strokeWidth="9"
                  strokeLinejoin="round"
                />
              </svg>
            </AbsoluteFill>
          )}
        </AbsoluteFill>

        {/* Layer 2: Midground Choreographed Puppet Stage (1.0x Camera Zoom, Pan & Shake!) */}
        <AbsoluteFill
          style={{
            transform: `translate3d(${(cam.panXPx + camShakeX).toFixed(1)}px, ${(cam.panYPx + camShakeY).toFixed(1)}px, 0) scale(${cam.zoom.toFixed(4)}) rotate(${cam.tiltDeg.toFixed(2)}deg)`,
            transformOrigin: '50% 52%',
          }}
        >

          {/* Optional Dashed Storytelling Connector Arrow */}
          {payload.connector && (() => {
            const c = payload.connector;
            const appAt = c.appearAtSec ?? 0.45;
            const cp = snap(t, appAt, 0.28);
            const x1 = (c.fromXPct / 100) * 1920;
            const x2 = (c.toXPct / 100) * 1920;
            const y = c.yPx ?? 530;
            const minX = Math.min(x1, x2);
            const width = Math.max(80, Math.abs(x2 - x1));
            const dashFlow = -(t12 * 36);
            return (
              <div
                style={{
                  position: 'absolute',
                  left: minX,
                  top: y - 48,
                  width,
                  height: 96,
                  opacity: cp,
                  pointerEvents: 'none',
                  zIndex: 5,
                }}
              >
                <svg width={width} height={96} viewBox={`0 0 ${width} 96`} style={{ overflow: 'visible' }}>
                  <path
                    d={`M 14 48 Q ${width / 2} 14 ${width - 18} 48`}
                    fill="none"
                    stroke={accent}
                    strokeWidth="5"
                    strokeLinecap="round"
                    strokeDasharray="12 10"
                    strokeDashoffset={dashFlow}
                  />
                  <path
                    d={`M ${width - 34} 34 L ${width - 14} 48 L ${width - 34} 62`}
                    fill="none"
                    stroke={accent}
                    strokeWidth="5.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
                {c.label && (
                  <div
                    style={{
                      position: 'absolute',
                      left: '50%',
                      top: -6,
                      transform: 'translateX(-50%) rotate(-2deg)',
                      padding: '5px 16px',
                      backgroundColor: '#FAF6EE',
                      border: `2.5px solid ${accent}`,
                      borderRadius: 6,
                      color: '#181B22',
                      fontFamily: art.fontMono,
                      fontSize: 22,
                      fontWeight: 900,
                      whiteSpace: 'nowrap',
                      boxShadow: '0 8px 18px rgba(0,0,0,0.22)',
                    }}
                  >
                    {c.label}
                  </div>
                )}
              </div>
            );
          })()}

          {/* Layer 2: Choreographed Paper-Cutout Puppet Cast, Houses & Props */}
          {payload.actors.map((actor) => {
            const enterAt = actor.buildAtSec !== undefined ? actor.buildAtSec : (actor.enterAtSec ?? 0.0);
            if (t < enterAt - 0.02) return null;

            const isBuildMode = actor.buildAtSec !== undefined;
            const buildDur = Math.max(0.35, actor.buildDurSec ?? 1.15);
            const rawBuildP = isBuildMode
              ? Math.max(0, Math.min(1, (t - enterAt) / buildDur))
              : 1;
            const buildP = isBuildMode ? Math.min(1, Math.ceil(rawBuildP * 10) / 10) : 1;
            const buildInProgress = isBuildMode && rawBuildP > 0.02 && rawBuildP < 0.99;

            const localEnterFrame = Math.max(0, frame - Math.round(enterAt * fps));
            const enterSp = spring({
              frame: localEnterFrame,
              fps,
              config: { damping: 14, stiffness: 190, mass: 0.78 },
            });

            const kf = evalKeyframes(actor, t);
            const exprs = actor.expressions;
            let activeExpr = exprs[0];
            for (const ex of exprs) {
              if (t >= ex.atSec) activeExpr = ex;
            }
            if (!activeExpr) return null;

            // v25.0 Multi-pose flipbook cycling: swap seamlessly across 2-6 Perchance poses with elastic pop!
            const cyclePool = (activeExpr.poseCycleKeys ?? []).filter((k) => Boolean(mediaUrls[k]));
            let resolvedMediaKey = activeExpr.mediaKey;
            let cyclePulse = 0;
            if (cyclePool.length >= 2) {
              const cycleFps = Math.max(1.0, Math.min(8.0, activeExpr.poseCycleFps ?? 3.2));
              const shouldCycle = !activeExpr.cycleOnSpeakOnly || isSpeakingNow;
              if (shouldCycle) {
                const elapsedBeat = Math.max(0, t - activeExpr.atSec);
                const rawIdx = Math.floor(elapsedBeat * cycleFps);
                const stepFrac = (elapsedBeat * cycleFps) - rawIdx;
                resolvedMediaKey = cyclePool[rawIdx % cyclePool.length];
                cyclePulse = stepFrac < 0.28 ? (1 - stepFrac / 0.28) : 0;
              } else {
                resolvedMediaKey = cyclePool[0];
              }
            }

            const imgUrl = mediaUrls[resolvedMediaKey] ?? mediaUrls[activeExpr.mediaKey];
            if (!imgUrl) return null;

            const swapLocalFrame = Math.max(0, frame - Math.round(activeExpr.atSec * fps));
            const isSwap = activeExpr.atSec > enterAt + 0.05;
            const swapPop = isSwap
              ? interpolate(
                  spring({ frame: swapLocalFrame, fps, config: { damping: 11, stiffness: 300, mass: 0.52 } }),
                  [0, 0.5, 1],
                  [0.92, 1.07, 1.0],
                )
              : 1.0;

            const motion: PuppetMicroMotion =
              activeExpr.motion ??
              (kf.speedX > 3.5 ? 'walk-hop' : actor.role === 'prop' ? 'float-prop' : 'calm-breathe');
            const dtSwap = Math.max(0, t12 - activeExpr.atSec);
            let microTx = 0;
            let microTy = 0;
            let microRot = 0;
            let microScaleX = 1 + cyclePulse * 0.032;
            let microScaleY = 1 - cyclePulse * 0.024;

            if (motion === 'walk-hop') {
              const phase = t12 * 13.5;
              const hop = Math.abs(Math.sin(phase));
              microTy = -hop * 34;
              microRot = Math.sin(phase) * 8.2;
              microScaleX *= 1 + (0.5 - hop) * 0.075;
              microScaleY *= 1 + (hop - 0.5) * 0.085;
            } else if (motion === 'musical-jam') {
              const beat = t12 * 10.5;
              const bounce = Math.abs(Math.sin(beat));
              microTy = -bounce * 18;
              microTx = Math.sin(beat * 0.5) * 10;
              microRot = Math.sin(beat) * 6.5;
              microScaleX *= 1 + (0.5 - bounce) * 0.055;
              microScaleY *= 1 + (bounce - 0.5) * 0.06;
            } else if (motion === 'excited-bounce') {
              const beat = t12 * 12.0;
              const bounce = Math.abs(Math.sin(beat));
              microTy = -bounce * 26;
              microRot = Math.sin(beat * 0.5) * 5.2;
              microScaleX *= 1 + (0.5 - bounce) * 0.07;
              microScaleY *= 1 + (bounce - 0.5) * 0.08;
            } else if (motion === 'dramatic-point') {
              const jab = Math.max(0, Math.sin(t12 * 7.5));
              microTx = jab * 16;
              microTy = -jab * 10;
              microRot = 4.5 + jab * 4.5;
              microScaleX *= 1 + jab * 0.04;
            } else if (motion === 'talk-nod' || activeExpr.speakSync) {
              const amp = activeExpr.speakSync && !isSpeakingNow ? 0.22 : 1.0;
              const talkWave = Math.sin(t12 * 10.4);
              const bounce = Math.abs(talkWave);
              microTy = -bounce * 13.5 * amp;
              microRot = talkWave * 4.8 * amp;
              microTx = Math.sin(t12 * 5.2) * 5.0 * amp;
              if (amp > 0.5) {
                microScaleX *= 1 + (0.5 - bounce) * 0.045;
                microScaleY *= 1 + bounce * 0.045;
              }
            } else if (motion === 'shock-jolt') {
              const decay = Math.max(0.3, 1 - dtSwap * 0.25);
              microTx = Math.sin(t12 * 36) * 9.5 * decay;
              microTy = -Math.abs(Math.cos(t12 * 24)) * 12 * decay;
              microRot = Math.sin(t12 * 30) * 5.5 * decay;
              microScaleY *= 1 + Math.abs(Math.sin(t12 * 24)) * 0.05 * decay;
            } else if (motion === 'huff-puff') {
              const cycle = Math.sin(t12 * 6.4);
              microScaleX *= 1 + cycle * 0.085;
              microScaleY *= 1 - cycle * 0.045;
              microRot = cycle * 5.5;
              microTx = cycle * 14;
            } else if (motion === 'tremble-collapse') {
              microTx = Math.sin(t12 * 48) * 11;
              microTy = Math.cos(t12 * 38) * 6;
              microRot = Math.sin(t12 * 36) * 5.4;
              microScaleX *= 1 + Math.sin(t12 * 40) * 0.025;
            } else if (motion === 'smug-lean') {
              microTy = Math.sin(t12 * 3.8) * 6.5;
              microRot = 2.8 + Math.sin(t12 * 2.8) * 3.2;
              microScaleY *= 1 + Math.sin(t12 * 3.8) * 0.02;
            } else if (motion === 'float-prop') {
              microTy = Math.sin(t12 * 3.6) * 10;
              microRot = Math.sin(t12 * 2.4) * 3.5;
            } else {
              microTy = Math.sin(t12 * 2.8) * 4.5;
              microRot = Math.sin(t12 * 2.0) * 1.8;
              microScaleY *= 1 + Math.sin(t12 * 2.8) * 0.014;
            }

            if (buildInProgress) {
              microTy += -Math.abs(Math.sin(t12 * 18)) * 9;
              microScaleX *= 1 + Math.sin(t12 * 18) * 0.035;
              microScaleY *= 1 - Math.sin(t12 * 18) * 0.03;
            }

            const enterFrom = actor.enterFrom ?? 'bottom';
            const enterDx = isBuildMode
              ? 0
              : enterFrom === 'left'
                ? (1 - enterSp) * -260
                : enterFrom === 'right'
                  ? (1 - enterSp) * 260
                  : 0;
            const enterDy = isBuildMode ? 0 : enterFrom === 'bottom' ? (1 - enterSp) * 190 : 0;
            const enterScale = isBuildMode ? 1.0 : enterFrom === 'pop' ? 0.72 + enterSp * 0.28 : 0.92 + enterSp * 0.08;

            const heightPx = actor.heightPx ?? (actor.role === 'setpiece' ? 470 : actor.role === 'prop' ? 320 : 460);
            const totalRot = kf.rotDeg + microRot;
            const totalOpacity = Math.min(1, enterSp * 1.5) * kf.opacity;

            const tagBg =
              activeExpr.tagTone === 'accent'
                ? accent
                : activeExpr.tagTone === 'amber'
                  ? '#F5A623'
                  : '#FAF6EE';
            const tagCol = activeExpr.tagTone === 'accent' ? '#FFFFFF' : '#181B22';
            const zIdx = actor.zIndex ?? (actor.role === 'setpiece' ? 4 : actor.role === 'prop' ? 7 : 6);

            // v24.0 Intro-Only Label Discipline: badges & nameTags introduce a character/concept cleanly,
            // then fade away automatically so viewers absorb the visual storytelling with zero sticker clutter!
            const tagElapsed = Math.max(0, t - Math.max(enterAt, activeExpr.atSec));
            const tagDur = activeExpr.persistTag ? 9999 : (activeExpr.tagDurationSec ?? 2.2);
            const tagFade = activeExpr.persistTag
              ? 1
              : interpolate(tagElapsed, [tagDur - 0.3, tagDur], [1, 0], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                });
            const nameElapsed = Math.max(0, t - enterAt);
            const nameDur = actor.persistNameTag ? 9999 : (actor.nameTagDurationSec ?? 2.4);
            const nameFade = actor.persistNameTag
              ? 1
              : interpolate(nameElapsed, [nameDur - 0.3, nameDur], [1, 0], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                });

            // v25.0 Environmental Scene Lighting Integration: match cutout brightness/temperature to storm/dim backdrops
            const envDark = stormDarkP * 0.16 + Math.max(0, (payload.backdropDim ?? 0.25) - 0.3) * 0.32;
            const actorBrightness = Math.max(0.74, 1.0 - envDark);
            const actorSaturate = Math.max(0.80, 1.0 - stormDarkP * 0.16 - (weatherKind === 'rain-storm' ? 0.08 : 0));
            const stormHue = weatherKind === 'rain-storm' ? ' hue-rotate(-8deg)' : '';

            return (
              <div
                key={actor.id}
                style={{
                  position: 'absolute',
                  left: `${kf.xPct.toFixed(2)}%`,
                  bottom: kf.bottomPx,
                  transform: `translate3d(calc(-50% + ${(enterDx + microTx).toFixed(1)}px), ${(enterDy + microTy).toFixed(1)}px, 0)`,
                  opacity: totalOpacity,
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  zIndex: zIdx,
                }}
              >
                {activeExpr.tag && tagFade > 0.02 && (
                  <div
                    style={{
                      marginBottom: 10,
                      padding: '6px 18px',
                      backgroundColor: tagBg,
                      color: tagCol,
                      border: '3px solid #181B22',
                      borderRadius: 10,
                      fontFamily: art.fontDisplay,
                      fontSize: 24,
                      fontWeight: 900,
                      letterSpacing: '0.02em',
                      textTransform: 'uppercase',
                      whiteSpace: 'nowrap',
                      opacity: tagFade,
                      transform: `rotate(${(kf.rotDeg * -0.4 - 1.5).toFixed(1)}deg) scale(${swapPop.toFixed(3)})`,
                      boxShadow: '0 8px 18px rgba(0,0,0,0.32)',
                    }}
                  >
                    {activeExpr.tag}
                  </div>
                )}

                {/* v25.0 Safe-Zone Intro NameTag: anchored cleanly ABOVE character head (never collides with bottom subtitles!) */}
                {actor.nameTag && nameFade > 0.02 && (
                  <div
                    style={{
                      marginBottom: 10,
                      position: 'relative',
                      zIndex: 11,
                      opacity: nameFade,
                      padding: '5px 18px',
                      backgroundColor: '#FAF6EE',
                      color: '#181B22',
                      border: '2.5px solid #181B22',
                      borderRadius: 6,
                      fontFamily: art.fontMono,
                      fontSize: 18,
                      fontWeight: 900,
                      letterSpacing: '0.08em',
                      textTransform: 'uppercase',
                      whiteSpace: 'nowrap',
                      boxShadow: '0 8px 18px rgba(0,0,0,0.45)',
                    }}
                  >
                    {actor.nameTag}
                  </div>
                )}

                <div
                  style={{
                    position: 'relative',
                    height: heightPx,
                    display: 'flex',
                    alignItems: 'flex-end',
                    justifyContent: 'center',
                    transformOrigin: '50% 92%',
                    transform: `rotate(${totalRot.toFixed(2)}deg) scale(${(enterScale * kf.scale * swapPop * microScaleX * (kf.flipX ? -1 : 1)).toFixed(3)}, ${(enterScale * kf.scale * swapPop * microScaleY).toFixed(3)})`,
                  }}
                >
                  {/* Soft grounded ambient contact shadow so characters sit naturally on the terrain */}
                  <div
                    style={{
                      position: 'absolute',
                      bottom: -10,
                      left: '50%',
                      width: '78%',
                      height: 30,
                      borderRadius: '50%',
                      background: 'radial-gradient(ellipse at center, rgba(12,10,8,0.48) 0%, rgba(12,10,8,0) 74%)',
                      transform: 'translateX(-50%)',
                      pointerEvents: 'none',
                    }}
                  />
                  <Img
                    src={imgUrl}
                    style={{
                      height: '100%',
                      width: 'auto',
                      maxWidth: 740,
                      objectFit: 'contain',
                      filter:
                        actorBrightness < 0.99 || actorSaturate < 0.99 || stormHue
                          ? `brightness(${actorBrightness.toFixed(2)}) saturate(${actorSaturate.toFixed(2)})${stormHue}`
                          : undefined,
                      clipPath: isBuildMode ? `inset(${((1 - buildP) * 100).toFixed(1)}% 0 0 0)` : undefined,
                    }}
                  />

                  {buildInProgress && (
                    <div style={{ position: 'absolute', left: '50%', bottom: 16, pointerEvents: 'none' }}>
                      {[-1, 0, 1].map((di) => {
                        const dp = (rawBuildP * 3 + (di + 1) * 0.3) % 1;
                        return (
                          <div
                            key={di}
                            style={{
                              position: 'absolute',
                              left: di * 95 + Math.sin(dp * 6) * 18,
                              bottom: dp * 75,
                              width: 44 + dp * 44,
                              height: 44 + dp * 44,
                              borderRadius: '50%',
                              backgroundColor: 'rgba(250, 246, 238, 0.78)',
                              border: '2px solid rgba(24,27,34,0.16)',
                              opacity: (1 - dp) * 0.85,
                              transform: 'translate(-50%, 0)',
                            }}
                          />
                        );
                      })}
                    </div>
                  )}

                  {actor.attachedProp && (() => {
                    const ap = actor.attachedProp;
                    const aFrom = ap.activeFromSec ?? 0;
                    const aUntil = ap.activeUntilSec ?? (ap.placardText ? aFrom + 2.8 : 9999);
                    if (t < aFrom || t > aUntil) return null;
                    const apFade = ap.placardText
                      ? interpolate(t, [aUntil - 0.3, aUntil], [1, 0], {
                          extrapolateLeft: 'clamp',
                          extrapolateRight: 'clamp',
                        })
                      : 1;
                    const swingDeg = (ap.swingDeg ?? 12) * Math.sin(t12 * (ap.swingSpeed ?? 9.5));
                    const apUrl = ap.mediaKey ? mediaUrls[ap.mediaKey] : undefined;
                    const apSvg = ap.svgKey ? svgMarkups[ap.svgKey] : undefined;
                    const apLottie = ap.lottieKey ? lottieAssets[ap.lottieKey] : undefined;
                    const tone = ap.placardTone ?? 'cream';
                    const pBg =
                      tone === 'red' ? '#DC2626' : tone === 'amber' ? '#F59E0B' : tone === 'dark' ? '#181B22' : '#FAF6EE';
                    const pCol = tone === 'red' || tone === 'dark' ? '#FFFFFF' : '#181B22';
                    // v25.0 Safe-Zone Clamp: negative yOffsetPx lifts prop upward from mid-torso (never offscreen below feet!)
                    const safeBottomPx =
                      ap.yOffsetPx < 0
                        ? Math.max(48, Math.round(heightPx * 0.56 + Math.abs(ap.yOffsetPx) * 0.65))
                        : Math.max(48, ap.yOffsetPx);
                    return (
                      <div
                        style={{
                          position: 'absolute',
                          left: `calc(50% + ${ap.xOffsetPx}px)`,
                          bottom: safeBottomPx,
                          opacity: apFade,
                          transformOrigin: ap.pivotOrigin ?? '50% 85%',
                          transform: `translate(-50%, 0) scaleX(${kf.flipX ? -1 : 1}) rotate(${swingDeg.toFixed(1)}deg)`,
                          pointerEvents: 'none',
                          zIndex: 9,
                        }}
                      >
                        {apUrl ? (
                          <Img
                            src={apUrl}
                            style={{
                              height: ap.sizePx ?? 145,
                              width: 'auto',
                              objectFit: 'contain',
                            }}
                          />
                        ) : (apSvg || apLottie) ? (
                          <AnimatedSvgIcon
                            svgMarkup={apSvg}
                            lottieData={apLottie}
                            size={ap.sizePx ?? 116}
                            startSec={aFrom}
                          />
                        ) : ap.placardText ? (
                          <div
                            style={{
                              padding: '8px 18px',
                              backgroundColor: pBg,
                              color: pCol,
                              border: '4px solid #181B22',
                              borderRadius: 8,
                              fontFamily: art.fontDisplay,
                              fontSize: 28,
                              fontWeight: 900,
                              letterSpacing: '0.02em',
                              whiteSpace: 'nowrap',
                              boxShadow: '0 10px 22px rgba(0,0,0,0.45)',
                            }}
                          >
                            {ap.placardText}
                          </div>
                        ) : null}
                      </div>
                    );
                  })()}
                </div>
              </div>
            );
          })}

          {/* Layer 2.5: v25.0 Free Animated SVG / 60fps Lottie / PNG Floating Props */}
          {(payload.floatingProps ?? []).map((fp, idx) => {
            const atSec = fp.atSec ?? 0;
            const dur = fp.durationSec ?? 9999;
            const dt = t - atSec;
            if (dt < 0 || dt > dur) return null;
            const localF = Math.max(0, frame - Math.round(atSec * fps));
            const sp = spring({ frame: localF, fps, config: { damping: 12, stiffness: 220, mass: 0.6 } });
            const fadeOut = dur < 9000 && dt > dur - 0.3 ? Math.max(0, (dur - dt) / 0.3) : 1;
            const fpSvg = fp.svgKey ? svgMarkups[fp.svgKey] : undefined;
            const fpLottie = fp.lottieKey ? lottieAssets[fp.lottieKey] : undefined;
            const fpImg = fp.mediaKey ? mediaUrls[fp.mediaKey] : undefined;
            if (!fpSvg && !fpLottie && !fpImg) return null;
            const sz = fp.sizePx ?? 96;
            const m = fp.motion ?? 'float';
            const dx = m === 'orbit' ? Math.cos(t12 * 3.4 + idx) * 28 : m === 'rise' ? Math.sin(dt * 3.8 + idx) * 18 : 0;
            const dy =
              m === 'rise'
                ? -dt * 38
                : m === 'orbit'
                  ? Math.sin(t12 * 3.4 + idx) * 18
                  : Math.sin(t12 * 3.6 + idx * 1.4) * 12;
            const rot = (fp.rotateDeg ?? 0) + (m === 'pop-spin' ? (1 - sp) * -28 : Math.sin(t12 * 2.8 + idx) * 6);
            return (
              <div
                key={`fprop-${idx}`}
                style={{
                  position: 'absolute',
                  left: `${fp.xPct}%`,
                  top: fp.yPx,
                  zIndex: 11,
                  opacity: Math.min(1, sp * 1.5) * fadeOut,
                  transform: `translate(-50%, -50%) translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) rotate(${rot.toFixed(1)}deg) scale(${(0.72 + sp * 0.28).toFixed(3)})`,
                  pointerEvents: 'none',
                  filter: 'drop-shadow(0 8px 16px rgba(0,0,0,0.38))',
                }}
              >
                {fpImg ? (
                  <Img src={fpImg} style={{ width: sz, height: sz, objectFit: 'contain' }} />
                ) : (
                  <AnimatedSvgIcon svgMarkup={fpSvg} lottieData={fpLottie} size={sz} startSec={atSec} />
                )}
              </div>
            );
          })}

          {/* Layer 3: Physical Story Particles (wind gusts, flying straw/sticks, brick clang, smoke!) */}
          {(payload.storyFx ?? []).map((fx, idx) => renderStoryFx(fx, idx))}

          {/* Layer 4: Comic Sound-Effect Popups (e.g. "HUFF!!", "CRASH!!", "CLANG!!") */}
          {(payload.sfxPops ?? []).map((pop, idx) => {
            const dur = pop.durationSec ?? 1.1;
            const dt = t - pop.atSec;
            if (dt < 0 || dt > dur) return null;
            const localF = Math.max(0, frame - Math.round(pop.atSec * fps));
            const sp = spring({ frame: localF, fps, config: { damping: 10, stiffness: 280, mass: 0.55 } });
            const fadeOut = dt > dur - 0.25 ? Math.max(0, (dur - dt) / 0.25) : 1;
            const col = pop.tone === 'amber' ? '#FACC15' : pop.tone === 'cyan' ? '#38D9F5' : '#FF4D3D';
            return (
              <div
                key={`pop-${idx}`}
                style={{
                  position: 'absolute',
                  left: `${pop.xPct}%`,
                  top: pop.yPx,
                  zIndex: 13,
                  color: col,
                  fontSize: 74,
                  fontWeight: 900,
                  letterSpacing: '-0.02em',
                  whiteSpace: 'nowrap',
                  textShadow:
                    '-4px -4px 0 #0B0E14, 4px -4px 0 #0B0E14, -4px 4px 0 #0B0E14, 4px 4px 0 #0B0E14, 0 12px 28px rgba(0,0,0,0.8)',
                  opacity: Math.min(1, sp * 1.5) * fadeOut,
                  transform: `translate(-50%, -50%) rotate(${(pop.rotateDeg ?? -8).toFixed(1)}deg) scale(${(0.55 + sp * 0.45).toFixed(3)})`,
                  pointerEvents: 'none',
                }}
              >
                {pop.text}
              </div>
            );
          })}
        </AbsoluteFill>

        {/* Layer 3: Foreground 2.5D Diorama Framing Layer (Physical Lens Outward Zoom + Clamped Parallax — Never Blocks Center!) */}
        {(payload.foregroundLayers ?? []).length > 0 && (
          <AbsoluteFill style={{ pointerEvents: 'none', zIndex: 14 }}>
            {(payload.foregroundLayers ?? []).map((fg, fi) => {
              const fgUrl = mediaUrls[fg.mediaKey];
              if (!fgUrl) return null;
              const pf = Math.min(0.45, Math.max(0.15, (fg.parallaxFactor ?? 1.65) * 0.2));
              const clampedPanX = Math.max(-95, Math.min(95, cam.panXPx * pf));
              const clampedPanY = Math.max(-45, Math.min(45, cam.panYPx * pf));
              // Physical camera lens behavior: zooming IN pushes near-foreground corner framing OUTWARD toward edges!
              const edgeSign = fg.xPct < 50 ? -1 : 1;
              const zoomOutwardX = edgeSign * Math.max(0, cam.zoom - 1.0) * 420;
              const zoomOutwardY = Math.max(0, cam.zoom - 1.0) * 140;
              const fgZoom = 1 + Math.max(0, cam.zoom - 1) * 0.35;
              const fgOpacity = (fg.opacity ?? 0.96) * Math.max(0.15, 1 - Math.max(0, cam.zoom - 1.15) * 1.4);
              return (
                <div
                  key={`fg-${fi}`}
                  style={{
                    position: 'absolute',
                    left: `${fg.xPct}%`,
                    bottom: fg.bottomPx ?? -36,
                    height: fg.heightPx ?? 205,
                    opacity: fgOpacity,
                    transformOrigin: '50% 100%',
                    transform: `translate3d(calc(-50% + ${(clampedPanX + zoomOutwardX + camShakeX * 1.2).toFixed(1)}px), ${(clampedPanY + zoomOutwardY + camShakeY * 1.2).toFixed(1)}px, 0) scale(${(fgZoom * (fg.flipX ? -1 : 1)).toFixed(3)}, ${fgZoom.toFixed(3)})`,
                    filter: fg.blurPx ? `blur(${fg.blurPx}px)` : undefined,
                  }}
                >
                  <Img src={fgUrl} style={{ height: '100%', width: 'auto', objectFit: 'contain' }} />
                </div>
              );
            })}
          </AbsoluteFill>
        )}

        {/* Layer 5: Pinned 1:1 Editorial Headline (Decoupled from camera shake/zoom!) */}
        {payload.headline && (
          <div
            style={{
              position: 'absolute',
              top: payload.twistHeadline ? 32 : 40,
              left: 110,
              right: 110,
              textAlign: 'center',
              zIndex: 15,
            }}
          >
            <div
              style={{
                position: 'relative',
                display: 'inline-block',
                fontSize: 58,
                fontWeight: 900,
                lineHeight: 1.08,
                letterSpacing: '-0.03em',
                textShadow: outlineShadow,
                opacity: strikeAt !== undefined ? interpolate(strikeP, [0, 1], [1, 0.45]) : 1,
              }}
            >
              {renderHeadlineWords(payload.headline, payload.accentWords, highlightP)}
              {strikeAt !== undefined && strikeP > 0.01 && (
                <div
                  style={{
                    position: 'absolute',
                    left: '-2%',
                    top: '52%',
                    height: 8,
                    width: `${(strikeP * 104).toFixed(1)}%`,
                    backgroundColor: '#DC2626',
                    borderRadius: 4,
                    transform: 'rotate(-1.2deg)',
                  }}
                />
              )}
            </div>
            {payload.twistHeadline && strikeAt !== undefined && t >= strikeAt + 0.1 && (
              <div
                style={{
                  marginTop: 10,
                  fontSize: 54,
                  fontWeight: 900,
                  letterSpacing: '-0.025em',
                  textShadow: outlineShadow,
                  opacity: twistP,
                  transform: `translateY(${((1 - twistP) * 14).toFixed(1)}px)`,
                }}
              >
                {renderHeadlineWords(
                  payload.twistHeadline,
                  payload.twistAccentWords ?? [payload.twistHeadline.split(' ')[0]],
                  twistP,
                )}
              </div>
            )}
          </div>
        )}

        {/* Slanted Physical Rubber Stamp Verdict (v25.0 High-Contrast Slate Backing) */}
        {payload.stamp && t >= stampAt && (
          <div
            style={{
              position: 'absolute',
              left: `${payload.stampXPct ?? 50}%`,
              top: `${payload.stampYPct ?? 54}%`,
              zIndex: 16,
              padding: '12px 34px',
              border: `6px solid ${payload.stampTone === 'amber' ? '#FBBF24' : '#EF4444'}`,
              borderRadius: 14,
              backgroundColor: 'rgba(15, 19, 28, 0.76)',
              color: payload.stampTone === 'amber' ? '#FDE047' : '#FCA5A5',
              fontSize: 58,
              fontWeight: 900,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              whiteSpace: 'nowrap',
              boxShadow: '0 16px 40px rgba(0,0,0,0.68)',
              opacity: Math.min(1, stampSpring * 1.5),
              transform: `translate(-50%, -50%) rotate(-7deg) scale(${interpolate(stampSpring, [0, 1], [1.9, 1.0]).toFixed(3)})`,
            }}
          >
            {payload.stamp}
          </div>
        )}

        {payload.sourceLabel && (
          <div
            style={{
              position: 'absolute',
              left: 72,
              top: 865,
              fontFamily: art.fontMono,
              fontSize: 20,
              fontWeight: 700,
              letterSpacing: '0.1em',
              color: isLight ? '#57534E' : '#E2E8F0',
              textShadow: isLight ? 'none' : '0 2px 8px rgba(0,0,0,0.85)',
              textTransform: 'uppercase',
              zIndex: 15,
            }}
          >
            {payload.sourceLabel}
          </div>
        )}

        <DualFpsCrumpleOverlay mode="paper" opacity={bgImgUrl ? 0.08 : isLight ? 0.2 : 0.12} stepFps={12} />
        {transitionFx && <TransitionOverlay kind={transitionFx} />}
        {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
      </AbsoluteFill>
    </KineticImpactFX>
  );
};
