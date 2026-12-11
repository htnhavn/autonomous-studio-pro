/**
 * @file SkeletalRigStage.tsx
 * @description Framework v8.0 Hierarchical 2D Skeletal Bone Rig for Modular SVG/PNG Parts.
 *
 * ZERO LLM stickman drawing & ZERO frozen full-frame AI illustrations!
 * Separates "Art Parts" (free CC0 vector packs like Open Peeps / Iconify / custom separated PNG parts)
 * from "Bone Animation" (Remotion forward-kinematics spring rig):
 *   - Bone Tree: `Root/Hip` -> `Torso` (breathing) -> `Head` (expression swap + head-tilt + subtle bob)
 *     + `LeftArm` / `RightArm` (optional separated limb parts snapped to exact `pivotX/pivotY`)
 *     + `FloatingProp` (pre-animated Iconify SMIL SVG or 60fps Lottie JSON reacting in sync!).
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { StampTitle } from './StampTitle';
import type { ArtDirectionTokens, SkeletalPoseKeyframe, StampOverlaySpec, UnidirectionalCameraMove } from './types';

interface SkeletalRigStageProps {
  art: ArtDirectionTokens;
  /** Map of expression name -> resolved image/SVG URL (e.g. `{ calm: "...", concerned: "...", awe: "..." }`) */
  expressionUrls: Record<string, string>;
  /** Optional separated modular limb URLs when rigging individual torso/head/arm PNG/SVG parts */
  modularParts?: {
    torsoUrl?: string;
    headUrl?: string;
    armLeftUrl?: string;
    armRightUrl?: string;
  };
  poseTrack: SkeletalPoseKeyframe[];
  svgMarkups?: Record<string, string>;
  lottieAssets?: Record<string, Record<string, unknown>>;
  backdropMood?: 'warm-morning' | 'cold-studio' | 'paper-editorial';
  cameraMove?: UnidirectionalCameraMove;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const SkeletalRigStage: React.FC<SkeletalRigStageProps> = ({
  art,
  expressionUrls,
  modularParts,
  poseTrack,
  svgMarkups = {},
  lottieAssets = {},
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

  // Interpolate bone angles smoothly across `poseTrack[]`
  let leanDeg = poses[0].leanDeg ?? 0;
  let headTiltDeg = poses[0].headTiltDeg ?? 0;
  let armLeftDeg = poses[0].armLeftDeg ?? 0;
  let armRightDeg = poses[0].armRightDeg ?? 0;
  let activeExpr = poses[0].expression ?? Object.keys(expressionUrls)[0] ?? 'calm';
  let activePropSvg = poses[0].propSvgKey;
  let activePropLottie = poses[0].propLottieKey;
  let activePropStart = poses[0].atSec;
  let activeBadge = poses[0].captionBadge;

  for (let i = 1; i < poses.length; i++) {
    const prev = poses[i - 1];
    const cur = poses[i];
    if (t >= cur.atSec) {
      const blend = interpolate(t, [cur.atSec, cur.atSec + 0.28], [0, 1], {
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
      }
    }
  }

  // Subtle organic breathing & micro-alive physics (strictly restrained, zero dizzy camera shake!)
  const breathY = Math.sin(t * 2.1) * 4.0;
  const breathScaleY = 1.0 + Math.sin(t * 2.1) * 0.012;
  const microHeadDeg = Math.sin(t * 1.45) * 1.4;

  // Unidirectional smooth camera move
  let camScale = 1.0;
  let camTx = 0;
  if (cameraMove === 'dolly-in') camScale = interpolate(p, [0, 1], [1.0, 1.06]);
  else if (cameraMove === 'dolly-out') camScale = interpolate(p, [0, 1], [1.06, 1.0]);
  else if (cameraMove === 'snap-in') {
    const sn = interpolate(t, [0, 0.24], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.exp) });
    camScale = 1.0 + 0.06 * sn + 0.02 * p;
  } else if (cameraMove === 'pan-right') {
    camScale = 1.05;
    camTx = interpolate(p, [0, 1], [-24, 24]);
  }

  const bgGradient =
    backdropMood === 'paper-editorial'
      ? `radial-gradient(circle at 42% 45%, #F4EFE6 0%, ${art.paperSurface} 68%, #D6CFC2 100%)`
      : backdropMood === 'warm-morning'
        ? 'radial-gradient(circle at 38% 36%, #24212D 0%, #141722 55%, #0B0D14 100%)'
        : 'radial-gradient(circle at 50% 42%, #172033 0%, #0C1018 72%, #07090F 100%)';

  const isLightBg = backdropMood === 'paper-editorial';
  const charUrl = expressionUrls[activeExpr] ?? Object.values(expressionUrls)[0] ?? '';

  const propSvgMarkup = activePropSvg ? svgMarkups[activePropSvg] : undefined;
  const propLottieData = activePropLottie ? lottieAssets[activePropLottie] : undefined;

  return (
    <AbsoluteFill style={{ background: bgGradient, overflow: 'hidden' }}>
      {/* Clean geometric studio lighting arcs (modern Kurzgesagt / Vox vector depth) */}
      <AbsoluteFill style={{ transform: `translate3d(${camTx.toFixed(1)}px, 0, 0) scale(${camScale.toFixed(4)})` }}>
        <svg width={1920} height={1080} style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
          {/* Soft floor horizon shadow */}
          <ellipse cx={640} cy={920} rx={320} ry={34} fill={isLightBg ? 'rgba(18,22,30,0.14)' : 'rgba(0,0,0,0.48)'} />
          {/* Studio backdrop accent halo behind character */}
          <circle
            cx={640}
            cy={520}
            r={310}
            fill={backdropMood === 'warm-morning' ? 'rgba(245,166,35,0.12)' : 'rgba(56,217,245,0.10)'}
          />
          <circle
            cx={640}
            cy={520}
            r={355}
            fill="none"
            stroke={isLightBg ? 'rgba(20,24,32,0.08)' : 'rgba(255,255,255,0.07)'}
            strokeWidth={1.5}
            strokeDasharray="6 10"
          />
        </svg>

        {/* === HIERARCHICAL 2D BONE RIG (Root/Hip -> Torso -> Head + Optional Limbs) === */}
        <div
          style={{
            position: 'absolute',
            left: 640,
            bottom: 120,
            transformOrigin: '50% 100%',
            transform: `translate3d(-50%, ${breathY.toFixed(1)}px, 0) rotate(${leanDeg.toFixed(2)}deg) scaleY(${breathScaleY.toFixed(4)})`,
          }}
        >
          {modularParts?.torsoUrl ? (
            /* Mode A: Separated Modular Parts Snapped to Exact Bone Pivots */
            <div style={{ position: 'relative', width: 520, height: 680 }}>
              {modularParts.armLeftUrl && (
                <Img
                  src={modularParts.armLeftUrl}
                  style={{
                    position: 'absolute',
                    left: 60,
                    top: 290,
                    width: 180,
                    transformOrigin: '80% 15%',
                    transform: `rotate(${armLeftDeg.toFixed(2)}deg)`,
                  }}
                />
              )}
              <Img
                src={modularParts.torsoUrl}
                style={{ position: 'absolute', left: 110, top: 250, width: 300, height: 420, objectFit: 'contain' }}
              />
              {modularParts.headUrl && (
                <Img
                  src={modularParts.headUrl}
                  style={{
                    position: 'absolute',
                    left: 140,
                    top: 20,
                    width: 240,
                    transformOrigin: '50% 85%',
                    transform: `rotate(${(headTiltDeg + microHeadDeg).toFixed(2)}deg)`,
                  }}
                />
              )}
              {modularParts.armRightUrl && (
                <Img
                  src={modularParts.armRightUrl}
                  style={{
                    position: 'absolute',
                    right: 60,
                    top: 290,
                    width: 180,
                    transformOrigin: '20% 15%',
                    transform: `rotate(${armRightDeg.toFixed(2)}deg)`,
                  }}
                />
              )}
            </div>
          ) : (
            /* Mode B: CC0 Vector Character Rig (Open Peeps / DiceBear multi-expression SVG on bone hierarchy) */
            <div
              style={{
                width: 680,
                height: 680,
                transformOrigin: '50% 78%',
                transform: `rotate(${(headTiltDeg + microHeadDeg).toFixed(2)}deg)`,
                filter: isLightBg
                  ? 'drop-shadow(0 18px 34px rgba(15,20,30,0.16))'
                  : 'drop-shadow(0 24px 48px rgba(0,0,0,0.55))',
              }}
            >
              {charUrl && <Img src={charUrl} style={{ width: '100%', height: '100%', objectFit: 'contain' }} />}
            </div>
          )}
        </div>

        {/* === RIGHT STAGE: PRE-ANIMATED SVG / LOTTIE PROP & CALLOUT PANEL === */}
        {(propSvgMarkup || propLottieData || activeBadge) && (
          <div
            style={{
              position: 'absolute',
              right: 130,
              top: '50%',
              transform: 'translateY(-50%)',
              width: 720,
              padding: '44px 48px',
              borderLeft: `3px solid ${art.accentPrimary}`,
              background: isLightBg ? 'rgba(255,255,255,0.72)' : 'rgba(14,18,28,0.76)',
              boxShadow: '0 24px 64px rgba(0,0,0,0.32)',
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
                size={156}
                startSec={activePropStart}
              />
            )}
            {activeBadge && (
              <div
                style={{
                  fontFamily: art.fontDisplay,
                  fontSize: 54,
                  fontWeight: 900,
                  letterSpacing: '-0.025em',
                  color: isLightBg ? '#111622' : art.inkPrimary,
                  lineHeight: 1.06,
                }}
              >
                {activeBadge}
              </div>
            )}
          </div>
        )}
      </AbsoluteFill>

      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
