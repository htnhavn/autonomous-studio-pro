import React, { useEffect, useRef } from 'react';
import { Img } from 'remotion';
import { KHANH_HOA_BORDERS, VIETNAM_BORDERS, type GeoRing } from './geoBorders';
import { ALMA_LAT_DEG, ALMA_LON_DEG, clamp01, smoothstep } from './types';

interface SatelliteDiveStageProps {
  tSec: number;
  width: number;
  height: number;
  satUrls: {
    z06: string;
    z08: string;
    z10: string;
    z12: string;
    z15: string;
    z17: string;
    z18: string;
  };
}

interface ZoomLayer {
  z: number;
  url: string;
}

interface WaypointLabel {
  label: string;
  sub: string;
  start: number;
  end: number;
}

const WAYPOINTS: WaypointLabel[] = [
  { label: 'Vietnam', sub: '12.07° N  ·  109.20° E', start: 32.15, end: 35.35 },
  { label: 'Khánh Hòa', sub: 'South Central Coast', start: 35.35, end: 38.55 },
  { label: 'Cam Ranh', sub: 'Bãi Dài Peninsula', start: 38.55, end: 41.35 },
  { label: 'Alma Resort Cam Ranh', sub: 'Bãi Dài Beachfront', start: 41.35, end: 44.10 },
];

// Exact 4-corner surveyor rectangle of Alma Resort Cam Ranh (30-ha beachfront parcel:
// NW highway corner -> NE beach corner -> SE beach corner -> SW highway corner)
const ALMA_RESORT_PARCEL: GeoRing[] = [
  [
    [109.1929, 12.0739],
    [109.1981, 12.0762],
    [109.1995, 12.0713],
    [109.1950, 12.0694],
  ],
];

function mercY(latDeg: number): number {
  const rad = (latDeg * Math.PI) / 180;
  return (1 - Math.asinh(Math.tan(rad)) / Math.PI) / 2;
}

const ALMA_MERC_Y = mercY(ALMA_LAT_DEG);

function getSlowZoomZ(tSec: number): number {
  const knots: [number, number][] = [
    [32.10, 5.75],
    [34.90, 7.10],
    [36.00, 9.05],
    [38.30, 10.35],
    [39.50, 12.15],
    [41.20, 13.70],
    [42.50, 15.65],
    [44.20, 16.75],
  ];
  if (tSec <= knots[0][0]) return knots[0][1];
  if (tSec >= knots[knots.length - 1][0]) return knots[knots.length - 1][1];
  for (let i = 0; i < knots.length - 1; i++) {
    const [t0, z0] = knots[i];
    const [t1, z1] = knots[i + 1];
    if (tSec >= t0 && tSec <= t1) {
      const u = (tSec - t0) / (t1 - t0);
      const s = 0.5 - 0.5 * Math.cos(u * Math.PI);
      const mix = u * 0.55 + s * 0.45;
      return z0 + (z1 - z0) * mix;
    }
  }
  return 18.25;
}

interface EtherealMapStyle {
  fillInner: string;
  haloOuter: string;
  haloWide: string;
  haloMid: string;
  haloSoft: string;
  filament: string;
  sparkleRgb: string;
  dash: number[];
  speed: number;
  widthScale: number;
  smoothCurve?: boolean;
}

/**
 * Act 3 (32.00s - 45.25s): Slow 12s Continuous Satellite Dive with Ethereal Luminous Light Veils
 * Transitions organically from midnight-sapphire night-globe twilight (so Vietnam & Khánh Hòa's
 * starlight/champagne-gold auras glow magically!) into luminous silver-pearl aerial clarity at Alma Resort!
 */
export const SatelliteDiveStage: React.FC<SatelliteDiveStageProps> = ({
  tSec,
  width,
  height,
  satUrls,
}) => {
  const auraCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const cw = 2560;
  const ch = 720;

  const diveStart = 32.05;
  const diveEnd = 44.25;
  const u = clamp01((tSec - diveStart) / (diveEnd - diveStart));
  const currentZ = getSlowZoomZ(tSec);
  const bankDeg = Math.sin(u * Math.PI * 1.1) * 4.2 - u * 2.6;

  const satIn = smoothstep(32.10, 33.40, tSec);
  const satOut = 1 - smoothstep(44.55, 45.05, tSec);
  const containerOpacity = satIn * satOut;

  // Seamless night-twilight -> silver-pearl luminance progression:
  // Deep celestial indigo twilight over Vietnam & Khánh Hòa (32s-39s) so the ethereal light veil shines like magic,
  // gracefully brightening into radiant pearl-silver over Cam Ranh & Alma Resort (39s-44s) -> white flash!
  const twilightFactor = 1 - smoothstep(37.5, 42.2, tSec); // 1.0 during VN/KH, fades smoothly to 0.22 at Alma!
  const satBrightness = 0.54 + (1 - twilightFactor) * 0.48; // 0.54 (moody night-silver) -> 1.02 (luminous pearl)

  useEffect(() => {
    const canvas = auraCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, cw, ch);
    if (tSec < 32.0 || tSec > 44.8 || containerOpacity <= 0.005) return;

    const n = Math.pow(2, currentZ);
    const pxPerTile = (cw / 11) * 1.12;
    const rad = (bankDeg * Math.PI) / 180;
    const cosB = Math.cos(rad);
    const sinB = Math.sin(rad);
    const cx = cw * 0.5;
    const cy = ch * 0.5;

    const projectPt = (lon: number, lat: number): [number, number] => {
      const dx = ((lon - ALMA_LON_DEG) / 360) * n * pxPerTile;
      const dy = (mercY(lat) - ALMA_MERC_Y) * n * pxPerTile;
      const rx = dx * cosB - dy * sinB;
      const ry = dx * sinB + dy * cosB;
      return [cx + rx, cy + ry];
    };

    const drawEtherealLightVeil = (rings: GeoRing[], alpha: number, style: EtherealMapStyle) => {
      if (alpha <= 0.005) return;

      const projRings: [number, number][][] = rings.map((ring) =>
        ring.map(([lon, lat]) => projectPt(lon, lat)),
      );

      const traceRingList = (ringList: [number, number][][]) => {
        ctx.beginPath();
        for (let r = 0; r < ringList.length; r++) {
          const pts = ringList[r];
          if (pts.length < 3) continue;
          if (style.smoothCurve) {
            const len = pts.length;
            const startX = (pts[len - 1][0] + pts[0][0]) * 0.5;
            const startY = (pts[len - 1][1] + pts[0][1]) * 0.5;
            ctx.moveTo(startX, startY);
            for (let i = 0; i < len; i++) {
              const cur = pts[i];
              const nxt = pts[(i + 1) % len];
              ctx.quadraticCurveTo(cur[0], cur[1], (cur[0] + nxt[0]) * 0.5, (cur[0 + 1] ? cur[1] + nxt[1] : cur[1] + nxt[1]) * 0.5);
            }
            ctx.closePath();
          } else {
            ctx.moveTo(pts[0][0], pts[0][1]);
            for (let i = 1; i < pts.length; i++) {
              ctx.lineTo(pts[i][0], pts[i][1]);
            }
            ctx.closePath();
          }
        }
      };

      // Separate primary mainland ring (longest polygon!) from small islands so islands get delicate non-blob halos!
      let maxIdx = 0;
      for (let i = 1; i < projRings.length; i++) {
        if (projRings[i].length > projRings[maxIdx].length) maxIdx = i;
      }
      const primaryRings = [projRings[maxIdx]];
      const islandRings = projRings.filter((_, i) => i !== maxIdx);

      const breathe = 0.88 + 0.12 * Math.sin(tSec * 2.6);
      const s = style.widthScale;

      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      // 1. Ethereal translucent light-veil fill
      ctx.globalAlpha = alpha * breathe;
      ctx.fillStyle = style.fillInner;
      traceRingList(projRings);
      ctx.fill();

      // 2. Concentric gossamer atmospheric light halos on primary territory
      ctx.setLineDash([]);
      const halos: [number, string][] = [
        [44 * s, style.haloOuter],
        [24 * s, style.haloWide],
        [12 * s, style.haloMid],
        [5.2 * s, style.haloSoft],
      ];
      for (const [lw, col] of halos) {
        ctx.strokeStyle = col;
        ctx.lineWidth = lw;
        traceRingList(primaryRings);
        ctx.stroke();
      }
      // Delicate scaled-down aura for small islands (like Phú Quốc) so they never over-bloom into white blobs!
      if (islandRings.length > 0) {
        for (const [lw, col] of [
          [10 * s, style.haloWide],
          [4.2 * s, style.haloMid],
          [1.8 * s, style.haloSoft],
        ] as [number, string][]) {
          ctx.strokeStyle = col;
          ctx.lineWidth = lw;
          traceRingList(islandRings);
          ctx.stroke();
        }
      }

      // 3. Whisper-thin shimmering starlight dashed filament tracing the exact border
      ctx.setLineDash(style.dash);
      ctx.lineDashOffset = -tSec * style.speed;
      ctx.strokeStyle = style.filament;
      ctx.lineWidth = 1.9 * s;
      ctx.globalAlpha = alpha * 0.90;
      traceRingList(projRings);
      ctx.stroke();

      // 4. Delicate twinkling stardust motes floating softly along the primary contour!
      ctx.setLineDash([]);
      const mainPts = primaryRings[0];
      if (mainPts && mainPts.length >= 3) {
        // Sample evenly along edges (works nicely for both dense GADM polygons and 6-point Alma parcel)
        const sparklePts: [number, number][] = [];
        if (mainPts.length < 30) {
          for (let i = 0; i < mainPts.length; i++) {
            const a = mainPts[i];
            const b = mainPts[(i + 1) % mainPts.length];
            for (let k = 0; k < 5; k++) {
              const f = k / 5;
              sparklePts.push([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]);
            }
          }
        } else {
          const step = Math.max(3, Math.floor(mainPts.length / 46));
          for (let i = 0; i < mainPts.length; i += step) sparklePts.push(mainPts[i]);
        }

        for (let i = 0; i < sparklePts.length; i++) {
          const [px, py] = sparklePts[i];
          if (px < -80 || px > cw + 80 || py < -80 || py > ch + 80) continue;
          const tw = 0.30 + 0.70 * Math.pow(0.5 + 0.5 * Math.sin(tSec * 3.6 + i * 1.7), 2);
          const rad = (3.2 + 4.4 * tw) * s;
          const g = ctx.createRadialGradient(px, py, 0, px, py, rad * 2.8);
          g.addColorStop(0, `rgba(255, 255, 255, ${(0.90 * tw * alpha).toFixed(3)})`);
          g.addColorStop(0.38, `rgba(${style.sparkleRgb}, ${(0.42 * tw * alpha).toFixed(3)})`);
          g.addColorStop(1, `rgba(${style.sparkleRgb}, 0)`);
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(px, py, rad * 2.8, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      ctx.restore();
    };

    const flashFade = 1 - smoothstep(43.75, 44.25, tSec);

    // 1. VIETNAM — Luminous Ice-Blue & Starlight-Silver Celestial Veil (32.1s - 37.6s)
    const vnAlpha =
      smoothstep(32.10, 32.75, tSec) * (1 - smoothstep(36.0, 37.5, tSec)) * containerOpacity;
    drawEtherealLightVeil(VIETNAM_BORDERS, vnAlpha, {
      fillInner: 'rgba(135, 192, 255, 0.16)',
      haloOuter: 'rgba(95, 165, 255, 0.08)',
      haloWide: 'rgba(145, 205, 255, 0.15)',
      haloMid: 'rgba(200, 232, 255, 0.28)',
      haloSoft: 'rgba(235, 246, 255, 0.45)',
      filament: 'rgba(255, 255, 255, 0.88)',
      sparkleRgb: '180, 224, 255',
      dash: [10, 10],
      speed: 22,
      widthScale: 1.0,
    });

    // 2. KHÁNH HÒA — Radiant Champagne-Gold & Pearl Starlight Veil (34.4s - 40.9s)
    const khAlpha =
      smoothstep(34.3, 35.4, tSec) * (1 - smoothstep(39.4, 40.9, tSec)) * containerOpacity;
    drawEtherealLightVeil(KHANH_HOA_BORDERS, khAlpha, {
      fillInner: 'rgba(255, 218, 148, 0.17)',
      haloOuter: 'rgba(255, 185, 95, 0.08)',
      haloWide: 'rgba(255, 210, 132, 0.16)',
      haloMid: 'rgba(255, 232, 178, 0.30)',
      haloSoft: 'rgba(255, 246, 215, 0.48)',
      filament: 'rgba(255, 252, 240, 0.90)',
      sparkleRgb: '255, 224, 158',
      dash: [9, 9],
      speed: 20,
      widthScale: 1.05,
    });

    // 3. ALMA RESORT CAM RANH — Dreamy Golden-Pearl Sanctuary Aura wrapping the beachfront property (40.8s - 44.1s)!
    const almaAlpha = smoothstep(40.8, 41.8, tSec) * flashFade * containerOpacity;
    if (almaAlpha > 0.005) {
      // Soft ambient golden-pearl glow blooming behind the resort towers & pools
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      const [ax, ay] = projectPt(ALMA_LON_DEG, ALMA_LAT_DEG);
      const sanctR = Math.min(cw * 0.22, Math.max(120, n * pxPerTile * 0.000018));
      const sg = ctx.createRadialGradient(ax, ay, sanctR * 0.05, ax, ay, sanctR);
      sg.addColorStop(0, `rgba(255, 238, 195, ${(0.24 * almaAlpha).toFixed(3)})`);
      sg.addColorStop(0.55, `rgba(255, 208, 130, ${(0.10 * almaAlpha).toFixed(3)})`);
      sg.addColorStop(1, 'rgba(255, 190, 100, 0)');
      ctx.fillStyle = sg;
      ctx.beginPath();
      ctx.arc(ax, ay, sanctR, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      drawEtherealLightVeil(ALMA_RESORT_PARCEL, almaAlpha, {
        fillInner: 'rgba(255, 228, 168, 0.14)',
        haloOuter: 'rgba(255, 195, 105, 0.09)',
        haloWide: 'rgba(255, 218, 145, 0.18)',
        haloMid: 'rgba(255, 238, 195, 0.34)',
        haloSoft: 'rgba(255, 248, 225, 0.52)',
        filament: 'rgba(255, 254, 245, 0.92)',
        sparkleRgb: '255, 230, 170',
        dash: [8, 8],
        speed: 18,
        widthScale: 1.0,
        smoothCurve: false,
      });
    }
  }, [tSec, currentZ, bankDeg, containerOpacity]);

  if (tSec < 32.00 || tSec > 45.35) return null;

  const layers: ZoomLayer[] = [
    { z: 6, url: satUrls.z06 },
    { z: 8, url: satUrls.z08 },
    { z: 10, url: satUrls.z10 },
    { z: 12, url: satUrls.z12 },
    { z: 15, url: satUrls.z15 },
    { z: 17, url: satUrls.z17 },
    { z: 18, url: satUrls.z18 },
  ];

  const cloudAlpha = smoothstep(32.15, 33.10, tSec) * (1 - smoothstep(33.45, 34.60, tSec));
  const preBloom = smoothstep(43.25, 44.20, tSec);
  const whiteFlashIn = smoothstep(43.90, 44.32, tSec);
  const whiteFlashOut = 1 - smoothstep(44.58, 45.15, tSec);
  const whiteFlash = whiteFlashIn * whiteFlashOut;
  const flareStrength = smoothstep(44.10, 44.45, tSec) * (1 - smoothstep(44.65, 45.15, tSec));
  const sideStreakAlpha = smoothstep(33.0, 34.0, tSec) * (1 - smoothstep(44.15, 44.65, tSec));

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        width,
        height,
        overflow: 'hidden',
        pointerEvents: 'none',
      }}
    >
      {/* Nested Multi-Scale Continuous Satellite Stack */}
      {containerOpacity > 0.002 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            opacity: containerOpacity,
            transform: `rotate(${bankDeg.toFixed(3)}deg) scale(1.12)`,
            transformOrigin: '50% 50%',
            filter: `brightness(${(satBrightness + preBloom * 0.95).toFixed(3)}) contrast(${(1.14 + preBloom * 0.16).toFixed(3)})`,
          }}
        >
          {layers.map((layer, idx) => {
            const dz = currentZ - layer.z;
            if (dz < -1.55 || dz > 2.45) return null;

            const scale = Math.pow(2, dz);
            const layerOpacity =
              idx === 0 ? 1 : smoothstep(layer.z - 1.45, layer.z - 0.15, currentZ);

            if (layerOpacity <= 0.005) return null;

            const featherMask =
              idx === 0
                ? undefined
                : 'radial-gradient(ellipse 48% 48% at 50% 50%, rgba(0,0,0,1) 62%, rgba(0,0,0,0) 98%)';

            return (
              <div
                key={layer.z}
                style={{
                  position: 'absolute',
                  inset: 0,
                  opacity: layerOpacity,
                  transform: `scale(${scale.toFixed(5)})`,
                  transformOrigin: '50% 50%',
                  WebkitMaskImage: featherMask,
                  maskImage: featherMask,
                  willChange: 'transform, opacity',
                }}
              >
                <Img
                  src={layer.url}
                  style={{
                    width: '100%',
                    height: '100%',
                    objectFit: 'cover',
                    display: 'block',
                  }}
                />
              </div>
            );
          })}
        </div>
      )}

      {/* Rich Deep-Sapphire Night-Earth Twilight Wash (blends seamlessly from 3D Night Globe into Vietnam & Khánh Hòa so the ethereal light veils shine like magic!) */}
      {containerOpacity > 0.002 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            opacity: containerOpacity * (0.18 + 0.56 * twilightFactor) * (1 - preBloom),
            background:
              'radial-gradient(ellipse 66% 78% at 50% 50%, rgba(8, 18, 52, 0.52) 0%, rgba(5, 12, 40, 0.80) 64%, rgba(2, 6, 24, 0.94) 100%)',
            mixBlendMode: 'multiply',
          }}
        />
      )}

      {/* Ethereal Celestial Light-Veil Aura Canvas (Vietnam -> Khánh Hòa -> Alma Resort!) */}
      <canvas
        ref={auraCanvasRef}
        width={cw}
        height={ch}
        style={{ position: 'absolute', inset: 0, width, height, display: 'block' }}
      />

      {/* Atmospheric Cloud Strata Pass-Through */}
      {cloudAlpha > 0.005 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            opacity: cloudAlpha * 0.58,
            transform: `scale(${(1.0 + (tSec - 32.1) * 0.45).toFixed(3)})`,
            background:
              'radial-gradient(ellipse 56% 48% at 48% 46%, rgba(225,240,255,0.72) 0%, rgba(185,215,255,0.34) 38%, rgba(120,165,245,0.10) 68%, transparent 100%), ' +
              'radial-gradient(ellipse 42% 36% at 62% 58%, rgba(220,236,255,0.62) 0%, rgba(175,205,245,0.22) 52%, transparent 100%)',
          }}
        />
      )}

      {/* Signature 32:9 Side-Wing Radial Atmosphere Vignette */}
      {sideStreakAlpha > 0.005 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            opacity: sideStreakAlpha * (1 - twilightFactor * 0.65),
            background:
              'linear-gradient(90deg, rgba(255,255,255,0.52) 0%, rgba(235,245,255,0.18) 11%, rgba(255,255,255,0) 22%, rgba(255,255,255,0) 78%, rgba(235,245,255,0.18) 89%, rgba(255,255,255,0.52) 100%)',
          }}
        />
      )}

      {/* Refined Luxury Location Pill: Vietnam -> Khánh Hòa -> Cam Ranh -> Alma Resort Cam Ranh */}
      {WAYPOINTS.map((wp) => {
        if (tSec < wp.start || tSec > wp.end) return null;
        const wpIn = smoothstep(wp.start, wp.start + 0.35, tSec);
        const wpOut = 1 - smoothstep(wp.end - 0.35, wp.end, tSec);
        const a = wpIn * wpOut;
        const isWarm = wp.label !== 'Vietnam';
        const isFinal = wp.label.startsWith('Alma');
        const yDrift = (1 - wpIn) * 14;
        return (
          <div
            key={wp.label}
            style={{
              position: 'absolute',
              left: 0,
              right: 0,
              bottom: 66,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              opacity: a,
              transform: `translateY(${yDrift.toFixed(1)}px)`,
            }}
          >
            <div
              style={{
                padding: isFinal ? '16px 52px 18px' : '12px 42px 14px',
                borderRadius: 999,
                background: 'rgba(6, 12, 32, 0.78)',
                border: isWarm
                  ? '1px solid rgba(255, 224, 165, 0.45)'
                  : '1px solid rgba(190, 224, 255, 0.45)',
                boxShadow: isWarm
                  ? '0 8px 36px rgba(0, 0, 0, 0.52), 0 0 24px rgba(255, 212, 138, 0.22)'
                  : '0 8px 36px rgba(0, 0, 0, 0.52), 0 0 24px rgba(155, 205, 255, 0.24)',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 4,
              }}
            >
              <div
                style={{
                  fontFamily: '"Avenir Next", "Helvetica Neue", Arial, sans-serif',
                  fontSize: isFinal ? 48 : 42,
                  fontWeight: 600,
                  letterSpacing: '0.14em',
                  color: '#FFFFFF',
                  textShadow: isWarm
                    ? '0 0 20px rgba(255, 226, 168, 0.55)'
                    : '0 0 20px rgba(190, 226, 255, 0.55)',
                }}
              >
                {wp.label}
              </div>
              <div
                style={{
                  fontFamily: '"Avenir Next", "Helvetica Neue", Arial, sans-serif',
                  fontSize: 19,
                  fontWeight: 500,
                  letterSpacing: '0.24em',
                  textTransform: 'uppercase',
                  color: isWarm ? 'rgba(255, 232, 190, 0.88)' : 'rgba(200, 228, 255, 0.88)',
                }}
              >
                {wp.sub}
              </div>
            </div>
          </div>
        );
      })}

      {/* Blinding White Flash + Blue-White Anamorphic Horizontal Lens Flare (43.90s - 45.15s) */}
      {whiteFlash > 0.002 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: '#FFFFFF',
            opacity: clamp01(whiteFlash * 1.15),
          }}
        />
      )}
      {flareStrength > 0.005 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            opacity: flareStrength,
            background:
              'radial-gradient(ellipse 36% 42% at 50% 50%, rgba(255,255,255,1) 0%, rgba(220,235,255,0.88) 38%, rgba(120,155,255,0.38) 70%, rgba(10,18,56,0) 100%), ' +
              'linear-gradient(180deg, transparent 41%, rgba(200,225,255,0.92) 49%, rgba(255,255,255,1) 50%, rgba(200,225,255,0.92) 51%, transparent 59%)',
          }}
        />
      )}
    </div>
  );
};
