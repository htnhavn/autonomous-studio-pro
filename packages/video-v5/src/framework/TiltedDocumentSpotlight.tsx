/**
 * @file TiltedDocumentSpotlight.tsx
 * @description Generic 3D-Tilted Real Document/PDF Snap-Zoom + Optical DOF Blur-Isolate Primitive.
 *
 * Works for ANY real high-DPI PDF/paper/report/filing (arXiv, SEC 10-K, IMF, patent, article):
 *   1. True CSS 3D perspective tilt (Kallaway Gary Provost optical depth) on warm drafting paper.
 *   2. Rapid 220ms exponential SNAP-ZOOM directly onto exact `pypdfium2` word bounding boxes.
 *   3. Heavy 15px Gaussian surround blur + dim isolating ONLY the active highlighted line.
 *   4. 12fps stepped optical yellow-amber highlighter (`mix-blend-mode: multiply`).
 *   5. Smooth continuous 3D camera glide across multiple `focusTargets[]` (zero jarring jump-cut!).
 *   6. Physical `<StampTitle style="stamp-slam" />` distilled callout above spotlight (zero wobble!).
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay, RoughenEdgesDefs } from './TactileFX';
import type { ArtDirectionTokens, DocumentFocusTarget, StampOverlaySpec } from './types';

interface TiltedDocumentSpotlightProps {
  art: ArtDirectionTokens;
  docImageUrl: string;
  docAspectRatio?: number;
  focusTargets: DocumentFocusTarget[];
  surroundBlurPx?: number;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const TiltedDocumentSpotlight: React.FC<TiltedDocumentSpotlightProps> = ({
  art,
  docImageUrl,
  docAspectRatio = 1.207,
  focusTargets,
  surroundBlurPx = 15,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;

  // Compute physical paper plate size centered on 1920x1080 drafting desk
  const maxH = height * 0.88;
  const maxW = width * 0.76;
  const plateH = Math.min(maxH, maxW / docAspectRatio);
  const plateW = plateH * docAspectRatio;
  const plateLeft = (width - plateW) / 2;
  const plateTop = (height - plateH) / 2;

  const targets =
    focusTargets.length > 0
      ? focusTargets
      : [
          {
            atSec: 0.25,
            highlightDurSec: 0.45,
            zoom: 2.2,
            boxes: [{ x: 0.25, y: 0.45, w: 0.5, h: 0.05 }],
          },
        ];

  const getTargetCenter = (ft: DocumentFocusTarget) => {
    if (!ft.boxes || ft.boxes.length === 0) {
      return { cx: width * 0.5, cy: height * 0.5, bandTopPct: 42, bandBotPct: 58 };
    }
    const avgX = ft.boxes.reduce((s, b) => s + b.x + b.w * 0.5, 0) / ft.boxes.length;
    const avgY = ft.boxes.reduce((s, b) => s + b.y + b.h * 0.5, 0) / ft.boxes.length;
    const minY = Math.min(...ft.boxes.map((b) => b.y));
    const maxY = Math.max(...ft.boxes.map((b) => b.y + b.h));
    return {
      cx: plateLeft + avgX * plateW,
      cy: plateTop + avgY * plateH,
      bandTopPct: Math.max(0, minY * 100 - 3.0),
      bandBotPct: Math.min(100, maxY * 100 + 3.0),
    };
  };

  // Compute rapid 220ms exponential Snap-Zoom into target 0, then smooth 300ms glide to target k
  const t0 = targets[0];
  const c0 = getTargetCenter(t0);
  const snapP = interpolate(t, [t0.atSec, t0.atSec + 0.24], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.exp),
  });

  let zoom = interpolate(snapP, [0, 1], [1.02, t0.zoom]);
  let camX = interpolate(snapP, [0, 1], [width * 0.5, c0.cx]);
  let camY = interpolate(snapP, [0, 1], [height * 0.5, c0.cy]);
  let bandTop = c0.bandTopPct;
  let bandBot = c0.bandBotPct;
  let rotX = interpolate(snapP, [0, 1], [3.5, 7.5]);
  let rotY = interpolate(snapP, [0, 1], [-2.5, -5.0]);
  let activeCallout = t >= t0.atSec + 0.14 ? t0.stampCallout : undefined;
  let activeCalloutStart = t0.atSec + 0.14;
  let activeCalloutAccent = t0.accentColor ?? art.accentPrimary;

  for (let k = 1; k < targets.length; k++) {
    const tk = targets[k];
    if (t >= tk.atSec) {
      const prev = getTargetCenter(targets[k - 1]);
      const cur = getTargetCenter(tk);
      const glideP = interpolate(t, [tk.atSec, tk.atSec + 0.30], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.exp),
      });
      zoom = interpolate(glideP, [0, 1], [targets[k - 1].zoom, tk.zoom]);
      camX = interpolate(glideP, [0, 1], [prev.cx, cur.cx]);
      camY = interpolate(glideP, [0, 1], [prev.cy, cur.cy]);
      bandTop = interpolate(glideP, [0, 1], [prev.bandTopPct, cur.bandTopPct]);
      bandBot = interpolate(glideP, [0, 1], [prev.bandBotPct, cur.bandBotPct]);
      rotY = interpolate(glideP, [0, 1], [-5.0, 4.5]);
      activeCallout = t >= tk.atSec + 0.12 ? tk.stampCallout : undefined;
      activeCalloutStart = tk.atSec + 0.12;
      activeCalloutAccent = tk.accentColor ?? art.accentPrimary;
    }
  }

  // Ultra-subtle unidirectional creep (0.5%/s, zero dizzy wobble!)
  zoom += 0.006 * t;
  const tx = (width * 0.5 - camX) * zoom;
  const ty = (height * 0.5 - camY) * zoom;

  // Feathered optical spotlight mask revealing ONLY the sharp active line over the blurred document!
  const topFade = Math.max(0, bandTop - 2.5);
  const botFade = Math.min(100, bandBot + 2.5);
  const spotlightMask = `linear-gradient(180deg, transparent ${topFade}%, black ${bandTop}%, black ${bandBot}%, transparent ${botFade}%)`;

  const renderPaperWithHighlights = (isBlurredLayer: boolean) => (
    <div
      style={{
        position: 'absolute',
        left: plateLeft,
        top: plateTop,
        width: plateW,
        height: plateH,
        backgroundColor: '#FFFFFF',
        boxShadow: isBlurredLayer ? '0 36px 90px rgba(0,0,0,0.45)' : 'none',
        overflow: 'hidden',
        maskImage: !isBlurredLayer && snapP > 0.05 ? spotlightMask : undefined,
        WebkitMaskImage: !isBlurredLayer && snapP > 0.05 ? spotlightMask : undefined,
      }}
    >
      <Img
        src={docImageUrl}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'fill',
          display: 'block',
        }}
      />
      {/* 12fps tactile Vox yellow-amber optical marker sweeps on exact PyMuPDF/PDFium bboxes */}
      {!isBlurredLayer &&
        targets.map((ft, fIdx) => {
          const hlStart = ft.atSec + 0.06;
          if (t < hlStart) return null;
          // 12fps stepped sweep for physical marker feel
          const tStepped = Math.floor((t - hlStart) * 12) / 12;
          const sw = Math.max(0, Math.min(1, tStepped / Math.max(0.12, ft.highlightDurSec)));
          return ft.boxes.map((b, bIdx) => (
            <div
              key={`${fIdx}-${bIdx}`}
              style={{
                position: 'absolute',
                left: `${b.x * 100 - 0.3}%`,
                top: `${b.y * 100 - 0.35}%`,
                width: `${(b.w * 100 + 0.6) * sw}%`,
                height: `${b.h * 100 + 0.7}%`,
                backgroundColor: 'rgba(255, 212, 42, 0.78)',
                mixBlendMode: 'darken',
                filter: 'url(#roughenMarker)',
                transform: 'rotate(-0.4deg)',
                borderBottom: '2px solid rgba(217, 119, 6, 0.85)',
              }}
            />
          ));
        })}
    </div>
  );

  return (
    <AbsoluteFill
      style={{
        perspective: 1650,
        overflow: 'hidden',
      }}
    >
      <RoughenEdgesDefs />
      <CinemaSurfaceBackdrop variant="paper-grain" baseColor={art.paperSurface} />
      {/* 3D Tilted Camera Stage */}
      <AbsoluteFill
        style={{
          transform: `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, 0) scale(${zoom.toFixed(4)}) rotateX(${rotX.toFixed(2)}deg) rotateY(${rotY.toFixed(2)}deg)`,
          transformOrigin: '50% 50%',
        }}
      >
        {/* Layer 1: Optical Depth-of-Field Blurred & Dimmed Surround Document */}
        <AbsoluteFill
          style={{
            filter: `blur(${(surroundBlurPx * snapP).toFixed(1)}px) brightness(${interpolate(snapP, [0, 1], [1.0, 0.56]).toFixed(3)})`,
          }}
        >
          {renderPaperWithHighlights(true)}
        </AbsoluteFill>

        {/* Layer 2: Razor-Sharp Highlighted Spotlight Band (masked in exact paper-plate coords) */}
        <AbsoluteFill>{renderPaperWithHighlights(false)}</AbsoluteFill>
      </AbsoluteFill>

      {/* Subtle lens vignette */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background: 'radial-gradient(ellipse 84% 78% at 50% 50%, transparent 52%, rgba(10,12,16,0.52) 100%)',
        }}
      />

      {/* Physical Stamped Callout ABOVE spotlight (rock-solid stillness, zero dizzy wobble!) */}
      {activeCallout && (
        <StampTitle
          art={art}
          durationInFrames={durationInFrames}
          spec={{
            style: 'stamp-slam',
            headline: activeCallout,
            accentColor: activeCalloutAccent,
            blurBackground: false,
            appearAtSec: activeCalloutStart,
            fontSizePx: 86,
            yPct: 0.22,
          }}
        />
      )}

      <DualFpsCrumpleOverlay mode="paper" opacity={0.18} stepFps={12} />
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
