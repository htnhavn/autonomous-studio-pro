/**
 * @file AnimatedMapStage.tsx
 * @description Framework v13.0 True 3D Rotating Earth Globe & Cartographic Storytelling Stage (`d3-geo` + `world-atlas`).
 *
 * Cinematic 3D Earth Globe (Johnny Harris / Vox / LEMMiNO grade):
 *   - True `geoOrthographic()` 3D spherical Earth with atmospheric limb glow, ocean shading & graticule.
 *   - Smooth multi-stop 3D globe rotation (`cameraStops[]`) that rotates directly to exact `(lon, lat)` coordinates
 *     and dynamically zooms out mid-flight then zooms into the destination country.
 *   - Exact GeoJSON country border highlighting (`highlightedCountries[]`) matched by ISO numeric ID or country name.
 *   - 3D elevated great-circle flying arrows (`routes[]`) with oriented arrowheads riding above Earth's curvature,
 *     hemisphere visibility clipping (ZERO North-Pole overflow / ZERO antimeridian wrap bugs!), and mobile-legible legend.
 */

import React, { useMemo } from 'react';
import { geoDistance, geoGraticule10, geoInterpolate, geoOrthographic, geoPath } from 'd3-geo';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { feature } from 'topojson-client';
import worldAtlas from 'world-atlas/countries-110m.json';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import { TransitionOverlay, type ExplosiveTransitionKind } from './TransitionOverlay';
import type {
  ArtDirectionTokens,
  GlobeCameraStop,
  HighlightedCountrySpec,
  MapLegendItem,
  MapPinSpec,
  MapRouteSpec,
  StampOverlaySpec,
} from './types';

const COUNTRY_NAME_ALIASES: Record<string, string> = {
  us: 'united states of america',
  usa: 'united states of america',
  'united states': 'united states of america',
  uk: 'united kingdom',
  vietnam: 'vietnam',
  'sri lanka': 'sri lanka',
  philippines: 'philippines',
  bangladesh: 'bangladesh',
};

function matchesCountryFeature(
  feat: GeoJSON.Feature,
  spec: HighlightedCountrySpec,
): boolean {
  const fid = String(feat.id ?? '').padStart(3, '0');
  if (spec.isoNumeric && fid === String(spec.isoNumeric).padStart(3, '0')) {
    return true;
  }
  const propName = String((feat.properties as { name?: string } | null)?.name ?? '').toLowerCase().trim();
  if (!spec.name || !propName) return false;
  const target = spec.name.toLowerCase().trim();
  const aliased = COUNTRY_NAME_ALIASES[target] ?? target;
  return propName === aliased || propName === target || propName.includes(aliased);
}

interface AnimatedMapStageProps {
  art: ArtDirectionTokens;
  title?: string;
  subtitle?: string;
  focusLon?: number;
  focusLat?: number;
  startZoom?: number;
  endZoom?: number;
  cameraStops?: GlobeCameraStop[];
  highlightedCountries?: HighlightedCountrySpec[];
  pins?: MapPinSpec[];
  routes?: MapRouteSpec[];
  legend?: MapLegendItem[];
  theme?: 'dark-telemetry' | 'paper-vox';
  transitionFx?: ExplosiveTransitionKind | string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const AnimatedMapStage: React.FC<AnimatedMapStageProps> = ({
  art,
  title,
  subtitle,
  focusLon = 90.4,
  focusLat = 23.8,
  startZoom = 1.15,
  endZoom = 1.65,
  cameraStops,
  highlightedCountries = [],
  pins = [],
  routes = [],
  legend = [],
  theme = 'dark-telemetry',
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;
  const totalSec = Math.max(0.5, durationInFrames / fps);

  const { countries, graticule } = useMemo(() => {
    const topo = worldAtlas as unknown as Parameters<typeof feature>[0];
    const obj = (worldAtlas as unknown as { objects: { countries: Parameters<typeof feature>[1] } }).objects.countries;
    const fc = feature(topo, obj) as unknown as GeoJSON.FeatureCollection;
    return { countries: fc.features, graticule: geoGraticule10() };
  }, []);

  // Build deterministic 3D camera stop sequence (auto-derived from pins/routes if omitted)
  const resolvedStops = useMemo<GlobeCameraStop[]>(() => {
    if (cameraStops && cameraStops.length > 0) {
      return [...cameraStops].sort((a, b) => a.atSec - b.atSec);
    }
    if (pins.length >= 2) {
      return pins.map((p, idx) => ({
        atSec: p.appearAtSec ?? (idx * totalSec) / Math.max(1, pins.length),
        lon: p.lon,
        lat: p.lat,
        zoom: idx === 0 ? startZoom : Math.max(startZoom, endZoom),
      }));
    }
    return [
      { atSec: 0, lon: focusLon, lat: focusLat, zoom: startZoom },
      { atSec: totalSec, lon: focusLon, lat: focusLat, zoom: endZoom },
    ];
  }, [cameraStops, pins, focusLon, focusLat, startZoom, endZoom, totalSec]);

  // Compute current 3D globe center (lon, lat) and zoom with cinematic hop-zoom arc between distant stops
  let curLon = resolvedStops[0].lon;
  let curLat = resolvedStops[0].lat;
  let curZoom = resolvedStops[0].zoom ?? startZoom;

  if (resolvedStops.length >= 2) {
    let segIdx = 0;
    for (let i = 0; i < resolvedStops.length - 1; i++) {
      if (t >= resolvedStops[i].atSec) segIdx = i;
    }
    const a = resolvedStops[segIdx];
    const b = resolvedStops[Math.min(resolvedStops.length - 1, segIdx + 1)];
    const holdA = a.holdSec ?? 0;
    const flyStart = a.atSec + holdA;
    const flyEnd = Math.max(flyStart + 0.05, b.atSec);
    const rawU = (t - flyStart) / (flyEnd - flyStart);
    const u = Math.max(0, Math.min(1, rawU));
    const eased = Easing.inOut(Easing.cubic)(u);

    const distRad = geoDistance([a.lon, a.lat], [b.lon, b.lat]);
    if (distRad > 0.001) {
      const interp = geoInterpolate([a.lon, a.lat], [b.lon, b.lat]);
      const pos = interp(eased);
      curLon = pos[0];
      curLat = pos[1];
    } else {
      curLon = a.lon;
      curLat = a.lat;
    }

    const zA = a.zoom ?? startZoom;
    const zB = b.zoom ?? endZoom;
    const linearZoom = zA + (zB - zA) * eased;
    // Slight aerial pull-back mid-flight on long cross-ocean hops so viewer sees the 3D arrow arc across the Earth!
    const hopPullback = distRad > 0.45 ? Math.sin(eased * Math.PI) * Math.min(0.42, distRad * 0.24) : 0;
    curZoom = Math.max(0.92, linearZoom - hopPullback);
  }

  const baseRadius = Math.min(width, height) * 0.43;
  const globeRadius = baseRadius * curZoom;
  const cx = width * 0.5;
  const cy = height * 0.52;

  const projection = geoOrthographic()
    .scale(globeRadius)
    .translate([cx, cy])
    .rotate([-curLon, -curLat, 0])
    .clipAngle(90);

  const pathGen = geoPath(projection);
  const centerRad: [number, number] = [curLon, curLat];

  const isPaper = theme === 'paper-vox';
  const oceanStart = isPaper ? '#BFD3E6' : '#142A4A';
  const oceanMid = isPaper ? '#93B4D1' : '#0B182E';
  const oceanEdge = isPaper ? '#688BA9' : '#050B16';
  const landFill = isPaper ? '#DED5C3' : '#1E2D45';
  const landStroke = isPaper ? '#8A7E6B' : '#3B547A';
  const gratStroke = isPaper ? 'rgba(30,45,65,0.14)' : 'rgba(148,185,240,0.11)';

  const toneColor = (tone?: string) =>
    tone === 'alert' ? art.accentAlert : tone === 'cyan' ? '#38BDF8' : art.accentPrimary;

  // Compute visible pins with simple vertical collision avoidance
  const visiblePins = pins
    .map((pin) => {
      const st = pin.appearAtSec ?? 0.1;
      if (t < st) return null;
      const d = geoDistance([pin.lon, pin.lat], centerRad);
      if (d > Math.PI * 0.48) return null;
      const pt = projection([pin.lon, pin.lat]);
      if (!pt) return null;
      const horizonAlpha = interpolate(d, [Math.PI * 0.36, Math.PI * 0.48], [1, 0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      // Fade pins smoothly if they rotate into the top-left title safe zone
      const inTitleSafeX = pt[0] < 680;
      const titleFade = inTitleSafeX
        ? interpolate(pt[1], [150, 225], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
        : 1;
      const pop = interpolate(t, [st, st + 0.28], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.back(1.6)),
      });
      return { pin, x: pt[0], y: pt[1], pop, alpha: horizonAlpha * titleFade, labelOffsetY: -22 };
    })
    .filter((x): x is NonNullable<typeof x> => x !== null && x.alpha > 0.02);

  for (let i = 0; i < visiblePins.length; i++) {
    for (let j = i + 1; j < visiblePins.length; j++) {
      const dx = Math.abs(visiblePins[i].x - visiblePins[j].x);
      const dy = Math.abs((visiblePins[i].y + visiblePins[i].labelOffsetY) - (visiblePins[j].y + visiblePins[j].labelOffsetY));
      if (dx < 260 && dy < 54) {
        if (visiblePins[i].y <= visiblePins[j].y) {
          visiblePins[i].labelOffsetY = -28;
          visiblePins[j].labelOffsetY = 34;
        } else {
          visiblePins[i].labelOffsetY = 34;
          visiblePins[j].labelOffsetY = -28;
        }
      }
    }
  }

  return (
    <AbsoluteFill style={{ overflow: 'hidden', background: isPaper ? art.paperSurface : '#05080F' }}>
      <CinemaSurfaceBackdrop
        variant={isPaper ? 'paper-grain' : 'cinema-grain'}
        baseColor={isPaper ? art.paperSurface : '#060A13'}
      />

      <svg width={width} height={height} style={{ position: 'absolute', inset: 0 }}>
        <defs>
          <radialGradient id="globe-ocean" cx="38%" cy="32%" r="68%">
            <stop offset="0%" stopColor={oceanStart} />
            <stop offset="58%" stopColor={oceanMid} />
            <stop offset="100%" stopColor={oceanEdge} />
          </radialGradient>
          <radialGradient id="globe-atmo" cx="50%" cy="50%" r="50%">
            <stop offset="82%" stopColor="rgba(56,189,248,0)" />
            <stop offset="96%" stopColor={isPaper ? 'rgba(30,64,175,0.16)' : 'rgba(56,189,248,0.28)'} />
            <stop offset="100%" stopColor="rgba(56,189,248,0)" />
          </radialGradient>
          <radialGradient id="globe-specular" cx="32%" cy="28%" r="55%">
            <stop offset="0%" stopColor="rgba(255,255,255,0.12)" />
            <stop offset="100%" stopColor="rgba(255,255,255,0)" />
          </radialGradient>
          <filter id="country-glow" x="-25%" y="-25%" width="150%" height="150%">
            <feGaussianBlur stdDeviation="4.5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <clipPath id="globe-clip">
            <circle cx={cx} cy={cy} r={globeRadius} />
          </clipPath>
        </defs>

        {/* Subtle outer atmospheric halo around 3D Earth */}
        <circle cx={cx} cy={cy} r={globeRadius * 1.07} fill="url(#globe-atmo)" />

        {/* 3D Earth Sphere */}
        <circle
          cx={cx}
          cy={cy}
          r={globeRadius}
          fill="url(#globe-ocean)"
          stroke={isPaper ? 'rgba(30,41,59,0.28)' : 'rgba(125,211,252,0.34)'}
          strokeWidth={2}
        />

        {/* Graticules + World Countries clipped strictly to sphere */}
        <g clipPath="url(#globe-clip)">
          <path d={pathGen(graticule) ?? ''} fill="none" stroke={gratStroke} strokeWidth={1} />

          {/* Base Landmasses */}
          {countries.map((feat, idx) => {
            const d = pathGen(feat);
            if (!d) return null;
            return (
              <path
                key={`c-${idx}`}
                d={d}
                fill={landFill}
                stroke={landStroke}
                strokeWidth={0.95}
              />
            );
          })}

          {/* Highlighted Target Country Borders (Glowing fill + illuminated border stroke!) */}
          {highlightedCountries.map((hc, hIdx) => {
            const appear = hc.appearAtSec ?? 0;
            if (t < appear) return null;
            const fade = interpolate(t, [appear, appear + 0.35], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.cubic),
            });
            const pulse = 0.78 + 0.22 * Math.sin((t - appear) * 4.5);
            const hlColor = hc.color ?? art.accentPrimary;
            return (
              <g key={`hl-${hIdx}`} opacity={fade}>
                {countries.map((feat, cIdx) => {
                  if (!matchesCountryFeature(feat, hc)) return null;
                  const d = pathGen(feat);
                  if (!d) return null;
                  return (
                    <g key={`hlf-${hIdx}-${cIdx}`}>
                      <path d={d} fill={hlColor} fillOpacity={0.28 * pulse} />
                      <path
                        d={d}
                        fill="none"
                        stroke={hlColor}
                        strokeWidth={3.6}
                        strokeLinejoin="round"
                        filter="url(#country-glow)"
                      />
                      <path d={d} fill="none" stroke="#FFFFFF" strokeOpacity={0.75} strokeWidth={1.2} />
                    </g>
                  );
                })}
              </g>
            );
          })}

          {/* Subtle 3D specular highlight on upper-left hemisphere */}
          <circle cx={cx} cy={cy} r={globeRadius} fill="url(#globe-specular)" pointerEvents="none" />
        </g>

        {/* 3D Elevated Great-Circle Flying Arrows (above Earth curvature!) */}
        {routes.map((rt, rIdx) => {
          const st = rt.appearAtSec ?? 0.3 + rIdx * 0.4;
          const dur = Math.max(0.3, rt.drawDurSec ?? 1.1);
          const prog = interpolate(t, [st, st + dur], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.inOut(Easing.cubic),
          });
          if (prog <= 0.01) return null;

          const interp = geoInterpolate([rt.fromLon, rt.fromLat], [rt.toLon, rt.toLat]);
          const distRad = geoDistance([rt.fromLon, rt.fromLat], [rt.toLon, rt.toLat]);
          const arcLift = Math.min(115, 28 + distRad * 52) * Math.min(1.25, curZoom);
          const steps = 56;
          const maxStep = Math.max(2, Math.floor(steps * prog));

          const screenPts: Array<[number, number]> = [];
          for (let s = 0; s <= maxStep; s++) {
            const frac = (s / steps) * prog;
            const geoPt = interp(frac);
            // Clip smoothly to visible front hemisphere so back-of-Earth arc never wraps awkwardly
            if (geoDistance(geoPt, centerRad) > Math.PI * 0.54) {
              continue;
            }
            const projPt = projection(geoPt);
            if (!projPt) continue;
            // Lift radially outward from globe center for true 3D orbital arc feel
            const vx = projPt[0] - cx;
            const vy = projPt[1] - cy;
            const len = Math.hypot(vx, vy) || 1;
            const radialScale = Math.sin(frac * Math.PI) * arcLift;
            const lx = projPt[0] + (vx / len) * radialScale;
            const ly = projPt[1] + (vy / len) * radialScale - Math.sin(frac * Math.PI) * 14;
            screenPts.push([lx, ly]);
          }
          if (screenPts.length < 2) return null;

          const dStr = screenPts.map((pt, i) => `${i === 0 ? 'M' : 'L'} ${pt[0].toFixed(1)} ${pt[1].toFixed(1)}`).join(' ');
          const tip = screenPts[screenPts.length - 1];
          const prev = screenPts[Math.max(0, screenPts.length - 3)];
          const angleDeg = (Math.atan2(tip[1] - prev[1], tip[0] - prev[0]) * 180) / Math.PI;
          const col = rt.color ?? art.accentAlert;
          const midPt = screenPts[Math.floor(screenPts.length * 0.5)];

          return (
            <g key={`rt-${rIdx}`}>
              <path d={dStr} fill="none" stroke={col} strokeWidth={11} strokeOpacity={0.26} strokeLinecap="round" />
              <path d={dStr} fill="none" stroke={col} strokeWidth={4.2} strokeLinecap="round" />
              {/* Live electric signal stream continuously coursing along the 3D arc even after landing! */}
              <path
                d={dStr}
                fill="none"
                stroke="#FFFFFF"
                strokeWidth={2.4}
                strokeOpacity={0.78}
                strokeLinecap="round"
                strokeDasharray="14 44"
                strokeDashoffset={-(t * 96)}
              />
              {prog >= 0.85 &&
                [0, 0.5].map((off, oIdx) => {
                  const u = ((t * 0.72 + off) % 1 + 1) % 1;
                  const sIdx = Math.min(screenPts.length - 1, Math.floor(u * (screenPts.length - 1)));
                  const orb = screenPts[sIdx];
                  return (
                    <g key={`orb-${oIdx}`} opacity={Math.sin(u * Math.PI)}>
                      <circle cx={orb[0]} cy={orb[1]} r={10} fill={col} fillOpacity={0.38} />
                      <circle cx={orb[0]} cy={orb[1]} r={4.5} fill="#FFFFFF" stroke={col} strokeWidth={1.8} />
                    </g>
                  );
                })}
              {/* Flying 3D directional arrowhead */}
              <g transform={`translate(${tip[0].toFixed(1)}, ${tip[1].toFixed(1)}) rotate(${angleDeg.toFixed(1)})`}>
                <circle r={9} fill={col} fillOpacity={0.32} />
                <polygon points="14,0 -8,-8 -4,0 -8,8" fill={col} stroke="#FFFFFF" strokeWidth={1.2} />
              </g>
              {/* Optional route label callout */}
              {rt.label && prog > 0.55 && (
                <g transform={`translate(${midPt[0].toFixed(1)}, ${(midPt[1] - 24).toFixed(1)})`}>
                  <rect
                    x={-(rt.label.length * 6.2 + 16)}
                    y={-15}
                    width={rt.label.length * 12.4 + 32}
                    height={30}
                    rx={6}
                    fill="rgba(7,11,20,0.92)"
                    stroke={col}
                    strokeWidth={1.5}
                  />
                  <text
                    x={0}
                    y={5}
                    textAnchor="middle"
                    fill="#F8FAFC"
                    fontFamily={art.fontMono}
                    fontSize={16}
                    fontWeight={800}
                    letterSpacing={0.8}
                  >
                    {rt.label}
                  </text>
                </g>
              )}
            </g>
          );
        })}

        {/* Crisp Mobile-Readable City Pins (front hemisphere only) */}
        {visiblePins.map(({ pin, x, y, pop, alpha, labelOffsetY }) => {
          const col = toneColor(pin.tone);
          const pulse = 1 + 0.35 * Math.sin(t * 4.2);
          const pillW = Math.max(146, pin.label.length * 14.5 + 34);
          return (
            <g key={pin.id} transform={`translate(${x.toFixed(1)}, ${y.toFixed(1)})`} opacity={alpha}>
              <circle r={16 * pulse} fill="none" stroke={col} strokeWidth={2.2} opacity={0.55} />
              <circle r={8 * pop} fill={col} stroke="#FFFFFF" strokeWidth={2.2} />
              <g transform={`translate(18, ${labelOffsetY}) scale(${pop.toFixed(3)})`}>
                <rect
                  x={0}
                  y={-21}
                  width={pillW}
                  height={42}
                  rx={7}
                  fill="rgba(7,11,20,0.95)"
                  stroke={col}
                  strokeWidth={2}
                />
                <text
                  x={16}
                  y={8}
                  fill="#F8FAFC"
                  fontFamily={art.fontMono}
                  fontSize={22}
                  fontWeight={800}
                  letterSpacing={0.9}
                >
                  {pin.label}
                </text>
              </g>
            </g>
          );
        })}
      </svg>

      {/* Top-Left Documentary Map Header */}
      {(title || subtitle) && (
        <div
          style={{
            position: 'absolute',
            left: 64,
            top: 44,
            paddingLeft: 20,
            background: isPaper ? 'rgba(244,239,230,0.88)' : 'rgba(6,10,19,0.78)',
            paddingTop: 10,
            paddingBottom: 10,
            paddingRight: 24,
            borderRadius: 6,
            backdropFilter: 'blur(6px)',
          }}
        >
          {subtitle && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 16,
                letterSpacing: 2.2,
                color: isPaper ? '#475569' : '#CBD5E1',
                textTransform: 'uppercase',
              }}
            >
              {subtitle}
            </div>
          )}
          {title && (
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 36,
                fontWeight: 900,
                color: isPaper ? '#0F172A' : art.inkPrimary,
                marginTop: 4,
              }}
            >
              {title}
            </div>
          )}
        </div>
      )}

      {/* Bottom-Left Status Legend (distinguishes command vs executed vs frozen vs recovered!) */}
      {legend.length > 0 && (
        <div
          style={{
            position: 'absolute',
            left: 64,
            bottom: 130,
            display: 'flex',
            flexWrap: 'wrap',
            gap: 22,
            background: 'rgba(6,10,19,0.9)',
            border: '1px solid rgba(148,163,184,0.28)',
            borderRadius: 8,
            padding: '14px 24px',
          }}
        >
          {legend.map((item, idx) => (
            <div key={idx} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span
                style={{
                  width: 15,
                  height: 15,
                  borderRadius: 3,
                  background: item.color,
                  boxShadow: `0 0 8px ${item.color}`,
                }}
              />
              <span
                style={{
                  fontFamily: art.fontMono,
                  fontSize: 20,
                  fontWeight: 800,
                  color: '#F1F5F9',
                  letterSpacing: 0.7,
                }}
              >
                {item.label}
              </span>
            </div>
          ))}
        </div>
      )}

      {isPaper && <DualFpsCrumpleOverlay mode="paper" opacity={0.06} />}
      {overlay && <StampTitle spec={overlay} art={art} durationInFrames={durationInFrames} />}
      <TransitionOverlay kind={transitionFx} />
    </AbsoluteFill>
  );
};
