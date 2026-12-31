/**
 * @file scenery_library.mjs
 * @description StudioAnimCore v33.0 — Art-Directed Kurzgesagt 2.5D Multi-Plane Scenery Worlds.
 *
 * Upgraded beyond raw `fillRect` boxes with volumetric atmospheric depth, rim-lit architectural
 * domes/arches, stylized rounded foliage, soft light cones, and recessed grounded floor planes.
 */

export const SCENE_PRESETS = [
  'kurz_deep_cosmos',
  'kurz_city_skyline',
  'kurz_central_bank',
  'kurz_stock_floor',
  'kurz_bio_cell',
  'kurz_atom_quantum',
  'kurz_data_center',
  'kurz_ocean_trench',
  'kurz_science_lab',
  'kurz_public_plaza',
  'kurz_planet_surface',
  'kurz_factory_floor',
];

function drawSkyGrad(ctx, w, h, c0, c1, c2) {
  const g = ctx.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0, c0);
  g.addColorStop(0.58, c1);
  g.addColorStop(1, c2);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
}

function drawGround(ctx, w, h, yPct, cTop, cBot, accentLine = null) {
  const gy = h * (yPct / 100);
  // Subtle horizon atmospheric haze right above ground plane
  const haze = ctx.createLinearGradient(0, gy - h * 0.14, 0, gy);
  haze.addColorStop(0, 'rgba(0,0,0,0)');
  haze.addColorStop(1, 'rgba(10,16,38,0.28)');
  ctx.fillStyle = haze;
  ctx.fillRect(0, gy - h * 0.14, w, h * 0.14);

  const g = ctx.createLinearGradient(0, gy, 0, h);
  g.addColorStop(0, cTop);
  g.addColorStop(1, cBot);
  ctx.fillStyle = g;
  ctx.fillRect(0, gy, w, h - gy);
  if (accentLine) {
    ctx.fillStyle = accentLine;
    ctx.globalAlpha = 0.72;
    ctx.fillRect(0, gy, w, Math.max(2, h * 0.004));
    ctx.globalAlpha = 1;
  }
}

export function drawScenePreset(ctx, sceneId, payload, w, h, sec, camOffset, getGlowSprite) {
  const s = w / 1920;
  const cx = camOffset?.x || 0;
  const cy = camOffset?.y || 0;

  if (sceneId === 'kurz_city_skyline') {
    drawSkyGrad(ctx, w, h, '#0E092C', '#2E1856', '#EC6D3D');
    const sunX = w * 0.52 - cx * 0.1;
    const sunY = h * 0.54 - cy * 0.1;
    const sunGlow = getGlowSprite('#FFB830', Math.round(310 * s));
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.45;
    ctx.drawImage(sunGlow, sunX - sunGlow.width * 0.5, sunY - sunGlow.height * 0.5);
    ctx.restore();
    const sunGrad = ctx.createLinearGradient(sunX, sunY - 140 * s, sunX, sunY + 140 * s);
    sunGrad.addColorStop(0, '#FEF08A');
    sunGrad.addColorStop(1, '#FB923C');
    ctx.fillStyle = sunGrad;
    ctx.beginPath();
    ctx.arc(sunX, sunY, 138 * s, 0, Math.PI * 2);
    ctx.fill();

    // Soft curved distant mountain/ridge silhouette
    ctx.fillStyle = '#25144A';
    ctx.beginPath();
    ctx.moveTo(0, h * 0.80);
    for (let x = 0; x <= w; x += 96 * s) {
      ctx.lineTo(x, h * 0.68 + Math.sin(x * 0.0032 + 0.8) * 52 * s);
    }
    ctx.lineTo(w, h * 0.80);
    ctx.closePath();
    ctx.fill();

    // Sleek rounded-top Kurzgesagt towers with spire domes & atmospheric shading
    for (let i = 0; i < 12; i++) {
      const bw = (108 + ((i * 37) % 64)) * s;
      const bh = (170 + ((i * 97) % 250)) * s;
      const bx = i * 172 * s - cx * 0.48 - 30 * s;
      const by = h * 0.81 - bh;
      const bGrad = ctx.createLinearGradient(bx, by, bx + bw, by + bh);
      bGrad.addColorStop(0, i % 2 === 0 ? '#1E154A' : '#281A5C');
      bGrad.addColorStop(1, '#100A2E');
      ctx.fillStyle = bGrad;
      ctx.beginPath();
      ctx.roundRect(bx, by, bw, bh + 10 * s, [14 * s, 14 * s, 0, 0]);
      ctx.fill();
      // Spire dome on every 3rd skyscraper
      if (i % 3 === 1) {
        ctx.fillStyle = '#38D9F5';
        ctx.beginPath();
        ctx.arc(bx + bw * 0.5, by, bw * 0.24, Math.PI, 0);
        ctx.fill();
      }
      // Warm rim-lit windows
      ctx.fillStyle = i % 3 === 0 ? 'rgba(56,217,245,0.72)' : 'rgba(255,184,48,0.76)';
      for (let wy = by + 26 * s; wy < h * 0.74; wy += 30 * s) {
        for (let wx = bx + 18 * s; wx < bx + bw - 26 * s; wx += 26 * s) {
          if (((Math.floor(wx + wy) + i) % 5) !== 0) {
            ctx.beginPath();
            ctx.roundRect(wx, wy, 12 * s, 14 * s, 3 * s);
            ctx.fill();
          }
        }
      }
    }
    // Smooth glowing transit light trails
    for (let p = 0; p < 4; p++) {
      const dir = p % 2 === 0 ? 1 : -1;
      const px = ((sec * (150 + p * 30) * dir + p * 460) % (w + 260 * s) + (w + 260 * s)) % (w + 260 * s) - 130 * s;
      const py = (250 + p * 78) * s;
      ctx.fillStyle = p % 2 === 0 ? 'rgba(56,217,245,0.85)' : 'rgba(251,113,133,0.85)';
      ctx.beginPath();
      ctx.roundRect(px, py, 58 * s, 9 * s, 5 * s);
      ctx.fill();
    }
    drawGround(ctx, w, h, 80, '#140E33', '#09061C', '#38D9F5');
    return true;
  }

  if (sceneId === 'kurz_central_bank') {
    drawSkyGrad(ctx, w, h, '#0B132B', '#162447', '#1F3460');
    // Soft volumetric golden cathedral light beams
    ctx.save();
    ctx.globalAlpha = 0.09;
    ctx.fillStyle = '#FDE047';
    for (let i = 0; i < 3; i++) {
      ctx.beginPath();
      ctx.moveTo((360 + i * 520) * s, 0);
      ctx.lineTo((520 + i * 520) * s, 0);
      ctx.lineTo((720 + i * 520) * s, h * 0.80);
      ctx.lineTo((400 + i * 520) * s, h * 0.80);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
    // Recessed neoclassical archway background
    ctx.fillStyle = 'rgba(15, 23, 42, 0.55)';
    for (const ax of [380, 960, 1540]) {
      const x = ax * s - cx * 0.25;
      ctx.beginPath();
      ctx.roundRect(x - 165 * s, 120 * s, 330 * s, 680 * s, [165 * s, 165 * s, 0, 0]);
      ctx.fill();
    }
    // Soft-lit architectural columns (with warm gold capitals, NOT plain white bars!)
    for (const px of [120, 660, 1260, 1800]) {
      const x = px * s - cx * 0.55;
      const colG = ctx.createLinearGradient(x - 40 * s, 0, x + 40 * s, 0);
      colG.addColorStop(0, '#CBD5E1');
      colG.addColorStop(0.55, '#94A3B8');
      colG.addColorStop(1, '#475569');
      ctx.fillStyle = colG;
      ctx.fillRect(x - 36 * s, 72 * s, 72 * s, h * 0.72);
      ctx.fillStyle = '#F59E0B';
      ctx.beginPath();
      ctx.roundRect(x - 48 * s, 54 * s, 96 * s, 26 * s, 6 * s);
      ctx.fill();
      ctx.beginPath();
      ctx.roundRect(x - 48 * s, h * 0.77, 96 * s, 26 * s, 6 * s);
      ctx.fill();
    }
    drawGround(ctx, w, h, 79, '#1E293B', '#0B1120', '#F59E0B');
    return true;
  }

  if (sceneId === 'kurz_stock_floor') {
    drawSkyGrad(ctx, w, h, '#050814', '#0B1226', '#141F3D');
    // Subtle translucent grid
    ctx.strokeStyle = 'rgba(56, 217, 245, 0.08)';
    ctx.lineWidth = 2 * s;
    for (let y = 180 * s; y < h * 0.78; y += 90 * s) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }
    // Smooth glowing trend line + faded background candlestick silhouette (low alpha so foreground heroes/metaphors pop!)
    const barW = 36 * s;
    ctx.save();
    ctx.globalAlpha = 0.42;
    for (let i = 0; i < 28; i++) {
      const bx = (70 + i * 66) * s - cx * 0.28;
      const wave = Math.sin(i * 0.4 + sec * 1.1) - (i > 15 ? (i - 15) * 0.08 : 0);
      const isUp = wave >= 0;
      const bh = (46 + Math.abs(wave) * 140) * s;
      const midY = (430 - wave * 95) * s;
      ctx.fillStyle = isUp ? '#10B981' : '#F43F5E';
      ctx.beginPath();
      ctx.roundRect(bx, midY - bh * 0.5, barW, bh, 5 * s);
      ctx.fill();
    }
    ctx.restore();
    // Clean slim header ticker
    ctx.fillStyle = 'rgba(15, 23, 42, 0.85)';
    ctx.fillRect(0, 0, w, 52 * s);
    ctx.fillStyle = '#38D9F5';
    ctx.font = `800 ${Math.round(20 * s)}px Menlo, monospace`;
    const ticker = 'FED RATE 4.75%   •   10Y YIELD +1.9%   •   LIQUIDITY WATCH   •   DEPOSIT FLOW   •   ';
    const tx = -((sec * 110 * s) % (860 * s));
    ctx.fillText(ticker + ticker, tx, 33 * s);
    drawGround(ctx, w, h, 80, '#0F172A', '#030712', '#38D9F5');
    return true;
  }

  if (sceneId === 'kurz_data_center') {
    drawSkyGrad(ctx, w, h, '#040814', '#0A1328', '#111E3D');
    // Subtle perspective server corridors (recessed low contrast so foreground pops!)
    for (let i = 0; i < 8; i++) {
      const rx = (85 + i * 226) * s - cx * 0.35;
      ctx.fillStyle = '#0C1428';
      ctx.strokeStyle = 'rgba(56, 217, 245, 0.16)';
      ctx.lineWidth = 3 * s;
      ctx.beginPath();
      ctx.roundRect(rx, 100 * s, 174 * s, h * 0.70, 12 * s);
      ctx.fill();
      ctx.stroke();
      for (let row = 0; row < 10; row++) {
        const ry = (132 + row * 60) * s;
        ctx.fillStyle = 'rgba(30,41,59,0.65)';
        ctx.beginPath();
        ctx.roundRect(rx + 14 * s, ry, 146 * s, 32 * s, 6 * s);
        ctx.fill();
        const blink = Math.floor(sec * 3.5 + i * 3 + row * 7) % 4;
        ctx.fillStyle = blink === 0 ? '#38D9F5' : blink === 1 ? '#10B981' : '#F43F5E';
        ctx.beginPath();
        ctx.arc(rx + 30 * s, ry + 16 * s, 4.5 * s, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    drawGround(ctx, w, h, 80, '#0B1120', '#020617', '#38D9F5');
    return true;
  }

  if (sceneId === 'kurz_public_plaza') {
    // Rich dusk-to-blue Kurzgesagt editorial plaza (harmonious palette, rounded stylized trees & soft sunlit facades — NO kindergarten primary-color boxes!)
    drawSkyGrad(ctx, w, h, '#0C4A6E', '#0284C7', '#BAE6FD');
    ctx.fillStyle = 'rgba(255,255,255,0.78)';
    for (let i = 0; i < 4; i++) {
      const clx = ((i * 510 + sec * (18 + i * 5)) % (w + 320 * s)) - 160 * s;
      const cly = (130 + (i % 2) * 70) * s;
      ctx.beginPath();
      ctx.roundRect(clx, cly, 150 * s, 42 * s, 21 * s);
      ctx.arc(clx + 52 * s, cly, 34 * s, 0, Math.PI * 2);
      ctx.arc(clx + 100 * s, cly + 4 * s, 28 * s, 0, Math.PI * 2);
      ctx.fill();
    }
    // Soft muted architectural skyline behind plaza
    const tones = ['#1E3A5F', '#274C77', '#335C67', '#2B4570'];
    for (let i = 0; i < 8; i++) {
      const hx = (20 + i * 244) * s - cx * 0.35;
      const hh = (260 + ((i * 67) % 150)) * s;
      const hy = h * 0.79 - hh;
      ctx.fillStyle = tones[i % tones.length];
      ctx.beginPath();
      ctx.roundRect(hx, hy, 220 * s, hh + 10 * s, [14 * s, 14 * s, 0, 0]);
      ctx.fill();
      ctx.fillStyle = 'rgba(224,242,254,0.35)';
      for (let r = 0; r < 3; r++) {
        ctx.beginPath();
        ctx.roundRect(hx + 34 * s, hy + (38 + r * 66) * s, 46 * s, 38 * s, 6 * s);
        ctx.roundRect(hx + 132 * s, hy + (38 + r * 66) * s, 46 * s, 38 * s, 6 * s);
        ctx.fill();
      }
    }
    // Stylized rounded Kurzgesagt trees lining the boulevard
    for (const tx of [220, 620, 1300, 1700]) {
      const x = tx * s - cx * 0.55;
      ctx.fillStyle = '#334155';
      ctx.fillRect(x - 8 * s, h * 0.66, 16 * s, h * 0.14);
      ctx.fillStyle = '#0D9488';
      ctx.beginPath();
      ctx.arc(x, h * 0.63, 56 * s, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#2DD4BF';
      ctx.beginPath();
      ctx.arc(x - 16 * s, h * 0.61, 34 * s, 0, Math.PI * 2);
      ctx.fill();
    }
    drawGround(ctx, w, h, 79, '#334155', '#1E293B', '#7DD3FC');
    return true;
  }

  if (sceneId === 'kurz_bio_cell') {
    drawSkyGrad(ctx, w, h, '#062038', '#0A3B5E', '#115E78');
    for (let i = 0; i < 12; i++) {
      const ox = ((i * 193 + sec * (16 + (i % 4) * 8)) % (w + 200 * s)) - 100 * s - cx * 0.35;
      const oy = (140 + ((i * 127) % 580)) * s + Math.sin(sec * 1.4 + i) * 18 * s;
      ctx.save();
      ctx.translate(ox, oy);
      ctx.rotate(sec * 0.2 * (i % 2 === 0 ? 1 : -1) + i);
      ctx.fillStyle = i % 3 === 0 ? 'rgba(52,211,153,0.28)' : 'rgba(56,217,245,0.24)';
      ctx.strokeStyle = i % 3 === 0 ? '#34D399' : '#38D9F5';
      ctx.lineWidth = 3.5 * s;
      ctx.beginPath();
      ctx.ellipse(0, 0, (40 + (i % 3) * 26) * s, (26 + (i % 4) * 16) * s, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }
    drawGround(ctx, w, h, 80, '#0E7490', '#083344', '#67E8F9');
    return true;
  }

  if (sceneId === 'kurz_atom_quantum') {
    drawSkyGrad(ctx, w, h, '#050414', '#12082E', '#240E4D');
    const qx = w * 0.5 - cx * 0.22;
    const qy = h * 0.44 - cy * 0.18;
    const qg = getGlowSprite('#38D9F5', Math.round(310 * s));
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.34;
    ctx.drawImage(qg, qx - qg.width * 0.5, qy - qg.height * 0.5);
    ctx.restore();
    for (let r = 0; r < 3; r++) {
      ctx.save();
      ctx.translate(qx, qy);
      ctx.rotate((r * Math.PI) / 3 + sec * 0.18);
      ctx.scale(1, 0.36);
      ctx.strokeStyle = r === 0 ? '#38D9F5' : r === 1 ? '#F472B6' : '#FDE047';
      ctx.lineWidth = 5 * s;
      ctx.beginPath();
      ctx.arc(0, 0, 310 * s, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
    drawGround(ctx, w, h, 80, '#1A0B3B', '#09031C', '#C084FC');
    return true;
  }

  if (sceneId === 'kurz_ocean_trench') {
    drawSkyGrad(ctx, w, h, '#0284C7', '#0C4A6E', '#041C2C');
    ctx.save();
    ctx.globalAlpha = 0.14;
    ctx.fillStyle = '#7DD3FC';
    for (let i = 0; i < 5; i++) {
      const sway = Math.sin(sec * 1.1 + i) * 45 * s;
      ctx.beginPath();
      ctx.moveTo((160 + i * 360) * s + sway, 0);
      ctx.lineTo((280 + i * 360) * s + sway, 0);
      ctx.lineTo((440 + i * 360) * s - sway, h * 0.82);
      ctx.lineTo((240 + i * 360) * s - sway, h * 0.82);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
    drawGround(ctx, w, h, 80, '#0E4C66', '#041E2B', '#38BDF8');
    return true;
  }

  if (sceneId === 'kurz_science_lab') {
    drawSkyGrad(ctx, w, h, '#0F172A', '#1E293B', '#283655');
    const bx = 280 * s - cx * 0.3;
    const by = 120 * s;
    ctx.fillStyle = 'rgba(14,165,233,0.12)';
    ctx.strokeStyle = 'rgba(56,217,245,0.55)';
    ctx.lineWidth = 3.5 * s;
    ctx.beginPath();
    ctx.roundRect(bx, by, 1360 * s, 480 * s, 20 * s);
    ctx.fill();
    ctx.stroke();
    ctx.strokeStyle = '#34D399';
    ctx.lineWidth = 4.5 * s;
    ctx.beginPath();
    for (let x = 0; x <= 1200; x += 24) {
      const px = bx + (80 + x) * s;
      const py = by + (240 + Math.sin(x * 0.015 + sec * 3.5) * 75) * s;
      if (x === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
    drawGround(ctx, w, h, 80, '#334155', '#1E293B', '#38D9F5');
    return true;
  }

  if (sceneId === 'kurz_planet_surface') {
    drawSkyGrad(ctx, w, h, '#2E1065', '#9D174D', '#FB923C');
    ctx.fillStyle = '#FDE047';
    ctx.beginPath();
    ctx.arc(w * 0.24 - cx * 0.14, h * 0.26, 92 * s, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#9A3412';
    ctx.beginPath();
    ctx.moveTo(0, h * 0.80);
    for (let x = 0; x <= w; x += 120 * s) {
      ctx.lineTo(x, h * 0.65 + Math.sin(x * 0.004 + 1.2) * 80 * s);
    }
    ctx.lineTo(w, h * 0.80);
    ctx.closePath();
    ctx.fill();
    drawGround(ctx, w, h, 79, '#C2410C', '#7C2D12', '#FDBA74');
    return true;
  }

  if (sceneId === 'kurz_factory_floor') {
    drawSkyGrad(ctx, w, h, '#141210', '#231F1D', '#352F2C');
    const gears = [
      { x: 420 * s, y: 420 * s, r: 160 * s, teeth: 12, spd: 0.35, col: 'rgba(217,119,6,0.45)' },
      { x: 705 * s, y: 500 * s, r: 115 * s, teeth: 9,  spd: -0.48, col: 'rgba(120,113,108,0.45)' },
      { x: 1480 * s, y: 380 * s, r: 180 * s, teeth: 14, spd: 0.30, col: 'rgba(245,158,11,0.42)' },
    ];
    for (const g of gears) {
      ctx.save();
      ctx.translate(g.x - cx * 0.3, g.y);
      ctx.rotate(sec * g.spd);
      ctx.fillStyle = g.col;
      for (let t = 0; t < g.teeth; t++) {
        ctx.save();
        ctx.rotate((t * Math.PI * 2) / g.teeth);
        ctx.fillRect(-15 * s, -g.r - 20 * s, 30 * s, 34 * s);
        ctx.restore();
      }
      ctx.beginPath();
      ctx.arc(0, 0, g.r, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#1C1917';
      ctx.beginPath();
      ctx.arc(0, 0, g.r * 0.44, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
    drawGround(ctx, w, h, 80, '#292524', '#141210', '#F59E0B');
    return true;
  }

  return false;
}
