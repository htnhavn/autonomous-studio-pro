/**
 * @file paper_diorama_compositor.mjs
 * @description Studio Paper-Craft Diorama Engine (v35.0) — Pure 100% Vector SVG 2.5D Shadow-Box Compositor.
 *
 * ZERO AI bitmap images. ZERO JS `fillRect` clipart. ZERO Python GoAnimate dolls!
 * Takes real borderless SVG artwork authored by Helium SVG Artist (`paper-diorama-svg.v1` + `paper-cutout-actor.v1`):
 *   1. Isolates & rasterizes each Z-plane `<g id="layer-*">` of a diorama SVG at oversampled resolution.
 *   2. Composites planes in true back-to-front Z-order with REAL directional cardstock drop-shadows cast
 *      onto the plane behind + smooth 2.5D parallax camera motion (`slow-push`, `tilt-down-reveal`, `pan-right`, `dramatic-close`).
 *   3. Animates any `<g id="layer-prop-*">` organically (`bob`, `sway`, `spin`, `pulse`, `crack-reveal`, `drain-down`, `rise-up`, `slide-right`, `slide-left`).
 *   4. Sandwiches borderless SVG cutout actors BETWEEN `layer-mid` and `layer-foreground` (TRUE foreground occlusion!)
 *      with 82/18 calm grounded pose-cutout swaps, 120ms face-before-body lead, psychological blinks, and lip-sync!
 *   5. Unifies the entire frame with fine cotton-paper fiber grain, volumetric light shafts, floating dust motes,
 *      and soft studio shadow-box vignette!
 */

import fs from 'node:fs';
import path from 'node:path';
import {
  applyPaperFinishPass,
  clamp,
  drawFloatingMotes,
  drawVolumetricBeam,
  easeInOutCubic,
  easeOutBack,
  easeOutCubic,
  evaluateDioramaCamera,
  getColorScript,
  lerp,
  setPaperCanvasFactory,
  withParallaxPlane,
} from './paper_craft_engine.mjs';

let _createCanvas = null;
let _loadImage = null;

export function initPaperCanvasRuntime({ createCanvas, loadImage }) {
  _createCanvas = createCanvas;
  _loadImage = loadImage;
  setPaperCanvasFactory(createCanvas);
}
import {
  FACE_LEAD_SEC,
  evaluateBlinkProgress,
  evaluateMouthState,
  normalizeExpression,
} from './facial_logic.mjs';

const DIORAMA_CACHE = new Map();
const CUTOUT_ACTOR_CACHE = new Map();

function hashSeed(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function parseSvgAttr(raw, name) {
  const m = new RegExp(`\\b${name}\\s*=\\s*["']([^"']+)["']`, 'i').exec(raw.slice(0, 800));
  return m ? m[1] : null;
}

function parseViewBox(raw) {
  const m = /viewBox\s*=\s*["']\s*([\d.-]+)[\s,]+([\d.-]+)[\s,]+([\d.-]+)[\s,]+([\d.-]+)\s*["']/i.exec(raw);
  if (!m) return { x: 0, y: 0, w: 1920, h: 1080 };
  return { x: parseFloat(m[1]), y: parseFloat(m[2]), w: parseFloat(m[3]), h: parseFloat(m[4]) };
}

/**
 * Extract top-level / named `<g id="...">` specs with optional `data-depth`, `data-anim`, `data-pivot`.
 */
function extractNamedGroups(rawSvg) {
  const groups = [];
  const rx = /<g\b([^>]*)>/gi;
  let m;
  while ((m = rx.exec(rawSvg)) !== null) {
    const attrs = m[1];
    const idM = /\bid\s*=\s*["']([^"']+)["']/i.exec(attrs);
    if (!idM) continue;
    const id = idM[1];
    const depthM = /\bdata-depth\s*=\s*["']([\d.-]+)["']/i.exec(attrs);
    const animM = /\bdata-anim\s*=\s*["']([^"']+)["']/i.exec(attrs);
    const pivM = /\bdata-pivot\s*=\s*["']\s*([\d.-]+)[\s,]+([\d.-]+)\s*["']/i.exec(attrs);
    groups.push({
      id,
      depth: depthM ? parseFloat(depthM[1]) : null,
      anim: animM ? animM[1] : null,
      pivot: pivM ? { x: parseFloat(pivM[1]), y: parseFloat(pivM[2]) } : null,
    });
  }
  return groups;
}

function isolateLayerSvg(rawSvg, keepId, siblingIds) {
  return rawSvg.replace(/<g\b([^>]*)>/gi, (full, attrs) => {
    const idM = /\bid\s*=\s*["']([^"']+)["']/i.exec(attrs);
    if (!idM) return full;
    const id = idM[1];
    if (!siblingIds.has(id)) return full;
    const cleaned = attrs
      .replace(/\bdisplay\s*=\s*["'][^"']*["']/gi, '')
      .replace(/\bstyle\s*=\s*["'][^"']*display\s*:\s*none[^"']*["']/gi, '');
    return id === keepId ? `<g${cleaned} display="inline">` : `<g${cleaned} display="none">`;
  });
}

async function rasterizeSvgLayer(svgMarkup, vb, outW, outH) {
  const normalized = svgMarkup.replace(/<svg\b([^>]*)>/i, (_f, attrs) => {
    const stripped = attrs
      .replace(/\bwidth\s*=\s*["'][^"']*["']/gi, '')
      .replace(/\bheight\s*=\s*["'][^"']*["']/gi, '');
    return `<svg${stripped} width="${outW}" height="${outH}">`;
  });
  const img = await _loadImage(Buffer.from(normalized, 'utf8'));
  const canvas = _createCanvas(outW, outH);
  const ctx = canvas.getContext('2d');
  ctx.drawImage(img, 0, 0, outW, outH);
  return canvas;
}

/**
 * Load and cache a layered `paper-diorama-svg.v1` SVG at target render resolution.
 */
export async function loadPaperDioramaSvg(svgPath, targetW, targetH) {
  const abs = path.resolve(svgPath);
  const stat = fs.statSync(abs);
  const key = `${abs}:${stat.mtimeMs}:${targetW}x${targetH}`;
  if (DIORAMA_CACHE.has(key)) return DIORAMA_CACHE.get(key);

  const raw = fs.readFileSync(abs, 'utf8');
  const vb = parseViewBox(raw);
  const colorScriptName = parseSvgAttr(raw, 'data-color-script') || 'gilded_institution';
  const allGroups = extractNamedGroups(raw).filter((g) => g.id.startsWith('layer-'));
  const layerIds = new Set(allGroups.map((g) => g.id));

  const defaultDepth = (id) => {
    if (id === 'layer-sky') return 0.0;
    if (id === 'layer-far') return 0.25;
    if (id === 'layer-mid') return 0.55;
    if (id === 'layer-foreground') return 1.35;
    if (id.startsWith('layer-prop-')) return 0.80;
    return 0.60;
  };

  // Rasterize each layer at slightly oversized canvas (1.16x) so 2.5D parallax zoom/pan stays razor sharp!
  const rw = Math.round(targetW * 1.12);
  const rh = Math.round(targetH * 1.12);
  const layers = await Promise.all(
    allGroups.map(async (g) => {
      const isolated = isolateLayerSvg(raw, g.id, layerIds);
      const canvas = await rasterizeSvgLayer(isolated, vb, rw, rh);
      return {
        id: g.id,
        depth: g.depth !== null ? g.depth : defaultDepth(g.id),
        anim: g.anim,
        pivot: g.pivot || { x: vb.w * 0.5, y: vb.h * 0.5 },
        canvas,
      };
    }),
  );

  // If SVG had no `layer-*` groups, rasterize whole image as a single mid layer
  if (layers.length === 0) {
    const canvas = await rasterizeSvgLayer(raw, vb, rw, rh);
    layers.push({ id: 'layer-mid', depth: 0.5, anim: null, pivot: { x: vb.w * 0.5, y: vb.h * 0.5 }, canvas });
  }

  layers.sort((a, b) => a.depth - b.depth);
  const entry = { vb, colorScriptName, layers, rw, rh };
  DIORAMA_CACHE.set(key, entry);
  return entry;
}

/**
 * Load and cache a borderless `paper-cutout-actor.v1` SVG (pre-rasterized pose + expression layers!).
 */
export async function loadPaperCutoutActorSvg(svgPath) {
  const abs = path.resolve(svgPath);
  const stat = fs.statSync(abs);
  const key = `${abs}:${stat.mtimeMs}`;
  if (CUTOUT_ACTOR_CACHE.has(key)) return CUTOUT_ACTOR_CACHE.get(key);

  const raw = fs.readFileSync(abs, 'utf8');
  const vb = parseViewBox(raw);
  const lidColor = parseSvgAttr(raw, 'data-lid-color') || '#E6C2A3';
  const archetype = parseSvgAttr(raw, 'data-archetype') || 'paper-person';
  const groups = extractNamedGroups(raw);
  const slotIds = new Set(
    groups
      .map((g) => g.id)
      .filter((id) =>
        id === 'actor-body' || id === 'actor-head' || id === 'mouth-talk' ||
        id.startsWith('pose-') || id.startsWith('expr-')
      ),
  );

  const rw = Math.round(vb.w * 2);
  const rh = Math.round(vb.h * 2);
  const parts = {};
  await Promise.all(
    [...slotIds].map(async (id) => {
      const isolated = isolateLayerSvg(raw, id, slotIds);
      parts[id] = await rasterizeSvgLayer(isolated, vb, rw, rh);
    }),
  );

  const entry = { vb, lidColor, archetype, parts, rw, rh };
  CUTOUT_ACTOR_CACHE.set(key, entry);
  return entry;
}

const EXPR_FALLBACK_ORDER = {
  neutral: ['expr-neutral', 'expr-explaining'],
  calm: ['expr-explaining', 'expr-neutral'],
  explaining: ['expr-explaining', 'expr-neutral'],
  skeptic: ['expr-skeptic', 'expr-neutral'],
  worried: ['expr-worried', 'expr-despair', 'expr-neutral'],
  serious: ['expr-neutral', 'expr-skeptic', 'expr-worried'],
  smug: ['expr-smug', 'expr-explaining'],
  happy: ['expr-explaining', 'expr-smug'],
  shock: ['expr-shock', 'expr-worried'],
  panic: ['expr-shock', 'expr-worried'],
  angry: ['expr-worried', 'expr-skeptic', 'expr-neutral'],
  despair: ['expr-despair', 'expr-worried'],
};

const POSE_TO_CUTOUT = {
  'idle-grounded': 'pose-poise',
  poise: 'pose-poise',
  'arms-crossed': 'pose-poise',
  'hand-on-hip': 'pose-poise',
  present: 'pose-present',
  'point-accuse': 'pose-present',
  'point-chart-high': 'pose-present',
  'brag-arms-wide': 'pose-present',
  'point-up-eureka': 'pose-present',
  'think-chin': 'pose-think',
  think: 'pose-think',
  'skeptic-tilt': 'pose-think',
  'read-clipboard': 'pose-think',
  despair: 'pose-despair',
  'facepalm-despair': 'pose-despair',
  'shock-freeze': 'pose-despair',
  'panic-hands-up': 'pose-despair',
};

function drawPaperCutoutActor(ctx, actorRig, actSpec, { width, height, sec, captionWords, shadowColor }) {
  const scaleR = width / 1920;
  const seed = hashSeed(String(actSpec.id || actSpec.svgKey || 'actor'));
  const poses = [...(actSpec.poses || [])].sort((a, b) => Number(a.atSec ?? 0) - Number(b.atSec ?? 0));

  // Evaluate pose (current beat) & expression (120ms face-before-body lead!)
  let curKf = poses[0] || {};
  let prevKf = null;
  for (let i = 0; i < poses.length; i++) {
    if (sec >= Number(poses[i].atSec ?? 0)) {
      prevKf = i > 0 ? poses[i - 1] : null;
      curKf = poses[i];
    }
  }
  const faceSec = sec + FACE_LEAD_SEC;
  let faceKf = poses[0] || {};
  let prevFaceKf = null;
  for (let i = 0; i < poses.length; i++) {
    if (faceSec >= Number(poses[i].atSec ?? 0)) {
      prevFaceKf = i > 0 ? poses[i - 1] : null;
      faceKf = poses[i];
    }
  }

  const rawPose = curKf.pose || actSpec.pose || 'pose-poise';
  const poseKey = actorRig.parts[rawPose] ? rawPose : (POSE_TO_CUTOUT[rawPose] || 'pose-poise');
  const normExpr = normalizeExpression(faceKf.expression || actSpec.expression || 'neutral');
  const prevExpr = prevFaceKf ? normalizeExpression(prevFaceKf.expression || actSpec.expression || 'neutral') : null;
  const swapSec = prevFaceKf ? Number(faceKf.atSec ?? 0) - FACE_LEAD_SEC : null;

  const exprCands = EXPR_FALLBACK_ORDER[normExpr] || ['expr-neutral'];
  let exprPart = null;
  for (const k of exprCands) {
    if (actorRig.parts[k]) { exprPart = actorRig.parts[k]; break; }
  }
  const posePart = actorRig.parts[poseKey] || actorRig.parts['pose-poise'];
  const bodyPart = actorRig.parts['actor-body'];
  const headPart = actorRig.parts['actor-head'];
  const mouthTalkPart = actorRig.parts['mouth-talk'];

  const speaking = Boolean(curKf.speaking ?? actSpec.speaking);
  const { mouthOpen, mouthEnergy } = evaluateMouthState(sec, captionWords, speaking);
  const blinkProgress = evaluateBlinkProgress({ sec, seed, expr: normExpr, swapSec, prevExpr, turnSec: null });

  // Smooth cardboard pop-up entry + 82/18 calm grounded breathing (ZERO hyperactivity!)
  const enterDelay = Number(actSpec.enterAtSec ?? 0);
  const enterDur = Number(actSpec.enterDurSec ?? 0.42);
  const enterRaw = enterDur > 0 ? clamp((sec - enterDelay) / enterDur, 0, 1) : 1;
  const enterE = actSpec.enterStyle === 'none' ? 1 : easeOutBack(enterRaw, 0.72);
  if (sec < enterDelay) return;

  // Subtle paper-cutout tilt pop on pose swap (South Park / TED-Ed tactile snap!)
  const dtPose = prevKf ? Math.max(0, sec - Number(curKf.atSec ?? 0)) : 99;
  const swapPop = dtPose < 0.24 ? Math.sin((dtPose / 0.24) * Math.PI) : 0;

  const breathe = Math.sin(sec * 1.28 + seed * 0.11);
  const xPct = Number(curKf.xPct ?? actSpec.xPct ?? 26);
  const bottomPx = Number(curKf.bottomPx ?? actSpec.bottomPx ?? 110);
  const hPx = Number(actSpec.heightPx ?? 560) * Number(curKf.scale ?? actSpec.scale ?? 1.0) * scaleR;
  const wPx = hPx * (actorRig.vb.w / actorRig.vb.h);
  const flipX = Boolean(curKf.flipX ?? actSpec.flipX ?? false);

  const cx = (xPct / 100) * width;
  const yBottom = height - bottomPx * scaleR + (1 - enterE) * 90 * scaleR;
  const tiltRad =
    breathe * 0.011 +
    swapPop * (flipX ? -0.025 : 0.025) +
    (speaking ? mouthEnergy * 0.014 * Math.sin(sec * 4.5 + seed) : 0);
  const squashX = 1 + swapPop * 0.024;
  const squashY = 1 - swapPop * 0.020;

  ctx.save();
  ctx.translate(cx, yBottom + breathe * 1.8 * scaleR);
  ctx.rotate(tiltRad);
  ctx.scale((flipX ? -1 : 1) * squashX, squashY);

  // Real physical cardstock drop shadow cast onto the diorama plane behind the actor!
  ctx.shadowColor = shadowColor;
  ctx.shadowBlur = 22 * scaleR;
  ctx.shadowOffsetX = (flipX ? -10 : 10) * scaleR;
  ctx.shadowOffsetY = 14 * scaleR;

  const dx = -wPx * 0.5;
  const dy = -hPx;
  if (bodyPart) ctx.drawImage(bodyPart, dx, dy, wPx, hPx);

  // Disable shadow for interior overlaid facial/pose layers so no double-shadow halo appears
  ctx.shadowColor = 'transparent';
  ctx.shadowBlur = 0;
  ctx.shadowOffsetX = 0;
  ctx.shadowOffsetY = 0;

  if (headPart) ctx.drawImage(headPart, dx, dy, wPx, hPx);
  if (exprPart) ctx.drawImage(exprPart, dx, dy, wPx, hPx);
  if (mouthOpen && mouthTalkPart) ctx.drawImage(mouthTalkPart, dx, dy, wPx, hPx);
  if (posePart) ctx.drawImage(posePart, dx, dy, wPx, hPx);

  // Subtle blink dim/overlay for living presence without ugly ovals
  if (blinkProgress > 0.65 && headPart) {
    ctx.save();
    ctx.fillStyle = actorRig.lidColor;
    ctx.globalAlpha = clamp((blinkProgress - 0.5) * 2, 0, 0.92);
    // Archetype-aware subtle blink bar aligned with 3/4 eyes region
    const isBird = actorRig.archetype.includes('bird') || actorRig.archetype.includes('duck');
    const ey = dy + hPx * (isBird ? 0.25 : 0.205);
    const ex = dx + wPx * (isBird ? 0.58 : 0.52);
    ctx.beginPath();
    ctx.roundRect(ex - wPx * 0.14, ey - hPx * 0.012, wPx * 0.28, hPx * 0.026, hPx * 0.01);
    ctx.fill();
    ctx.restore();
  }

  ctx.restore();
}

/**
 * Draw animated prop layer with crisp tactile shadow-box depth.
 */
function drawAnimatedPropLayer(ctx, layer, { width, height, sec, dur, scaleR, shadowColor, propOverrides }) {
  const ov = (propOverrides && propOverrides[layer.id]) || {};
  const anim = String(ov.anim || layer.anim || 'bob').toLowerCase();
  const progress = clamp(dur > 0 ? sec / dur : 0, 0, 1);

  ctx.save();
  if (layer.depth > 0.05) {
    ctx.shadowColor = shadowColor;
    ctx.shadowBlur = (10 + layer.depth * 14) * scaleR;
    ctx.shadowOffsetX = (4 + layer.depth * 6) * scaleR;
    ctx.shadowOffsetY = (6 + layer.depth * 9) * scaleR;
  }

  const px = (layer.pivot.x / 1920) * width;
  const py = (layer.pivot.y / 1080) * height;
  const bleedX = -(width * 0.06);
  const bleedY = -(height * 0.06);
  const drawW = width * 1.12;
  const drawH = height * 1.12;

  if (anim === 'crack-reveal') {
    // Progressive vertical reveal of an iceberg fissure / tear!
    const frac = easeInOutCubic(clamp((sec - 0.5) / Math.max(0.8, dur * 0.72), 0, 1));
    ctx.beginPath();
    ctx.rect(0, 0, width, height * frac);
    ctx.clip();
    ctx.drawImage(layer.canvas, bleedX, bleedY, drawW, drawH);
  } else if (anim === 'drain-down') {
    // Smooth downward liquid/reserve drain inside gauge!
    const drainFrac = easeInOutCubic(clamp((sec - 0.35) / Math.max(0.8, dur * 0.78), 0, 1));
    const shiftY = drainFrac * height * 0.24;
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, height * 0.18 + shiftY, width, height * 0.82);
    ctx.clip();
    ctx.drawImage(layer.canvas, bleedX, bleedY + shiftY * 0.55, drawW, drawH);
    ctx.restore();
  } else if (anim === 'spin') {
    const degPerSec = Number(ov.degPerSec ?? 22);
    ctx.translate(px, py);
    ctx.rotate(((sec * degPerSec) * Math.PI) / 180);
    ctx.translate(-px, -py);
    ctx.drawImage(layer.canvas, bleedX, bleedY, drawW, drawH);
  } else if (anim === 'sway') {
    const ang = Math.sin(sec * 1.45) * 0.018;
    ctx.translate(px, py);
    ctx.rotate(ang);
    ctx.translate(-px, -py);
    ctx.drawImage(layer.canvas, bleedX, bleedY, drawW, drawH);
  } else if (anim === 'slide-right') {
    const dx = Math.sin(progress * Math.PI) * 34 * scaleR + progress * 22 * scaleR;
    ctx.drawImage(layer.canvas, bleedX + dx, bleedY, drawW, drawH);
  } else if (anim === 'slide-left') {
    const dx = -(progress * 38 * scaleR);
    ctx.drawImage(layer.canvas, bleedX + dx, bleedY, drawW, drawH);
  } else if (anim === 'rise-up') {
    const dy = (1 - easeOutCubic(clamp(sec / Math.max(0.6, dur * 0.45), 0, 1))) * 60 * scaleR;
    ctx.drawImage(layer.canvas, bleedX, bleedY + dy, drawW, drawH);
  } else if (anim === 'pulse') {
    const s = 1 + Math.sin(sec * 3.2) * 0.018;
    ctx.translate(px, py);
    ctx.scale(s, s);
    ctx.translate(-px, -py);
    ctx.drawImage(layer.canvas, bleedX, bleedY, drawW, drawH);
  } else if (anim === 'none') {
    ctx.drawImage(layer.canvas, bleedX, bleedY, drawW, drawH);
  } else {
    // Gentle tactile paper bob/float
    const dy = Math.sin(sec * 1.65 + layer.depth * 3) * 6.5 * scaleR;
    const dx = Math.cos(sec * 1.1 + layer.depth * 2) * 4.0 * scaleR;
    ctx.drawImage(layer.canvas, bleedX + dx, bleedY + dy, drawW, drawH);
  }

  ctx.restore();
}

/**
 * Draw crisp tactile editorial metric/callout card overlaid cleanly on the diorama (Vietnamese-safe!).
 */
function drawPaperCallout(ctx, callout, { width, height, sec, scaleR, palette }) {
  if (!callout || !callout.value) return;
  const appear = Number(callout.atSec ?? 0.35);
  if (sec < appear) return;
  const t = easeOutBack(clamp((sec - appear) / 0.38, 0, 1), 0.9);
  const cx = (Number(callout.xPct ?? 74) / 100) * width;
  const cy = (Number(callout.yPct ?? 26) / 100) * height;
  const bw = Number(callout.widthPx ?? 360) * scaleR;
  const bh = Number(callout.heightPx ?? 126) * scaleR;

  // Optional live animated counter (e.g. 92% -> 4%)
  let displayVal = String(callout.value);
  if (Number.isFinite(callout.fromNum) && Number.isFinite(callout.toNum)) {
    const dur = Math.max(0.5, Number(callout.countDurSec ?? 2.4));
    const p = easeInOutCubic(clamp((sec - appear) / dur, 0, 1));
    const cur = lerp(Number(callout.fromNum), Number(callout.toNum), p);
    const decimals = Number(callout.decimals ?? 0);
    displayVal = `${callout.prefix || ''}${cur.toFixed(decimals)}${callout.suffix || ''}`;
  }

  ctx.save();
  ctx.translate(cx, cy + (1 - t) * 18 * scaleR);
  ctx.scale(0.92 + t * 0.08, 0.92 + t * 0.08);
  ctx.globalAlpha = clamp((sec - appear) / 0.22, 0, 1);

  ctx.shadowColor = palette.shadow;
  ctx.shadowBlur = 24 * scaleR;
  ctx.shadowOffsetX = 8 * scaleR;
  ctx.shadowOffsetY = 12 * scaleR;
  ctx.fillStyle = callout.tone === 'alert' ? '#24131A' : '#FAF5EA';
  ctx.beginPath();
  ctx.roundRect(-bw * 0.5, -bh * 0.5, bw, bh, 14 * scaleR);
  ctx.fill();

  ctx.shadowColor = 'transparent';
  // Top accent tape strip
  ctx.fillStyle = callout.tone === 'alert' ? palette.alert : palette.accent;
  ctx.beginPath();
  ctx.roundRect(-bw * 0.5, -bh * 0.5, bw, 8 * scaleR, [14 * scaleR, 14 * scaleR, 0, 0]);
  ctx.fill();

  const inkMain = callout.tone === 'alert' ? '#FAF5EA' : '#182233';
  const inkSub = callout.tone === 'alert' ? '#F6A5A5' : '#53627A';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  if (callout.label) {
    ctx.fillStyle = inkSub;
    ctx.font = `700 ${Math.round(18 * scaleR)}px Inter, "DejaVu Sans", sans-serif`;
    ctx.fillText(String(callout.label).toUpperCase(), -bw * 0.5 + 22 * scaleR, -bh * 0.5 + 22 * scaleR, bw - 44 * scaleR);
  }
  ctx.fillStyle = callout.tone === 'alert' ? palette.alert : inkMain;
  ctx.font = `900 ${Math.round(46 * scaleR)}px Inter, "DejaVu Sans", sans-serif`;
  ctx.fillText(displayVal, -bw * 0.5 + 22 * scaleR, -bh * 0.5 + 50 * scaleR, bw - 44 * scaleR);

  ctx.restore();
}

/**
 * Render one complete frame of a `paper_diorama_stage` shot!
 */
export function renderPaperDioramaFrame(ctx, {
  diorama,
  actorRigs,
  payload,
  width,
  height,
  sec,
  dur,
  captionWords,
}) {
  const scaleR = width / 1920;
  const palette = getColorScript(payload.colorScript || diorama.colorScriptName);
  const cam = evaluateDioramaCamera(payload, sec, dur);
  const actors = (payload.actors || []).filter((a) => a && typeof a === 'object');
  const propOverrides = payload.propAnimations || {};

  // Split diorama layers cleanly into back/mid (depth < 1.0) and foreground occlusion (depth >= 1.0)!
  const backAndMid = diorama.layers.filter((l) => l.depth < 1.0);
  const foreground = diorama.layers.filter((l) => l.depth >= 1.0);

  // 1. Render Sky, Far, Mid & Mid-Props with authentic 2.5D parallax & physical shadow-box cast shadows
  const bleedX = -(width * 0.06);
  const bleedY = -(height * 0.06);
  const drawW = width * 1.12;
  const drawH = height * 1.12;

  for (const layer of backAndMid) {
    withParallaxPlane(ctx, width, height, cam, layer.depth, () => {
      if (layer.id.startsWith('layer-prop-')) {
        drawAnimatedPropLayer(ctx, layer, { width, height, sec, dur, scaleR, shadowColor: palette.shadow, propOverrides });
      } else {
        ctx.save();
        if (layer.depth > 0.05) {
          ctx.shadowColor = palette.shadow;
          ctx.shadowBlur = (12 + layer.depth * 18) * scaleR;
          ctx.shadowOffsetX = (5 + layer.depth * 7) * scaleR;
          ctx.shadowOffsetY = (8 + layer.depth * 10) * scaleR;
        }
        ctx.drawImage(layer.canvas, bleedX, bleedY, drawW, drawH);
        ctx.restore();
      }
    });
  }

  // 2. Optional volumetric atmospheric light shaft (spotlight / sunbeams / underwater rays)
  if (payload.lighting === 'spotlight') {
    drawVolumetricBeam(ctx, width * 0.50, -20, width * 0.14, width * 0.50, height * 1.05, width * 0.62, 'rgba(247, 208, 138, 0.24)', 0);
  } else if (payload.lighting === 'sunbeams') {
    drawVolumetricBeam(ctx, width * 0.16, -20, width * 0.18, width * 0.44, height * 1.05, width * 0.42, 'rgba(255, 240, 198, 0.15)', 0);
    drawVolumetricBeam(ctx, width * 0.34, -20, width * 0.12, width * 0.66, height * 1.05, width * 0.32, 'rgba(255, 240, 198, 0.10)', 0);
  } else if (payload.lighting === 'underwater') {
    drawVolumetricBeam(ctx, width * 0.35, height * 0.22, width * 0.16, width * 0.26, height * 1.05, width * 0.38, 'rgba(130, 232, 245, 0.13)', 0);
    drawVolumetricBeam(ctx, width * 0.68, height * 0.22, width * 0.14, width * 0.78, height * 1.05, width * 0.34, 'rgba(130, 232, 245, 0.11)', 0);
  }

  // 3. Render Borderless SVG Cutout Actors at depth=0.92 (NATURALLY OCCLUDED behind `layer-foreground`!)
  if (actors.length > 0) {
    withParallaxPlane(ctx, width, height, cam, 0.92, () => {
      for (const act of actors) {
        const aid = String(act.id || act.svgKey || 'actor');
        const rig = actorRigs.get(aid);
        if (!rig) continue;
        drawPaperCutoutActor(ctx, rig, act, { width, height, sec, captionWords, shadowColor: palette.shadow });
      }
    });
  }

  // 4. Render Foreground Occlusion Layers (`layer-foreground` & near props, depth >= 1.0 — desks, balconies, waves, umbrellas!)
  for (const layer of foreground) {
    withParallaxPlane(ctx, width, height, cam, layer.depth, () => {
      if (layer.id.startsWith('layer-prop-')) {
        drawAnimatedPropLayer(ctx, layer, { width, height, sec, dur, scaleR, shadowColor: palette.shadow, propOverrides });
      } else {
        ctx.save();
        ctx.shadowColor = palette.shadow;
        ctx.shadowBlur = 28 * scaleR;
        ctx.shadowOffsetX = 0;
        ctx.shadowOffsetY = -10 * scaleR;
        ctx.drawImage(layer.canvas, bleedX, bleedY, drawW, drawH);
        ctx.restore();
      }
    });
  }

  // 5. Subtle floating paper dust motes / underwater bubbles
  if (payload.motes !== false) {
    drawFloatingMotes(ctx, width, height, sec, {
      count: payload.lighting === 'underwater' ? 32 : 22,
      color: payload.lighting === 'underwater' ? 'rgba(205, 248, 255, 0.36)' : 'rgba(255, 244, 214, 0.32)',
      seed: hashSeed(String(payload.dioramaSvg || 'diorama')),
      speedY: payload.lighting === 'underwater' ? -24 : -10,
      scaleR,
    });
  }

  // 6. Tactile editorial callout card(s) (crisp Vietnamese typography + optional live count!)
  const callouts = Array.isArray(payload.callouts) ? payload.callouts : (payload.callout ? [payload.callout] : []);
  for (const co of callouts) {
    drawPaperCallout(ctx, co, { width, height, sec, scaleR, palette });
  }

  // 7. Unified Tactile Cotton-Paper Grain + Studio Shadow-Box Vignette!
  applyPaperFinishPass(ctx, width, height, {
    grainAlpha: Number(payload.grainAlpha ?? 0.24),
    vignetteAlpha: Number(payload.vignetteAlpha ?? 0.36),
  });
}
