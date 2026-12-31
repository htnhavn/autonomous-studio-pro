/**
 * @file metaphor_stage.mjs
 * @description StudioAnimCore v33.0 — True Kurzgesagt Visual Metaphor & Infographic Storytelling Engine.
 *
 * Instead of lining 4 puppets in a row waving randomly, each shot can anchor a bespoke animated
 * flat-vector visual metaphor synced directly to the narration:
 *   1. `bank_vault_drain`     — Giant golden bank vault opening + golden money stream draining a live reserve gauge
 *   2. `bond_iceberg_freeze`  — Underwater cutaway of deposits trapped inside a cracking blue bond iceberg
 *   3. `domino_collapse`      — Perspective chain reaction of monolithic bank towers toppling with shockwaves
 *   4. `scale_balance_tip`    — Precision Kurzgesagt fulcrum tilting violently as red loss outweighs cash reserves
 *   5. `server_overload`      — Glowing neural/banking core pulsing from cyan to critical crimson meltdown
 *   6. `black_hole_pull`      — Accretion disk with gravitational lensing arcs pulling glowing matter inward
 *   7. `rocket_trajectory`    — Stylized trajectory arc with glowing telemetry rings & milestone readouts
 *   8. `crowd_wave_silhouette`— Layered atmospheric Kurzgesagt silhouettes surging toward a glowing exit portal
 */

export const METAPHOR_PRESETS = [
  'bank_vault_drain',
  'bond_iceberg_freeze',
  'domino_collapse',
  'scale_balance_tip',
  'server_overload',
  'black_hole_pull',
  'rocket_trajectory',
  'crowd_wave_silhouette',
];

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const easeOutCubic = (t) => 1 - (1 - clamp(t, 0, 1)) ** 3;
const easeInOutCubic = (t) => {
  const x = clamp(t, 0, 1);
  return x < 0.5 ? 4 * x ** 3 : 1 - ((-2 * x + 2) ** 3) / 2;
};

export function drawVisualMetaphor(ctx, spec, w, h, sec, durSec, getGlowSprite) {
  if (!spec) return;
  const kind = typeof spec === 'string' ? spec : String(spec.kind || spec.preset || '');
  if (!kind) return;
  const cfg = typeof spec === 'object' ? spec : {};
  const s = w / 1920;
  const cx = (Number(cfg.xPct ?? 58) / 100) * w;
  const cy = (Number(cfg.yPct ?? 46) / 100) * h;
  const progress = clamp(sec / Math.max(0.5, durSec), 0, 1);

  ctx.save();

  if (kind === 'bank_vault_drain') {
    const drain = easeInOutCubic(progress);
    const vx = cx - 180 * s;
    const vy = cy;
    // Soft rim glow
    const glow = getGlowSprite('#FFB830', Math.round(240 * s));
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.32;
    ctx.drawImage(glow, vx - glow.width * 0.5, vy - glow.height * 0.5);
    ctx.restore();

    // Circular vault body
    ctx.fillStyle = '#1E293B';
    ctx.strokeStyle = '#F59E0B';
    ctx.lineWidth = 14 * s;
    ctx.beginPath();
    ctx.arc(vx, vy, 155 * s, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Vault interior draining level
    ctx.save();
    ctx.beginPath();
    ctx.arc(vx, vy, 138 * s, 0, Math.PI * 2);
    ctx.clip();
    const liquidTop = vy - 125 * s + drain * 225 * s;
    const liqGrad = ctx.createLinearGradient(vx, liquidTop, vx, vy + 140 * s);
    liqGrad.addColorStop(0, '#FDE047');
    liqGrad.addColorStop(1, '#D97706');
    ctx.fillStyle = liqGrad;
    ctx.fillRect(vx - 145 * s, liquidTop, 290 * s, 290 * s);
    // Wavy meniscus
    ctx.fillStyle = '#FEF08A';
    ctx.beginPath();
    ctx.ellipse(vx, liquidTop, 138 * s, 14 * s, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // Vault wheel rim
    ctx.save();
    ctx.translate(vx, vy);
    ctx.rotate(-sec * 1.4);
    ctx.strokeStyle = 'rgba(248,250,252,0.55)';
    ctx.lineWidth = 8 * s;
    for (let k = 0; k < 4; k++) {
      const a = (k * Math.PI) / 2;
      ctx.beginPath();
      ctx.moveTo(Math.cos(a) * 32 * s, Math.sin(a) * 32 * s);
      ctx.lineTo(Math.cos(a) * 95 * s, Math.sin(a) * 95 * s);
      ctx.stroke();
    }
    ctx.restore();

    // Flowing stream of glowing coins/bills draining rightwards
    for (let i = 0; i < 18; i++) {
      const t = (sec * 1.35 + i * 0.17) % 1;
      const bx = vx + 130 * s + t * 380 * s;
      const by = vy + Math.sin(t * Math.PI * 1.8 + i) * 48 * s + t * 65 * s;
      ctx.fillStyle = i % 2 === 0 ? '#FDE047' : '#34D399';
      ctx.strokeStyle = '#0F172A';
      ctx.lineWidth = 2.5 * s;
      ctx.save();
      ctx.translate(bx, by);
      ctx.rotate(t * 2.4 + i);
      ctx.beginPath();
      ctx.roundRect(-16 * s, -9 * s, 32 * s, 18 * s, 4 * s);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }

    // Sleek vertical liquidity reserve tank on right
    const gx = cx + 260 * s;
    const gy = cy - 145 * s;
    const gw = 110 * s;
    const gh = 290 * s;
    ctx.fillStyle = 'rgba(15, 23, 42, 0.86)';
    ctx.strokeStyle = '#38D9F5';
    ctx.lineWidth = 4 * s;
    ctx.beginPath();
    ctx.roundRect(gx, gy, gw, gh, 16 * s);
    ctx.fill();
    ctx.stroke();

    const remPct = Math.max(0.04, 0.92 - drain * 0.88);
    const fillH = (gh - 20 * s) * remPct;
    ctx.fillStyle = remPct < 0.25 ? '#F43F5E' : '#10B981';
    ctx.beginPath();
    ctx.roundRect(gx + 10 * s, gy + gh - 10 * s - fillH, gw - 20 * s, fillH, 10 * s);
    ctx.fill();

    // Clean hero readout label
    const lbl = String(cfg.label || 'CASH RESERVE');
    const metric = String(cfg.metric || `${Math.round(remPct * 100)}%`);
    ctx.fillStyle = '#F8FAFC';
    ctx.font = `900 ${Math.round(38 * s)}px Inter, Helvetica, Arial, sans-serif`;
    ctx.textAlign = 'center';
    ctx.fillText(metric, gx + gw * 0.5, gy - 22 * s);
    ctx.fillStyle = '#94A3B8';
    ctx.font = `800 ${Math.round(17 * s)}px Menlo, monospace`;
    ctx.fillText(lbl.toUpperCase(), gx + gw * 0.5, gy + gh + 32 * s);
  } else if (kind === 'bond_iceberg_freeze') {
    // Deep ocean waterline + giant crystalline underwater bond iceberg trapping glowing money blocks
    const waterY = cy - 85 * s;
    ctx.fillStyle = 'rgba(56, 217, 245, 0.14)';
    ctx.fillRect(cx - 460 * s, waterY, 920 * s, 320 * s);
    ctx.strokeStyle = '#38D9F5';
    ctx.lineWidth = 4 * s;
    ctx.beginPath();
    for (let x = -460; x <= 460; x += 40) {
      const wx = cx + x * s;
      const wy = waterY + Math.sin(x * 0.02 + sec * 3.2) * 8 * s;
      if (x === -460) ctx.moveTo(wx, wy);
      else ctx.lineTo(wx, wy);
    }
    ctx.stroke();

    // Iceberg silhouette (small tip above, massive locked mass below)
    ctx.save();
    ctx.translate(cx, waterY);
    const bob = Math.sin(sec * 1.4) * 6 * s;
    ctx.translate(0, bob);
    // Above water crystal tip
    ctx.fillStyle = '#E0F2FE';
    ctx.beginPath();
    ctx.moveTo(-95 * s, 0);
    ctx.lineTo(-28 * s, -108 * s);
    ctx.lineTo(42 * s, -78 * s);
    ctx.lineTo(105 * s, 0);
    ctx.closePath();
    ctx.fill();
    // Submerged massive iceberg body
    const iceGrad = ctx.createLinearGradient(0, 0, 0, 260 * s);
    iceGrad.addColorStop(0, 'rgba(56, 189, 248, 0.78)');
    iceGrad.addColorStop(1, 'rgba(12, 74, 110, 0.92)');
    ctx.fillStyle = iceGrad;
    ctx.beginPath();
    ctx.moveTo(-110 * s, 0);
    ctx.lineTo(-210 * s, 128 * s);
    ctx.lineTo(-80 * s, 255 * s);
    ctx.lineTo(118 * s, 232 * s);
    ctx.lineTo(220 * s, 108 * s);
    ctx.lineTo(112 * s, 0);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = '#BAE6FD';
    ctx.lineWidth = 4 * s;
    ctx.stroke();

    // Trapped golden deposit bricks inside the ice
    for (const [bx, by, rot] of [[-95, 78, -0.18], [0, 118, 0.1], [86, 86, 0.22], [-36, 178, -0.08], [56, 168, 0.15]]) {
      ctx.save();
      ctx.translate(bx * s, by * s);
      ctx.rotate(rot);
      ctx.fillStyle = '#F59E0B';
      ctx.strokeStyle = '#0F172A';
      ctx.lineWidth = 3 * s;
      ctx.beginPath();
      ctx.roundRect(-34 * s, -18 * s, 68 * s, 36 * s, 6 * s);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#FEF08A';
      ctx.font = `900 ${Math.round(20 * s)}px Inter, sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('$', 0, 1 * s);
      ctx.restore();
    }

    // Animated red fracture cracks growing across the iceberg as rate shock hits
    const crackProg = easeOutCubic(progress);
    ctx.strokeStyle = '#FB7185';
    ctx.lineWidth = 5 * s;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(0, -10 * s);
    ctx.lineTo(-22 * s * crackProg, 70 * s * crackProg);
    ctx.lineTo(18 * s * crackProg, 145 * s * crackProg);
    ctx.lineTo(-14 * s * crackProg, 220 * s * crackProg);
    ctx.stroke();

    if (cfg.label || cfg.metric) {
      ctx.fillStyle = '#F8FAFC';
      ctx.font = `900 ${Math.round(34 * s)}px Inter, sans-serif`;
      ctx.textAlign = 'center';
      ctx.fillText(String(cfg.metric || '-$15.1B FROZEN'), 0, -135 * s);
    }
    ctx.restore();
  } else if (kind === 'domino_collapse') {
    const count = 6;
    const baseY = cy + 165 * s;
    const startX = cx - 320 * s;
    const spacing = 126 * s;
    for (let i = 0; i < count; i++) {
      const trigger = i * 0.14;
      const fallT = easeOutCubic(clamp((progress - trigger) / 0.28, 0, 1));
      const angle = fallT * (i === count - 1 ? 1.32 : 0.92);
      const px = startX + i * spacing;
      const bw = 54 * s;
      const bh = (210 + i * 16) * s;

      ctx.save();
      ctx.translate(px, baseY);
      ctx.rotate(angle);
      const col = i >= count - 2 ? '#F43F5E' : i >= 2 ? '#F59E0B' : '#38BDF8';
      ctx.fillStyle = col;
      ctx.strokeStyle = '#0F172A';
      ctx.lineWidth = 4.5 * s;
      ctx.beginPath();
      ctx.roundRect(-bw * 0.5, -bh, bw, bh, 8 * s);
      ctx.fill();
      ctx.stroke();
      // Subtle geometric window/stripe detail
      ctx.fillStyle = 'rgba(255,255,255,0.28)';
      ctx.fillRect(-bw * 0.26, -bh + 24 * s, bw * 0.52, bh * 0.55);
      ctx.restore();

      // Impact shockwave ring when each tile hits
      if (fallT > 0.72 && fallT < 0.99) {
        ctx.strokeStyle = 'rgba(253,224,71,0.7)';
        ctx.lineWidth = 4 * s;
        ctx.beginPath();
        ctx.arc(px + 48 * s, baseY - 8 * s, (fallT - 0.72) * 160 * s, Math.PI, Math.PI * 2);
        ctx.stroke();
      }
    }
    if (cfg.metric || cfg.label) {
      ctx.fillStyle = '#F8FAFC';
      ctx.font = `900 ${Math.round(36 * s)}px Inter, sans-serif`;
      ctx.textAlign = 'center';
      ctx.fillText(String(cfg.metric || cfg.label), cx, cy - 175 * s);
    }
  } else if (kind === 'scale_balance_tip') {
    const tilt = easeInOutCubic(progress) * 0.34;
    const baseY = cy + 165 * s;
    // Fulcrum triangle
    ctx.fillStyle = '#475569';
    ctx.strokeStyle = '#F8FAFC';
    ctx.lineWidth = 4 * s;
    ctx.beginPath();
    ctx.moveTo(cx, cy - 20 * s);
    ctx.lineTo(cx - 56 * s, baseY);
    ctx.lineTo(cx + 56 * s, baseY);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Tilting beam
    ctx.save();
    ctx.translate(cx, cy - 20 * s);
    ctx.rotate(tilt);
    ctx.fillStyle = '#E2E8F0';
    ctx.beginPath();
    ctx.roundRect(-270 * s, -12 * s, 540 * s, 24 * s, 12 * s);
    ctx.fill();

    // Left pan (shrinking green cash)
    ctx.fillStyle = '#10B981';
    ctx.beginPath();
    ctx.roundRect(-245 * s, -82 * s, 96 * s, 68 * s, 10 * s);
    ctx.fill();
    ctx.fillStyle = '#FFFFFF';
    ctx.font = `900 ${Math.round(24 * s)}px Inter, sans-serif`;
    ctx.textAlign = 'center';
    ctx.fillText(String(cfg.leftLabel || 'CASH'), -197 * s, -42 * s);

    // Right pan (heavy crimson debt/run weight)
    ctx.fillStyle = '#F43F5E';
    ctx.beginPath();
    ctx.roundRect(120 * s, -148 * s, 145 * s, 134 * s, 12 * s);
    ctx.fill();
    ctx.fillStyle = '#FFFFFF';
    ctx.font = `900 ${Math.round(30 * s)}px Inter, sans-serif`;
    ctx.fillText(String(cfg.rightLabel || '-$42B'), 192 * s, -72 * s);
    ctx.restore();
  } else if (kind === 'server_overload') {
    const heat = easeInOutCubic(progress);
    const col = heat > 0.5 ? '#F43F5E' : '#38D9F5';
    const glow = getGlowSprite(col, Math.round((190 + heat * 110) * s));
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.45;
    ctx.drawImage(glow, cx - glow.width * 0.5, cy - glow.height * 0.5);
    ctx.restore();

    for (let r = 0; r < 3; r++) {
      const rr = ((sec * 110 + r * 95) % 280) * s;
      ctx.strokeStyle = col;
      ctx.globalAlpha = Math.max(0, 1 - rr / (280 * s));
      ctx.lineWidth = 5 * s;
      ctx.beginPath();
      ctx.arc(cx, cy, 70 * s + rr, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    ctx.fillStyle = '#0F172A';
    ctx.strokeStyle = col;
    ctx.lineWidth = 8 * s;
    ctx.beginPath();
    ctx.roundRect(cx - 110 * s, cy - 110 * s, 220 * s, 220 * s, 32 * s);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#F8FAFC';
    ctx.font = `900 ${Math.round(42 * s)}px Menlo, monospace`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(String(cfg.metric || `${Math.round(62 + heat * 37)}%`), cx, cy);
  } else if (kind === 'black_hole_pull') {
    const halo = getGlowSprite('#FF4D6D', Math.round(290 * s));
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.48;
    ctx.drawImage(halo, cx - halo.width * 0.5, cy - halo.height * 0.5);
    ctx.restore();
    // Accretion disk rings
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-0.22);
    ctx.scale(1, 0.28);
    for (const [r, c, lw] of [[240, '#FFB830', 18], [190, '#FF4D6D', 14], [145, '#38D9F5', 10]]) {
      ctx.strokeStyle = c;
      ctx.lineWidth = lw * s;
      ctx.beginPath();
      ctx.arc(0, 0, r * s, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.restore();
    // Event horizon
    ctx.fillStyle = '#02040A';
    ctx.strokeStyle = '#FDE047';
    ctx.lineWidth = 5 * s;
    ctx.beginPath();
    ctx.arc(cx, cy, 96 * s, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else if (kind === 'crowd_wave_silhouette') {
    // Clean layered Kurzgesagt silhouette wave surging toward glowing exit arch (conveys 30+ crowd without clutter!)
    const baseY = h * 0.80;
    const archX = w * 0.84;
    const archGlow = getGlowSprite('#38D9F5', Math.round(180 * s));
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.35;
    ctx.drawImage(archGlow, archX - archGlow.width * 0.5, baseY - 140 * s - archGlow.height * 0.5);
    ctx.restore();
    ctx.fillStyle = '#38D9F5';
    ctx.beginPath();
    ctx.roundRect(archX - 58 * s, baseY - 210 * s, 116 * s, 210 * s, [58 * s, 58 * s, 0, 0]);
    ctx.fill();
    for (let layer = 0; layer < 2; layer++) {
      ctx.fillStyle = layer === 0 ? 'rgba(30,41,59,0.72)' : 'rgba(15,23,42,0.92)';
      const n = layer === 0 ? 14 : 10;
      for (let i = 0; i < n; i++) {
        const px = ((i * 118 + sec * (70 + layer * 45)) % (w * 0.82)) + 40 * s;
        const bob = Math.abs(Math.sin(sec * 8 + i)) * (10 + layer * 4) * s;
        const sc = (layer === 0 ? 0.65 : 0.92) * s;
        const py = baseY - bob;
        ctx.beginPath();
        ctx.arc(px, py - 95 * sc, 22 * sc, 0, Math.PI * 2);
        ctx.roundRect(px - 22 * sc, py - 70 * sc, 44 * sc, 56 * sc, 16 * sc);
        ctx.fill();
      }
    }
  } else if (kind === 'rocket_trajectory') {
    const startX = cx - 320 * s;
    const endX = cx + 320 * s;
    const baseY = cy + 160 * s;
    ctx.strokeStyle = 'rgba(148,163,184,0.35)';
    ctx.setLineDash([10 * s, 10 * s]);
    ctx.lineWidth = 4 * s;
    ctx.beginPath();
    ctx.moveTo(startX, baseY);
    ctx.quadraticCurveTo(cx, cy - 260 * s, endX, baseY - 120 * s);
    ctx.stroke();
    ctx.setLineDash([]);
    const t = easeInOutCubic(progress);
    const rx = (1 - t) ** 2 * startX + 2 * (1 - t) * t * cx + t ** 2 * endX;
    const ry = (1 - t) ** 2 * baseY + 2 * (1 - t) * t * (cy - 260 * s) + t ** 2 * (baseY - 120 * s);
    const rg = getGlowSprite('#FFB830', Math.round(64 * s));
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.drawImage(rg, rx - rg.width * 0.5, ry - rg.height * 0.5);
    ctx.restore();
    ctx.fillStyle = '#F8FAFC';
    ctx.beginPath();
    ctx.arc(rx, ry, 18 * s, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.restore();
}
