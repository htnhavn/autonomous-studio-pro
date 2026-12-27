/**
 * @file SkeletalRigStage.tsx
 * @description Framework v18.1 Clean Vector Character Stage (Zero Hand-Drawn Doodles, Zero Box Clutter, Zero Text Jitter).
 *
 * Strictly separates:
 *   1. Camera/Art Layer (smooth subpixel motion ONLY on backdrop/character art — NEVER scaling live text!)
 *   2. Crisp 1:1 Typography Layer (pure bold OUTLINED typography without opaque rectangular boxes!)
 *   3. Engine-native assets ONLY: CC0/MIT multi-expression vector character packs + Iconify SMIL SVGs + Lottie JSONs
 *      (ZERO hand-coded amateur SVG doodles!).
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { StampTitle } from './StampTitle';
import type {
  ArtDirectionTokens,
  CharacterActingMotion,
  ImpactFxSpec,
  SkeletalPoseKeyframe,
  StampOverlaySpec,
  UnidirectionalCameraMove,
} from './types';

interface SkeletalRigStageProps {
  art: ArtDirectionTokens;
  expressionUrls: Record<string, string>;
  secondaryExpressionUrls?: Record<string, string>;
  modularParts?: {
    torsoUrl?: string;
    headUrl?: string;
    armLeftUrl?: string;
    armRightUrl?: string;
  };
  poseTrack: SkeletalPoseKeyframe[];
  svgMarkups?: Record<string, string>;
  lottieAssets?: Record<string, Record<string, unknown>>;
  layout?: 'split-prop' | 'stage-pair' | 'photo-pip';
  headline?: string;
  accentWords?: string[];
  characterLabel?: string;
  secondaryCharacterLabel?: string;
  backdropImageUrl?: string;
  sourceLabel?: string;
  backdropMood?: 'warm-morning' | 'cold-studio' | 'paper-editorial';
  cameraMove?: UnidirectionalCameraMove;
  transitionFx?: string;
  impactFx?: ImpactFxSpec;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

const snap = (t: number, start: number, duration = 0.2) =>
  interpolate(t, [start, start + duration], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

/** Crisp multi-layer dark outline shadow so typography pops cleanly over any background with ZERO square box. */
const OUTLINED_SHADOW_DARK =
  '0 0 2px #07090E, -2px -2px 0 #07090E, 2px -2px 0 #07090E, -2px 2px 0 #07090E, 2px 2px 0 #07090E, 0 8px 26px rgba(0,0,0,0.78)';
const OUTLINED_SHADOW_LIGHT =
  '0 0 2px #F5F0E6, -2px -2px 0 #F5F0E6, 2px -2px 0 #F5F0E6, -2px 2px 0 #F5F0E6, 2px 2px 0 #F5F0E6, 0 6px 18px rgba(15,20,30,0.16)';

function computeActingMotion(motion: CharacterActingMotion | undefined, t: number) {
  const m = motion ?? 'idle-breathe';
  if (m === 'laugh-bounce') {
    const bounce = Math.abs(Math.sin(t * 11.0)) * -16;
    const tilt = Math.sin(t * 11.0) * 3.8;
    return { tx: 0, ty: bounce, rot: tilt, scaleY: 1 + Math.abs(Math.sin(t * 11.0)) * 0.035, glitch: false };
  }
  if (m === 'panic-shake') {
    const tx = Math.sin(t * 32) * 5.5;
    const ty = Math.cos(t * 25) * 3.8;
    const rot = Math.sin(t * 28) * 2.4;
    return { tx, ty, rot, scaleY: 1.0, glitch: false };
  }
  if (m === 'head-despair') {
    const slump = interpolate(t, [0, 0.55], [0, 22], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    return { tx: 0, ty: slump + Math.sin(t * 2.2) * 4, rot: -4.5 + Math.sin(t * 2.2) * 1.2, scaleY: 0.97, glitch: false };
  }
  if (m === 'robot-glitch') {
    const cycle = t % 1.15;
    const active = cycle > 0.85 && cycle < 0.98;
    const tx = active ? (Math.sin(t * 95) > 0 ? 10 : -10) : 0;
    const rot = active ? (Math.cos(t * 70) > 0 ? 3.0 : -3.0) : Math.sin(t * 2.4) * 1.3;
    return { tx, ty: Math.sin(t * 2.4) * 4, rot, scaleY: 1.0, glitch: active };
  }
  if (m === 'hop-excited') {
    const hop = Math.abs(Math.sin(t * 7.2)) * -22;
    const rot = Math.sin(t * 7.2) * 2.8;
    return { tx: 0, ty: hop, rot, scaleY: 1 + Math.abs(Math.sin(t * 7.2)) * 0.04, glitch: false };
  }
  if (m === 'snooze-sway') {
    return { tx: Math.sin(t * 1.3) * 7, ty: Math.sin(t * 2.6) * 3.5, rot: Math.sin(t * 1.3) * 5.5, scaleY: 0.985, glitch: false };
  }
  return {
    tx: 0,
    ty: Math.sin(t * 2.1) * 3.5,
    rot: Math.sin(t * 1.45) * 1.2,
    scaleY: 1.0 + Math.sin(t * 2.1) * 0.01,
    glitch: false,
  };
}

export const SkeletalRigStage: React.FC<SkeletalRigStageProps> = ({
  art,
  expressionUrls,
  secondaryExpressionUrls,
  modularParts,
  poseTrack,
  svgMarkups = {},
  lottieAssets = {},
  layout = 'split-prop',
  headline,
  accentWords,
  characterLabel,
  secondaryCharacterLabel,
  backdropImageUrl,
  sourceLabel,
  backdropMood = 'warm-morning',
  cameraMove = 'dolly-in',
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  const poses: SkeletalPoseKeyframe[] =
    poseTrack.length > 0
      ? poseTrack
      : [{ atSec: 0, expression: Object.keys(expressionUrls)[0] ?? 'calm', leanDeg: 0, headTiltDeg: 0 }];

  let leanDeg = poses[0].leanDeg ?? 0;
  let headTiltDeg = poses[0].headTiltDeg ?? 0;
  let armLeftDeg = poses[0].armLeftDeg ?? 0;
  let armRightDeg = poses[0].armRightDeg ?? 0;
  let activeExpr = poses[0].expression ?? Object.keys(expressionUrls)[0] ?? 'calm';
  let activePropSvg = poses[0].propSvgKey;
  let activePropLottie = poses[0].propLottieKey;
  let activePropStart = poses[0].atSec;
  let activeBadge = poses[0].captionBadge;
  let activeMotion = poses[0].actingMotion;
  let activeSpeech = poses[0].speechBubble;
  let activeSpeechTone = poses[0].speechTone ?? 'light';
  let activeSpeechStart = poses[0].atSec;

  let activeSecExpr = poses[0].secondaryExpression ?? (secondaryExpressionUrls ? Object.keys(secondaryExpressionUrls)[0] : undefined);
  let activeSecMotion = poses[0].secondaryMotion;
  let activeSecSpeech = poses[0].secondarySpeechBubble;
  let activeSecSpeechStart = poses[0].atSec;

  for (let i = 1; i < poses.length; i++) {
    const prev = poses[i - 1];
    const cur = poses[i];
    if (t >= cur.atSec) {
      const blend = interpolate(t, [cur.atSec, cur.atSec + 0.25], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      leanDeg = interpolate(blend, [0, 1], [prev.leanDeg ?? 0, cur.leanDeg ?? 0]);
      headTiltDeg = interpolate(blend, [0, 1], [prev.headTiltDeg ?? 0, cur.headTiltDeg ?? 0]);
      armLeftDeg = interpolate(blend, [0, 1], [prev.armLeftDeg ?? 0, cur.armLeftDeg ?? 0]);
      armRightDeg = interpolate(blend, [0, 1], [prev.armRightDeg ?? 0, cur.armRightDeg ?? 0]);
      if (blend > 0.15) {
        if (cur.expression) activeExpr = cur.expression;
        if (cur.propSvgKey !== undefined) {
          activePropSvg = cur.propSvgKey;
          activePropStart = cur.atSec;
        }
        if (cur.propLottieKey !== undefined) {
          activePropLottie = cur.propLottieKey;
          activePropStart = cur.atSec;
        }
        if (cur.captionBadge !== undefined) activeBadge = cur.captionBadge;
        if (cur.actingMotion !== undefined) activeMotion = cur.actingMotion;
        if (cur.speechBubble !== undefined) {
          activeSpeech = cur.speechBubble;
          activeSpeechTone = cur.speechTone ?? 'light';
          activeSpeechStart = cur.atSec;
        }
        if (cur.secondaryExpression !== undefined) activeSecExpr = cur.secondaryExpression;
        if (cur.secondaryMotion !== undefined) activeSecMotion = cur.secondaryMotion;
        if (cur.secondarySpeechBubble !== undefined) {
          activeSecSpeech = cur.secondarySpeechBubble;
          activeSecSpeechStart = cur.atSec;
        }
      }
    }
  }

  const m1 = computeActingMotion(activeMotion, t);
  const m2 = computeActingMotion(activeSecMotion, t);

  // Camera zoom applies ONLY to the backdrop image layer — NEVER to DOM text (eliminates zoom text shimmer!)
  const bgScale =
    cameraMove === 'dolly-out'
      ? interpolate(p, [0, 1], [1.06, 1.01])
      : cameraMove === 'static'
        ? 1.01
        : interpolate(p, [0, 1], [1.01, 1.06]);

  const bgGradient =
    backdropMood === 'paper-editorial'
      ? `radial-gradient(circle at 42% 45%, #F5F0E6 0%, ${art.paperSurface} 68%, #D6CFC2 100%)`
      : backdropMood === 'warm-morning'
        ? 'radial-gradient(circle at 38% 36%, #24212D 0%, #141722 55%, #0B0D14 100%)'
        : 'radial-gradient(circle at 50% 42%, #172033 0%, #0C1018 72%, #07090F 100%)';

  const isLightBg = backdropMood === 'paper-editorial' && !backdropImageUrl;
  const ink = isLightBg ? '#111622' : art.inkPrimary;
  const accent = art.accentPrimary || '#F5A623';
  const alertCol = art.accentAlert || '#F04438';
  const outlineShadow = isLightBg ? OUTLINED_SHADOW_LIGHT : OUTLINED_SHADOW_DARK;

  const charUrl = expressionUrls[activeExpr] ?? Object.values(expressionUrls)[0] ?? '';
  const secCharUrl =
    secondaryExpressionUrls && activeSecExpr
      ? secondaryExpressionUrls[activeSecExpr] ?? Object.values(secondaryExpressionUrls)[0] ?? ''
      : secondaryExpressionUrls
        ? Object.values(secondaryExpressionUrls)[0] ?? ''
        : '';

  const propSvgMarkup = activePropSvg ? svgMarkups[activePropSvg] : undefined;
  const propLottieData = activePropLottie ? lottieAssets[activePropLottie] : undefined;
  const isPair = layout === 'stage-pair' && Boolean(secCharUrl);

  const primaryX = isPair ? 470 : 560;
  const primarySize = isPair ? 470 : 520;
  const primaryBottom = 175;
  const speechAlpha1 = snap(t, activeSpeechStart, 0.18);
  const speechAlpha2 = snap(t, activeSecSpeechStart, 0.18);

  return (
    <AbsoluteFill style={{ background: bgGradient, overflow: 'hidden' }}>
      {/* === LAYER 1: BACKDROP PHOTO (smooth subpixel zoom isolated from typography!) === */}
      {backdropImageUrl && (
        <AbsoluteFill style={{ transform: `scale(${bgScale.toFixed(5)})`, willChange: 'transform' }}>
          <Img
            src={backdropImageUrl}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              filter: layout === 'photo-pip' ? 'contrast(1.06) brightness(0.52) blur(3px)' : 'contrast(1.06) brightness(0.32) blur(10px)',
            }}
          />
          <AbsoluteFill
            style={{
              background:
                'radial-gradient(ellipse 80% 78% at 50% 48%, rgba(10,12,18,0.22) 0%, rgba(8,10,16,0.82) 100%)',
            }}
          />
        </AbsoluteFill>
      )}

      {/* Subtle studio lighting arcs */}
      <svg width={1920} height={1080} style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
        <ellipse
          cx={primaryX}
          cy={905}
          rx={isPair ? 210 : 250}
          ry={26}
          fill={isLightBg ? 'rgba(18,22,30,0.14)' : 'rgba(0,0,0,0.52)'}
        />
        {isPair && (
          <ellipse cx={1450} cy={905} rx={210} ry={26} fill={isLightBg ? 'rgba(18,22,30,0.14)' : 'rgba(0,0,0,0.52)'} />
        )}
        <circle
          cx={primaryX}
          cy={555}
          r={isPair ? 230 : 265}
          fill={backdropMood === 'warm-morning' ? 'rgba(245,166,35,0.12)' : 'rgba(56,217,245,0.11)'}
        />
        {isPair && <circle cx={1450} cy={555} r={230} fill="rgba(240,68,56,0.12)" />}
      </svg>

      {/* === LAYER 2: ANIMATED VECTOR CHARACTER ART === */}
      <div
        style={{
          position: 'absolute',
          left: primaryX,
          bottom: primaryBottom,
          transformOrigin: '50% 100%',
          transform: `translate3d(calc(-50% + ${m1.tx.toFixed(2)}px), ${m1.ty.toFixed(2)}px, 0) rotate(${leanDeg.toFixed(2)}deg) scaleY(${m1.scaleY.toFixed(4)})`,
        }}
      >
        {modularParts?.torsoUrl ? (
          <div style={{ position: 'relative', width: 520, height: 640 }}>
            {modularParts.armLeftUrl && (
              <Img
                src={modularParts.armLeftUrl}
                style={{
                  position: 'absolute', left: 60, top: 270, width: 180,
                  transformOrigin: '80% 15%', transform: `rotate(${armLeftDeg.toFixed(2)}deg)`,
                }}
              />
            )}
            <Img src={modularParts.torsoUrl} style={{ position: 'absolute', left: 110, top: 230, width: 300, height: 400, objectFit: 'contain' }} />
            {modularParts.headUrl && (
              <Img
                src={modularParts.headUrl}
                style={{
                  position: 'absolute', left: 140, top: 10, width: 240,
                  transformOrigin: '50% 85%', transform: `rotate(${(headTiltDeg + m1.rot).toFixed(2)}deg)`,
                }}
              />
            )}
            {modularParts.armRightUrl && (
              <Img
                src={modularParts.armRightUrl}
                style={{
                  position: 'absolute', right: 60, top: 270, width: 180,
                  transformOrigin: '20% 15%', transform: `rotate(${armRightDeg.toFixed(2)}deg)`,
                }}
              />
            )}
          </div>
        ) : (
          <div
            style={{
              width: primarySize,
              height: primarySize,
              transformOrigin: '50% 78%',
              transform: `rotate(${(headTiltDeg + m1.rot).toFixed(2)}deg)`,
              filter: m1.glitch
                ? 'drop-shadow(-6px 0 0 #38D9F5) drop-shadow(6px 0 0 #F04438)'
                : isLightBg
                  ? 'drop-shadow(0 18px 32px rgba(15,20,30,0.18))'
                  : 'drop-shadow(0 24px 48px rgba(0,0,0,0.58))',
            }}
          >
            {charUrl && <Img src={charUrl} style={{ width: '100%', height: '100%', objectFit: 'contain' }} />}
          </div>
        )}
      </div>

      {isPair && (
        <div
          style={{
            position: 'absolute',
            left: 1450,
            bottom: primaryBottom,
            transformOrigin: '50% 100%',
            transform: `translate3d(calc(-50% + ${m2.tx.toFixed(2)}px), ${m2.ty.toFixed(2)}px, 0) scaleY(${m2.scaleY.toFixed(4)})`,
          }}
        >
          <div
            style={{
              width: primarySize,
              height: primarySize,
              transformOrigin: '50% 78%',
              transform: `rotate(${m2.rot.toFixed(2)}deg)`,
              filter: isLightBg
                ? 'drop-shadow(0 18px 32px rgba(15,20,30,0.18))'
                : 'drop-shadow(0 24px 48px rgba(0,0,0,0.58))',
            }}
          >
            <Img src={secCharUrl} style={{ width: '100%', height: '100%', objectFit: 'contain' }} />
          </div>
        </div>
      )}

      {/* === LAYER 3: CRISP 1:1 PINNED OUTLINED TYPOGRAPHY (ZERO ZOOM JITTER, ZERO OPAQUE BOXES!) === */}
      {headline && (
        <div
          style={{
            position: 'absolute',
            top: 68,
            left: 120,
            right: 120,
            fontFamily: art.fontDisplay,
            fontSize: 72,
            fontWeight: 900,
            lineHeight: 1.08,
            textAlign: 'center',
            letterSpacing: '-0.035em',
            color: ink,
            textShadow: outlineShadow,
          }}
        >
          {headline.split(' ').map((word, index) => {
            const active = accentWords?.some((w) => w.toLowerCase() === word.toLowerCase());
            return (
              <React.Fragment key={index}>
                {index > 0 ? ' ' : ''}
                <span style={{ color: active ? accent : ink }}>{word}</span>
              </React.Fragment>
            );
          })}
        </div>
      )}

      {/* Clean outlined speech quote (no rectangular box!) */}
      {activeSpeech && (
        <div
          style={{
            position: 'absolute',
            top: headline ? 196 : 120,
            left: primaryX - 240,
            width: 520,
            textAlign: 'center',
            fontFamily: art.fontDisplay,
            fontSize: 40,
            fontWeight: 900,
            letterSpacing: '-0.02em',
            color: activeSpeechTone === 'alert' ? alertCol : activeSpeechTone === 'accent' ? accent : '#FFFFFF',
            textShadow: outlineShadow,
            opacity: speechAlpha1,
          }}
        >
          “{activeSpeech}”
        </div>
      )}

      {isPair && activeSecSpeech && (
        <div
          style={{
            position: 'absolute',
            top: headline ? 196 : 120,
            left: 1450 - 260,
            width: 520,
            textAlign: 'center',
            fontFamily: art.fontDisplay,
            fontSize: 40,
            fontWeight: 900,
            letterSpacing: '-0.02em',
            color: alertCol,
            textShadow: outlineShadow,
            opacity: speechAlpha2,
          }}
        >
          “{activeSecSpeech}”
        </div>
      )}

      {/* Clean outlined role labels below characters (pinned 1:1, never colliding with captions) */}
      {characterLabel && (
        <div
          style={{
            position: 'absolute',
            left: primaryX - 200,
            top: 868,
            width: 400,
            textAlign: 'center',
            fontFamily: art.fontMono,
            fontSize: 26,
            fontWeight: 800,
            letterSpacing: '0.12em',
            textTransform: 'uppercase',
            color: accent,
            textShadow: outlineShadow,
          }}
        >
          {characterLabel}
        </div>
      )}
      {isPair && secondaryCharacterLabel && (
        <div
          style={{
            position: 'absolute',
            left: 1450 - 200,
            top: 868,
            width: 400,
            textAlign: 'center',
            fontFamily: art.fontMono,
            fontSize: 26,
            fontWeight: 800,
            letterSpacing: '0.12em',
            textTransform: 'uppercase',
            color: alertCol,
            textShadow: outlineShadow,
          }}
        >
          {secondaryCharacterLabel}
        </div>
      )}

      {/* Center / Right-stage Floating Animated Prop + Outlined Display Callout (NO heavy dark rectangular box!) */}
      {isPair ? (
        (propSvgMarkup || propLottieData || activeBadge) && (
          <div
            style={{
              position: 'absolute',
              left: '50%',
              top: '55%',
              transform: 'translate(-50%, -50%)',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: 16,
            }}
          >
            {(propSvgMarkup || propLottieData) && (
              <AnimatedSvgIcon
                svgMarkup={propSvgMarkup}
                lottieData={propLottieData}
                size={132}
                startSec={activePropStart}
                style={{ color: isLightBg ? '#111622' : accent }}
              />
            )}
            {activeBadge && (
              <div
                style={{
                  fontFamily: art.fontDisplay,
                  fontSize: 48,
                  fontWeight: 900,
                  color: '#FFFFFF',
                  textShadow: outlineShadow,
                  whiteSpace: 'nowrap',
                }}
              >
                {activeBadge}
              </div>
            )}
          </div>
        )
      ) : (
        (propSvgMarkup || propLottieData || activeBadge) && (
          <div
            style={{
              position: 'absolute',
              right: 120,
              top: headline ? '54%' : '50%',
              transform: 'translateY(-50%)',
              width: 760,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'flex-start',
              gap: 24,
            }}
          >
            {(propSvgMarkup || propLottieData) && (
              <AnimatedSvgIcon
                svgMarkup={propSvgMarkup}
                lottieData={propLottieData}
                size={180}
                startSec={activePropStart}
                style={{ color: isLightBg ? '#111622' : accent }}
              />
            )}
            {activeBadge && (
              <div
                style={{
                  fontFamily: art.fontDisplay,
                  fontSize: 64,
                  fontWeight: 900,
                  letterSpacing: '-0.025em',
                  color: ink,
                  textShadow: outlineShadow,
                  lineHeight: 1.08,
                }}
              >
                {activeBadge}
              </div>
            )}
          </div>
        )
      )}

      {sourceLabel && (
        <div
          style={{
            position: 'absolute',
            left: 88,
            top: 868,
            color: isLightBg ? '#4B5563' : art.inkMuted,
            fontSize: 22,
            fontFamily: art.fontMono,
            fontWeight: 600,
            textShadow: outlineShadow,
          }}
        >
          {sourceLabel}
        </div>
      )}

      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
