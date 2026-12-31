import React, { useEffect, useRef } from 'react';
import { clamp01, easeOutCubic, smoothstep } from './types';

interface WelcomeFinaleStageProps {
  tSec: number;
  width: number;
  height: number;
}

interface Pt {
  x: number;
  y: number;
  w?: number;
}

/**
 * Hand-crafted expressive calligraphic waypoints for "Welcome"
 * Pure hero finale (logo removed per user direction) — grandly centered on the 32:9 LED wall!
 */
const WELCOME_STROKES: Pt[][] = [
  [
    // "W"
    { x: 52, y: 48, w: 0.7 },
    { x: 64, y: 120, w: 1.15 },
    { x: 82, y: 210, w: 1.25 },
    { x: 100, y: 274, w: 1.0 },
    { x: 118, y: 220, w: 0.9 },
    { x: 146, y: 148, w: 0.95 },
    { x: 162, y: 196, w: 1.1 },
    { x: 180, y: 268, w: 1.1 },
    { x: 202, y: 204, w: 0.95 },
    { x: 230, y: 84, w: 0.85 },
    // connector -> "e"
    { x: 222, y: 186, w: 0.85 },
    { x: 238, y: 248, w: 0.95 },
    { x: 268, y: 236, w: 0.9 },
    // "e"
    { x: 300, y: 204, w: 0.85 },
    { x: 306, y: 178, w: 0.85 },
    { x: 282, y: 174, w: 0.9 },
    { x: 268, y: 212, w: 1.0 },
    { x: 286, y: 254, w: 1.05 },
    { x: 326, y: 246, w: 0.95 },
    // "l"
    { x: 364, y: 172, w: 0.85 },
    { x: 386, y: 74, w: 0.85 },
    { x: 374, y: 54, w: 0.85 },
    { x: 356, y: 108, w: 1.05 },
    { x: 350, y: 208, w: 1.15 },
    { x: 366, y: 258, w: 1.05 },
    { x: 404, y: 244, w: 0.9 },
    // "c"
    { x: 446, y: 192, w: 0.85 },
    { x: 472, y: 174, w: 0.9 },
    { x: 446, y: 176, w: 0.95 },
    { x: 424, y: 214, w: 1.05 },
    { x: 442, y: 256, w: 1.05 },
    { x: 486, y: 244, w: 0.92 },
    // "o"
    { x: 526, y: 206, w: 0.9 },
    { x: 562, y: 176, w: 0.95 },
    { x: 590, y: 198, w: 1.0 },
    { x: 582, y: 242, w: 1.05 },
    { x: 544, y: 258, w: 1.05 },
    { x: 520, y: 226, w: 0.95 },
    { x: 534, y: 184, w: 0.9 },
    { x: 574, y: 186, w: 0.85 },
    { x: 604, y: 214, w: 0.88 },
    // "m"
    { x: 626, y: 182, w: 0.95 },
    { x: 642, y: 178, w: 0.98 },
    { x: 646, y: 228, w: 1.05 },
    { x: 642, y: 256, w: 1.0 },
    { x: 658, y: 206, w: 0.9 },
    { x: 684, y: 176, w: 0.95 },
    { x: 702, y: 192, w: 1.0 },
    { x: 702, y: 248, w: 1.05 },
    { x: 718, y: 206, w: 0.9 },
    { x: 744, y: 176, w: 0.95 },
    { x: 764, y: 196, w: 1.0 },
    { x: 766, y: 248, w: 1.05 },
    { x: 794, y: 254, w: 0.95 },
    // "e" + flourish tail
    { x: 836, y: 220, w: 0.9 },
    { x: 862, y: 188, w: 0.9 },
    { x: 846, y: 170, w: 0.9 },
    { x: 818, y: 192, w: 1.0 },
    { x: 816, y: 238, w: 1.08 },
    { x: 848, y: 260, w: 1.05 },
    { x: 904, y: 258, w: 0.9 },
    { x: 958, y: 262, w: 0.65 },
    { x: 992, y: 268, w: 0.30 },
  ],
];

function catmullRom(p0: number, p1: number, p2: number, p3: number, t: number): number {
  const t2 = t * t;
  const t3 = t2 * t;
  return (
    0.5 *
    (2 * p1 +
      (-p0 + p2) * t +
      (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 +
      (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
  );
}

interface SampledPt {
  x: number;
  y: number;
  w: number;
  s: number;
}

const SAMPLED_PATH: SampledPt[] = (() => {
  const pts = WELCOME_STROKES[0];
  const raw: { x: number; y: number; w: number }[] = [];
  const subSteps = 22;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[Math.min(pts.length - 1, i + 2)];
    for (let j = 0; j < subSteps; j++) {
      const t = j / subSteps;
      raw.push({
        x: catmullRom(p0.x, p1.x, p2.x, p3.x, t),
        y: catmullRom(p0.y, p1.y, p2.y, p3.y, t),
        w: (p1.w ?? 1) * (1 - t) + (p2.w ?? 1) * t,
      });
    }
  }
  const last = pts[pts.length - 1];
  raw.push({ x: last.x, y: last.y, w: last.w ?? 0.3 });

  let total = 0;
  const dists = [0];
  for (let i = 1; i < raw.length; i++) {
    total += Math.hypot(raw[i].x - raw[i - 1].x, raw[i].y - raw[i - 1].y);
    dists.push(total);
  }
  return raw.map((p, i) => ({ ...p, s: total > 0 ? dists[i] / total : 0 }));
})();

const EMBERS = Array.from({ length: 180 }, (_, i) => ({
  spawnS: (i / 180) * 0.98 + 0.01,
  vx: Math.sin(i * 17.3) * 38,
  vy: -24 - ((i * 41) % 48),
  size: 1.6 + ((i * 23) % 10) * 0.28,
  life: 0.78 + ((i * 31) % 10) * 0.12,
}));

/**
 * Act 5 (62.25s - 79.50s): Pure Fiery Molten-Gold Light-Painting "Welcome" Finale (NO LOGO)
 */
export const WelcomeFinaleStage: React.FC<WelcomeFinaleStageProps> = ({
  tSec,
  width,
  height,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const cw = 2560;
  const ch = 720;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, cw, ch);
    if (tSec < 62.25) return;

    const stageIn = smoothstep(62.25, 62.75, tSec);
    const finalFadeOut = 1 - smoothstep(78.25, 79.42, tSec);
    const masterAlpha = stageIn * finalFadeOut;
    if (masterAlpha <= 0.002) return;

    // 1. Deep velvety midnight-indigo stage backdrop
    ctx.fillStyle = '#01030d';
    ctx.fillRect(0, 0, cw, ch);

    const bgGrad = ctx.createRadialGradient(cw * 0.5, ch * 0.52, ch * 0.05, cw * 0.5, ch * 0.52, cw * 0.56);
    bgGrad.addColorStop(0, `rgba(18, 28, 86, ${(0.74 * masterAlpha).toFixed(3)})`);
    bgGrad.addColorStop(0.55, `rgba(9, 16, 56, ${(0.84 * masterAlpha).toFixed(3)})`);
    bgGrad.addColorStop(1, `rgba(3, 6, 26, ${(0.95 * masterAlpha).toFixed(3)})`);
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, cw, ch);

    // Subtle royal-blue side-wall glows
    const sideL = ctx.createRadialGradient(cw * 0.06, ch * 0.52, 10, cw * 0.06, ch * 0.52, cw * 0.18);
    sideL.addColorStop(0, `rgba(38, 52, 160, ${(0.42 * masterAlpha).toFixed(3)})`);
    sideL.addColorStop(1, 'rgba(10, 14, 52, 0)');
    ctx.fillStyle = sideL;
    ctx.fillRect(0, 0, cw * 0.3, ch);

    const sideR = ctx.createRadialGradient(cw * 0.94, ch * 0.52, 10, cw * 0.94, ch * 0.52, cw * 0.18);
    sideR.addColorStop(0, `rgba(38, 52, 160, ${(0.42 * masterAlpha).toFixed(3)})`);
    sideR.addColorStop(1, 'rgba(10, 14, 52, 0)');
    ctx.fillStyle = sideR;
    ctx.fillRect(cw * 0.7, 0, cw * 0.3, ch);

    // 2. Calligraphic Fiery Light-Painting "Welcome" — grandly dead-center!
    const drawStart = 62.65;
    const drawEnd = 74.60;
    const drawProg = clamp01((tSec - drawStart) / (drawEnd - drawStart));

    // Centered grand scale (bigger now that Welcome owns the entire finale cleanly!)
    const boxW = cw * 0.44;
    const boxH = boxW * 0.34;
    const ox = (cw - boxW) * 0.5;
    const oy = (ch - boxH) * 0.5;
    const sx = boxW / 1000;
    const sy = boxH / 340;

    // Climax warm glow swell right on the 75.5s-76.4s final orchestral chord!
    const climaxSwell = smoothstep(75.2, 76.25, tSec) * (1 - smoothstep(76.4, 78.2, tSec)) * 0.35;

    if (drawProg > 0.001) {
      let maxIdx = 0;
      for (let i = 0; i < SAMPLED_PATH.length; i++) {
        if (SAMPLED_PATH[i].s <= drawProg) maxIdx = i;
        else break;
      }

      const drawStrokePass = (
        lineW: number,
        color: string,
        offsetX = 0,
        offsetY = 0,
        limitIdx = maxIdx,
      ) => {
        if (limitIdx < 1) return;
        ctx.save();
        ctx.globalCompositeOperation = 'lighter';
        ctx.strokeStyle = color;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.lineWidth = lineW;
        ctx.beginPath();
        ctx.moveTo(ox + SAMPLED_PATH[0].x * sx + offsetX, oy + SAMPLED_PATH[0].y * sy + offsetY);
        for (let i = 1; i <= limitIdx; i++) {
          ctx.lineTo(ox + SAMPLED_PATH[i].x * sx + offsetX, oy + SAMPLED_PATH[i].y * sy + offsetY);
        }
        ctx.stroke();
        ctx.restore();
      };

      const pulse = 0.92 + 0.08 * Math.sin(tSec * 9.5) + climaxSwell;

      // Double-edge crimson light-wand echo on opening "W"
      const wEchoIdx = Math.min(maxIdx, Math.floor(SAMPLED_PATH.length * 0.21));
      drawStrokePass(12.5, `rgba(255, 52, 14, ${(0.24 * masterAlpha).toFixed(3)})`, -8, -4, wEchoIdx);
      drawStrokePass(5.2, `rgba(255, 92, 28, ${(0.52 * masterAlpha).toFixed(3)})`, -8, -4, wEchoIdx);

      // Multi-layer concentric additive molten fire bloom (zero shadowBlur!)
      drawStrokePass(52, `rgba(255, 42, 8, ${(0.08 * pulse * masterAlpha).toFixed(3)})`);
      drawStrokePass(32, `rgba(255, 68, 14, ${(0.17 * pulse * masterAlpha).toFixed(3)})`);
      drawStrokePass(18, `rgba(255, 126, 22, ${(0.36 * pulse * masterAlpha).toFixed(3)})`);
      drawStrokePass(10.5, `rgba(255, 174, 42, ${(0.68 * pulse * masterAlpha).toFixed(3)})`);
      drawStrokePass(5.8, `rgba(255, 224, 118, ${(0.94 * masterAlpha).toFixed(3)})`);
      drawStrokePass(2.6, `rgba(255, 252, 234, ${(0.98 * masterAlpha).toFixed(3)})`);

      // Blazing spark pen-tip while writing
      const tipFade = 1 - smoothstep(74.40, 75.15, tSec);
      if (tipFade > 0.01) {
        const tip = SAMPLED_PATH[maxIdx];
        const tx = ox + tip.x * sx;
        const ty = oy + tip.y * sy;
        ctx.save();
        ctx.globalCompositeOperation = 'lighter';
        const tg = ctx.createRadialGradient(tx, ty, 0, tx, ty, 52);
        tg.addColorStop(0, `rgba(255, 255, 245, ${(0.98 * tipFade * masterAlpha).toFixed(3)})`);
        tg.addColorStop(0.25, `rgba(255, 195, 70, ${(0.78 * tipFade * masterAlpha).toFixed(3)})`);
        tg.addColorStop(0.60, `rgba(255, 75, 18, ${(0.34 * tipFade * masterAlpha).toFixed(3)})`);
        tg.addColorStop(1, 'rgba(255, 40, 0, 0)');
        ctx.fillStyle = tg;
        ctx.beginPath();
        ctx.arc(tx, ty, 52, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // Drifting golden ember sparks
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      for (let i = 0; i < EMBERS.length; i++) {
        const e = EMBERS[i];
        const spawnTime = drawStart + e.spawnS * (drawEnd - drawStart);
        const age = tSec - spawnTime;
        if (age < 0 || age > e.life) continue;
        const pIdx = Math.min(SAMPLED_PATH.length - 1, Math.floor(e.spawnS * (SAMPLED_PATH.length - 1)));
        const sp = SAMPLED_PATH[pIdx];
        const ex = ox + sp.x * sx + e.vx * age;
        const ey = oy + sp.y * sy + e.vy * age + 18 * age * age;
        const ea = (1 - age / e.life) * masterAlpha * 0.88;
        ctx.fillStyle = `rgba(255, 198, 88, ${ea.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(ex, ey, e.size * (1 - 0.5 * (age / e.life)), 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    // 3. Wrap-Around Golden Side-Wall Accent Lines
    const sideLineIn = smoothstep(71.2, 73.6, tSec) * masterAlpha;
    if (sideLineIn > 0.01) {
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      const lineLen = cw * 0.068 * easeOutCubic(sideLineIn);
      const yLine = ch * 0.64;
      ctx.lineCap = 'round';
      for (const [lw, col] of [
        [15, `rgba(255, 82, 18, ${(0.28 * sideLineIn).toFixed(3)})`],
        [4.5, `rgba(255, 188, 72, ${(0.90 * sideLineIn).toFixed(3)})`],
      ] as [number, string][]) {
        ctx.strokeStyle = col;
        ctx.lineWidth = lw;
        ctx.beginPath();
        ctx.moveTo(0, yLine - 10);
        ctx.quadraticCurveTo(lineLen * 0.55, yLine + 6, lineLen, yLine + 2);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(cw, yLine - 10);
        ctx.quadraticCurveTo(cw - lineLen * 0.55, yLine + 6, cw - lineLen, yLine + 2);
        ctx.stroke();
      }
      ctx.restore();
    }
  }, [tSec]);

  if (tSec < 62.25) return null;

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
      <canvas
        ref={canvasRef}
        width={cw}
        height={ch}
        style={{ position: 'absolute', inset: 0, width, height, display: 'block' }}
      />
    </div>
  );
};
