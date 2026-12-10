/**
 * @file CinematicCamera.tsx
 * @description 2.5D Virtual Camera Rig with `@remotion/noise` organic drift,
 * rack-focus depth entry, and smooth editorial push/pull choreography.
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { noise2D } from '@remotion/noise';
import type { CameraMoveId } from '../types/v5-brief';

interface CinematicCameraProps {
  move?: CameraMoveId;
  durationInFrames: number;
  seed?: string;
  children: React.ReactNode;
}

export const CinematicCamera: React.FC<CinematicCameraProps> = ({
  move = 'slow-push',
  durationInFrames,
  seed = 'cam',
  children,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = Math.max(0, Math.min(1, frame / Math.max(1, durationInFrames - 1)));

  // Subtle organic cinema handheld/gimbal micro-drift
  const driftX = noise2D(`${seed}-x`, t * 0.25, 0.1) * 3.5;
  const driftY = noise2D(`${seed}-y`, 0.3, t * 0.22) * 2.5;
  const driftRot = noise2D(`${seed}-r`, t * 0.18, 0.7) * 0.14;

  let scale = 1.0;
  let tx = 0;
  let ty = 0;
  let blurPx = 0;

  switch (move) {
    case 'slow-push':
      scale = interpolate(p, [0, 1], [1.0, 1.048], { easing: Easing.out(Easing.cubic) });
      break;
    case 'slow-pull':
      scale = interpolate(p, [0, 1], [1.055, 1.0], { easing: Easing.out(Easing.cubic) });
      break;
    case 'drift-right':
      scale = 1.035;
      tx = interpolate(p, [0, 1], [-18, 18], { easing: Easing.inOut(Easing.sin) });
      break;
    case 'drift-left':
      scale = 1.035;
      tx = interpolate(p, [0, 1], [18, -18], { easing: Easing.inOut(Easing.sin) });
      break;
    case 'rack-focus':
      scale = interpolate(p, [0, 0.22, 1], [1.07, 1.015, 1.035], {
        easing: Easing.out(Easing.cubic),
      });
      blurPx = interpolate(frame, [0, 14], [7, 0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.quad),
      });
      break;
    case 'impact-settle':
      scale = interpolate(frame, [0, 10, durationInFrames], [1.09, 1.005, 1.028], {
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.exp),
      });
      break;
    case 'static-handheld':
    default:
      scale = 1.012;
      break;
  }

  return (
    <AbsoluteFill
      style={{
        transform: `translate3d(${(tx + driftX).toFixed(2)}px, ${(ty + driftY).toFixed(2)}px, 0) scale(${scale.toFixed(4)}) rotate(${driftRot.toFixed(3)}deg)`,
        filter: blurPx > 0.15 ? `blur(${blurPx.toFixed(2)}px)` : undefined,
        transformOrigin: '50% 50%',
        willChange: 'transform',
      }}
    >
      {children}
    </AbsoluteFill>
  );
};
