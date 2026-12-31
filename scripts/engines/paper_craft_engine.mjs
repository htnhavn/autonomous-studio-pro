/**
 * @file paper_craft_engine.mjs
 * @description Studio Paper-Craft Diorama Engine (v35.0) — Unified Tactile Paper-Cutout Materiality & Color Scripts.
 *
 * ZERO thick black GoAnimate outlines. ZERO flat digital `fillRect` programmer art.
 * Every shape is rendered as physical multi-layer archival cardstock:
 *   - Directional soft drop-shadow cast onto the Z-plane behind it (light from upper-left -38 deg)
 *   - Subtle directional gradient modeling (warm key / cool shade)
 *   - Crisp 1.4px top-left cardstock cut-edge bevel highlight
 *   - Full-frame organic cotton-paper fiber grain + filmic vignette + volumetric light beams
 */

let _createCanvas = null;

export function setPaperCanvasFactory(fn) {
  _createCanvas = fn;
}

export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const easeOutCubic = (t) => { const x = clamp(t, 0, 1); return 1 - (1 - x) ** 3; };
export const easeInOutCubic = (t) => { const x = clamp(t, 0, 1); return x < 0.5 ? 4 * x ** 3 : 1 - ((-2 * x + 2) ** 3) / 2; };
export const easeOutBack = (t, s = 1.15) => { const x = clamp(t, 0, 1) - 1; return 1 + (s + 1) * x ** 3 + s * x ** 2; };

export const COLOR_SCRIPTS = {
  gilded_institution: {
    name: 'gilded_institution',
    skyTop: '#16243D',
    skyMid: '#243B61',
    skyBot: '#3E587D',
    paperLight: '#F4ECE0',
    paperMid: '#DFD2BD',
    paperDark: '#B8A68C',
    accent: '#E9B949',
    accentSoft: '#F6D88C',
    secondary: '#2A9D8F',
    alert: '#E63946',
    ink: '#182233',
    shadow: 'rgba(10, 15, 28, 0.44)',
    lightTint: 'rgba(255, 236, 194, 0.22)',
  },
  abyssal_ice: {
    name: 'abyssal_ice',
    skyTop: '#CBE8EC',
    skyMid: '#E3F3F5',
    skyBot: '#F5EFE2',
    waterTop: '#1D6B82',
    waterMid: '#10445B',
    waterBot: '#071F2E',
    paperLight: '#E8F7FA',
    paperMid: '#8CC9D8',
    paperDark: '#3A7F96',
    accent: '#F5B73B',
    accentSoft: '#FFE08A',
    secondary: '#4FD1C5',
    alert: '#F25C54',
    ink: '#0C2233',
    shadow: 'rgba(4, 18, 30, 0.48)',
    lightTint: 'rgba(195, 245, 255, 0.20)',
  },
  storm_amber: {
    name: 'storm_amber',
    skyTop: '#101829',
    skyMid: '#1E2C47',
    skyBot: '#314261',
    paperLight: '#495C7E',
    paperMid: '#2D3C59',
    paperDark: '#1A243B',
    accent: '#F4A261',
    accentSoft: '#FFD199',
    secondary: '#38BDF8',
    alert: '#E63946',
    ink: '#0D1321',
    shadow: 'rgba(5, 9, 18, 0.54)',
    lightTint: 'rgba(244, 162, 97, 0.18)',
  },
  vault_crimson: {
    name: 'vault_crimson',
    skyTop: '#141720',
    skyMid: '#1E2230',
    skyBot: '#29242E',
    paperLight: '#F4C95D',
    paperMid: '#C8963E',
    paperDark: '#7A5422',
    accent: '#F4B942',
    accentSoft: '#FCE39C',
    secondary: '#2EC4B6',
    alert: '#E63946',
    ink: '#12151D',
    shadow: 'rgba(6, 7, 12, 0.58)',
    lightTint: 'rgba(244, 185, 66, 0.20)',
  },
  noir_spotlight: {
    name: 'noir_spotlight',
    skyTop: '#090C14',
    skyMid: '#121724',
    skyBot: '#1B1F2E',
    paperLight: '#E8DCC8',
    paperMid: '#70493B',
    paperDark: '#3A231E',
    accent: '#F7D08A',
    accentSoft: '#FFF0CC',
    secondary: '#52796F',
    alert: '#E63946',
    ink: '#0E1118',
    shadow: 'rgba(3, 5, 10, 0.68)',
    lightTint: 'rgba(247, 208, 138, 0.24)',
  },
  solar_cosmos: {
    name: 'solar_cosmos',
    skyTop: '#0E0A24',
    skyMid: '#1D1445',
    skyBot: '#311D5E',
    paperLight: '#F6E8FF',
    paperMid: '#7B4FA8',
    paperDark: '#361D5C',
    accent: '#FFD166',
    accentSoft: '#FFEEB0',
    secondary: '#4CC9F0',
    alert: '#F72585',
    ink: '#120C2B',
    shadow: 'rgba(8, 4, 22, 0.56)',
    lightTint: 'rgba(76, 201, 240, 0.20)',
  },
  editorial_ivory: {
    name: 'editorial_ivory',
    skyTop: '#F7F2E8',
    skyMid: '#EFE7D8',
    skyBot: '#E4D8C4',
    paperLight: '#FCF9F2',
    paperMid: '#E6DAC6',
    paperDark: '#C8B89E',
    accent: '#E07A5F',
    accentSoft: '#F2CC8F',
    secondary: '#3D5A80',
    alert: '#D62828',
    ink: '#1E242B',
    shadow: 'rgba(36, 28, 18, 0.24)',
    lightTint: 'rgba(255, 252, 242, 0.35)',
  },
};

export function getColorScript(name) {
  return COLOR_SCRIPTS[name] || COLOR_SCRIPTS.gilded_institution;
}

// Deterministic fast PRNG for organic paper grain & dust motes
export function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

let PAPER_GRAIN_PATTERN_CANVAS = null;

/**
 * Pre-bake a seamless 256x256 warm cotton-paper fiber texture once per process.
 * Gives EVERY vector shape physical archival paper tactility (zero plastic digital sheen!).
 */
export function getPaperGrainCanvas() {
  if (PAPER_GRAIN_PATTERN_CANVAS) return PAPER_GRAIN_PATTERN_CANVAS;
  if (!_createCanvas) return null;
  const size = 256;
  const c = _createCanvas(size, size);
  const gctx = c.getContext('2d');
  const rng = mulberry32(35017);

  // Neutral mid-grey base for soft-light/overlay compositing
  gctx.fillStyle = '#808080';
  gctx.fillRect(0, 0, size, size);

  // Fine cotton speckles
  for (let i = 0; i < 4200; i++) {
    const x = rng() * size;
    const y = rng() * size;
    const r = 0.6 + rng() * 1.4;
    const light = rng() > 0.5;
    gctx.fillStyle = light ? 'rgba(255,248,236,0.14)' : 'rgba(26,22,18,0.13)';
    gctx.fillRect(x, y, r, r);
  }

  // Subtle organic paper pulp micro-fibers
  gctx.lineWidth = 0.85;
  for (let i = 0; i < 480; i++) {
    const x = rng() * size;
    const y = rng() * size;
    const len = 4 + rng() * 12;
    const ang = rng() * Math.PI * 2;
    gctx.strokeStyle = rng() > 0.45 ? 'rgba(255,250,240,0.11)' : 'rgba(35,28,20,0.10)';
    gctx.beginPath();
    gctx.moveTo(x, y);
    gctx.lineTo(x + Math.cos(ang) * len, y + Math.sin(ang) * len);
    gctx.stroke();
  }

  PAPER_GRAIN_PATTERN_CANVAS = c;
  return c;
}

/**
 * Draw ANY vector path as a real physical cut-cardstock layer:
 *   1. Cast directional shadow-box drop shadow onto the plane behind (`shadowDepth`: 0..3)
 *   2. Fill with rich matte pigment or directional gradient (ZERO thick black outlines!)
 *   3. Optional razor-crisp cardstock cut-edge highlight (`edgeHighlight`)
 */
export function drawPaperShape(ctx, buildPath, {
  fill = '#E8DCC8',
  shadowDepth = 1.0,
  shadowColor = 'rgba(8, 12, 24, 0.44)',
  edgeColor = 'rgba(255, 250, 238, 0.24)',
  edgeWidth = 1.5,
  scaleR = 1.0,
  innerShade = null,
} = {}) {
  ctx.save();
  if (shadowDepth > 0.01) {
    ctx.shadowColor = shadowColor;
    ctx.shadowBlur = 14 * shadowDepth * scaleR;
    ctx.shadowOffsetX = 6 * shadowDepth * scaleR;
    ctx.shadowOffsetY = 9 * shadowDepth * scaleR;
  }
  ctx.beginPath();
  buildPath(ctx);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.restore();

  if (innerShade) {
    ctx.save();
    ctx.beginPath();
    buildPath(ctx);
    ctx.clip();
    ctx.fillStyle = innerShade;
    ctx.fillRect(-4000, -4000, 8000, 8000);
    ctx.restore();
  }

  if (edgeColor && edgeWidth > 0) {
    ctx.save();
    ctx.beginPath();
    buildPath(ctx);
    ctx.clip();
    ctx.strokeStyle = edgeColor;
    ctx.lineWidth = edgeWidth * 2 * scaleR;
    ctx.stroke();
    ctx.restore();
  }
}

/**
 * Draw soft volumetric light beam / spotlight cone / sun shaft.
 */
export function drawVolumetricBeam(ctx, xTop, yTop, topW, xBot, yBot, botW, colorRgba, fadeAlpha = 0) {
  ctx.save();
  const grad = ctx.createLinearGradient(xTop, yTop, xBot, yBot);
  grad.addColorStop(0, colorRgba);
  grad.addColorStop(0.65, colorRgba.replace(/[\d.]+\)$/, (m) => `${(parseFloat(m) * 0.42).toFixed(3)})`));
  grad.addColorStop(1, `rgba(255, 248, 230, ${fadeAlpha})`);
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.moveTo(xTop - topW * 0.5, yTop);
  ctx.lineTo(xTop + topW * 0.5, yTop);
  ctx.lineTo(xBot + botW * 0.5, yBot);
  ctx.lineTo(xBot - botW * 0.5, yBot);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

/**
 * Draw tactile drifting paper-cutout dust motes / light specks.
 */
export function drawFloatingMotes(ctx, width, height, sec, {
  count = 28,
  color = 'rgba(255, 244, 214, 0.45)',
  seed = 101,
  speedY = -12,
  scaleR = 1,
} = {}) {
  const rng = mulberry32(seed);
  ctx.save();
  ctx.fillStyle = color;
  for (let i = 0; i < count; i++) {
    const bx = rng() * width;
    const by = rng() * height;
    const r = (1.6 + rng() * 3.2) * scaleR;
    const ph = rng() * Math.PI * 2;
    const spd = 0.6 + rng() * 0.9;
    const x = (bx + Math.sin(sec * 0.7 * spd + ph) * 26 * scaleR + width) % width;
    const y = (by + sec * speedY * spd * scaleR + height * 4) % height;
    ctx.globalAlpha = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(sec * 1.4 + ph));
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/**
 * Unified Full-Frame Paper-Craft Finish Pass:
 *   - Organic cotton-paper grain tiled seamlessly via `soft-light`
 *   - Subtle warm/cool studio edge vignette framing the shadow-box
 */
export function applyPaperFinishPass(ctx, width, height, {
  grainAlpha = 0.22,
  vignetteAlpha = 0.36,
  warmTint = null,
} = {}) {
  const tile = getPaperGrainCanvas();
  if (tile) {
    ctx.save();
    ctx.globalCompositeOperation = 'soft-light';
    ctx.globalAlpha = grainAlpha;
    const pat = ctx.createPattern(tile, 'repeat');
    if (pat) {
      ctx.fillStyle = pat;
      ctx.fillRect(0, 0, width, height);
    }
    ctx.restore();
  }

  if (warmTint) {
    ctx.save();
    ctx.globalCompositeOperation = 'multiply';
    ctx.fillStyle = warmTint;
    ctx.fillRect(0, 0, width, height);
    ctx.restore();
  }

  if (vignetteAlpha > 0.01) {
    ctx.save();
    const cx = width * 0.5;
    const cy = height * 0.48;
    const rad = Math.hypot(width, height) * 0.58;
    const vg = ctx.createRadialGradient(cx, cy, rad * 0.48, cx, cy, rad);
    vg.addColorStop(0, 'rgba(6, 9, 16, 0)');
    vg.addColorStop(1, `rgba(6, 9, 16, ${vignetteAlpha})`);
    ctx.fillStyle = vg;
    ctx.fillRect(0, 0, width, height);
    ctx.restore();
  }
}

/**
 * Compute smooth 2.5D Shadow-Box camera motion (gentle pan + subtle zoom + calm breathing).
 */
export function evaluateDioramaCamera(payload, sec, dur) {
  const p = clamp(dur > 0 ? sec / dur : 0, 0, 1);
  const eased = easeInOutCubic(p);
  const move = String(payload?.cameraMove || 'slow-push').toLowerCase();
  let zoom = 1.0;
  let panX = 0; // -1..+1 normalized shift
  let panY = 0;

  if (move === 'slow-push') {
    zoom = lerp(1.0, 1.075, eased);
    panY = lerp(0.0, -0.02, eased);
  } else if (move === 'slow-pull') {
    zoom = lerp(1.09, 1.0, eased);
  } else if (move === 'tilt-down-reveal') {
    zoom = lerp(1.06, 1.02, eased);
    panY = lerp(-0.10, 0.08, eased);
  } else if (move === 'pan-right') {
    zoom = 1.05;
    panX = lerp(-0.06, 0.06, eased);
  } else if (move === 'pan-left') {
    zoom = 1.05;
    panX = lerp(0.06, -0.06, eased);
  } else if (move === 'dramatic-close') {
    zoom = lerp(1.02, 1.14, eased);
    panY = lerp(0.02, -0.04, eased);
  } else {
    zoom = lerp(1.0, 1.04, eased);
  }

  return { zoom, panX, panY, progress: p };
}

/**
 * Apply 2.5D parallax transform for a given depth plane (`depth`: 0.0 far sky -> 1.0 hero -> 1.45 foreground).
 */
export function withParallaxPlane(ctx, width, height, cam, depth, drawFn) {
  ctx.save();
  const z = 1 + (cam.zoom - 1) * (0.55 + depth * 0.45);
  const dx = -cam.panX * width * 0.35 * depth;
  const dy = -cam.panY * height * 0.35 * depth;
  ctx.translate(width * 0.5 + dx, height * 0.5 + dy);
  ctx.scale(z, z);
  ctx.translate(-width * 0.5, -height * 0.5);
  drawFn(ctx);
  ctx.restore();
}
