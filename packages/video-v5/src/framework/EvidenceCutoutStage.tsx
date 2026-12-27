/**
 * @file EvidenceCutoutStage.tsx
 * @description Framework v8.0 3D Floating Editorial Newspaper / Filing / Quote Cutout Stage.
 *
 * Zero AI images needed: renders crisp physical-feeling press clippings, reports, or headline cutouts
 * in CSS 3D perspective with 12fps optical yellow marker sweep over `highlightPhrase`, surround vignette,
 * and optional pre-animated Iconify SVG / Lottie icon badge!
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay, TORN_PAPER_CLIP_PATH } from './TactileFX';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

interface EvidenceCutoutStageProps {
  art: ArtDirectionTokens;
  publication: string;
  dateLabel?: string;
  headline: string;
  bodyExcerpt: string;
  highlightPhrase?: string;
  highlightAtSec?: number;
  badgeSvgKey?: string;
  badgeLottieKey?: string;
  backdropImageUrl?: string;
  theme?: 'paper-desk' | 'photo-blur' | 'cinema-dark';
  svgMarkups?: Record<string, string>;
  lottieAssets?: Record<string, Record<string, unknown>>;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const EvidenceCutoutStage: React.FC<EvidenceCutoutStageProps> = ({
  art,
  publication,
  dateLabel,
  headline,
  bodyExcerpt,
  highlightPhrase,
  highlightAtSec = 0.45,
  badgeSvgKey,
  badgeLottieKey,
  backdropImageUrl,
  theme = 'paper-desk',
  svgMarkups = {},
  lottieAssets = {},
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  const pop = spring({ frame, fps, config: { damping: 18, stiffness: 130, mass: 0.85 } });
  const scale = interpolate(pop, [0, 1], [0.92, 1.0]) * interpolate(p, [0, 1], [1.0, 1.05]);
  const rotX = interpolate(p, [0, 1], [6.5, 3.0]);
  const rotY = interpolate(p, [0, 1], [-5.5, -2.0]);
  // Dodford 0:04 Focus-Rack entrance: clipping enters out-of-focus and snaps sharp in 5 frames!
  const enterBlur = interpolate(t, [0, 0.2], [8.5, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  // 12fps tactile marker sweep
  const hlDt = Math.max(0, t - highlightAtSec);
  const hlStepped = Math.floor(hlDt * 12) / 12;
  const hlPct = Math.max(0, Math.min(100, (hlStepped / 0.45) * 100));

  const renderHighlightedBody = () => {
    if (!highlightPhrase) return bodyExcerpt;
    const idx = bodyExcerpt.toLowerCase().indexOf(highlightPhrase.toLowerCase());
    if (idx < 0) return bodyExcerpt;
    const before = bodyExcerpt.slice(0, idx);
    const match = bodyExcerpt.slice(idx, idx + highlightPhrase.length);
    const after = bodyExcerpt.slice(idx + highlightPhrase.length);
    return (
      <>
        {before}
        <span
          style={{
            position: 'relative',
            display: 'inline',
            padding: '2px 6px',
            backgroundImage: 'linear-gradient(90deg, rgba(255,212,42,0.78), rgba(255,212,42,0.78))',
            backgroundRepeat: 'no-repeat',
            backgroundSize: `${hlPct.toFixed(1)}% 100%`,
            fontWeight: 700,
            color: '#0D1017',
          }}
        >
          {match}
        </span>
        {after}
      </>
    );
  };

  const badgeSvg = badgeSvgKey ? svgMarkups[badgeSvgKey] : undefined;
  const badgeLottie = badgeLottieKey ? lottieAssets[badgeLottieKey] : undefined;

  return (
    <AbsoluteFill
      style={{
        justifyContent: 'center',
        alignItems: 'center',
        perspective: 1650,
        overflow: 'hidden',
      }}
    >
      <CinemaSurfaceBackdrop
        variant={backdropImageUrl ? 'photo-blur' : theme === 'paper-desk' ? 'paper-grain' : 'cinema-grain'}
        baseColor={theme === 'paper-desk' ? '#DCD4C4' : '#12151E'}
        backdropImageUrl={backdropImageUrl}
      />
      {/* Physical Paper Cutout Card in 3D Perspective with Focus-Rack & Roughened Paper Edge */}
      <div
        style={{
          width: 1280,
          backgroundColor: '#F6F1E6',
          color: '#151922',
          padding: '64px 80px',
          boxShadow: '0 40px 96px rgba(24,20,14,0.42), 0 0 0 1px rgba(20,24,34,0.14)',
          transform: `scale(${scale.toFixed(4)}) rotateX(${rotX.toFixed(2)}deg) rotateY(${rotY.toFixed(2)}deg) rotateZ(-0.6deg)`,
          clipPath: TORN_PAPER_CLIP_PATH,
          filter: enterBlur > 0.1 ? `blur(${enterBlur.toFixed(1)}px)` : undefined,
          position: 'relative',
        }}
      >
        {/* Top Masthead Rule */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            borderBottom: '3px solid #151922',
            paddingBottom: 18,
            marginBottom: 30,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            {(badgeSvg || badgeLottie) && <AnimatedSvgIcon svgMarkup={badgeSvg} lottieData={badgeLottie} size={46} startSec={0.1} />}
            <span
              style={{
                fontFamily: art.fontMono,
                fontSize: 18,
                fontWeight: 800,
                letterSpacing: '0.18em',
                textTransform: 'uppercase',
              }}
            >
              {publication}
            </span>
          </div>
          {dateLabel && (
            <span style={{ fontFamily: art.fontMono, fontSize: 16, color: '#5A6270', letterSpacing: '0.12em' }}>
              {dateLabel}
            </span>
          )}
        </div>

        {/* Serif Editorial Headline */}
        <div
          style={{
            fontFamily: art.fontSerif,
            fontSize: 56,
            fontWeight: 700,
            lineHeight: 1.12,
            letterSpacing: '-0.015em',
            marginBottom: 28,
            color: '#10131A',
          }}
        >
          {headline}
        </div>

        {/* Body Excerpt with 12fps Optical Marker Highlight */}
        <div
          style={{
            fontFamily: art.fontSerif,
            fontSize: 30,
            lineHeight: 1.56,
            color: '#2A303D',
          }}
        >
          {renderHighlightedBody()}
        </div>
      </div>

      <DualFpsCrumpleOverlay mode="paper" opacity={0.18} stepFps={12} />
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
