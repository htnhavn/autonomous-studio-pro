/**
 * @file SystemsSimulationStage.tsx
 * @description Framework v17 — Data-Driven Frame-Accurate HTML5 Canvas2D Systems Simulation Stage.
 *
 * Generalized into 3 pure-data simulation modes (100% deterministic from `useCurrentFrame()`):
 *   1. `queue_bottleneck`: Producer reservoir -> narrow choke pipe -> starved/saturated consumer + live oscilloscope.
 *   2. `memory_allocation`: Legacy contiguous fragmentation (left) vs packed non-contiguous block allocator (right).
 *   3. `unit_economics_flow`: Particle-stream Sankey flow from Gross Revenue into Infra/COGS/CAC/Net Margin buckets.
 */

import React, { useEffect, useRef } from 'react';
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import { TransitionOverlay } from './TransitionOverlay';
import type {
  ArtDirectionTokens,
  SimulationRequestSpec,
  StampOverlaySpec,
  UnitEconomicsBucketSpec,
} from './types';

export type SystemsSimulationMode =
  | 'queue_bottleneck'
  | 'memory_allocation'
  | 'unit_economics_flow';

export interface SystemsSimulationStageProps {
  art: ArtDirectionTokens;
  mode: SystemsSimulationMode;
  eyebrow?: string;
  title: string;
  sourceLabel?: string;
  /** Mode-specific pure-data config */
  config?: Record<string, unknown>;
  backdropImageUrl?: string;
  transitionFx?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

const DEFAULT_REQUESTS: SimulationRequestSpec[] = [
  { name: 'TENANT-A (max 2048)', used: 0.25, reserved: 0.75, color: '#38D9F5' },
  { name: 'TENANT-B (max 2048)', used: 0.42, reserved: 0.58, color: '#F5A623' },
  { name: 'TENANT-C (max 2048)', used: 0.18, reserved: 0.82, color: '#2DD4BF' },
  {
    name: 'TENANT-D (QUEUED / OOM)',
    used: 0,
    reserved: 0,
    blocked: true,
    blockedText: 'ALLOCATION REJECTED — NO CONTIGUOUS SPAN AVAILABLE',
    color: '#F04438',
  },
];

const DEFAULT_BUCKETS: UnitEconomicsBucketSpec[] = [
  { label: 'GPU / INFERENCE COGS', sharePct: 48, valueText: '$48.0M', sublabel: 'H100 + API tokens', tone: 'alert' },
  { label: 'CLOUD & DATA PIPELINE', sharePct: 16, valueText: '$16.0M', sublabel: 'Egress + vector DB', tone: 'amber' },
  { label: 'GO-TO-MARKET & OPS', sharePct: 22, valueText: '$22.0M', sublabel: 'Enterprise sales + support', tone: 'cyan' },
  { label: 'NET OPERATING MARGIN', sharePct: 14, valueText: '$14.0M', sublabel: '14% contribution', tone: 'success' },
];

function drawMemoryAllocationSimulation(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  progress: number,
  tSec: number,
  art: ArtDirectionTokens,
  cfg: Record<string, unknown>,
) {
  ctx.clearRect(0, 0, w, h);

  const padX = 104;
  const topY = 272;
  const panelW = (w - padX * 2 - 84) / 2;
  const panelH = 590;

  const leftTitle = String(cfg.leftTitle ?? 'CONTIGUOUS PRE-ALLOCATION // FRAGMENTED');
  const rightTitle = String(cfg.rightTitle ?? 'PAGED BLOCK ALLOCATOR // NON-CONTIGUOUS');
  const leftMetricPct = Number(cfg.leftMetricPct ?? 27);
  const leftMetricLabel = String(cfg.leftMetricLabel ?? 'EFFECTIVE UTILIZATION (73% WASTED)');
  const rightMetricPct = Number(cfg.rightMetricPct ?? 96);
  const rightMetricLabel = String(cfg.rightMetricLabel ?? 'PACKED BLOCK UTILIZATION (<4% WASTE)');
  const blockPrefix = String(cfg.blockLabelPrefix ?? 'B');
  const requests = (Array.isArray(cfg.requests) && cfg.requests.length > 0
    ? (cfg.requests as SimulationRequestSpec[])
    : DEFAULT_REQUESTS);

  const leftFill = Math.min(1, Math.max(0.28, progress / 0.44));
  const rightReveal = Math.max(0, Math.min(1, (progress - 0.32) / 0.4));

  // === LEFT PANEL ===
  ctx.save();
  ctx.strokeStyle = 'rgba(244,245,247,0.18)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(padX, topY - 16);
  ctx.lineTo(padX + panelW, topY - 16);
  ctx.stroke();

  ctx.fillStyle = art.accentAlert;
  ctx.font = '700 15px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(leftTitle, padX, topY - 32);

  const rowH = 90;
  const rowGap = 24;
  const cols = 16;
  const cellGap = 6;
  const cellW = (panelW - (cols - 1) * cellGap) / cols;

  requests.slice(0, 4).forEach((req, rIdx) => {
    const y = topY + 28 + rIdx * (rowH + rowGap);
    ctx.fillStyle = art.inkMuted;
    ctx.font = '600 14px "JetBrains Mono", Menlo, monospace';
    ctx.fillText(req.name, padX, y - 10);

    if (req.blocked) {
      const pulse = 0.48 + 0.35 * Math.sin(tSec * 6);
      ctx.strokeStyle = `rgba(240, 68, 56, ${pulse.toFixed(2)})`;
      ctx.setLineDash([7, 6]);
      ctx.lineWidth = 2;
      ctx.strokeRect(padX, y, panelW, 54);
      ctx.setLineDash([]);
      ctx.fillStyle = `rgba(240, 68, 56, ${(0.72 + 0.22 * Math.sin(tSec * 6)).toFixed(2)})`;
      ctx.font = '700 15px "JetBrains Mono", Menlo, monospace';
      ctx.fillText(req.blockedText ?? 'ALLOCATION BLOCKED — NO CONTIGUOUS SPAN', padX + 18, y + 33);
      return;
    }

    const usedCells = Math.round(cols * Math.max(0, Math.min(1, req.used)) * leftFill);
    const reservedCells = Math.round(
      cols * Math.max(0, Math.min(1, req.used + req.reserved)) * Math.min(1, leftFill * 1.28),
    );
    const activeCol = req.color ?? '#38D9F5';

    for (let c = 0; c < cols; c++) {
      const cx = padX + c * (cellW + cellGap);
      if (c < usedCells) {
        ctx.fillStyle = activeCol;
        ctx.fillRect(cx, y, cellW, 54);
      } else if (c < reservedCells) {
        ctx.fillStyle = 'rgba(240, 68, 56, 0.14)';
        ctx.fillRect(cx, y, cellW, 54);
        ctx.strokeStyle = 'rgba(240, 68, 56, 0.48)';
        ctx.lineWidth = 1;
        ctx.strokeRect(cx + 0.5, y + 0.5, cellW - 1, 53);
        ctx.beginPath();
        ctx.moveTo(cx + 4, y + 50);
        ctx.lineTo(cx + cellW - 4, y + 4);
        ctx.stroke();
      } else {
        ctx.fillStyle = 'rgba(244, 245, 247, 0.05)';
        ctx.fillRect(cx, y, cellW, 54);
      }
    }
  });

  ctx.fillStyle = art.accentAlert;
  ctx.font = '800 46px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(`${Math.round(leftMetricPct * leftFill)}%`, padX, topY + panelH - 18);
  ctx.fillStyle = art.inkMuted;
  ctx.font = '600 15px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(leftMetricLabel, padX + 118, topY + panelH - 28);
  ctx.restore();

  // === RIGHT PANEL ===
  const rightX = padX + panelW + 84;
  ctx.save();
  ctx.globalAlpha = 0.22 + 0.78 * rightReveal;

  ctx.strokeStyle = 'rgba(56,217,245,0.4)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(rightX, topY - 16);
  ctx.lineTo(rightX + panelW, topY - 16);
  ctx.stroke();

  ctx.fillStyle = '#38D9F5';
  ctx.font = '700 15px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(rightTitle, rightX, topY - 32);

  const pCols = 8;
  const pRows = 5;
  const bGap = 10;
  const bW = (panelW - (pCols - 1) * bGap) / pCols;
  const bH = 66;
  const palette = ['#38D9F5', art.accentPrimary, '#2DD4BF', '#A78BFA'];
  const totalPacked = Math.round((pCols * pRows * rightMetricPct) / 100 * rightReveal);

  for (let i = 0; i < pCols * pRows; i++) {
    const r = Math.floor(i / pCols);
    const c = i % pCols;
    const bx = rightX + c * (bW + bGap);
    const by = topY + 26 + r * (bH + bGap);

    if (i < totalPacked) {
      const owner = (i * 7 + 3) % 4;
      ctx.fillStyle = palette[owner];
      ctx.globalAlpha = (0.24 + 0.72 * rightReveal) * (0.86 + 0.14 * Math.sin(tSec * 3.5 + i * 0.4));
      ctx.fillRect(bx, by, bW, bH);

      ctx.globalAlpha = 0.96 * rightReveal;
      ctx.fillStyle = '#07090E';
      ctx.font = '800 14px "JetBrains Mono", Menlo, monospace';
      ctx.fillText(`${blockPrefix}${String(i).padStart(2, '0')}`, bx + 10, by + 26);
      ctx.font = '600 12px "JetBrains Mono", Menlo, monospace';
      ctx.fillText(`T-${String.fromCharCode(65 + owner)}`, bx + 10, by + 48);
    } else {
      ctx.globalAlpha = 0.25;
      ctx.strokeStyle = 'rgba(244,245,247,0.22)';
      ctx.strokeRect(bx + 0.5, by + 0.5, bW - 1, bH - 1);
    }
  }

  if (rightReveal > 0.35) {
    ctx.globalAlpha = 0.88 * rightReveal;
    ctx.strokeStyle = art.inkPrimary;
    ctx.lineWidth = 2.2;
    const chain = [1, 5, 9, 13, 21, 29];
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

  ctx.globalAlpha = 0.24 + 0.76 * rightReveal;
  ctx.fillStyle = '#2DD4BF';
  ctx.font = '800 46px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(`${Math.round(rightMetricPct * rightReveal)}%`, rightX, topY + panelH - 18);
  ctx.fillStyle = art.inkPrimary;
  ctx.font = '600 15px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(rightMetricLabel, rightX + 118, topY + panelH - 28);
  ctx.restore();
}

function drawQueueBottleneckSimulation(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  progress: number,
  tSec: number,
  art: ArtDirectionTokens,
  cfg: Record<string, unknown>,
) {
  ctx.clearRect(0, 0, w, h);

  const leftTitle = String(cfg.leftTitle ?? 'UPSTREAM PRODUCER / RESERVOIR');
  const leftSubtitle = String(cfg.leftSubtitle ?? '140 GB // 3.35 TB/s BANDWIDTH');
  const rightTitle = String(cfg.rightTitle ?? 'DOWNSTREAM COMPUTE WORKERS');
  const rightSubtitle = String(cfg.rightSubtitle ?? 'UTILIZATION: 11.4% — QUEUE STARVED');
  const chokeLabel = String(cfg.chokeLabel ?? 'BOTTLENECK CHOKEPOINT');
  const oscLabel = String(cfg.oscLabel ?? 'LINK SATURATION TELEMETRY // 98.6% PEAK');
  const congested = cfg.congested !== false;
  const packetCount = Math.max(24, Math.min(140, Number(cfg.packetCount ?? 84)));
  const leftColor = String(cfg.leftColor ?? '#38D9F5');
  const rightColor = String(cfg.rightColor ?? art.accentPrimary);

  const leftX = 104;
  const rightX = w - 104;
  const midY = h * 0.52;
  const boxW = 390;
  const boxH = 380;
  const busStart = w * 0.345;
  const busEnd = w * 0.655;

  // Left Producer Box
  ctx.strokeStyle = leftColor;
  ctx.lineWidth = 2;
  ctx.strokeRect(leftX, midY - boxH / 2, boxW, boxH);
  ctx.fillStyle = 'rgba(56, 217, 245, 0.07)';
  ctx.fillRect(leftX, midY - boxH / 2, boxW, boxH);
  ctx.fillStyle = leftColor;
  ctx.fillRect(leftX, midY - boxH / 2, boxW, 5);

  ctx.fillStyle = leftColor;
  ctx.font = '800 17px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(leftTitle, leftX + 24, midY - boxH / 2 + 42);
  ctx.fillStyle = art.inkMuted;
  ctx.font = '600 14px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(leftSubtitle, leftX + 24, midY - boxH / 2 + 68);

  // Right Consumer Box
  ctx.strokeStyle = rightColor;
  ctx.lineWidth = 2;
  ctx.strokeRect(rightX - boxW, midY - boxH / 2, boxW, boxH);
  ctx.fillStyle = 'rgba(245, 166, 35, 0.06)';
  ctx.fillRect(rightX - boxW, midY - boxH / 2, boxW, boxH);
  ctx.fillStyle = rightColor;
  ctx.fillRect(rightX - boxW, midY - boxH / 2, boxW, 5);

  ctx.fillStyle = rightColor;
  ctx.font = '800 17px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(rightTitle, rightX - boxW + 24, midY - boxH / 2 + 42);
  ctx.fillStyle = congested ? art.accentAlert : '#2DD4BF';
  ctx.font = '700 14px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(rightSubtitle, rightX - boxW + 24, midY - boxH / 2 + 68);

  // Bottleneck Choke Pipe
  const pipeHalf = congested ? 38 : 74;
  const pipeCol = congested ? art.accentAlert : '#2DD4BF';
  ctx.fillStyle = congested ? 'rgba(240, 68, 56, 0.13)' : 'rgba(45, 212, 191, 0.11)';
  ctx.fillRect(busStart, midY - pipeHalf, busEnd - busStart, pipeHalf * 2);
  ctx.strokeStyle = pipeCol;
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(busStart, midY - pipeHalf);
  ctx.lineTo(busEnd, midY - pipeHalf);
  ctx.moveTo(busStart, midY + pipeHalf);
  ctx.lineTo(busEnd, midY + pipeHalf);
  ctx.stroke();

  ctx.fillStyle = pipeCol;
  ctx.font = '800 15px "JetBrains Mono", Menlo, monospace';
  ctx.textAlign = 'center';
  ctx.fillText(chokeLabel, w * 0.5, midY - pipeHalf - 18);
  ctx.textAlign = 'left';

  // Deterministic flowing packets funnelling through choke pipe
  for (let i = 0; i < packetCount; i++) {
    const speed = (congested ? 0.21 : 0.34) + (i % 5) * 0.03;
    const u = (tSec * speed + i / packetCount) % 1.0;
    const startX = leftX + boxW - 90;
    const endX = rightX - boxW + 90;
    const x = startX + u * (endX - startX);
    const laneSpread = ((i % 11) - 5) * 26;
    const inChoke = Math.exp(-Math.pow((x - w * 0.5) / 245, 2));
    const squeeze = congested ? 0.85 : 0.52;
    const y = midY + 22 + laneSpread * (1 - squeeze * inChoke);

    ctx.fillStyle = inChoke > 0.52 ? pipeCol : leftColor;
    ctx.globalAlpha = 0.9;
    ctx.fillRect(x - 7, y - 3.5, 14, 7);
  }
  ctx.globalAlpha = 1.0;

  // Live Oscilloscope Saturation Waveform
  const oscY = h - 164;
  ctx.fillStyle = art.inkMuted;
  ctx.font = '600 13px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(oscLabel, leftX, oscY - 34);

  ctx.strokeStyle = 'rgba(244, 245, 247, 0.16)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(leftX, oscY);
  ctx.lineTo(rightX, oscY);
  ctx.stroke();

  ctx.strokeStyle = congested ? art.accentAlert : '#38D9F5';
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  for (let x = leftX; x <= rightX; x += 8) {
    const rel = (x - leftX) / (rightX - leftX);
    const amp = congested ? 16 : 9;
    const wave =
      Math.sin(rel * 28 - tSec * 9.5) * amp +
      Math.sin(rel * 73 + tSec * 14) * 5 +
      (progress > 0.25 && congested ? -12 : 0);
    const y = oscY + wave;
    if (x === leftX) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.stroke();
}

function drawUnitEconomicsFlowSimulation(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  progress: number,
  tSec: number,
  art: ArtDirectionTokens,
  cfg: Record<string, unknown>,
) {
  ctx.clearRect(0, 0, w, h);

  const inflowLabel = String(cfg.inflowLabel ?? 'GROSS ARR INFLOW');
  const inflowValue = String(cfg.inflowValue ?? '$100.0M');
  const inflowSublabel = String(cfg.inflowSublabel ?? '100% ENTERPRISE BILLINGS');
  const buckets = (Array.isArray(cfg.buckets) && cfg.buckets.length > 0
    ? (cfg.buckets as UnitEconomicsBucketSpec[])
    : DEFAULT_BUCKETS);

  const toneHex = (tone?: string) =>
    tone === 'alert'
      ? art.accentAlert
      : tone === 'success'
        ? '#2DD4BF'
        : tone === 'cyan'
          ? '#38D9F5'
          : tone === 'muted'
            ? '#64748B'
            : art.accentPrimary;

  const leftX = 104;
  const sourceW = 340;
  const sourceTop = 276;
  const sourceH = 540;
  const rightX = w - 104 - 470;
  const bucketW = 470;
  const totalShare = Math.max(1, buckets.reduce((acc, b) => acc + Math.max(1, b.sharePct), 0));

  // Source Pillar (Gross Revenue)
  ctx.fillStyle = 'rgba(56, 217, 245, 0.08)';
  ctx.fillRect(leftX, sourceTop, sourceW, sourceH);
  ctx.strokeStyle = '#38D9F5';
  ctx.lineWidth = 2;
  ctx.strokeRect(leftX, sourceTop, sourceW, sourceH);
  ctx.fillStyle = '#38D9F5';
  ctx.fillRect(leftX, sourceTop, sourceW, 6);

  ctx.fillStyle = '#38D9F5';
  ctx.font = '700 15px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(inflowLabel, leftX + 26, sourceTop + 48);
  ctx.fillStyle = art.inkPrimary;
  ctx.font = '800 54px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(inflowValue, leftX + 26, sourceTop + 114);
  ctx.fillStyle = art.inkMuted;
  ctx.font = '600 15px "JetBrains Mono", Menlo, monospace';
  ctx.fillText(inflowSublabel, leftX + 26, sourceTop + 150);

  // Compute bucket positions + curved Sankey bands + animated revenue particles
  const gapY = 22;
  const usableH = sourceH - gapY * Math.max(0, buckets.length - 1);
  let curRightY = sourceTop;
  let curSrcY = sourceTop;

  buckets.forEach((b, idx) => {
    const frac = Math.max(0.08, b.sharePct / totalShare);
    const bH = Math.max(82, usableH * frac);
    const srcBandH = sourceH * (b.sharePct / totalShare);
    const col = toneHex(b.tone);

    const reveal = Math.max(0, Math.min(1, (progress * 1.45 - idx * 0.12) / 0.36));
    const sx = leftX + sourceW;
    const sy1 = curSrcY + srcBandH * 0.5;
    const ex = rightX;
    const ey1 = curRightY + bH * 0.5;
    const cpX = (sx + ex) * 0.5;

    // Translucent Sankey Ribbon
    ctx.save();
    ctx.globalAlpha = 0.24 * Math.max(0.25, reveal);
    ctx.strokeStyle = col;
    ctx.lineWidth = Math.max(12, Math.min(82, srcBandH * 0.72));
    ctx.beginPath();
    ctx.moveTo(sx, sy1);
    ctx.bezierCurveTo(cpX, sy1, cpX, ey1, ex, ey1);
    ctx.stroke();
    ctx.restore();

    // Animated deterministic currency particles flowing along the cubic Bezier
    const pCount = Math.max(6, Math.round((b.sharePct / 100) * 32));
    for (let k = 0; k < pCount; k++) {
      const u = (tSec * (0.28 + (k % 3) * 0.04) + k / pCount + idx * 0.17) % 1.0;
      const omt = 1 - u;
      const px =
        omt * omt * omt * sx +
        3 * omt * omt * u * cpX +
        3 * omt * u * u * cpX +
        u * u * u * ex;
      const py =
        omt * omt * omt * sy1 +
        3 * omt * omt * u * sy1 +
        3 * omt * u * u * ey1 +
        u * u * u * ey1 +
        (((k % 5) - 2) * Math.min(10, srcBandH * 0.12));

      ctx.fillStyle = col;
      ctx.globalAlpha = 0.85 * Math.max(0.3, reveal);
      ctx.beginPath();
      ctx.arc(px, py, 4.2, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1.0;

    // Destination Bucket Card
    ctx.save();
    ctx.globalAlpha = Math.max(0.25, reveal);
    ctx.fillStyle = '#101522';
    ctx.fillRect(rightX, curRightY, bucketW, bH);
    ctx.strokeStyle = col;
    ctx.lineWidth = 2;
    ctx.strokeRect(rightX, curRightY, bucketW, bH);
    ctx.fillStyle = col;
    ctx.fillRect(rightX, curRightY, 7, bH);

    const textY = curRightY + Math.max(0, (bH - 82) / 2);
    ctx.fillStyle = col;
    ctx.font = '800 15px "JetBrains Mono", Menlo, monospace';
    ctx.fillText(`${b.label} (${b.sharePct}%)`, rightX + 22, textY + 30);

    ctx.fillStyle = art.inkPrimary;
    ctx.font = '800 32px "JetBrains Mono", Menlo, monospace';
    ctx.fillText(b.valueText, rightX + 22, textY + 68);

    if (b.sublabel) {
      ctx.fillStyle = art.inkMuted;
      ctx.font = '500 14px "JetBrains Mono", Menlo, monospace';
      ctx.fillText(b.sublabel, rightX + 220, textY + 64);
    }
    ctx.restore();

    curSrcY += srcBandH;
    curRightY += bH + gapY;
  });
}

export const SystemsSimulationStage: React.FC<SystemsSimulationStageProps> = ({
  art,
  mode,
  eyebrow = 'DETERMINISTIC SYSTEMS SIMULATION',
  title,
  sourceLabel,
  config = {},
  backdropImageUrl,
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const progress = frame / Math.max(1, durationInFrames - 1);
  const tSec = frame / fps;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    if (mode === 'queue_bottleneck') {
      drawQueueBottleneckSimulation(ctx, width, height, progress, tSec, art, config);
    } else if (mode === 'unit_economics_flow') {
      drawUnitEconomicsFlowSimulation(ctx, width, height, progress, tSec, art, config);
    } else {
      drawMemoryAllocationSimulation(ctx, width, height, progress, tSec, art, config);
    }
  }, [art, config, frame, height, mode, progress, tSec, width]);

  const headerOp = interpolate(frame, [0, 8], [0.86, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <CinemaSurfaceBackdrop
        variant={backdropImageUrl ? 'photo-blur' : 'cinema-grain'}
        baseColor={art.darkSurface}
        backdropImageUrl={backdropImageUrl}
      />

      {/* Header */}
      <div
        style={{
          position: 'absolute',
          top: 72,
          left: 104,
          right: 104,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          opacity: headerOp,
          zIndex: 2,
        }}
      >
        <div style={{ maxWidth: 1220 }}>
          <div
            style={{
              fontFamily: art.fontMono,
              fontSize: 15,
              fontWeight: 700,
              letterSpacing: '0.2em',
              color: art.accentPrimary,
              textTransform: 'uppercase',
              marginBottom: 8,
            }}
          >
            {eyebrow}
          </div>
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: 48,
              fontWeight: 800,
              letterSpacing: '-0.03em',
              color: art.inkPrimary,
              lineHeight: 1.06,
            }}
          >
            {title}
          </div>
        </div>

        {sourceLabel && (
          <div
            style={{
              fontFamily: art.fontMono,
              fontSize: 14,
              letterSpacing: '0.1em',
              color: art.inkMuted,
              textTransform: 'uppercase',
              borderTop: '2px solid rgba(255,255,255,0.18)',
              paddingTop: 8,
              maxWidth: 420,
              textAlign: 'right',
            }}
          >
            {sourceLabel}
          </div>
        )}
      </div>

      <canvas
        ref={canvasRef}
        width={width}
        height={height}
        style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', zIndex: 1 }}
      />

      <DualFpsCrumpleOverlay mode="film" opacity={0.09} stepFps={12} />
      {transitionFx && <TransitionOverlay kind={transitionFx} />}
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
