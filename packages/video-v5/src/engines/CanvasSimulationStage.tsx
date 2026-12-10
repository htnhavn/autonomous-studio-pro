/**
 * @file CanvasSimulationStage.tsx
 * @description Engine C — Deterministic Frame-Accurate Systems & Memory Simulation
 * rendered on HTML5 Canvas2D (KV-Cache Fragmentation vs PagedAttention, Bandwidth Bottleneck).
 *
 * Impossible to fake with static Tailwind boxes: animates real physical memory pages,
 * pointer indirection arcs, token queues, and real-time saturation oscilloscopes synced
 * to `useCurrentFrame()`.
 */

import React, { useEffect, useRef } from 'react';
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import type { BrandTokens } from '../brand/tokens';

function drawKvMemorySimulation(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  progress: number,
  tSec: number,
) {
  ctx.clearRect(0, 0, w, h);

  // Split comparison: Left = Contiguous Allocation (60-80% wasted), Right = PagedAttention (96% packed)
  const padX = 96;
  const topY = 250;
  const panelW = (w - padX * 2 - 90) / 2;
  const panelH = 620;

  // Phase progression: 0..0.42 builds contiguous fragmentation, 0.42..1.0 reveals PagedAttention compaction
  const leftFill = Math.min(1, progress / 0.45);
  const rightReveal = Math.max(0, Math.min(1, (progress - 0.36) / 0.38));

  // === LEFT PANEL: CONTIGUOUS PRE-ALLOCATION (WASTE) ===
  ctx.save();
  ctx.strokeStyle = 'rgba(237,234,226,0.16)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(padX, topY - 18);
  ctx.lineTo(padX + panelW, topY - 18);
  ctx.stroke();

  ctx.fillStyle = '#F04438';
  ctx.font = '600 15px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('LEGACY CONTIGUOUS KV-CACHE // PRE-ALLOCATED SLOTS', padX, topY - 34);

  const requests = [
    { name: 'REQ-A (max 2048)', used: 0.24, reserved: 0.76, color: '#38D9F5' },
    { name: 'REQ-B (max 2048)', used: 0.41, reserved: 0.59, color: '#F5A623' },
    { name: 'REQ-C (max 2048)', used: 0.16, reserved: 0.84, color: '#2DD4BF' },
    { name: 'REQ-D (OOM BLOCKED)', used: 0.0, reserved: 0.0, color: '#F04438' },
  ];

  const rowH = 98;
  const rowGap = 28;
  const cols = 16;
  const cellGap = 6;
  const cellW = (panelW - (cols - 1) * cellGap) / cols;

  requests.forEach((req, rIdx) => {
    const y = topY + 26 + rIdx * (rowH + rowGap);
    ctx.fillStyle = '#8A909E';
    ctx.font = '500 13px "JetBrains Mono", Menlo, monospace';
    ctx.fillText(req.name, padX, y - 10);

    if (rIdx === 3) {
      // Blocked request trying to enter fragmented VRAM
      const pulse = 0.45 + 0.35 * Math.sin(tSec * 6);
      ctx.strokeStyle = `rgba(240, 68, 56, ${pulse.toFixed(2)})`;
      ctx.setLineDash([6, 6]);
      ctx.strokeRect(padX, y, panelW, 56);
      ctx.setLineDash([]);
      ctx.fillStyle = `rgba(240, 68, 56, ${(0.65 + 0.25 * Math.sin(tSec * 6)).toFixed(2)})`;
      ctx.font = '600 16px "JetBrains Mono", Menlo, monospace';
      ctx.fillText('ALLOCATION REJECTED — NO CONTIGUOUS 2048-TOKEN SPAN', padX + 20, y + 34);
      return;
    }

    const usedCells = Math.round(cols * req.used * leftFill);
    const reservedCells = Math.round(cols * (req.used + req.reserved) * Math.min(1, leftFill * 1.3));

    for (let c = 0; c < cols; c++) {
      const cx = padX + c * (cellW + cellGap);
      if (c < usedCells) {
        ctx.fillStyle = req.color;
        ctx.fillRect(cx, y, cellW, 56);
      } else if (c < reservedCells) {
        // Wasted reserved slot with diagonal hatch
        ctx.fillStyle = 'rgba(240, 68, 56, 0.14)';
        ctx.fillRect(cx, y, cellW, 56);
        ctx.strokeStyle = 'rgba(240, 68, 56, 0.48)';
        ctx.lineWidth = 1;
        ctx.strokeRect(cx + 0.5, y + 0.5, cellW - 1, 56 - 1);
        ctx.beginPath();
        ctx.moveTo(cx + 4, y + 52);
        ctx.lineTo(cx + cellW - 4, y + 4);
        ctx.stroke();
      } else {
        ctx.fillStyle = 'rgba(237, 234, 226, 0.04)';
        ctx.fillRect(cx, y, cellW, 56);
      }
    }
  });

  // Left efficiency gauge
  ctx.fillStyle = '#F04438';
  ctx.font = '700 44px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(`${Math.round(27 * leftFill)}%`, padX, topY + panelH - 18);
  ctx.fillStyle = '#8A909E';
  ctx.font = '500 14px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('EFFECTIVE HBM UTILIZATION (73% WASTED)', padX + 110, topY + panelH - 28);
  ctx.restore();

  // === RIGHT PANEL: PAGEDATTENTION NON-CONTIGUOUS PHYSICAL BLOCKS ===
  const rightX = padX + panelW + 90;
  ctx.save();
  ctx.globalAlpha = 0.18 + 0.82 * rightReveal;

  ctx.strokeStyle = 'rgba(56,217,245,0.35)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(rightX, topY - 18);
  ctx.lineTo(rightX + panelW, topY - 18);
  ctx.stroke();

  ctx.fillStyle = '#38D9F5';
  ctx.font = '600 15px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('PAGEDATTENTION // VIRTUAL-TO-PHYSICAL 16-TOKEN BLOCKS', rightX, topY - 34);

  // Physical VRAM Grid (8 cols x 5 rows = 40 physical blocks packed tightly non-contiguously)
  const pCols = 8;
  const pRows = 5;
  const bGap = 10;
  const bW = (panelW - (pCols - 1) * bGap) / pCols;
  const bH = 68;
  const palette = ['#38D9F5', '#F5A623', '#2DD4BF', '#A78BFA'];

  const totalPacked = Math.round(38 * rightReveal);
  for (let i = 0; i < pCols * pRows; i++) {
    const r = Math.floor(i / pCols);
    const c = i % pCols;
    const bx = rightX + c * (bW + bGap);
    const by = topY + 26 + r * (bH + bGap);

    if (i < totalPacked) {
      // Deterministic non-contiguous interleaving across 4 concurrent requests
      const owner = (i * 7 + 3) % 4;
      const col = palette[owner];
      ctx.fillStyle = col;
      ctx.globalAlpha = (0.2 + 0.72 * rightReveal) * (0.85 + 0.15 * Math.sin(tSec * 3.5 + i * 0.4));
      ctx.fillRect(bx, by, bW, bH);

      ctx.globalAlpha = 0.95 * rightReveal;
      ctx.fillStyle = '#07080A';
      ctx.font = '700 13px "JetBrains Mono", Menlo, monospace';
      ctx.fillText(`B${String(i).padStart(2, '0')}`, bx + 10, by + 26);
      ctx.font = '500 11px "JetBrains Mono", Menlo, monospace';
      ctx.fillText(`R-${String.fromCharCode(65 + owner)}`, bx + 10, by + 48);
    } else {
      ctx.globalAlpha = 0.25;
      ctx.strokeStyle = 'rgba(237,234,226,0.22)';
      ctx.strokeRect(bx + 0.5, by + 0.5, bW - 1, bH - 1);
    }
  }

  // Animated virtual pointer arcs connecting REQ-A's scattered blocks
  if (rightReveal > 0.35) {
    ctx.globalAlpha = 0.85 * rightReveal;
    ctx.strokeStyle = '#EDEAE2';
    ctx.lineWidth = 2;
    const chain = [1, 5, 9, 13, 21];
    ctx.beginPath();
    chain.forEach((idx, k) => {
      const r = Math.floor(idx / pCols);
      const c = idx % pCols;
      const cx = rightX + c * (bW + bGap) + bW / 2;
      const cy = topY + 26 + r * (bH + bGap) + bH / 2;
      if (k === 0) ctx.moveTo(cx, cy);
      else ctx.quadraticCurveTo(cx - 24, cy - 36, cx, cy);
    });
    ctx.stroke();
  }

  ctx.globalAlpha = 0.2 + 0.8 * rightReveal;
  ctx.fillStyle = '#2DD4BF';
  ctx.font = '700 44px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(`${Math.round(96 * rightReveal)}%`, rightX, topY + panelH - 18);
  ctx.fillStyle = '#EDEAE2';
  ctx.font = '500 14px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('ZERO EXTERNAL FRAGMENTATION (<4% WASTE)', rightX + 110, topY + panelH - 28);
  ctx.restore();
}

function drawPacketBottleneckSimulation(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  progress: number,
  tSec: number,
) {
  ctx.clearRect(0, 0, w, h);

  const leftX = 110;
  const rightX = w - 110;
  const midY = h * 0.55;
  const busStart = w * 0.34;
  const busEnd = w * 0.66;

  // Draw Left: HBM3E Storage Reservoir
  ctx.strokeStyle = 'rgba(56, 217, 245, 0.55)';
  ctx.lineWidth = 2;
  ctx.strokeRect(leftX, midY - 210, 340, 420);
  ctx.fillStyle = 'rgba(56, 217, 245, 0.06)';
  ctx.fillRect(leftX, midY - 210, 340, 420);

  ctx.fillStyle = '#38D9F5';
  ctx.font = '700 16px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('HBM3E WEIGHTS (140 GB)', leftX + 24, midY - 174);
  ctx.fillStyle = '#8A909E';
  ctx.font = '500 13px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('3.35 TB/s PHYSICAL CEILING', leftX + 24, midY - 150);

  // Draw Right: Tensor Core ALU Array (989 TFLOPS, Starved!)
  ctx.strokeStyle = 'rgba(245, 166, 35, 0.55)';
  ctx.lineWidth = 2;
  ctx.strokeRect(rightX - 360, midY - 210, 360, 420);
  ctx.fillStyle = 'rgba(245, 166, 35, 0.05)';
  ctx.fillRect(rightX - 360, midY - 210, 360, 420);

  ctx.fillStyle = '#F5A623';
  ctx.font = '700 16px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('FP16 TENSOR CORES (989 TFLOPS)', rightX - 336, midY - 174);
  ctx.fillStyle = '#F04438';
  ctx.font = '600 13px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('UTILIZATION: 7.8% — MEMORY STARVED', rightX - 336, midY - 150);

  // Draw Narrow Bottleneck Choke Pipe
  ctx.fillStyle = 'rgba(240, 68, 56, 0.12)';
  ctx.fillRect(busStart, midY - 38, busEnd - busStart, 76);
  ctx.strokeStyle = '#F04438';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(busStart, midY - 38);
  ctx.lineTo(busEnd, midY - 38);
  ctx.moveTo(busStart, midY + 38);
  ctx.lineTo(busEnd, midY + 38);
  ctx.stroke();

  ctx.fillStyle = '#F04438';
  ctx.font = '700 14px "JetBrains Mono", Menlo, monospace';
  ctx.fillText('THE MEMORY WALL CHOKEPOINT', busStart + 150, midY - 56);

  // 80 deterministic weight-tensor packets squeezing through the narrow bus
  const count = 84;
  for (let i = 0; i < count; i++) {
    const speed = 0.22 + (i % 5) * 0.03;
    const u = (tSec * speed + i / count) % 1.0;
    const x = leftX + 260 + u * (rightX - 320 - (leftX + 260));
    const laneSpread = ((i % 11) - 5) * 30;
    // Funnel smoothly into the narrow 76px pipe in the middle
    const inChoke = Math.exp(-Math.pow((x - w * 0.5) / 260, 2));
    const y = midY + laneSpread * (1 - 0.84 * inChoke);

    ctx.fillStyle = inChoke > 0.55 ? '#F04438' : '#38D9F5';
    ctx.globalAlpha = 0.88;
    ctx.fillRect(x - 6, y - 3, 12, 6);
  }
  ctx.globalAlpha = 1.0;

  // Live Oscilloscope Bandwidth Saturation Waveform at bottom
  const oscY = h - 138;
  ctx.strokeStyle = 'rgba(237, 234, 226, 0.18)';
  ctx.beginPath();
  ctx.moveTo(leftX, oscY);
  ctx.lineTo(rightX, oscY);
  ctx.stroke();

  ctx.strokeStyle = '#38D9F5';
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (let x = leftX; x <= rightX; x += 8) {
    const rel = (x - leftX) / (rightX - leftX);
    const wave =
      Math.sin(rel * 28 - tSec * 9) * 14 +
      Math.sin(rel * 73 + tSec * 14) * 5 +
      (progress > 0.2 ? -18 : 0);
    const y = oscY + wave;
    if (x === leftX) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.stroke();
}

export const CanvasSimulationStage: React.FC<{
  brand: BrandTokens;
  payload: Record<string, unknown>;
  durationInFrames: number;
}> = ({ brand, payload, durationInFrames }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const mode = String(payload.mode ?? 'kv-memory-fragmentation');
  const eyebrow = String(payload.eyebrow ?? 'LIVE SYSTEMS SIMULATION');
  const title = String(payload.title ?? 'HOW PAGEDATTENTION ELIMINATES 73% VRAM WASTE');
  const progress = frame / Math.max(1, durationInFrames - 1);
  const tSec = frame / fps;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    if (mode === 'packet-bottleneck') {
      drawPacketBottleneckSimulation(ctx, width, height, progress, tSec);
    } else {
      drawKvMemorySimulation(ctx, width, height, progress, tSec);
    }
  }, [frame, mode, progress, tSec, width, height]);

  const headerOp = interpolate(frame, [2, 14], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  return (
    <AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          top: 90,
          left: 96,
          right: 96,
          opacity: headerOp,
        }}
      >
        <div
          style={{
            fontFamily: brand.fontMono,
            fontSize: 14,
            letterSpacing: '0.2em',
            color: brand.accentPrimary,
            textTransform: 'uppercase',
            marginBottom: 8,
          }}
        >
          {eyebrow}
        </div>
        <div
          style={{
            fontFamily: brand.fontDisplay,
            fontSize: 44,
            fontWeight: 700,
            letterSpacing: '-0.03em',
            color: brand.inkPrimary,
          }}
        >
          {title}
        </div>
      </div>

      <canvas
        ref={canvasRef}
        width={width}
        height={height}
        style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}
      />
    </AbsoluteFill>
  );
};
