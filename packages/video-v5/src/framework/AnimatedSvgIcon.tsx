/**
 * @file AnimatedSvgIcon.tsx
 * @description Deterministic Frame-Scrubbed Renderer for Pre-Animated SVGs & Lottie JSONs.
 *
 * Solves headless Chromium SMIL wall-clock desync:
 *   - For pre-animated SMIL SVGs (`line-md`, `meteocons`, `svg-spinners`), parses inline SVG
 *     and calls native W3C `svgEl.pauseAnimations(); svgEl.setCurrentTime(localSec)` every frame
 *     so stroke draw-ins, pulsing alerts, and weather loops render 100% deterministically!
 *   - For commercial-safe Lottie JSONs (Google Noto Animated Emoji, LottieFiles), delegates to
 *     `@remotion/lottie` `<Lottie />` which scrubs `lottie-web` to the exact frame!
 */

import React, { useLayoutEffect, useRef } from 'react';
import { Lottie, type LottieAnimationData } from '@remotion/lottie';
import { useCurrentFrame, useVideoConfig } from 'remotion';

interface AnimatedSvgIconProps {
  svgMarkup?: string;
  lottieData?: Record<string, unknown>;
  size?: number;
  startSec?: number;
  loopSec?: number;
  playbackRate?: number;
  style?: React.CSSProperties;
}

export const AnimatedSvgIcon: React.FC<AnimatedSvgIconProps> = ({
  svgMarkup,
  lottieData,
  size = 96,
  startSec = 0,
  loopSec,
  playbackRate = 1.0,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const containerRef = useRef<HTMLDivElement>(null);

  const localSec = Math.max(0, (frame / fps - startSec) * playbackRate);
  const scrubbedSec = loopSec && loopSec > 0 ? localSec % loopSec : localSec;

  useLayoutEffect(() => {
    const host = containerRef.current;
    if (!host) return;
    const svgEl = host.querySelector('svg') as SVGSVGElement | null;
    if (!svgEl) return;
    svgEl.setAttribute('width', '100%');
    svgEl.setAttribute('height', '100%');
    try {
      if (typeof svgEl.pauseAnimations === 'function') {
        svgEl.pauseAnimations();
      }
      if (typeof svgEl.setCurrentTime === 'function') {
        svgEl.setCurrentTime(scrubbedSec);
      }
    } catch {
      // Static SVG without SMIL timeline
    }
  }, [scrubbedSec, svgMarkup]);

  if (lottieData) {
    return (
      <div style={{ width: size, height: size, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', ...style }}>
        <Lottie
          animationData={lottieData as unknown as LottieAnimationData}
          playbackRate={playbackRate}
          loop
          style={{ width: '100%', height: '100%' }}
        />
      </div>
    );
  }

  if (svgMarkup) {
    return (
      <div
        ref={containerRef}
        style={{
          width: size,
          height: size,
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          ...style,
        }}
        dangerouslySetInnerHTML={{ __html: svgMarkup }}
      />
    );
  }

  return null;
};
