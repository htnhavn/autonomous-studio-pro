import React, { useEffect, useRef } from 'react';
import { continueRender, delayRender } from 'remotion';
import { KHANH_HOA_BORDERS, VIETNAM_BORDERS, type GeoRing } from './geoBorders';
import { ALMA_LAT_DEG, ALMA_LON_DEG, clamp01, easeInOutCubic, easeOutCubic, smoothstep } from './types';

interface NightEarthStageProps {
  tSec: number;
  width: number;
  height: number;
  earthNightUrl: string;
}

const BURST_RAYS = Array.from({ length: 220 }, (_, i) => {
  const angle = -Math.PI * 0.96 + (i / 219) * Math.PI * 0.92 + Math.sin(i * 19.7) * 0.025;
  const speed = 0.65 + ((i * 37) % 100) / 105;
  const len = 120 + ((i * 53) % 210);
  const thick = 1.8 + ((i * 29) % 10) * 0.26;
  return { angle, speed, len, thick };
});

const STARS = Array.from({ length: 340 }, (_, i) => ({
  x: ((i * 7919) % 10000) / 10000,
  y: ((i * 6271 + 1337) % 10000) / 10000,
  r: 0.65 + ((i * 31) % 10) * 0.14,
  phase: (i * 1.73) % (Math.PI * 2),
  speed: 1.8 + ((i * 19) % 10) * 0.35,
  bright: 0.40 + ((i * 47) % 10) * 0.055,
}));

interface EarthTexData {
  data: Uint8ClampedArray;
  w: number;
  h: number;
}

const INV_2PI = 1 / (Math.PI * 2);
const INV_PI = 1 / Math.PI;
const DEG2RAD = Math.PI / 180;
const ALMA_LAT_RAD = ALMA_LAT_DEG * DEG2RAD;
const ALMA_LON_RAD = ALMA_LON_DEG * DEG2RAD;
const COS_ALMA_LAT = Math.cos(ALMA_LAT_RAD);

interface EarthPose {
  lonDeg: number;
  latDeg: number;
  camDist: number;
  yOffset: number;
  opacity: number;
}

function getEarthPose(tSec: number): EarthPose {
  const actIn = smoothstep(15.42, 15.85, tSec);
  const actOut = 1 - smoothstep(32.10, 33.40, tSec);
  const opacity = actIn * actOut;

  let lonDeg: number;
  let latDeg: number;
  let camDist: number;
  let yOffset: number;

  if (tSec < 19.8) {
    const u = easeInOutCubic((tSec - 15.5) / 4.3);
    lonDeg = 20 - u * 45;
    latDeg = 42 - u * 4;
    camDist = 1.60 - easeOutCubic((tSec - 15.5) / 2.2) * 0.14;
    yOffset = 0.54 - easeOutCubic((tSec - 15.5) / 2.0) * 0.06;
  } else if (tSec < 24.4) {
    const u = easeInOutCubic((tSec - 19.8) / 4.6);
    lonDeg = -25 - u * 92;
    latDeg = 38 - u * 7;
    camDist = 1.46 + Math.sin(u * Math.PI) * 0.06;
    yOffset = 0.48;
  } else if (tSec < 29.5) {
    const u = easeInOutCubic((tSec - 24.4) / 5.1);
    lonDeg = -117 - u * (250.8028 - 117);
    latDeg = 31 - u * (31 - ALMA_LAT_DEG);
    camDist = 1.46 - u * 0.06;
    yOffset = 0.48 - u * 0.30;
  } else {
    const u = clamp01((tSec - 29.5) / 3.9);
    const dive = Math.pow(u, 1.55);
    lonDeg = ALMA_LON_DEG;
    latDeg = ALMA_LAT_DEG;
    camDist = 1.40 - dive * 0.31;
    yOffset = 0.18 * (1 - easeOutCubic(clamp01(u * 1.45)));
  }

  return { lonDeg, latDeg, camDist, yOffset, opacity };
}

function renderEarthPixels(
  ctx: CanvasRenderingContext2D,
  imgData: ImageData,
  tex: EarthTexData,
  tSec: number,
  pose: EarthPose,
  cw: number,
  ch: number,
) {
  ctx.clearRect(0, 0, cw, ch);
  if (pose.opacity <= 0.002) return;

  const lonRad = pose.lonDeg * DEG2RAD;
  const latRad = pose.latDeg * DEG2RAD;
  const reveal = smoothstep(15.45, 16.25, tSec);
  const vnHighlight = smoothstep(28.6, 29.8, tSec) * (1 - smoothstep(32.0, 33.0, tSec));
  const vnPulse = 0.72 + 0.28 * Math.sin(tSec * 6.5);

  const cl = Math.cos(latRad);
  const sl = Math.sin(latRad);
  const cg = Math.cos(lonRad);
  const sg = Math.sin(lonRad);

  const sunLen = Math.hypot(0.68, 0.62, 0.38);
  const sunX = 0.68 / sunLen;
  const sunY = 0.62 / sunLen;
  const sunZ = 0.38 / sunLen;

  const aspect = cw / ch;
  const fov = 0.72;
  const roY = pose.yOffset;
  const roZ = pose.camDist;
  const cVal = roY * roY + roZ * roZ - 1.0;

  const out = imgData.data;
  const tData = tex.data;
  const tw = tex.w;
  const th = tex.h;
  const alphaByte = Math.round(pose.opacity * 255);

  const xRay = new Float32Array(cw);
  const sideGlowArr = new Float32Array(cw);
  for (let px = 0; px < cw; px++) {
    const nx = (px / (cw - 1)) * 2 - 1;
    xRay[px] = nx * aspect * fov;
    const dg = Math.abs(nx) - 0.72;
    sideGlowArr[px] = Math.exp(-dg * dg * 3.8) * 0.065;
  }

  let ptr = 0;
  for (let py = 0; py < ch; py++) {
    const ny = 1 - (py / (ch - 1)) * 2;
    const ryBase = ny * fov;

    for (let px = 0; px < cw; px++) {
      const rxBase = xRay[px];
      const invLen = 1 / Math.sqrt(rxBase * rxBase + ryBase * ryBase + 1.0);
      const rdx = rxBase * invLen;
      const rdy = ryBase * invLen;
      const rdz = -invLen;

      const sgw = sideGlowArr[px];
      let rCol = 0.004 + 0.06 * sgw;
      let gCol = 0.008 + 0.10 * sgw;
      let bCol = 0.026 + 0.38 * sgw;

      const bVal = roY * rdy + roZ * rdz;
      const hVal = bVal * bVal - cVal;

      if (hVal >= 0) {
        const tHit = -bVal - Math.sqrt(hVal);
        if (tHit > 0) {
          const Nx = rdx * tHit;
          const Ny = roY + rdy * tHit;
          const Nz = roZ + rdz * tHit;

          const y1 = cl * Ny + sl * Nz;
          const z1 = -sl * Ny + cl * Nz;
          const gx = cg * Nx + sg * z1;
          const gy = y1;
          const gz = -sg * Nx + cg * z1;

          const lat = Math.asin(gy < -1 ? -1 : gy > 1 ? 1 : gy);
          const lon = Math.atan2(gx, gz);
          let u = lon * INV_2PI + 0.5;
          u = u - Math.floor(u);
          const v = 0.5 - lat * INV_PI;

          const tx = Math.min(tw - 1, Math.max(0, (u * tw) | 0));
          const ty = Math.min(th - 1, Math.max(0, (v * th) | 0));
          const tIdx = (ty * tw + tx) * 4;

          const tr = tData[tIdx] * (1 / 255);
          const tg = tData[tIdx + 1] * (1 / 255);
          const tb = tData[tIdx + 2] * (1 / 255);

          const ndotv = -(Nx * rdx + Ny * rdy + Nz * rdz);
          const oneMinus = ndotv < 0 ? 1 : ndotv > 1 ? 0 : 1 - ndotv;
          const fresnel = oneMinus * oneMinus * oneMinus;

          const sunRimRaw = Nx * sunX + Ny * sunY + Nz * sunZ;
          const sunRim = sunRimRaw > 0 ? sunRimRaw : 0;
          const crescent = sunRim * sunRim * sunRim * (0.30 + 1.85 * fresnel);

          let sr = 0.008 + tr * 1.85 + 0.16 * fresnel * 0.78 + 0.78 * crescent * 0.95;
          let sgC = 0.016 + tg * 1.85 + 0.34 * fresnel * 0.78 + 0.88 * crescent * 0.95;
          let sb = 0.048 + tb * 1.85 + 0.88 * fresnel * 0.78 + 1.00 * crescent * 0.95;

          // Subtle warm champagne-starlight gleam over Cam Ranh / Alma Resort (matches night city lights!)
          if (vnHighlight > 0.002) {
            const dLat = lat - ALMA_LAT_RAD;
            let dLon = lon - ALMA_LON_RAD;
            if (dLon > Math.PI) dLon -= Math.PI * 2;
            else if (dLon < -Math.PI) dLon += Math.PI * 2;
            if (Math.abs(dLat) < 0.06 && Math.abs(dLon) < 0.06) {
              const angDist = Math.hypot(dLon * COS_ALMA_LAT, dLat);
              const corePin = Math.exp(-angDist * 220.0) * 1.15 * vnPulse;
              const haloPin = Math.exp(-angDist * 75.0) * 0.32 * vnPulse;
              const add = (corePin + haloPin) * vnHighlight;
              sr += 1.0 * add;
              sgC += 0.92 * add;
              sb += 0.76 * add;
            }
          }

          rCol = rCol + (sr - rCol) * reveal;
          gCol = gCol + (sgC - gCol) * reveal;
          bCol = bCol + (sb - bCol) * reveal;
        }
      } else {
        const tClosest = -bVal > 0 ? -bVal : 0;
        const cpx = rdx * tClosest;
        const cpy = roY + rdy * tClosest;
        const cpz = roZ + rdz * tClosest;
        const dist = Math.sqrt(cpx * cpx + cpy * cpy + cpz * cpz);
        if (dist < 1.58) {
          const atmoDist = dist > 1.0 ? dist - 1.0 : 0;
          const edgeFade = dist > 1.22 ? Math.max(0, 1 - (dist - 1.22) / 0.36) : 1.0;
          const halo = Math.exp(-atmoDist * 10.5) * edgeFade * edgeFade * reveal;
          const invD = 1 / dist;
          const sunAlignRaw = (cpx * sunX + cpy * sunY + cpz * sunZ) * invD * 0.68 + 0.42;
          const sunAlign = sunAlignRaw < 0 ? 0 : sunAlignRaw > 1 ? 1 : sunAlignRaw;
          const s2 = sunAlign * sunAlign;
          const boost = (0.28 + 1.55 * s2 * sunAlign) * halo;
          rCol += (0.16 + (0.82 - 0.16) * s2) * boost;
          gCol += (0.32 + (0.92 - 0.32) * s2) * boost;
          bCol += (0.88 + (1.0 - 0.88) * s2) * boost;
        }
      }

      out[ptr++] = rCol >= 1 ? 255 : (rCol * 255) | 0;
      out[ptr++] = gCol >= 1 ? 255 : (gCol * 255) | 0;
      out[ptr++] = bCol >= 1 ? 255 : (bCol * 255) | 0;
      out[ptr++] = alphaByte;
    }
  }

  ctx.putImageData(imgData, 0, 0);

  // Twinkling stars strictly occluded behind Earth sphere
  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  for (let i = 0; i < STARS.length; i++) {
    const s = STARS[i];
    const nx = s.x * 2 - 1;
    const ny = 1 - s.y * 2;
    const rx = nx * aspect * fov;
    const ry = ny * fov;
    const invLen = 1 / Math.sqrt(rx * rx + ry * ry + 1.0);
    const bStar = roY * (ry * invLen) + roZ * (-invLen);
    if (bStar * bStar - (cVal - 0.04) >= 0) continue;

    const sx = s.x * cw;
    const sy = s.y * ch;
    const twinkle = 0.55 + 0.45 * Math.sin(tSec * s.speed + s.phase);
    const sa = s.bright * twinkle * pose.opacity * 0.85;
    ctx.fillStyle = `rgba(218, 232, 255, ${sa.toFixed(3)})`;
    ctx.beginPath();
    ctx.arc(sx, sy, s.r, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

interface EtherealAuraStyle {
  fillInner: string;
  veilWide: string;
  veilMid: string;
  veilSoft: string;
  filament: string;
  sparkleRgb: string;
  dash: number[];
  dashSpeed: number;
  widthScale: number;
}

/**
 * Ethereal Celestial Light-Veil Wrap on the 3D Night Globe:
 * - Soft luminous translucent light-fill illuminating the entire territory from within like starlight mist
 * - 4 gossamer concentric additive aura halos (blending seamlessly with Earth's night lights & atmospheric rim!)
 * - Whisper-thin shimmering pearl-white filament dashed edge + delicate twinkling stardust motes along the coast
 */
function drawEtherealGlobeAura(
  ctx: CanvasRenderingContext2D,
  rings: GeoRing[],
  pose: EarthPose,
  cw: number,
  ch: number,
  alpha: number,
  tSec: number,
  style: EtherealAuraStyle,
) {
  if (alpha <= 0.004) return;
  const lonRad = pose.lonDeg * DEG2RAD;
  const latRad = pose.latDeg * DEG2RAD;
  const cl = Math.cos(latRad);
  const sl = Math.sin(latRad);
  const cg = Math.cos(lonRad);
  const sg = Math.sin(lonRad);
  const aspect = cw / ch;
  const fov = 0.72;

  const projectedRings: { x: number; y: number }[][] = [];
  for (let r = 0; r < rings.length; r++) {
    const ring = rings[r];
    const pts: { x: number; y: number }[] = [];
    for (let i = 0; i < ring.length; i++) {
      const pLon = ring[i][0] * DEG2RAD;
      const pLat = ring[i][1] * DEG2RAD;
      const cLat = Math.cos(pLat);
      const gx = cLat * Math.sin(pLon);
      const gy = Math.sin(pLat);
      const gz = cLat * Math.cos(pLon);

      const nx = cg * gx - sg * gz;
      const ny1 = gy;
      const nz1 = sg * gx + cg * gz;
      const Nx = nx;
      const Ny = cl * ny1 - sl * nz1;
      const Nz = sl * ny1 + cl * nz1;

      if (Nz < 0.06) continue;
      const dz = pose.camDist - Nz;
      if (dz <= 0.05) continue;
      const sx = (0.5 + (Nx / (dz * fov * aspect)) * 0.5) * cw;
      const sy = (0.5 - ((Ny - pose.yOffset) / (dz * fov)) * 0.5) * ch;
      pts.push({ x: sx, y: sy });
    }
    if (pts.length >= 3) projectedRings.push(pts);
  }
  if (projectedRings.length === 0) return;

  const traceAll = () => {
    ctx.beginPath();
    for (let r = 0; r < projectedRings.length; r++) {
      const pts = projectedRings[r];
      ctx.moveTo(pts[0].x, pts[0].y);
      for (let i = 1; i < pts.length; i++) {
        ctx.lineTo(pts[i].x, pts[i].y);
      }
      ctx.closePath();
    }
  };

  const breathe = 0.88 + 0.12 * Math.sin(tSec * 2.8);
  const s = style.widthScale;

  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // 1. Soft translucent celestial inner light veil (makes Vietnam / Khánh Hòa shape glow magically from within!)
  ctx.globalAlpha = alpha * breathe;
  ctx.fillStyle = style.fillInner;
  traceAll();
  ctx.fill();

  // 2. Silky multi-layer ethereal atmospheric light wrap (continuous misty aura — NO harsh chunky stroke!)
  ctx.setLineDash([]);
  const auraPasses: [number, string][] = [
    [28 * s, style.veilWide],
    [16 * s, style.veilMid],
    [8 * s, style.veilSoft],
  ];
  for (const [lw, stroke] of auraPasses) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lw;
    traceAll();
    ctx.stroke();
  }

  // 3. Delicate gossamer starlight dashed filament tracing the exact contour
  ctx.setLineDash(style.dash);
  ctx.lineDashOffset = -tSec * style.dashSpeed;
  ctx.strokeStyle = style.filament;
  ctx.lineWidth = 1.65 * s;
  ctx.globalAlpha = alpha * 0.92;
  traceAll();
  ctx.stroke();

  // 4. Twinkling stardust light motes shimmering gently along the primary mainland perimeter!
  ctx.setLineDash([]);
  let mainRing = projectedRings[0];
  for (let i = 1; i < projectedRings.length; i++) {
    if (projectedRings[i].length > mainRing.length) mainRing = projectedRings[i];
  }
  const step = Math.max(3, Math.floor(mainRing.length / 42));
  for (let i = 0; i < mainRing.length; i += step) {
    const pt = mainRing[i];
    const tw = 0.35 + 0.65 * Math.pow(0.5 + 0.5 * Math.sin(tSec * 3.8 + i * 1.9), 2);
    const rad = (2.6 + 3.2 * tw) * s;
    const g = ctx.createRadialGradient(pt.x, pt.y, 0, pt.x, pt.y, rad * 2.4);
    g.addColorStop(0, `rgba(255, 255, 255, ${(0.88 * tw * alpha).toFixed(3)})`);
    g.addColorStop(0.45, `rgba(${style.sparkleRgb}, ${(0.40 * tw * alpha).toFixed(3)})`);
    g.addColorStop(1, `rgba(${style.sparkleRgb}, 0)`);
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(pt.x, pt.y, rad * 2.4, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.restore();
}

export const NightEarthStage: React.FC<NightEarthStageProps> = ({
  tSec,
  width,
  height,
  earthNightUrl,
}) => {
  const earthCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const texRef = useRef<EarthTexData | null>(null);
  const imgDataRef = useRef<ImageData | null>(null);
  const tSecRef = useRef<number>(tSec);
  tSecRef.current = tSec;

  const ew = 1600;
  const eh = 450;
  const bw = 2560;
  const bh = 720;

  useEffect(() => {
    const handle = delayRender('Load & rasterize earth_night_stage.jpg');
    let cancelled = false;
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      if (cancelled) {
        continueRender(handle);
        return;
      }
      const tw = 2048;
      const th = 1024;
      const off = document.createElement('canvas');
      off.width = tw;
      off.height = th;
      const octx = off.getContext('2d');
      if (octx) {
        octx.drawImage(img, 0, 0, tw, th);
        texRef.current = { data: octx.getImageData(0, 0, tw, th).data, w: tw, h: th };
      }
      const c = earthCanvasRef.current;
      if (c && texRef.current) {
        const ctx = c.getContext('2d');
        if (ctx) {
          if (!imgDataRef.current) imgDataRef.current = ctx.createImageData(ew, eh);
          const pose = getEarthPose(tSecRef.current);
          renderEarthPixels(ctx, imgDataRef.current, texRef.current, tSecRef.current, pose, ew, eh);
        }
      }
      continueRender(handle);
    };
    img.onerror = () => {
      continueRender(handle);
    };
    img.src = earthNightUrl;
    return () => {
      cancelled = true;
    };
  }, [earthNightUrl]);

  useEffect(() => {
    const c = earthCanvasRef.current;
    if (!c || !texRef.current) return;
    const ctx = c.getContext('2d');
    if (!ctx) return;
    if (!imgDataRef.current) imgDataRef.current = ctx.createImageData(ew, eh);
    const pose = getEarthPose(tSec);
    renderEarthPixels(ctx, imgDataRef.current, texRef.current, tSec, pose, ew, eh);
  }, [tSec]);

  useEffect(() => {
    const canvas = overlayCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, bw, bh);
    const pose = getEarthPose(tSec);

    // 1. Explosive Earth-rise starburst (15.45s - 17.65s)
    const dt = tSec - 15.45;
    if (dt >= 0 && dt <= 2.2) {
      const prog = dt / 2.2;
      const fade = smoothstep(0.0, 0.14, prog) * (1 - smoothstep(0.35, 1.0, prog));
      if (fade > 0.005) {
        ctx.save();
        ctx.globalCompositeOperation = 'lighter';
        const cx = bw * 0.5;
        const cy = bh * 0.92;
        const flash = Math.exp(-dt * 4.2);
        if (flash > 0.02) {
          const fg = ctx.createRadialGradient(cx, bh * 0.56, 10, cx, bh * 0.56, bh * 0.85);
          fg.addColorStop(0, `rgba(255, 245, 255, ${(flash * 0.90).toFixed(3)})`);
          fg.addColorStop(0.35, `rgba(175, 150, 255, ${(flash * 0.48).toFixed(3)})`);
          fg.addColorStop(1, 'rgba(60, 45, 180, 0)');
          ctx.fillStyle = fg;
          ctx.fillRect(0, 0, bw, bh);
        }
        for (let i = 0; i < BURST_RAYS.length; i++) {
          const r = BURST_RAYS[i];
          const dist = bh * 0.25 + easeOutCubic(prog) * bw * 0.58 * r.speed;
          const len = r.len * (1.25 - prog * 0.65);
          const x1 = cx + Math.cos(r.angle) * dist;
          const y1 = cy + Math.sin(r.angle) * dist;
          const x0 = cx + Math.cos(r.angle) * Math.max(0, dist - len);
          const y0 = cy + Math.sin(r.angle) * Math.max(0, dist - len);

          ctx.strokeStyle = `rgba(235, 222, 255, ${(fade * 0.90).toFixed(3)})`;
          ctx.lineWidth = r.thick;
          ctx.lineCap = 'round';
          ctx.beginPath();
          ctx.moveTo(x0, y0);
          ctx.lineTo(x1, y1);
          ctx.stroke();
        }
        ctx.restore();
      }
    }

    // 2. VIETNAM — Ethereal Starlight-Silver & Ice-Sapphire Light Veil wrapping Vietnam on the 3D Night Globe!
    const vnAuraAlpha = smoothstep(27.8, 29.3, tSec) * pose.opacity;
    if (vnAuraAlpha > 0.005) {
      drawEtherealGlobeAura(ctx, VIETNAM_BORDERS, pose, bw, bh, vnAuraAlpha, tSec, {
        fillInner: 'rgba(135, 185, 255, 0.14)',
        veilWide: 'rgba(110, 170, 255, 0.075)',
        veilMid: 'rgba(165, 212, 255, 0.16)',
        veilSoft: 'rgba(218, 238, 255, 0.30)',
        filament: 'rgba(245, 250, 255, 0.85)',
        sparkleRgb: '185, 222, 255',
        dash: [8, 9],
        dashSpeed: 18,
        widthScale: 0.92,
      });
    }

    // 3. KHÁNH HÒA — Warm Champagne-Gold Celestial Aura blooming gently inside Vietnam's coast (30.2s - 33.4s)!
    const khAuraAlpha = smoothstep(30.2, 31.3, tSec) * pose.opacity;
    if (khAuraAlpha > 0.005) {
      drawEtherealGlobeAura(ctx, KHANH_HOA_BORDERS, pose, bw, bh, khAuraAlpha, tSec, {
        fillInner: 'rgba(255, 214, 138, 0.24)',
        veilWide: 'rgba(255, 188, 95, 0.10)',
        veilMid: 'rgba(255, 215, 135, 0.22)',
        veilSoft: 'rgba(255, 238, 190, 0.38)',
        filament: 'rgba(255, 248, 225, 0.92)',
        sparkleRgb: '255, 222, 155',
        dash: [5, 6],
        dashSpeed: 14,
        widthScale: 0.72,
      });
    }
  }, [tSec]);

  return (
    <div style={{ position: 'absolute', inset: 0, width, height, pointerEvents: 'none' }}>
      <canvas
        ref={earthCanvasRef}
        width={ew}
        height={eh}
        style={{ position: 'absolute', inset: 0, width, height, display: 'block' }}
      />
      <canvas
        ref={overlayCanvasRef}
        width={bw}
        height={bh}
        style={{ position: 'absolute', inset: 0, width, height, display: 'block' }}
      />
    </div>
  );
};
