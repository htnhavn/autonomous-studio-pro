/**
 * @file AnimatedMapStage.tsx
 * @description Framework v8.0 Real Vector World Map & Geodesic Route Flyover (`d3-geo` + `world-atlas`).
 *
 * Vox / Johnny Harris / Fern documentary cartography primitive:
 *   - Uses real `world-atlas/countries-110m.json` TopoJSON (ZERO fake drawings!).
 *   - Smooth unidirectional zoom/fly-to any `(focusLon, focusLat)` coordinate.
 *   - Animated glowing great-circle geodesic routes (`routes[]`) drawn progressively with `stroke-dashoffset`.
 *   - Pulsing city radar pins (`pins[]`) with razor-sharp mono labels and optional `StampTitle`.
 */

import React, { useMemo } from 'react';
import { geoInterpolate, geoNaturalEarth1, geoPath } from 'd3-geo';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { feature } from 'topojson-client';
import worldAtlas from 'world-atlas/countries-110m.json';
import { StampTitle } from './StampTitle';
import type { ArtDirectionTokens, MapPinSpec, MapRouteSpec, StampOverlaySpec } from './types';

interface AnimatedMapStageProps {
  art: ArtDirectionTokens;
  title?: string;
  subtitle?: string;
  focusLon?: number;
  focusLat?: number;
  startZoom?: number;
  endZoom?: number;
  pins?: MapPinSpec[];
  routes?: MapRouteSpec[];
  theme?: 'dark-telemetry' | 'paper-vox';
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const AnimatedMapStage: React.FC<AnimatedMapStageProps> = ({
  art,
  title,
  subtitle,
  focusLon = 10,
  focusLat = 26,
  startZoom = 1.05,
  endZoom = 1.38,
  pins = [],
  routes = [],
  theme = 'dark-telemetry',
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  const { countries, pathGen, projection } = useMemo(() => {
    const topo = worldAtlas as unknown as Parameters<typeof feature>[0];
    const obj = (worldAtlas as unknown as { objects: { countries: Parameters<typeof feature>[1] } }).objects.countries;
    const fc = feature(topo, obj) as unknown as GeoJSON.FeatureCollection;
    const proj = geoNaturalEarth1().fitExtent(
      [
        [60, 110],
        [width - 60, height - 90],
      ],
      fc,
    );
    return { countries: fc.features, pathGen: geoPath(proj), projection: proj };
  }, [width, height]);

  // Compute smooth unidirectional fly-to toward focus coordinate
  const focusPt = projection([focusLon, focusLat]) ?? [width * 0.5, height * 0.5];
  const zoomP = interpolate(p, [0, 1], [0, 1], { easing: Easing.out(Easing.cubic) });
  const zoom = interpolate(zoomP, [0, 1], [startZoom, endZoom]);
  const tx = (width * 0.5 - focusPt[0]) * (zoom - 1.0) * 0.65;
  const ty = (height * 0.5 - focusPt[1]) * (zoom - 1.0) * 0.65;

  const isPaper = theme === 'paper-vox';
  const bg = isPaper ? art.paperSurface : '#090D16';
  const landFill = isPaper ? '#D5CEC1' : '#182235';
  const landStroke = isPaper ? '#A89F8F' : '#2C3D5C';
  const gridStroke = isPaper ? 'rgba(20,24,32,0.06)' : 'rgba(255,255,255,0.045)';

  const toneColor = (tone?: string) =>
    tone === 'alert' ? art.accentAlert : tone === 'cyan' ? '#38D9F5' : art.accentPrimary;

  return (
    <AbsoluteFill style={{ backgroundColor: bg, overflow: 'hidden', perspective: 1800 }}>
      {/* Subtle 3D tilted cartographic table */}
      <AbsoluteFill
        style={{
          transform: `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${zoom.toFixed(4)}) rotateX(5deg)`,
          transformOrigin: '50% 50%',
        }}
      >
        <svg width={width} height={height} style={{ position: 'absolute', inset: 0 }}>
          {/* Coordinate graticule lines */}
          {Array.from({ length: 12 }).map((_, i) => (
            <line key={`v-${i}`} x1={(width / 12) * i} y1={0} x2={(width / 12) * i} y2={height} stroke={gridStroke} strokeWidth={1} />
          ))}
          {Array.from({ length: 7 }).map((_, i) => (
            <line key={`h-${i}`} x1={0} y1={(height / 7) * i} x2={width} y2={(height / 7) * i} stroke={gridStroke} strokeWidth={1} />
          ))}

          {/* Real world countries from world-atlas TopoJSON */}
          <g>
            {countries.map((feat, idx) => (
              <path
                key={idx}
                d={pathGen(feat) ?? ''}
                fill={landFill}
                stroke={landStroke}
                strokeWidth={0.85}
              />
            ))}
          </g>

          {/* Animated Great-Circle Geodesic Routes */}
          {routes.map((rt, rIdx) => {
            const st = rt.appearAtSec ?? 0.25 + rIdx * 0.22;
            const dur = rt.drawDurSec ?? 0.65;
            const prog = interpolate(t, [st, st + dur], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.cubic),
            });
            if (prog <= 0.01) return null;
            const interp = geoInterpolate([rt.fromLon, rt.fromLat], [rt.toLon, rt.toLat]);
            const steps = 36;
            const maxStep = Math.max(2, Math.floor(steps * prog));
            const pts: string[] = [];
            for (let s = 0; s <= maxStep; s++) {
              const frac = (s / steps) * prog;
              const pt = projection(interp(frac));
              if (pt) {
                // Slight visual arc lift so routes read cleanly like Vox/Bloomberg telemetry
                const lift = Math.sin(frac * Math.PI) * 28;
                pts.push(`${s === 0 ? 'M' : 'L'} ${pt[0].toFixed(1)} ${(pt[1] - lift).toFixed(1)}`);
              }
            }
            const col = rt.color ?? art.accentPrimary;
            return (
              <g key={`rt-${rIdx}`}>
                <path d={pts.join(' ')} fill="none" stroke={col} strokeWidth={6} strokeOpacity={0.22} strokeLinecap="round" />
                <path d={pts.join(' ')} fill="none" stroke={col} strokeWidth={2.6} strokeLinecap="round" />
              </g>
            );
          })}

          {/* Pulsing City Radar Pins */}
          {pins.map((pin, pIdx) => {
            const pt = projection([pin.lon, pin.lat]);
            if (!pt) return null;
            const st = pin.appearAtSec ?? 0.1 + pIdx * 0.15;
            if (t < st) return null;
            const dt = t - st;
            const pop = interpolate(dt, [0, 0.22], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.exp),
            });
            const pulseR = 10 + ((dt * 26) % 28);
            const pulseOp = Math.max(0, 1 - ((dt * 26) % 28) / 28) * 0.65;
            const col = toneColor(pin.tone);
            return (
              <g key={pin.id} opacity={pop}>
                <circle cx={pt[0]} cy={pt[1]} r={pulseR} fill="none" stroke={col} strokeWidth={2} strokeOpacity={pulseOp} />
                <circle cx={pt[0]} cy={pt[1]} r={6.5} fill={col} stroke="#090D16" strokeWidth={2} />
                <rect
                  x={pt[0] + 12}
                  y={pt[1] - 16}
                  width={pin.label.length * 11.5 + 22}
                  height={28}
                  rx={4}
                  fill="rgba(9,13,22,0.88)"
                  stroke={col}
                  strokeWidth={1.2}
                />
                <text
                  x={pt[0] + 23}
                  y={pt[1] + 3}
                  fill={art.inkPrimary}
                  fontFamily={art.fontMono}
                  fontSize={14}
                  fontWeight={700}
                  letterSpacing="0.08em"
                >
                  {pin.label}
                </text>
              </g>
            );
          })}
        </svg>
      </AbsoluteFill>

      {/* Top-Left Editorial Map Header */}
      {(title || subtitle) && (
        <div
          style={{
            position: 'absolute',
            left: 72,
            top: 56,
            borderLeft: `4px solid ${art.accentPrimary}`,
            paddingLeft: 20,
            background: isPaper ? 'rgba(232,227,217,0.86)' : 'rgba(9,13,22,0.78)',
            paddingTop: 10,
            paddingBottom: 10,
            paddingRight: 24,
          }}
        >
          {subtitle && (
            <div style={{ fontFamily: art.fontMono, fontSize: 14, letterSpacing: '0.2em', color: art.accentPrimary, textTransform: 'uppercase' }}>
              {subtitle}
            </div>
          )}
          {title && (
            <div style={{ fontFamily: art.fontDisplay, fontSize: 38, fontWeight: 900, color: isPaper ? '#111622' : art.inkPrimary, marginTop: 4 }}>
              {title}
            </div>
          )}
        </div>
      )}

      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
