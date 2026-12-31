import React, { useEffect, useRef } from 'react';
import { ACT1_BEAT_HITS_SEC, clamp01, easeOutCubic, smoothstep } from './types';

interface TwinPortalsStageProps {
  tSec: number;
  width: number;
  height: number;
}

interface StreakParticle {
  portal: 0 | 1;
  angle: number;
  speed: number;
  phase: number;
  len: number;
  thick: number;
  palette: number; // 0 = white, 1 = electric cyan, 2 = neon violet/magenta
  isSideWing: boolean;
}

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// High-density explosive particle bank (1480 streaks across full 32:9 LED wall!)
const PARTICLES: StreakParticle[] = (() => {
  const rng = mulberry32(20261229);
  const list: StreakParticle[] = [];
  for (let i = 0; i < 1480; i++) {
    const portal: 0 | 1 = i % 2 === 0 ? 0 : 1;
    const isSideWing = i >= 1060;
    let angle: number;
    if (isSideWing) {
      const spread = (rng() - 0.5) * 1.25;
      angle = portal === 0 ? Math.PI + spread : spread;
    } else {
      angle = rng() * Math.PI * 2;
    }
    const rPal = rng();
    const palette = rPal < 0.48 ? 0 : rPal < 0.76 ? 1 : 2;
    list.push({
      portal,
      angle,
      speed: isSideWing ? 0.65 + rng() * 1.15 : 0.34 + rng() * 0.96,
      phase: rng(),
      len: isSideWing ? 65 + rng() * 195 : 22 + rng() * 92,
      thick: isSideWing ? 2.0 + rng() * 3.0 : 1.3 + rng() * 2.6,
      palette,
      isSideWing,
    });
  }
  return list;
})();

/**
 * Act 1 (0.00s - 15.65s): High-Impact Explosive Audio-Reactive Soundwave Rings,
 * Chromatic Shockwaves, Center Energy Bridge & Full-32:9 Starburst Plasma.
 */
export const TwinPortalsStage: React.FC<TwinPortalsStageProps> = ({ tSec, width, height }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const cw = 2560;
  const ch = 720;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, cw, ch);

    const actFadeOut = 1 - smoothstep(14.85, 15.55, tSec);
    if (actFadeOut <= 0.001) return;

    // Instantaneous beat impact energy + punchy sub-hit peak
    let beatEnergy = 0;
    let sharpPunch = 0;
    for (let i = 0; i < ACT1_BEAT_HITS_SEC.length; i++) {
      const dt = tSec - ACT1_BEAT_HITS_SEC[i];
      if (dt >= 0 && dt < 0.85) {
        beatEnergy = Math.max(beatEnergy, Math.exp(-dt * 4.4));
        sharpPunch = Math.max(sharpPunch, Math.exp(-dt * 11.5));
      }
    }

    // 1. Deep black stage + explosive reactive violet/cyan/indigo nebula wash
    ctx.fillStyle = '#000000';
    ctx.fillRect(0, 0, cw, ch);

    const bgWash = smoothstep(0.4, 1.65, tSec) * (0.38 + 0.52 * beatEnergy) * actFadeOut;
    const bgGrad = ctx.createRadialGradient(cw * 0.5, ch * 0.54, ch * 0.04, cw * 0.5, ch * 0.54, cw * 0.58);
    bgGrad.addColorStop(0, `rgba(92, 68, 225, ${(bgWash * 0.88).toFixed(3)})`);
    bgGrad.addColorStop(0.32, `rgba(42, 46, 175, ${(bgWash * 0.72).toFixed(3)})`);
    bgGrad.addColorStop(0.68, `rgba(14, 24, 98, ${(bgWash * 0.48).toFixed(3)})`);
    bgGrad.addColorStop(1, 'rgba(2, 4, 22, 0)');
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, cw, ch);

    // Symmetrical twin portal centers
    const p0x = cw * 0.385;
    const p1x = cw * 0.615;
    const py = ch * 0.54;
    const centers: [number, number][] = [
      [p0x, py],
      [p1x, py],
    ];

    // 2. Opening warm-white spotlights (0.20s - 1.55s)
    const spotIn = smoothstep(0.18, 0.72, tSec);
    const spotOut = 1 - smoothstep(1.32, 1.65, tSec);
    const spotAlpha = spotIn * spotOut;
    if (spotAlpha > 0.002) {
      const spotR = ch * (0.22 + 0.035 * Math.sin(tSec * 7.0));
      for (const [cx, cy] of centers) {
        const sg = ctx.createRadialGradient(cx, cy, spotR * 0.10, cx, cy, spotR);
        sg.addColorStop(0, `rgba(255, 245, 228, ${(0.75 * spotAlpha).toFixed(3)})`);
        sg.addColorStop(0.65, `rgba(220, 210, 195, ${(0.40 * spotAlpha).toFixed(3)})`);
        sg.addColorStop(1, 'rgba(180, 170, 160, 0)');
        ctx.fillStyle = sg;
        ctx.beginPath();
        ctx.arc(cx, cy, spotR, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    const burstIn = smoothstep(1.28, 1.52, tSec);
    const dissolve = 1 - smoothstep(14.30, 15.10, tSec);
    const dustFade = 1 - smoothstep(14.85, 15.52, tSec);

    if (burstIn > 0.002) {
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';

      const coreAlpha = burstIn * dissolve;

      // A. Blazing Plasma Cores + Horizontal Anamorphic Beat Lens Flares
      if (coreAlpha > 0.005) {
        for (const [cx, cy] of centers) {
          const rCore = ch * (0.21 + 0.16 * beatEnergy + 0.09 * sharpPunch);
          const cg = ctx.createRadialGradient(cx, cy, 0, cx, cy, rCore);
          cg.addColorStop(0, `rgba(255, 255, 255, ${(1.0 * coreAlpha).toFixed(3)})`);
          cg.addColorStop(0.16, `rgba(210, 244, 255, ${(0.88 * coreAlpha).toFixed(3)})`);
          cg.addColorStop(0.38, `rgba(165, 115, 255, ${(0.55 * coreAlpha).toFixed(3)})`);
          cg.addColorStop(0.70, `rgba(75, 55, 235, ${(0.22 * coreAlpha).toFixed(3)})`);
          cg.addColorStop(1, 'rgba(30, 20, 140, 0)');
          ctx.fillStyle = cg;
          ctx.beginPath();
          ctx.arc(cx, cy, rCore, 0, Math.PI * 2);
          ctx.fill();

          // Horizontal explosive lens flare streak shooting across stage on every percussion hit!
          if (beatEnergy > 0.12) {
            const flW = cw * (0.22 + 0.34 * beatEnergy);
            const flH = 8 + 26 * sharpPunch;
            const fg = ctx.createLinearGradient(cx - flW, cy, cx + flW, cy);
            fg.addColorStop(0, 'rgba(120, 195, 255, 0)');
            fg.addColorStop(0.38, `rgba(140, 220, 255, ${(0.34 * beatEnergy * coreAlpha).toFixed(3)})`);
            fg.addColorStop(0.50, `rgba(255, 255, 255, ${(0.85 * beatEnergy * coreAlpha).toFixed(3)})`);
            fg.addColorStop(0.62, `rgba(195, 140, 255, ${(0.34 * beatEnergy * coreAlpha).toFixed(3)})`);
            fg.addColorStop(1, 'rgba(140, 90, 255, 0)');
            ctx.fillStyle = fg;
            ctx.fillRect(cx - flW, cy - flH * 0.5, flW * 2, flH);
          }
        }

        // B. Center Collision Plasma Flash where the two soundwave rings collide!
        if (beatEnergy > 0.22) {
          const midX = cw * 0.5;
          const colR = ch * (0.12 + 0.16 * beatEnergy);
          const mg = ctx.createRadialGradient(midX, py, 0, midX, py, colR);
          mg.addColorStop(0, `rgba(255, 252, 255, ${(0.65 * beatEnergy * coreAlpha).toFixed(3)})`);
          mg.addColorStop(0.35, `rgba(130, 230, 255, ${(0.35 * beatEnergy * coreAlpha).toFixed(3)})`);
          mg.addColorStop(1, 'rgba(90, 60, 255, 0)');
          ctx.fillStyle = mg;
          ctx.beginPath();
          ctx.arc(midX, py, colR, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // C. High-Density Radial Starburst Light-Streaks across ALL 3840px width
      const activeT = Math.max(0, tSec - 1.28);
      const dissolveMix = smoothstep(14.25, 14.95, tSec);
      for (let i = 0; i < PARTICLES.length; i++) {
        const p = PARTICLES[i];
        const [cx, cy] = centers[p.portal];

        const travelRate = p.speed * (p.isSideWing ? 0.68 : 0.54);
        const rawProg = (p.phase + activeT * travelRate) % 1.0;

        const maxDist = p.isSideWing ? cw * 0.56 : ch * 0.68;
        const dist = (p.isSideWing ? ch * 0.12 : ch * 0.04) + Math.pow(rawProg, 1.08) * maxDist;

        const cosA = Math.cos(p.angle);
        const sinA = Math.sin(p.angle);

        const streakLen =
          p.len *
          (0.40 + 1.35 * rawProg) *
          (1.0 + 0.85 * beatEnergy) *
          (1.0 - 0.88 * dissolveMix);

        const x1 = cx + cosA * dist;
        const y1 = cy + sinA * dist;
        const x0 = cx + cosA * Math.max(4, dist - streakLen);
        const y0 = cy + sinA * Math.max(4, dist - streakLen);

        if (x1 < -150 || x1 > cw + 150 || y1 < -100 || y1 > ch + 100) continue;

        const env =
          smoothstep(0.0, 0.08, rawProg) *
          (1 - smoothstep(0.70, 1.0, rawProg)) *
          burstIn *
          (p.isSideWing ? dissolve : dustFade);
        if (env <= 0.01) continue;

        const wingBoost = p.isSideWing ? 0.42 + 0.78 * beatEnergy : 0.80 + 0.40 * beatEnergy;
        const alpha = clamp01(env * wingBoost * 0.96);

        if (p.palette === 0) {
          ctx.strokeStyle = `rgba(255, 252, 255, ${alpha.toFixed(3)})`;
        } else if (p.palette === 1) {
          ctx.strokeStyle = `rgba(115, 232, 255, ${alpha.toFixed(3)})`;
        } else {
          ctx.strokeStyle = `rgba(210, 130, 255, ${alpha.toFixed(3)})`;
        }
        ctx.lineWidth = p.thick * (1 + 0.35 * sharpPunch) * (1 - 0.35 * dissolveMix);
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(x0, y0);
        ctx.lineTo(x1, y1);
        ctx.stroke();
      }

      // D. EXPLOSIVE AUDIO-REACTIVE SOUNDWAVE RINGS (Harmonic Equalizer Ripples + Radial Bars!)
      if (coreAlpha > 0.01) {
        const wavePts = 140;
        for (let pi = 0; pi < 2; pi++) {
          const [cx, cy] = centers[pi];
          const dir = pi === 0 ? 1 : -1;

          // 1. Radial Audio Spectrum Spikes radiating directly around the inner portal ring!
          const barCount = 72;
          const barBaseR = ch * (0.20 + 0.04 * beatEnergy);
          for (let b = 0; b < barCount; b++) {
            const ang = (b / barCount) * Math.PI * 2 + dir * tSec * 0.45;
            const harmonic =
              Math.abs(Math.sin(b * 0.75 + tSec * 14.0)) * 0.55 +
              Math.abs(Math.cos(b * 1.9 - tSec * 21.0)) * 0.45;
            const barLen = (14 + harmonic * 78) * (0.35 + 1.15 * beatEnergy);
            const bx0 = cx + Math.cos(ang) * barBaseR;
            const by0 = cy + Math.sin(ang) * barBaseR;
            const bx1 = cx + Math.cos(ang) * (barBaseR + barLen);
            const by1 = cy + Math.sin(ang) * (barBaseR + barLen);
            ctx.strokeStyle =
              b % 2 === 0
                ? `rgba(130, 235, 255, ${(0.68 * coreAlpha).toFixed(3)})`
                : `rgba(225, 165, 255, ${(0.62 * coreAlpha).toFixed(3)})`;
            ctx.lineWidth = 3.2;
            ctx.beginPath();
            ctx.moveTo(bx0, by0);
            ctx.lineTo(bx1, by1);
            ctx.stroke();
          }

          // 2. Vibrating Harmonic Soundwave Ring (chromatic cyan + magenta + blazing white core!)
          const baseR = ch * (0.285 + 0.048 * beatEnergy + 0.025 * sharpPunch);
          const waveLayers: { dr: number; lw: number; col: string; ampMul: number }[] = [
            { dr: 5, lw: 13, col: `rgba(90, 215, 255, ${(0.28 * coreAlpha).toFixed(3)})`, ampMul: 1.25 },
            { dr: -4, lw: 10, col: `rgba(220, 95, 255, ${(0.32 * coreAlpha).toFixed(3)})`, ampMul: 1.1 },
            { dr: 0, lw: 4.4, col: `rgba(255, 252, 248, ${(0.96 * coreAlpha).toFixed(3)})`, ampMul: 1.0 },
          ];
          for (const wl of waveLayers) {
            ctx.strokeStyle = wl.col;
            ctx.lineWidth = wl.lw;
            ctx.beginPath();
            for (let k = 0; k <= wavePts; k++) {
              const ang = (k / wavePts) * Math.PI * 2;
              const vib =
                (Math.sin(ang * 8 + dir * tSec * 16) * 0.45 +
                  Math.sin(ang * 14 - dir * tSec * 23) * 0.35 +
                  Math.cos(ang * 22 + tSec * 31) * 0.20) *
                (4 + 34 * beatEnergy) *
                wl.ampMul;
              const r = baseR + wl.dr + vib;
              const x = cx + Math.cos(ang) * r;
              const y = cy + Math.sin(ang) * r;
              if (k === 0) ctx.moveTo(x, y);
              else ctx.lineTo(x, y);
            }
            ctx.closePath();
            ctx.stroke();
          }
        }

        // 3. Beat-Spawned MASSIVE Expanding Chromatic Shockwave Rings (blasting across the entire LED wall!)
        for (let hi = 0; hi < ACT1_BEAT_HITS_SEC.length; hi++) {
          const dt = tSec - ACT1_BEAT_HITS_SEC[hi];
          if (dt < 0 || dt > 1.85) continue;
          const prog = dt / 1.85;
          const easeP = easeOutCubic(prog);
          const ringR = ch * (0.14 + easeP * 0.92);
          const ringAlpha = (1 - smoothstep(0.12, 1.0, prog)) * coreAlpha;
          if (ringAlpha <= 0.01) continue;

          const isHugeShock = hi % 2 === 0;
          for (let pi = 0; pi < 2; pi++) {
            const [cx, cy] = centers[pi];
            const rot = (pi === 0 ? 1 : -1) * (tSec * 0.85 + hi * 0.95);

            if (isHugeShock) {
              // Outer neon cyan plasma halo ring
              ctx.strokeStyle = `rgba(95, 225, 255, ${(ringAlpha * 0.42).toFixed(3)})`;
              ctx.lineWidth = 18 * (1 - prog * 0.65);
              ctx.beginPath();
              ctx.arc(cx, cy, ringR + 4, 0, Math.PI * 2);
              ctx.stroke();

              // Inner magenta chromatic offset ring
              ctx.strokeStyle = `rgba(225, 105, 255, ${(ringAlpha * 0.38).toFixed(3)})`;
              ctx.lineWidth = 11 * (1 - prog * 0.6);
              ctx.beginPath();
              ctx.arc(cx, cy, Math.max(8, ringR - 5), 0, Math.PI * 2);
              ctx.stroke();

              // Blazing pure white core shockwave
              ctx.strokeStyle = `rgba(255, 252, 245, ${(ringAlpha * 0.96).toFixed(3)})`;
              ctx.lineWidth = 4.2 * (1 - prog * 0.45);
              ctx.beginPath();
              ctx.arc(cx, cy, ringR, 0, Math.PI * 2);
              ctx.stroke();
            } else {
              // Fast energetic broken orbital arcs
              ctx.strokeStyle = `rgba(180, 232, 255, ${(ringAlpha * 0.55).toFixed(3)})`;
              ctx.lineWidth = 9 * (1 - prog * 0.5);
              ctx.beginPath();
              ctx.arc(cx, cy, ringR, rot, rot + Math.PI * 1.15);
              ctx.stroke();

              ctx.strokeStyle = `rgba(255, 250, 240, ${(ringAlpha * 0.90).toFixed(3)})`;
              ctx.lineWidth = 3.0;
              ctx.beginPath();
              ctx.arc(cx, cy, ringR, rot, rot + Math.PI * 1.15);
              ctx.stroke();
              ctx.beginPath();
              ctx.arc(cx, cy, ringR, rot + Math.PI * 1.32, rot + Math.PI * 1.88);
              ctx.stroke();
            }
          }
        }
      }

      ctx.restore();
    }
  }, [tSec]);

  return (
    <canvas
      ref={canvasRef}
      width={cw}
      height={ch}
      style={{
        position: 'absolute',
        inset: 0,
        width,
        height,
        display: 'block',
      }}
    />
  );
};
