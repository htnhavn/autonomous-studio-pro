/**
 * @file PrimarySourcePlate.tsx
 * @description Engine B — 3D Perspective Physical Archival Document / arXiv Paper / Web Plate
 * with Rough.js hand-inked technical annotations & animated optical highlighter sweep.
 *
 * Renders high-DPI Chromium-captured primary-source PNG plates floating in 3D space
 * with multi-layered physical shadow, rack-focus zoom into the key passage, and organic
 * Rough.js editorial annotations (Lemmino / Vox / Modern MBA craft).
 */

import React, { useEffect, useRef } from 'react';
import { AbsoluteFill, Easing, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import rough from 'roughjs';
import type { BrandTokens } from '../brand/tokens';

interface HighlightBox {
  xPct: number;
  yPct: number;
  wPct: number;
  hPct: number;
  label?: string;
}

export const PrimarySourcePlate: React.FC<{
  brand: BrandTokens;
  payload: Record<string, unknown>;
  evidenceAssets: Record<string, string>;
  durationInFrames: number;
}> = ({ brand, payload, evidenceAssets, durationInFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const svgRef = useRef<SVGSVGElement | null>(null);

  const plateId = String(payload.plateId ?? '');
  const imgSrc = evidenceAssets[plateId] ?? String(payload.fallbackUrl ?? '');
  const eyebrow = String(payload.eyebrow ?? 'PRIMARY SOURCE // FORENSIC TEARDOWN');
  const title = String(payload.title ?? 'ARXIV EVIDENCE PLATE');
  const takeaway = String(payload.takeaway ?? '');
  const highlight = (payload.highlight as HighlightBox | undefined) ?? {
    xPct: 12,
    yPct: 48,
    wPct: 68,
    hPct: 11,
    label: 'KEY FINDING',
  };

  const enter = spring({ frame, fps, config: brand.springConfig });
  const p = frame / Math.max(1, durationInFrames - 1);

  // 3D perspective glide: enters tilted in space, settles smoothly while slowly zooming toward the key metric
  const rotY = interpolate(p, [0, 0.35, 1], [-12, -5.5, -2.5], { easing: Easing.out(Easing.cubic) });
  const rotX = interpolate(p, [0, 0.35, 1], [6.5, 2.8, 1.2], { easing: Easing.out(Easing.cubic) });
  const zoom = interpolate(p, [0, 0.35, 1], [0.94, 1.0, 1.06], { easing: Easing.out(Easing.cubic) });
  const plateY = interpolate(enter, [0, 1], [70, 0]);

  // Optical highlighter sweep progress across the target line
  const sweepPct = interpolate(frame, [20, 48], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  // Draw authentic Rough.js hand-inked architectural circle/underline over the plate
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);

    if (frame < 24) return;
    const rc = rough.svg(svg);
    const w = 1120;
    const h = 736;
    const hx = (highlight.xPct / 100) * w;
    const hy = (highlight.yPct / 100) * h;
    const hw = (highlight.wPct / 100) * w;
    const hh = (highlight.hPct / 100) * h;

    // Deterministic seed so the hand-drawn ink line stays steady (or subtly 8fps tactile)
    const inkSeed = 42;
    const box = rc.rectangle(hx - 10, hy - 8, hw + 20, hh + 16, {
      stroke: '#D97706',
      strokeWidth: 3.2,
      roughness: 1.65,
      bowing: 1.4,
      seed: inkSeed,
    });
    svg.appendChild(box);
  }, [frame >= 24, highlight.hPct, highlight.wPct, highlight.xPct, highlight.yPct]);

  return (
    <AbsoluteFill style={{ flexDirection: 'row', alignItems: 'center', padding: '80px 92px', gap: 68 }}>
      {/* Left editorial commentary column (34% width) */}
      <div style={{ flex: '0.52', display: 'flex', flexDirection: 'column', gap: 22 }}>
        <div
          style={{
            fontFamily: brand.fontMono,
            fontSize: 14,
            letterSpacing: '0.2em',
            color: brand.accentPrimary,
            textTransform: 'uppercase',
            opacity: enter,
          }}
        >
          {eyebrow}
        </div>
        <div
          style={{
            fontFamily: brand.fontDisplay,
            fontSize: 48,
            fontWeight: 700,
            letterSpacing: '-0.03em',
            lineHeight: 1.08,
            color: brand.inkPrimary,
            opacity: enter,
          }}
        >
          {title}
        </div>
        <div style={{ width: 96, height: 2, backgroundColor: brand.accentSecondary }} />
        {takeaway && (
          <div
            style={{
              fontFamily: brand.fontBody,
              fontSize: 23,
              lineHeight: 1.52,
              color: brand.inkSecondary,
              opacity: interpolate(frame, [10, 24], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
            }}
          >
            {takeaway}
          </div>
        )}
        {highlight.label && (
          <div
            style={{
              marginTop: 12,
              borderLeft: `3px solid ${brand.accentPrimary}`,
              paddingLeft: 16,
              fontFamily: brand.fontMono,
              fontSize: 16,
              color: brand.accentPrimary,
              letterSpacing: '0.08em',
              opacity: interpolate(frame, [24, 38], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
            }}
          >
            &gt; {highlight.label}
          </div>
        )}
      </div>

      {/* Right 3D perspective primary-source physical plate (66% width) */}
      <div
        style={{
          flex: '1.0',
          perspective: 1600,
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
        }}
      >
        <div
          style={{
            position: 'relative',
            width: 1120,
            height: 736,
            transform: `translateY(${plateY}px) rotateY(${rotY}deg) rotateX(${rotX}deg) scale(${zoom})`,
            transformStyle: 'preserve-3d',
            boxShadow: '0 42px 110px rgba(0,0,0,0.78), 0 0 0 1px rgba(237,234,226,0.16)',
            overflow: 'hidden',
            backgroundColor: '#F4F1EA',
          }}
        >
          {imgSrc ? (
            <Img
              src={imgSrc}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
              }}
            />
          ) : (
            <div
              style={{
                width: '100%',
                height: '100%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontFamily: brand.fontMono,
                color: '#16181D',
              }}
            >
              MISSING EVIDENCE PLATE: {plateId}
            </div>
          )}

          {/* Animated Optical Amber Highlighter Sweep */}
          <div
            style={{
              position: 'absolute',
              left: `${highlight.xPct}%`,
              top: `${highlight.yPct}%`,
              width: `${(highlight.wPct * sweepPct) / 100}%`,
              height: `${highlight.hPct}%`,
              backgroundColor: 'rgba(245, 166, 35, 0.34)',
              mixBlendMode: 'multiply',
              borderBottom: '3px solid rgba(217, 119, 6, 0.85)',
              pointerEvents: 'none',
            }}
          />

          {/* Rough.js Hand-Inked Technical Annotation Overlay */}
          <svg
            ref={svgRef}
            width={1120}
            height={736}
            style={{
              position: 'absolute',
              inset: 0,
              pointerEvents: 'none',
              opacity: interpolate(frame, [24, 34], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
            }}
          />
        </div>
      </div>
    </AbsoluteFill>
  );
};
