#!/usr/bin/env node
/**
 * @file skia_cinematic_compositor.mjs
 * @description Carbon Unified 2D Animation & Multi-Style Cinema Engine (v31.0).
 *
 * Unifies Vector Rigging + Analytical 2-Bone IK + Secondary Spring Physics + In-Process OpenBone
 * Weighted-Mesh/State-Machine + Kurzgesagt 5-Plane Parallax & Additive HDR Particles + Editorial
 * Charts/Cards + Unified Cinema Chrome (StampTitle, Transitions, KineticCaptions) on ONE native
 * Rust Skia (@napi-rs/canvas) surface piped directly into FFmpeg (h264_videotoolbox / libx264).
 *
 * Zero Chromium. Batch-persistent asset/rig cache across all shots in an episode.
 */

import { execFileSync, spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import { fileURLToPath, pathToFileURL } from 'node:url';
import {
  ACTION_LOOPS,
  JOINT_KEYS,
  POSE_PRESETS,
  applyProceduralActionLoop,
  clampJointsV34,
  drawActorEmblem,
  easeAnticipateOvershoot,
  getPoseEnergyTier,
  getPoseViewMode,
  resolveJoints,
} from './motion_library.mjs';
import {
  CANONICAL_EXPRESSIONS,
  LEGACY_FACE_MAP,
  drawMoodMouth,
  drawProceduralFaceV34,
  evaluateFacialState,
} from './facial_logic.mjs';
import { METAPHOR_PRESETS, drawVisualMetaphor } from './metaphor_stage.mjs';
import { SCENE_PRESETS, drawScenePreset } from './scenery_library.mjs';
import { applyPaperFinishPass } from './paper_craft_engine.mjs';
import {
  initPaperCanvasRuntime,
  loadPaperCutoutActorSvg,
  loadPaperDioramaSvg,
  renderPaperDioramaFrame,
} from './paper_diorama_compositor.mjs';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..', '..');
const TEXTURE_DIR = path.join(ROOT, 'packages', 'video-v5', 'public', 'textures');

// ---------------------------------------------------------------------------
// 1. Dynamic Module Loader (local node_modules OR global @openbone/cli)
// ---------------------------------------------------------------------------
function resolveModuleCandidates() {
  const roots = [
    path.join(ROOT, 'node_modules'),
    path.join(ROOT, 'packages', 'video-v5', 'node_modules'),
  ];
  if (process.env.OPENBONE_MODULES_DIR) roots.unshift(process.env.OPENBONE_MODULES_DIR);
  try {
    const npmPrefix = execFileSync('npm', ['prefix', '-g'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    if (npmPrefix) {
      roots.push(path.join(npmPrefix, 'lib', 'node_modules', '@openbone', 'cli', 'node_modules'));
      roots.push(path.join(npmPrefix, 'node_modules', '@openbone', 'cli', 'node_modules'));
      roots.push(path.join(npmPrefix, 'lib', 'node_modules'));
    }
  } catch {
    // ignore
  }
  const nvmDir = path.join(os.homedir(), '.nvm', 'versions', 'node');
  if (fs.existsSync(nvmDir)) {
    for (const ver of fs.readdirSync(nvmDir).sort().reverse()) {
      roots.push(path.join(nvmDir, ver, 'lib', 'node_modules', '@openbone', 'cli', 'node_modules'));
    }
  }
  return roots.filter((p) => fs.existsSync(p));
}

const MODULE_ROOTS = resolveModuleCandidates();

async function importEnginePkg(subpathCandidates) {
  for (const root of MODULE_ROOTS) {
    for (const sub of subpathCandidates) {
      const full = path.join(root, sub);
      if (fs.existsSync(full)) {
        return import(pathToFileURL(full).href);
      }
    }
  }
  throw new Error(`Missing engine package [${subpathCandidates.join(', ')}] across [${MODULE_ROOTS.join(', ')}]`);
}

const SkiaMod = await importEnginePkg(['@napi-rs/canvas/index.js']);
const { createCanvas, loadImage } = SkiaMod;
initPaperCanvasRuntime({ createCanvas, loadImage });

let OpenBoneCore = null;
let OpenBoneRender = null;
let OpenBoneRuntime = null;
try {
  OpenBoneCore = await importEnginePkg(['@openbone/core/dist/index.js']);
  OpenBoneRender = await importEnginePkg(['@openbone/render-canvas/dist/index.js']);
  OpenBoneRuntime = await importEnginePkg(['@openbone/runtime/dist/index.js']);
} catch {
  // OpenBone optional if only Skia is installed
}

// ---------------------------------------------------------------------------
// 2. Constants & Math / Kinematics / IK Primitives (36 poses x 12 actions = 432 animations in motion_library.mjs)
// ---------------------------------------------------------------------------
const EXPRESSION_IDS = {
  calm: 'face-calm',
  smug: 'face-smug',
  shock: 'face-shock',
  angry: 'face-angry',
};

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const lerp = (a, b, t) => a + (b - a) * t;
const easeOutCubic = (t) => { const x = clamp(t, 0, 1); return 1 - (1 - x) ** 3; };
const easeInOutQuad = (t) => { const x = clamp(t, 0, 1); return x < 0.5 ? 2 * x * x : 1 - ((-2 * x + 2) ** 2) / 2; };
const easeInOutCubic = (t) => { const x = clamp(t, 0, 1); return x < 0.5 ? 4 * x ** 3 : 1 - ((-2 * x + 2) ** 3) / 2; };
const easeOutBack = (t, overshoot = 1.42) => {
  const x = clamp(t, 0, 1);
  const c3 = overshoot + 1;
  return 1 + c3 * ((x - 1) ** 3) + overshoot * ((x - 1) ** 2);
};

function hashSeed(str) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h >>> 0;
}

/**
 * Analytical 2-Bone IK Solver in SVG rest-pose viewBox coordinates.
 * Given rest pivots A (shoulder/hip), B (elbow/knee), C (hand/ankle) and target T,
 * returns exact delta angles (deg) { upperDeg, lowerDeg } to reach T smoothly.
 */
function solveTwoBoneIK(ax, ay, bx, by, cx, cy, tx, ty, bendSign = 1) {
  const l1 = Math.hypot(bx - ax, by - ay);
  const l2 = Math.hypot(cx - bx, cy - by);
  if (l1 < 1e-3 || l2 < 1e-3) return { upperDeg: 0, lowerDeg: 0 };

  const restUpperRad = Math.atan2(by - ay, bx - ax);
  const restLowerOffsetRad = Math.atan2(cy - by, cx - bx) - restUpperRad;

  const dx = tx - ax;
  const dy = ty - ay;
  const dist = clamp(Math.hypot(dx, dy), Math.abs(l1 - l2) + 0.5, (l1 + l2) * 0.998);
  const targetAngle = Math.atan2(dy, dx);

  const cosA = clamp((l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist), -1, 1);
  const cosB = clamp((l1 * l1 + l2 * l2 - dist * dist) / (2 * l1 * l2), -1, 1);
  const angleA = Math.acos(cosA);
  const angleB = Math.acos(cosB);

  const worldUpper = targetAngle - bendSign * angleA;
  const bendOffset = bendSign * (Math.PI - angleB);

  const upperDelta = ((worldUpper - restUpperRad) * 180) / Math.PI;
  const lowerDelta = ((bendOffset - restLowerOffsetRad) * 180) / Math.PI;
  return {
    upperDeg: ((upperDelta + 540) % 360) - 180,
    lowerDeg: ((lowerDelta + 540) % 360) - 180,
  };
}

// ---------------------------------------------------------------------------
// 3. Zero-DOM High-Speed SVG Puppet Limb Decomposer & Trimmed Sprite Cache
// ---------------------------------------------------------------------------
const PUPPET_CACHE = new Map();
const IMAGE_CACHE = new Map();
const PAPER_TILE_CACHE = new Map();
const GLOW_SPRITE_CACHE = new Map();
const OBONE_SESSION_CACHE = new Map();

function extractViewBox(svgText) {
  const m = /viewBox\s*=\s*["']([^"']+)["']/i.exec(svgText);
  if (m) {
    const nums = m[1].trim().split(/[\s,]+/).map(Number);
    if (nums.length === 4 && nums.every(Number.isFinite)) {
      return { x: nums[0], y: nums[1], w: nums[2], h: nums[3] };
    }
  }
  return { x: 0, y: 0, w: 400, h: 520 };
}

function extractPivotsAndOrder(svgText) {
  const pivots = {};
  const tagRe = /<g\b([^>]*)>/gi;
  let m;
  const orderedIds = [];
  while ((m = tagRe.exec(svgText)) !== null) {
    const attrs = m[1];
    const idM = /\bid\s*=\s*["']([^"']+)["']/i.exec(attrs);
    if (!idM) continue;
    const id = idM[1];
    orderedIds.push(id);
    const pvM = /\bdata-pivot\s*=\s*["']([^"']+)["']/i.exec(attrs);
    if (pvM) {
      const parts = pvM[1].split(',').map((s) => Number(s.trim()));
      if (parts.length === 2 && Number.isFinite(parts[0]) && Number.isFinite(parts[1])) {
        pivots[id] = { x: parts[0], y: parts[1] };
      }
    }
  }
  return { pivots, orderedIds };
}

const KNOWN_ARTICULATED_SLOTS = [
  'coat-lining-back',
  'thigh-l', 'shin-l',
  'thigh-r', 'shin-r',
  'head-base',
  'face-calm', 'face-smug', 'face-shock', 'face-angry',
  'mouth-closed', 'mouth-open',
  'torso',
  'upper-arm-l', 'forearm-l',
  'upper-arm-r', 'forearm-r',
];

/**
 * Isolate a single leaf slot in the SVG by setting `display="none"` on all other leaf slots
 * while preserving the entire ancestor `<g>` style/transform chain and `<defs>` intact!
 */
function isolateSlotSvg(rawSvg, keepSlotId, allLeafSlots) {
  return rawSvg.replace(/<g\b([^>]*)>/gi, (full, attrs) => {
    const idM = /\bid\s*=\s*["']([^"']+)["']/i.exec(attrs);
    if (!idM) return full;
    const id = idM[1];
    if (!allLeafSlots.has(id)) {
      // Ensure container ancestors are visible
      const cleaned = attrs.replace(/\bdisplay\s*=\s*["'][^"']*["']/gi, '');
      return `<g${cleaned}>`;
    }
    const cleaned = attrs.replace(/\bdisplay\s*=\s*["'][^"']*["']/gi, '');
    if (id === keepSlotId) {
      return `<g${cleaned} display="inline">`;
    }
    return `<g${cleaned} display="none">`;
  });
}

/**
 * Rasterize an isolated SVG slot at oversampled resolution (`scale=2`) and trim to its
 * tight non-zero alpha bounding box in viewBox coordinates `{ canvas, vx, vy, vw, vh }`!
 */
async function rasterizeTrimmedSlot(slotSvg, vb, oversample = 2) {
  const rw = Math.max(16, Math.round(vb.w * oversample));
  const rh = Math.max(16, Math.round(vb.h * oversample));
  const normalizedSvg = slotSvg.replace(/<svg\b([^>]*)>/i, (_f, attrs) => {
    const stripped = attrs
      .replace(/\bwidth\s*=\s*["'][^"']*["']/gi, '')
      .replace(/\bheight\s*=\s*["'][^"']*["']/gi, '');
    return `<svg${stripped} width="${rw}" height="${rh}">`;
  });
  const img = await loadImage(Buffer.from(normalizedSvg, 'utf8'));
  const scratch = createCanvas(rw, rh);
  const sctx = scratch.getContext('2d');
  sctx.drawImage(img, 0, 0, rw, rh);
  const data = scratch.data();

  let minX = rw, minY = rh, maxX = -1, maxY = -1;
  for (let y = 0; y < rh; y++) {
    const rowOff = y * rw * 4;
    for (let x = 0; x < rw; x++) {
      if (data[rowOff + x * 4 + 3] > 2) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }
  if (maxX < minX || maxY < minY) return null;

  const pad = 2;
  minX = Math.max(0, minX - pad);
  minY = Math.max(0, minY - pad);
  maxX = Math.min(rw - 1, maxX + pad);
  maxY = Math.min(rh - 1, maxY + pad);
  const tw = maxX - minX + 1;
  const th = maxY - minY + 1;

  const trimmed = createCanvas(tw, th);
  trimmed.getContext('2d').drawImage(scratch, minX, minY, tw, th, 0, 0, tw, th);

  return {
    canvas: trimmed,
    vx: vb.x + minX / oversample,
    vy: vb.y + minY / oversample,
    vw: tw / oversample,
    vh: th / oversample,
  };
}

async function loadPuppetRig(svgPath) {
  const abs = path.resolve(svgPath);
  const stat = fs.statSync(abs);
  const cacheKey = `${abs}:${stat.mtimeMs}`;
  if (PUPPET_CACHE.has(cacheKey)) return PUPPET_CACHE.get(cacheKey);

  const rawSvg = fs.readFileSync(abs, 'utf8');
  const vb = extractViewBox(rawSvg);
  const { pivots, orderedIds } = extractPivotsAndOrder(rawSvg);
  const presentSlots = KNOWN_ARTICULATED_SLOTS.filter((id) => orderedIds.includes(id));

  // If this SVG is not a structured `svg-puppet-rig.v1` character, load as a crisp static vector sprite
  if (presentSlots.length < 6 || !orderedIds.includes('upper-body')) {
    const whole = await rasterizeTrimmedSlot(rawSvg, vb, 2);
    const fallbackRig = { isArticulated: false, vb, pivots, whole, rawSvg };
    PUPPET_CACHE.set(cacheKey, fallbackRig);
    return fallbackRig;
  }

  const leafSet = new Set(presentSlots);
  const parts = {};
  await Promise.all(
    presentSlots.map(async (slotId) => {
      const isolated = isolateSlotSvg(rawSvg, slotId, leafSet);
      parts[slotId] = await rasterizeTrimmedSlot(isolated, vb, 2);
    }),
  );

  // Preserve exact DOM draw order inside `upper-body` (e.g. `head` before `torso` in royal_tailor.svg!)
  const upperChildrenOrder = ['head', 'torso', 'arm-l', 'arm-r'].sort(
    (a, b) => orderedIds.indexOf(a) - orderedIds.indexOf(b),
  );

  const normPivots = {
    'puppet-root': pivots['puppet-root'] || { x: 200, y: 485 },
    'upper-body': pivots['upper-body'] || { x: 200, y: 308 },
    head: pivots.head || { x: 200, y: 174 },
    'arm-l': pivots['arm-l'] || { x: 148, y: 200 },
    'forearm-l': pivots['forearm-l'] || { x: 100, y: 260 },
    'prop-socket-l': pivots['prop-socket-l'] || { x: 55, y: 325 },
    'arm-r': pivots['arm-r'] || { x: 252, y: 200 },
    'forearm-r': pivots['forearm-r'] || { x: 300, y: 260 },
    'prop-socket-r': pivots['prop-socket-r'] || { x: 345, y: 325 },
    'leg-l': pivots['leg-l'] || { x: 180, y: 308 },
    'shin-l': pivots['shin-l'] || { x: 176, y: 392 },
    'leg-r': pivots['leg-r'] || { x: 220, y: 308 },
    'shin-r': pivots['shin-r'] || { x: 224, y: 392 },
  };
  // v34.0 Option A: Auto-measure baked SVG A-pose rest angles ONCE per rig so 0° = straight down (+Y) for EVERY puppet!
  const segDeg = (a, b) => (Math.atan2(-(b.x - a.x), b.y - a.y) * 180) / Math.PI;
  const restUpperL = segDeg(normPivots['arm-l'], normPivots['forearm-l']);
  const restForeAbsL = segDeg(normPivots['forearm-l'], normPivots['prop-socket-l']);
  const restUpperR = segDeg(normPivots['arm-r'], normPivots['forearm-r']);
  const restForeAbsR = segDeg(normPivots['forearm-r'], normPivots['prop-socket-r']);
  const svgAttr = (name) => {
    const m = new RegExp(`\\b${name}\\s*=\\s*["']([^"']+)["']`, 'i').exec(rawSvg.slice(0, 600));
    return m ? m[1] : null;
  };

  const rig = {
    isArticulated: true,
    vb,
    pivots: normPivots,
    restAngles: {
      upperL: restUpperL,
      foreRelL: restForeAbsL - restUpperL,
      upperR: restUpperR,
      foreRelR: restForeAbsR - restUpperR,
    },
    faceMeta: {
      faceFamily: svgAttr('data-face-family'),
      lidColor: svgAttr('data-lid-color'),
      inkColor: svgAttr('data-ink-color'),
      accentColor: svgAttr('data-accent-color'),
      eyewear: svgAttr('data-eyewear') || 'none',
    },
    parts,
    upperChildrenOrder,
    rawSvg,
  };
  PUPPET_CACHE.set(cacheKey, rig);
  return rig;
}

// ---------------------------------------------------------------------------
// 4. Real SVG -> `.obone` Compiler & In-Process OpenBone Skeleton Renderer
// ---------------------------------------------------------------------------
export async function compileSvgPuppetToOboneFile(svgPath, outObonePath) {
  if (!OpenBoneCore) throw new Error('@openbone/core is required to compile .obone files');
  const rig = await loadPuppetRig(svgPath);
  if (!rig.isArticulated) throw new Error(`SVG ${svgPath} is not an articulated svg-puppet-rig.v1 character`);

  const { DocumentStore, serialize, validate } = OpenBoneCore;
  const store = new DocumentStore();
  const { vb, pivots, parts } = rig;
  const ox = pivots['puppet-root'].x;
  const oy = pivots['puppet-root'].y;
  // Convert SVG viewBox (y-down) to OpenBone skeleton space (y-up around origin ox, oy)
  const toSkel = (pt) => ({ x: pt.x - ox, y: oy - pt.y });

  store.apply('setDocument', {
    name: path.basename(svgPath, '.svg'),
    width: vb.w,
    height: vb.h,
    originX: ox,
    originY: oy,
    fps: 30,
    background: null,
  });

  const pWaist = toSkel(pivots['upper-body']);
  const pHead = toSkel(pivots.head);
  const pArmL = toSkel(pivots['arm-l']);
  const pForeL = toSkel(pivots['forearm-l']);
  const pHandL = toSkel(pivots['prop-socket-l']);
  const pArmR = toSkel(pivots['arm-r']);
  const pForeR = toSkel(pivots['forearm-r']);
  const pHandR = toSkel(pivots['prop-socket-r']);
  const pLegL = toSkel(pivots['leg-l']);
  const pShinL = toSkel(pivots['shin-l']);
  const pLegR = toSkel(pivots['leg-r']);
  const pShinR = toSkel(pivots['shin-r']);

  // Build hierarchical bones (local offsets in y-up space)
  store.apply('addBone', { name: 'upper-body', x: pWaist.x, y: pWaist.y, length: 110, rotation: 0 });
  store.apply('addBone', { name: 'head', parent: 'upper-body', x: pHead.x - pWaist.x, y: pHead.y - pWaist.y, length: 85, rotation: 0 });
  store.apply('addBone', { name: 'arm-l', parent: 'upper-body', x: pArmL.x - pWaist.x, y: pArmL.y - pWaist.y, length: Math.hypot(pForeL.x - pArmL.x, pForeL.y - pArmL.y), rotation: 0 });
  store.apply('addBone', { name: 'forearm-l', parent: 'arm-l', x: pForeL.x - pArmL.x, y: pForeL.y - pArmL.y, length: Math.hypot(pHandL.x - pForeL.x, pHandL.y - pForeL.y), rotation: 0 });
  store.apply('addBone', { name: 'arm-r', parent: 'upper-body', x: pArmR.x - pWaist.x, y: pArmR.y - pWaist.y, length: Math.hypot(pForeR.x - pArmR.x, pForeR.y - pArmR.y), rotation: 0 });
  store.apply('addBone', { name: 'forearm-r', parent: 'arm-r', x: pForeR.x - pArmR.x, y: pForeR.y - pArmR.y, length: Math.hypot(pHandR.x - pForeR.x, pHandR.y - pForeR.y), rotation: 0 });
  store.apply('addBone', { name: 'leg-l', x: pLegL.x, y: pLegL.y, length: Math.hypot(pShinL.x - pLegL.x, pShinL.y - pLegL.y), rotation: 0 });
  store.apply('addBone', { name: 'shin-l', parent: 'leg-l', x: pShinL.x - pLegL.x, y: pShinL.y - pLegL.y, length: 85, rotation: 0 });
  store.apply('addBone', { name: 'leg-r', x: pLegR.x, y: pLegR.y, length: Math.hypot(pShinR.x - pLegR.x, pShinR.y - pLegR.y), rotation: 0 });
  store.apply('addBone', { name: 'shin-r', parent: 'leg-r', x: pShinR.x - pLegR.x, y: pShinR.y - pLegR.y, length: 85, rotation: 0 });
  store.apply('addBone', { name: 'ik-foot-l', x: pShinL.x, y: 0, length: 15, rotation: 0 });
  store.apply('addBone', { name: 'ik-foot-r', x: pShinR.x, y: 0, length: 15, rotation: 0 });

  // Attach trimmed PNG sprites in exact back-to-front draw order
  const slotBindings = [
    ['coat-lining-back', 'upper-body', pWaist],
    ['thigh-l', 'leg-l', pLegL],
    ['shin-l', 'shin-l', pShinL],
    ['thigh-r', 'leg-r', pLegR],
    ['shin-r', 'shin-r', pShinR],
    ['head-base', 'head', pHead],
    ['face-calm', 'head', pHead],
    ['mouth-closed', 'head', pHead],
    ['torso', 'upper-body', pWaist],
    ['upper-arm-l', 'arm-l', pArmL],
    ['forearm-l', 'forearm-l', pForeL],
    ['upper-arm-r', 'arm-r', pArmR],
    ['forearm-r', 'forearm-r', pForeR],
  ];

  for (const [partId, boneName, boneWorld] of slotBindings) {
    const part = parts[partId];
    if (!part) continue;
    const pngDataUri = `data:image/png;base64,${part.canvas.toBuffer('image/png').toString('base64')}`;
    // IMPORTANT: OpenBone's CanvasRenderer computes image->world UVs from doc image pixel dimensions (2x oversampled canvas),
    // while `addRegion` width/height specifies the target skeleton-unit quad (1x viewBox units).
    store.apply('addImage', { name: partId, src: pngDataUri, width: part.canvas.width, height: part.canvas.height });
    store.apply('addSlot', { name: partId, bone: boneName, attachment: partId });
    const cx = part.vx + part.vw * 0.5;
    const cy = part.vy + part.vh * 0.5;
    const skCenter = toSkel({ x: cx, y: cy });
    store.apply('addRegion', {
      slot: partId,
      name: partId,
      image: partId,
      x: Number((skCenter.x - boneWorld.x).toFixed(2)),
      y: Number((skCenter.y - boneWorld.y).toFixed(2)),
      width: Number(part.vw.toFixed(2)),
      height: Number(part.vh.toFixed(2)),
    });
  }

  // Secondary physics inertia on forearms + 2-bone IK constraints on legs
  store.apply('addIkConstraint', { name: 'leg-ik-l', bones: ['leg-l', 'shin-l'], target: 'ik-foot-l', bendPositive: true, mix: 0.0 });
  store.apply('addIkConstraint', { name: 'leg-ik-r', bones: ['leg-r', 'shin-r'], target: 'ik-foot-r', bendPositive: false, mix: 0.0 });
  store.apply('addPhysicsConstraint', { name: 'forearm-l-inertia', bone: 'forearm-l', rotate: 0.28, inertia: 0.45, strength: 130, damping: 0.86 });
  store.apply('addPhysicsConstraint', { name: 'forearm-r-inertia', bone: 'forearm-r', rotate: 0.28, inertia: 0.45, strength: 130, damping: 0.86 });

  // Author built-in animations (idle, walk, talk, panic, celebrate) + Rive-style State Machine!
  store.apply('createAnimation', { name: 'idle', duration: 2.0 });
  store.apply('setKeys', {
    animation: 'idle',
    target: 'bone',
    id: 'upper-body',
    property: 'rotation',
    keys: [{ time: 0, value: 0, curve: 'easeInOut' }, { time: 1.0, value: 1.8, curve: 'easeInOut' }, { time: 2.0, value: 0 }],
  });

  store.apply('createAnimation', { name: 'talk', duration: 1.2 });
  store.apply('setKeys', {
    animation: 'talk',
    target: 'bone',
    id: 'arm-r',
    property: 'rotation',
    keys: [{ time: 0, value: 18, curve: 'easeInOut' }, { time: 0.6, value: 52, curve: 'easeInOut' }, { time: 1.2, value: 18 }],
  });
  store.apply('setKeys', {
    animation: 'talk',
    target: 'bone',
    id: 'head',
    property: 'rotation',
    keys: [{ time: 0, value: -3, curve: 'easeInOut' }, { time: 0.6, value: 4, curve: 'easeInOut' }, { time: 1.2, value: -3 }],
  });

  store.apply('createAnimation', { name: 'walk', duration: 0.8 });
  for (const [boneId, amp] of [['leg-l', 22], ['leg-r', -22], ['arm-l', -20], ['arm-r', 20]]) {
    store.apply('setKeys', {
      animation: 'walk',
      target: 'bone',
      id: boneId,
      property: 'rotation',
      keys: [{ time: 0, value: amp, curve: 'easeInOut' }, { time: 0.4, value: -amp, curve: 'easeInOut' }, { time: 0.8, value: amp }],
    });
  }

  store.apply('createAnimation', { name: 'panic', duration: 0.6 });
  for (const [boneId, lo, hi] of [['arm-l', -95, -115], ['arm-r', 95, 115]]) {
    store.apply('setKeys', {
      animation: 'panic',
      target: 'bone',
      id: boneId,
      property: 'rotation',
      keys: [{ time: 0, value: lo, curve: 'easeInOut' }, { time: 0.3, value: hi, curve: 'easeInOut' }, { time: 0.6, value: lo }],
    });
  }

  store.apply('createStateMachine', { name: 'actor_sm' });
  store.apply('addState', { stateMachine: 'actor_sm', name: 'idle', animation: 'idle', loop: true });
  store.apply('addState', { stateMachine: 'actor_sm', name: 'walk', animation: 'walk', loop: true });
  store.apply('addState', { stateMachine: 'actor_sm', name: 'talk', animation: 'talk', loop: true });
  store.apply('addState', { stateMachine: 'actor_sm', name: 'panic', animation: 'panic', loop: true });

  const problems = validate(store.doc).filter((p) => p.severity === 'error');
  if (problems.length > 0) {
    throw new Error(`OpenBone validation errors: ${JSON.stringify(problems.slice(0, 3))}`);
  }
  fs.mkdirSync(path.dirname(outObonePath), { recursive: true });
  fs.writeFileSync(outObonePath, serialize(store.doc), 'utf8');
  return {
    ok: true,
    outObonePath,
    bones: store.doc.skeleton.bones.length,
    slots: store.doc.skeleton.slots.length,
    ikConstraints: (store.doc.skeleton.ik || []).length,
    physicsConstraints: (store.doc.skeleton.physics || []).length,
    animations: (store.doc.animations || []).map((a) => a.name),
  };
}

async function loadOpenBoneActor(obonePath) {
  if (!OpenBoneCore || !OpenBoneRender || !OpenBoneRuntime) {
    throw new Error('OpenBone runtime packages unavailable');
  }
  const abs = path.resolve(obonePath);
  const stat = fs.statSync(abs);
  const key = `${abs}:${stat.mtimeMs}`;
  if (OBONE_SESSION_CACHE.has(key)) return OBONE_SESSION_CACHE.get(key);

  const doc = OpenBoneCore.deserialize(fs.readFileSync(abs, 'utf8'));
  const images = new Map();
  for (const asset of OpenBoneCore.textureAssets(doc)) {
    const src = asset.src;
    if (src.startsWith('data:')) {
      const b64 = src.slice(src.indexOf(',') + 1);
      images.set(asset.id, await loadImage(Buffer.from(b64, 'base64')));
    } else {
      const imgPath = path.isAbsolute(src) ? src : path.resolve(path.dirname(abs), src);
      if (fs.existsSync(imgPath)) images.set(asset.id, await loadImage(imgPath));
    }
  }
  const entry = { doc, images };
  OBONE_SESSION_CACHE.set(key, entry);
  return entry;
}

// ---------------------------------------------------------------------------
// 5. Actor Kinematics: Fluid Anticipation/Overshoot + 12 Action Loops + 2-Bone IK + Eye-Blink
// ---------------------------------------------------------------------------
function isSpeakingAtSec(sec, captionWords) {
  if (!captionWords || captionWords.length === 0) {
    return Math.floor(sec * 5.5) % 2 === 0;
  }
  for (const w of captionWords) {
    const st = Number(w.startSec ?? w.start_sec ?? 0);
    const en = Number(w.endSec ?? w.end_sec ?? st + 0.1);
    if (sec >= st - 0.02 && sec <= en + 0.03) {
      const dur = Math.max(0.08, en - st);
      const phase = (sec - st) / dur;
      return dur > 0.24 ? Math.floor(phase * 3) % 2 === 0 : phase < 0.78;
    }
  }
  return false;
}

function isBlinkingAtSec(sec, actorSeed) {
  // Deterministic organic eye-blink every ~3.4s lasting 110ms (never robotic)
  const period = 3.1 + ((actorSeed % 100) / 100) * 1.1;
  const offset = ((actorSeed >> 8) % 100) / 100 * period;
  const local = (sec + offset) % period;
  return local >= 0 && local < 0.11;
}

function evaluateActorState(actor, sec, captionWords, rig, shotContext = null) {
  const seed = hashSeed(String(actor.id || actor.svgKey || 'actor'));
  const poses = [...(actor.poses || [])].sort((a, b) => Number(a.atSec ?? 0) - Number(b.atSec ?? 0));
  if (poses.length === 0) {
    const idlePose = actor.pose || 'idle-grounded';
    const idleJoints = resolveJoints({ pose: idlePose });
    const speaking = Boolean(actor.speaking);
    const xPct = Number(actor.xPct ?? 50);
    const flipX = Boolean(actor.flipX);
    const face = evaluateFacialState({ actor, poses: [], sec, seed, captionWords, speaking, actorXPct: xPct, flipX, shotContext });
    const loop = applyProceduralActionLoop(idleJoints, actor.action, sec, seed, {
      speaking,
      mouthOpen: face.mouthOpen,
      mouthEnergy: face.mouthEnergy,
      isMovingHoriz: false,
      poseName: idlePose,
    });
    return {
      xPct,
      bottomPx: Number(actor.bottomPx ?? 148),
      flipX,
      scaleX: Number(actor.scale ?? 1.0) * (1 + loop.extraSquash),
      scaleY: Number(actor.scale ?? 1.0) * (1 - loop.extraSquash * 0.85),
      joints: idleJoints,
      ikAppliedL: false,
      ikAppliedR: false,
      expression: face.expr,
      mouthSet: face.mouthSet,
      mouthState: face.mouthState,
      mouthOpen: face.mouthOpen,
      blinkProgress: face.blinkProgress,
      blinking: face.blinking,
      gazeDx: face.gazeDx,
      gazeDy: face.gazeDy,
      sec,
      rootDyPx: loop.rootDyPx,
      rootRotDeg: loop.rootRotDeg,
      emblem: actor.emblem || null,
      emblemAgeSec: sec,
      speechBubble: null,
    };
  }

  let curIdx = 0;
  for (let i = 0; i < poses.length; i++) {
    if (sec >= Number(poses[i].atSec ?? 0)) curIdx = i;
  }
  const prevKf = poses[Math.max(0, curIdx - 1)];
  const curKf = poses[curIdx];
  const nextKf = poses[Math.min(poses.length - 1, curIdx + 1)];

  // v34.0 Tier-Gated Transition Easing & Squash (T0/T1 = calm easeOutCubic, 0 overshoot, 0 bounce!)
  const curTier = Math.max(getPoseEnergyTier(curKf.pose), curKf.spring === true ? 2 : 0);
  const defaultTrans = curTier === 0 ? 0.58 : curTier === 1 ? 0.50 : curTier === 2 ? 0.40 : 0.24;
  const transSec = Math.max(0.18, Number(curKf.transitionSec ?? defaultTrans));
  const dt = Math.max(0, sec - Number(curKf.atSec ?? 0));
  const tRaw = curIdx === 0 ? 1 : Math.min(1, dt / transSec);
  const allowSpring = curKf.spring !== false && actor.kurzSpring !== false;
  const tCore =
    curTier >= 3 && allowSpring ? easeAnticipateOvershoot(tRaw, 1.06) :
    curTier === 2 && allowSpring ? easeOutBack(tRaw, 0.32) :
    easeOutCubic(tRaw);

  const prevJ = resolveJoints(prevKf);
  const curJ = resolveJoints(curKf);
  const joints = {};
  for (const k of JOINT_KEYS) {
    joints[k] = lerp(prevJ[k], curJ[k], tCore);
  }

  // Tier-Gated Staggered Follow-Through (subtle cubic lag on T0/T1, damped settle on T2, full whip on T3)
  if (curIdx > 0 && dt < transSec * 1.65 && actor.secondaryMotion !== false) {
    const tArm = clamp((dt - 0.025) / (transSec * 1.08), 0, 1);
    const tTip = clamp((dt - 0.050) / (transSec * 1.15), 0, 1);
    const eArm = curTier >= 3 && allowSpring ? easeOutBack(tArm, 0.72) : (curTier === 2 && allowSpring ? easeOutBack(tArm, 0.28) : easeOutCubic(tArm));
    const eTip = curTier >= 3 && allowSpring ? easeOutBack(tTip, 0.85) : (curTier === 2 && allowSpring ? easeOutBack(tTip, 0.35) : easeOutCubic(tTip));
    for (const k of ['arm-l', 'arm-r']) joints[k] = lerp(prevJ[k], curJ[k], eArm);
    for (const k of ['forearm-l', 'forearm-r', 'head']) joints[k] = lerp(prevJ[k], curJ[k], eTip);
  }

  // Volume-preserving squash strictly gated by energy tier (ZERO squash on T0/T1 calm narration!)
  let squash = 0;
  if (curIdx > 0 && dt < 0.20 && curTier >= 2 && allowSpring) {
    const amp = curTier >= 3 ? 0.040 : 0.014;
    squash = Math.sin((dt / 0.20) * Math.PI) * amp;
  }

  let xPct = Number(curKf.xPct ?? actor.xPct ?? 50);
  let bottomPx = Number(curKf.bottomPx ?? actor.bottomPx ?? 148);
  let isMovingHoriz = false;
  let vxPctPerSec = 0;
  let autoFlip = null;
  if (curIdx < poses.length - 1 && nextKf.xPct !== undefined && Number(nextKf.xPct) !== xPct) {
    const segDur = Math.max(0.1, Number(nextKf.atSec ?? 0) - Number(curKf.atSec ?? 0));
    const segT = clamp((sec - Number(curKf.atSec ?? 0)) / segDur, 0, 1);
    const eased = easeInOutQuad(segT);
    const targetX = Number(nextKf.xPct);
    const dx = targetX - xPct;
    if (Math.abs(dx) > 2.5) autoFlip = dx < 0;
    vxPctPerSec = dx / segDur;
    xPct = lerp(xPct, targetX, eased);
    if (nextKf.bottomPx !== undefined) bottomPx = lerp(bottomPx, Number(nextKf.bottomPx), eased);
    if (segT > 0.02 && segT < 0.98) isMovingHoriz = true;
  } else if (curIdx > 0 && prevKf.xPct !== undefined && curKf.xPct !== undefined && prevKf.xPct !== curKf.xPct) {
    const dx = Number(curKf.xPct) - Number(prevKf.xPct);
    if (Math.abs(dx) > 2.5) autoFlip = dx < 0;
    vxPctPerSec = dx / Math.max(0.15, transSec);
    xPct = lerp(Number(prevKf.xPct), Number(curKf.xPct), clamp(tRaw, 0, 1));
    if (tRaw < 0.98) isMovingHoriz = true;
  }

  const speaking = Boolean(curKf.speaking ?? actor.speaking);
  const flipX = curKf.flipX ?? (autoFlip !== null ? autoFlip : (actor.flipX ?? false));
  const face = evaluateFacialState({ actor, poses, sec, seed, captionWords, speaking, actorXPct: xPct, flipX, shotContext });

  const actionName = curKf.action || actor.action || (curKf.pose === 'walk-stride' ? 'walk-cycle' : curKf.pose === 'run-sprint' ? 'run-cycle' : curKf.pose === 'floating-zero-g' ? 'float-zero-g' : null);
  const loop = applyProceduralActionLoop(joints, actionName, sec, seed, {
    speaking,
    mouthOpen: face.mouthOpen,
    mouthEnergy: face.mouthEnergy,
    isMovingHoriz,
    vxPctPerSec,
    poseName: curKf.pose,
  });
  const rootDyPx = loop.rootDyPx;
  squash += loop.extraSquash;

  // Analytical 2-Bone IK Overrides (hand pointing to world target or grounded foot-lock!)
  let ikAppliedL = false;
  let ikAppliedR = false;
  if (rig?.isArticulated) {
    const pv = rig.pivots;
    const ikR = curKf.ikRightHand || actor.ikRightHand || actor.ikHands?.right;
    if (ikR && Number.isFinite(ikR.x) && Number.isFinite(ikR.y)) {
      const solved = solveTwoBoneIK(
        pv['arm-r'].x, pv['arm-r'].y,
        pv['forearm-r'].x, pv['forearm-r'].y,
        pv['prop-socket-r'].x, pv['prop-socket-r'].y,
        Number(ikR.x), Number(ikR.y),
        -1,
      );
      joints['arm-r'] = solved.upperDeg;
      joints['forearm-r'] = solved.lowerDeg;
      ikAppliedR = true;
    }
    const ikL = curKf.ikLeftHand || actor.ikLeftHand || actor.ikHands?.left;
    if (ikL && Number.isFinite(ikL.x) && Number.isFinite(ikL.y)) {
      const solved = solveTwoBoneIK(
        pv['arm-l'].x, pv['arm-l'].y,
        pv['forearm-l'].x, pv['forearm-l'].y,
        pv['prop-socket-l'].x, pv['prop-socket-l'].y,
        Number(ikL.x), Number(ikL.y),
        1,
      );
      joints['arm-l'] = solved.upperDeg;
      joints['forearm-l'] = solved.lowerDeg;
      ikAppliedL = true;
    }
  }

  // Smooth syllable-energy head emphasis (replaces rigid +2.0° toggle!)
  if (face.mouthEnergy > 0.05) joints.head += face.mouthEnergy * 1.3;
  clampJointsV34(joints, getPoseViewMode(curKf.pose, actionName));

  const baseScale = Number(curKf.scale ?? actor.scale ?? 1.0);
  return {
    xPct,
    bottomPx,
    flipX,
    scaleX: baseScale * (1 + squash),
    scaleY: baseScale * (1 - squash * 0.85),
    joints,
    ikAppliedL,
    ikAppliedR,
    expression: face.expr,
    mouthSet: face.mouthSet,
    mouthState: face.mouthState,
    mouthOpen: face.mouthOpen,
    blinkProgress: face.blinkProgress,
    blinking: face.blinking,
    gazeDx: face.gazeDx,
    gazeDy: face.gazeDy,
    sec,
    rootDyPx,
    rootRotDeg: loop.rootRotDeg,
    emblem: curKf.emblem || actor.emblem || null,
    emblemAgeSec: curKf.emblem ? dt : sec,
    speechBubble: curKf.speechBubble || null,
  };
}

// ---------------------------------------------------------------------------
// 6. High-Speed Skia Limb Renderer (Sub-0.15ms/actor/frame!)
// ---------------------------------------------------------------------------
function rotateAroundPivot(ctx, deg, pivot) {
  if (Math.abs(deg) < 0.02 || !pivot) return;
  ctx.translate(pivot.x, pivot.y);
  ctx.rotate((deg * Math.PI) / 180);
  ctx.translate(-pivot.x, -pivot.y);
}

function drawTrimmedPart(ctx, part) {
  if (!part) return;
  ctx.drawImage(part.canvas, part.vx, part.vy, part.vw, part.vh);
}

function drawArticulatedPuppet(ctx, rig, st, cx, yBottom, widthPx, heightPx) {
  ctx.save();
  // Anchor bottom-center (cx, yBottom) matching SvgPuppetStage transformOrigin 50% 93%
  ctx.translate(cx, yBottom);
  if (st.rootRotDeg && Math.abs(st.rootRotDeg) > 0.05) {
    ctx.rotate((st.rootRotDeg * Math.PI) / 180);
  }
  ctx.scale((st.flipX ? -1 : 1) * st.scaleX, st.scaleY);
  ctx.translate(-widthPx * 0.5, -heightPx);

  if (!rig.isArticulated) {
    if (rig.whole) {
      const sx = widthPx / rig.vb.w;
      const sy = heightPx / rig.vb.h;
      ctx.scale(sx, sy);
      drawTrimmedPart(ctx, rig.whole);
    }
    ctx.restore();
    return;
  }

  const { vb, pivots, parts, upperChildrenOrder } = rig;
  ctx.scale(widthPx / vb.w, heightPx / vb.h);
  ctx.translate(-vb.x, -vb.y + st.rootDyPx);

  // Lazily sample puppet skin tone once from head-base cheek region for seamless eye-blink eyelids
  if (!rig._skinColor) {
    let skin = '#F2D8B5';
    const hb = parts['head-base'];
    if (hb?.canvas) {
      const sx = Math.floor(hb.canvas.width * 0.36);
      const sy = Math.floor(hb.canvas.height * 0.46);
      const px = hb.canvas.getContext('2d').getImageData(sx, sy, 1, 1).data;
      if (px[3] > 200 && (px[0] + px[1] + px[2]) > 140) {
        skin = `rgb(${px[0]}, ${px[1]}, ${px[2]})`;
      }
    }
    rig._skinColor = skin;
  }

  // 1. Back coat lining
  drawTrimmedPart(ctx, parts['coat-lining-back']);

  // 2. Left leg + shin
  ctx.save();
  rotateAroundPivot(ctx, st.joints['leg-l'], pivots['leg-l']);
  drawTrimmedPart(ctx, parts['thigh-l']);
  ctx.save();
  rotateAroundPivot(ctx, st.joints['shin-l'], pivots['shin-l']);
  drawTrimmedPart(ctx, parts['shin-l']);
  ctx.restore();
  ctx.restore();

  // 3. Right leg + shin
  ctx.save();
  rotateAroundPivot(ctx, st.joints['leg-r'], pivots['leg-r']);
  drawTrimmedPart(ctx, parts['thigh-r']);
  ctx.save();
  rotateAroundPivot(ctx, st.joints['shin-r'], pivots['shin-r']);
  drawTrimmedPart(ctx, parts['shin-r']);
  ctx.restore();
  ctx.restore();

  // 4. Upper body in exact SVG DOM order (`head`, `torso`, `arm-l`, `arm-r`)
  ctx.save();
  rotateAroundPivot(ctx, st.joints['upper-body'], pivots['upper-body']);

  for (const childId of upperChildrenOrder) {
    if (childId === 'torso') {
      drawTrimmedPart(ctx, parts.torso);
    } else if (childId === 'head') {
      ctx.save();
      rotateAroundPivot(ctx, st.joints.head, pivots.head);
      drawTrimmedPart(ctx, parts['head-base']);
      if (rig.faceMeta?.faceFamily) {
        // v34.0 Procedural High-Craft Face (12 expressions x 6 mood mouths x live gaze x archetype-safe blinks!)
        drawProceduralFaceV34(ctx, {
          expr: st.expression || 'neutral',
          mouthSet: st.mouthSet || 'neutral',
          mouthState: st.mouthState || 'closed',
          blinkProgress: st.blinkProgress ?? (st.blinking ? 1 : 0),
          gazeDx: st.gazeDx || 0,
          gazeDy: st.gazeDy || 0,
          faceFamily: rig.faceMeta.faceFamily,
          lidColor: rig.faceMeta.lidColor,
          inkColor: rig.faceMeta.inkColor,
          accentColor: rig.faceMeta.accentColor,
          eyewear: rig.faceMeta.eyewear,
          sec: st.sec || 0,
        });
      } else {
        // Backward-compatible path for custom hand-drawn `svg-puppet-rig.v1` puppets (e.g. royal_tailor.svg)
        const faceKey = LEGACY_FACE_MAP[st.expression] || EXPRESSION_IDS[st.expression] || 'face-calm';
        const facePart = parts[faceKey] || parts['face-calm'];
        drawTrimmedPart(ctx, facePart);
        if (st.blinking && facePart) {
          const ey = facePart.vy + facePart.vh * 0.56;
          const exL = facePart.vx + facePart.vw * 0.29;
          const exR = facePart.vx + facePart.vw * 0.71;
          const erx = Math.max(9, facePart.vw * 0.165);
          const ery = Math.max(6.5, facePart.vh * 0.21);
          ctx.fillStyle = rig._skinColor;
          ctx.strokeStyle = '#141416';
          ctx.lineWidth = 3.4;
          for (const ex of [exL, exR]) {
            ctx.beginPath();
            ctx.ellipse(ex, ey, erx, ery, 0, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
            ctx.beginPath();
            ctx.lineWidth = 4.2;
            ctx.lineCap = 'round';
            ctx.moveTo(ex - erx * 0.85, ey + 1);
            ctx.quadraticCurveTo(ex, ey + ery * 0.48, ex + erx * 0.85, ey + 1);
            ctx.stroke();
            ctx.lineWidth = 3.4;
          }
        }
        const negMouth = st.mouthSet && st.mouthSet !== 'warm';
        if (negMouth && parts['mouth-closed']) {
          const mc = parts['mouth-closed'];
          drawMoodMouth(ctx, {
            cx: mc.vx + mc.vw * 0.5,
            cy: mc.vy + mc.vh * 0.5,
            mouthSet: st.mouthSet,
            mouthState: st.mouthState || (st.mouthOpen ? 'wide' : 'closed'),
            inkColor: '#141416',
          });
        } else {
          drawTrimmedPart(ctx, st.mouthOpen ? (parts['mouth-open'] || parts['mouth-closed']) : parts['mouth-closed']);
        }
      }
      ctx.restore();
    } else if (childId === 'arm-l') {
      const rest = rig.restAngles || { upperL: 0, foreRelL: 0 };
      const applyArmL = st.ikAppliedL ? st.joints['arm-l'] : (st.joints['arm-l'] - rest.upperL);
      const applyForeL = st.ikAppliedL ? st.joints['forearm-l'] : (st.joints['forearm-l'] - rest.foreRelL);
      ctx.save();
      rotateAroundPivot(ctx, applyArmL, pivots['arm-l']);
      drawTrimmedPart(ctx, parts['upper-arm-l']);
      ctx.save();
      rotateAroundPivot(ctx, applyForeL, pivots['forearm-l']);
      drawTrimmedPart(ctx, parts['forearm-l']);
      ctx.restore();
      ctx.restore();
    } else if (childId === 'arm-r') {
      const rest = rig.restAngles || { upperR: 0, foreRelR: 0 };
      const applyArmR = st.ikAppliedR ? st.joints['arm-r'] : (st.joints['arm-r'] - rest.upperR);
      const applyForeR = st.ikAppliedR ? st.joints['forearm-r'] : (st.joints['forearm-r'] - rest.foreRelR);
      ctx.save();
      rotateAroundPivot(ctx, applyArmR, pivots['arm-r']);
      drawTrimmedPart(ctx, parts['upper-arm-r']);
      ctx.save();
      rotateAroundPivot(ctx, applyForeR, pivots['forearm-r']);
      drawTrimmedPart(ctx, parts['forearm-r']);
      ctx.restore();
      ctx.restore();
    }
  }

  ctx.restore();
  ctx.restore();
}

// ---------------------------------------------------------------------------
// 7. Kurzgesagt Worlds, Planets, Additive HDR Particles & Inline Data Charts
// ---------------------------------------------------------------------------
function getGlowSprite(colorHex, radiusPx = 32) {
  const r = Math.max(4, Math.round(radiusPx));
  const key = `${colorHex}:${r}`;
  if (GLOW_SPRITE_CACHE.has(key)) return GLOW_SPRITE_CACHE.get(key);
  const c = createCanvas(r * 2, r * 2);
  const gctx = c.getContext('2d');
  const grad = gctx.createRadialGradient(r, r, 0, r, r, r);
  grad.addColorStop(0, colorHex);
  grad.addColorStop(0.35, `${colorHex}AA`);
  grad.addColorStop(1, `${colorHex}00`);
  gctx.fillStyle = grad;
  gctx.fillRect(0, 0, r * 2, r * 2);
  GLOW_SPRITE_CACHE.set(key, c);
  return c;
}

function drawKurzgesagtWorld(ctx, payload, w, h, sec, camOffset) {
  if (payload.scenePreset && payload.scenePreset !== 'kurz_deep_cosmos') {
    if (drawScenePreset(ctx, String(payload.scenePreset), payload, w, h, sec, camOffset, getGlowSprite)) {
      return;
    }
  }
  const scaleR = w / 1920;
  const topColor = payload.skyTopColor || '#090D24';
  const midColor = payload.skyMidColor || '#131D47';
  const botColor = payload.skyBottomColor || '#1E2E68';

  const sky = ctx.createLinearGradient(0, 0, 0, h);
  sky.addColorStop(0, topColor);
  sky.addColorStop(0.55, midColor);
  sky.addColorStop(1, botColor);
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, w, h);

  // Atmospheric nebula radial glow
  const nebulaColor = payload.nebulaColor || '#38D9F5';
  const neb = getGlowSprite(nebulaColor.slice(0, 7), Math.round(420 * scaleR));
  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  ctx.globalAlpha = 0.22;
  ctx.drawImage(neb, w * 0.58 - neb.width * 0.5 - camOffset.x * 0.15, h * 0.34 - neb.height * 0.5 - camOffset.y * 0.15);
  ctx.restore();

  // Optional Kurzgesagt Celestial Planet / Black-Hole (Plane 0.25x parallax)
  if (payload.celestialBody !== false) {
    const cb = payload.celestialBody || {};
    const px = w * Number(cb.xPct ?? 74) / 100 - camOffset.x * 0.25;
    const py = h * Number(cb.yPct ?? 30) / 100 - camOffset.y * 0.25 + Math.sin(sec * 0.7) * 6 * scaleR;
    const pr = Number(cb.radiusPx ?? 128) * scaleR;
    const bodyCol = cb.color || '#FF4D6D';
    const rimCol = cb.rimColor || '#FFB830';

    const halo = getGlowSprite(rimCol.slice(0, 7), Math.round(pr * 2.1));
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.38;
    ctx.drawImage(halo, px - halo.width * 0.5, py - halo.height * 0.5);
    ctx.restore();

    const pGrad = ctx.createLinearGradient(px - pr, py - pr, px + pr, py + pr);
    pGrad.addColorStop(0, rimCol);
    pGrad.addColorStop(0.42, bodyCol);
    pGrad.addColorStop(1, '#140E2E');
    ctx.fillStyle = pGrad;
    ctx.beginPath();
    ctx.arc(px, py, pr, 0, Math.PI * 2);
    ctx.fill();

    // Tilted orbital ring
    if (cb.rings !== false) {
      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(-0.32);
      ctx.scale(1, 0.28);
      ctx.strokeStyle = `${rimCol}CC`;
      ctx.lineWidth = Math.max(2, 11 * scaleR);
      ctx.beginPath();
      ctx.arc(0, 0, pr * 1.68, 0.15 * Math.PI, 1.85 * Math.PI);
      ctx.stroke();
      ctx.restore();
    }
  }

  // Multi-plane curved flat-vector parallax hills (0.45x, 0.72x)
  const hills = payload.parallaxHills || [
    { yPct: 76, ampPx: 42, speed: 12, parallax: 0.42, color: '#15204A' },
    { yPct: 85, ampPx: 28, speed: 24, parallax: 0.72, color: '#0C1330' },
  ];
  for (let li = 0; li < hills.length; li++) {
    const layer = hills[li];
    const pFactor = Number(layer.parallax ?? (0.4 + li * 0.3));
    const yBase = (h * Number(layer.yPct ?? 82)) / 100 - camOffset.y * pFactor;
    const amp = Number(layer.ampPx ?? 30) * scaleR;
    const spd = Number(layer.speed ?? 16) * scaleR;
    ctx.fillStyle = layer.color || '#121B3D';
    ctx.beginPath();
    ctx.moveTo(0, h);
    const steps = 36;
    for (let s = 0; s <= steps; s++) {
      const x = (s / steps) * w;
      const worldX = x + camOffset.x * pFactor + sec * spd;
      const ang = worldX * (0.0042 + li * 0.0014) + li * 1.9;
      const y = yBase + Math.sin(ang) * amp + Math.cos(ang * 0.52) * amp * 0.45;
      ctx.lineTo(x, y);
    }
    ctx.lineTo(w, h);
    ctx.closePath();
    ctx.fill();
  }
}

function drawAdditiveParticles(ctx, payload, w, h, sec, camOffset) {
  const preset = payload.particlePreset || (payload.starCount ? 'stardust' : null);
  const swarmCount = Number(payload.swarmCount ?? 0);
  const scaleR = w / 1920;

  if (preset) {
    const count = Number(payload.particleCount ?? payload.starCount ?? (preset === 'explosion_burst' ? 90 : 48));
    const pColor = (payload.particleColor || payload.accentColor || '#38D9F5').slice(0, 7);
    const altColor = '#FFB830';
    const glowA = getGlowSprite(pColor, Math.round(18 * scaleR));
    const glowB = getGlowSprite(altColor, Math.round(16 * scaleR));

    ctx.save();
    ctx.globalCompositeOperation = preset === 'rain_storm' ? 'source-over' : 'lighter';
    for (let i = 0; i < count; i++) {
      const seed = (i * 2654435761) >>> 0;
      const u = (seed % 1000) / 1000;
      const v = ((seed >>> 10) % 1000) / 1000;

      if (preset === 'rain_storm') {
        const speed = (680 + (seed % 340)) * scaleR;
        const rx = ((u * w * 1.3 - sec * speed * 0.28) % (w * 1.2) + w * 1.2) % (w * 1.2) - w * 0.1;
        const ry = ((v * h + sec * speed) % (h * 1.15)) - h * 0.08;
        ctx.strokeStyle = 'rgba(186, 230, 253, 0.38)';
        ctx.lineWidth = Math.max(1, 1.8 * scaleR);
        ctx.beginPath();
        ctx.moveTo(rx, ry);
        ctx.lineTo(rx - 9 * scaleR, ry + 28 * scaleR);
        ctx.stroke();
      } else if (preset === 'explosion_burst') {
        const burstStart = Number(payload.burstAtSec ?? 0.15);
        const bt = Math.max(0, sec - burstStart);
        if (bt <= 0) continue;
        const angle = u * Math.PI * 2;
        const vel = (140 + v * 520) * scaleR;
        const drag = (1 - Math.exp(-bt * 2.4)) / 2.4;
        const cx = w * 0.5 + Math.cos(angle) * vel * drag;
        const cy = h * 0.48 + Math.sin(angle) * vel * drag + 45 * scaleR * bt * bt;
        const fade = clamp(1 - bt / 2.4, 0, 1);
        if (fade <= 0.02) continue;
        const spr = i % 3 === 0 ? glowB : glowA;
        const sz = spr.width * (0.45 + v * 0.9) * fade;
        ctx.globalAlpha = fade * 0.9;
        ctx.drawImage(spr, cx - sz * 0.5, cy - sz * 0.5, sz, sz);
      } else {
        // stardust / ember_rise
        const speed = (10 + ((seed >>> 20) % 26)) * scaleR;
        const px = ((u * w - sec * speed - camOffset.x * 0.3) % w + w) % w;
        const py = preset === 'ember_rise'
          ? ((v * h - sec * speed * 1.8) % h + h) % h
          : ((v * h + Math.sin(sec * 1.1 + i) * 8 * scaleR - camOffset.y * 0.3) % h + h) % h;
        const pulse = 0.45 + 0.55 * Math.sin(sec * 2.4 + i * 0.7);
        const spr = i % 4 === 0 ? glowB : glowA;
        const sz = spr.width * (0.35 + ((seed >>> 24) % 5) * 0.14);
        ctx.globalAlpha = (0.35 + 0.55 * pulse);
        ctx.drawImage(spr, px - sz * 0.5, py - sz * 0.5, sz, sz);
      }
    }
    if (preset === 'explosion_burst' || preset === 'shockwave_ring') {
      const burstStart = Number(payload.burstAtSec ?? 0.15);
      const bt = Math.max(0, sec - burstStart);
      if (bt > 0 && bt < 1.35) {
        const p = bt / 1.35;
        const rad = easeOutCubic(p) * w * 0.46;
        ctx.globalAlpha = (1 - p) * 0.75;
        ctx.strokeStyle = pColor;
        ctx.lineWidth = Math.max(2, (16 * (1 - p) + 2) * scaleR);
        ctx.beginPath();
        ctx.arc(w * 0.5, h * 0.48, rad, 0, Math.PI * 2);
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  // Deterministic Boids / Cellular / Cosmic Swarm
  if (swarmCount > 0) {
    const accent = (payload.accentColor || '#38D9F5').slice(0, 7);
    const glow = getGlowSprite(accent, Math.round(22 * scaleR));
    ctx.save();
    for (let i = 0; i < swarmCount; i++) {
      const seed = (i * 1103515245 + 12345) >>> 0;
      const bx = ((seed % 1000) / 1000) * w;
      const by = (((seed >>> 10) % 1000) / 1000) * h * 0.75 + h * 0.1;
      const vx = (38 + (seed % 75)) * scaleR;
      const px = ((bx + sec * vx) % (w + 80)) - 40;
      const py = by + Math.sin(sec * 2.6 + i * 0.55) * 18 * scaleR;
      const r = (7 + (i % 5) * 3) * scaleR;

      ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = 0.45;
      ctx.drawImage(glow, px - r * 2.2, py - r * 2.2, r * 4.4, r * 4.4);

      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 0.95;
      ctx.fillStyle = i % 3 === 0 ? accent : '#FFB830';
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }
}

function drawCuttingMatEvidence(ctx, payload, art, w, h, sec) {
  const scaleR = w / 1920;
  // Tactical self-healing dark green/slate drafting cutting mat + grid
  ctx.fillStyle = payload.matColor || '#162420';
  ctx.fillRect(0, 0, w, h);

  const gridStep = Math.round(48 * scaleR);
  ctx.strokeStyle = 'rgba(210, 235, 222, 0.11)';
  ctx.lineWidth = Math.max(1, 1.2 * scaleR);
  ctx.beginPath();
  for (let x = gridStep; x < w; x += gridStep) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x, h);
  }
  for (let y = gridStep; y < h; y += gridStep) {
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
  }
  ctx.stroke();

  // Outer drafting registration border
  const m = 42 * scaleR;
  ctx.strokeStyle = 'rgba(210, 235, 222, 0.28)';
  ctx.lineWidth = Math.max(1.5, 2 * scaleR);
  ctx.strokeRect(m, m, w - m * 2, h - m * 2);

  // Header title
  if (payload.title || payload.headline) {
    ctx.font = `900 ${Math.round(44 * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
    ctx.fillStyle = '#F5EFE0';
    ctx.fillText(String(payload.title || payload.headline), 86 * scaleR, 108 * scaleR);
  }

  const rawCards = Array.isArray(payload.cards)
    ? payload.cards
    : Array.isArray(payload.items)
      ? payload.items
      : [
          {
            label: payload.publication || payload.kicker || 'EXHIBIT A',
            title: payload.claim || payload.subline || payload.bodyExcerpt || payload.headline || 'VERIFIED RECORD',
            value: payload.heroMetric || payload.metric || '',
            note: payload.sourceLabel || payload.footerNote || '',
          },
        ];

  const cols = Math.min(3, Math.max(1, rawCards.length));
  const cardW = ((w - 220 * scaleR) / cols) - 24 * scaleR;
  const cardH = 430 * scaleR;
  const startX = 110 * scaleR;
  const baseY = 175 * scaleR;

  for (let i = 0; i < rawCards.length; i++) {
    const c = rawCards[i] || {};
    const appear = Number(c.appearAtSec ?? (0.1 + i * 0.18));
    if (sec < appear) continue;
    const pop = easeOutBack(clamp((sec - appear) / 0.32, 0, 1), 1.18);
    const col = i % cols;
    const cx = startX + col * (cardW + 28 * scaleR) + cardW * 0.5;
    const cy = baseY + cardH * 0.5;
    const tilt = ((i % 2 === 0 ? -1 : 1) * 1.4 * Math.PI) / 180;

    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(tilt);
    ctx.scale(pop, pop);
    ctx.translate(-cardW * 0.5, -cardH * 0.5);

    drawRoundedCard(ctx, 0, 0, cardW, cardH, {
      fill: '#F5EFE0',
      stroke: '#141416',
      radius: 12 * scaleR,
      lineWidth: 4 * scaleR,
      shadowOffset: 9 * scaleR,
    });

    // Masking tape strip at top center
    ctx.fillStyle = 'rgba(229, 168, 35, 0.78)';
    ctx.fillRect(cardW * 0.36, -12 * scaleR, cardW * 0.28, 24 * scaleR);

    // Subtle ruled ledger lines for editorial documentary feel
    ctx.strokeStyle = 'rgba(20, 20, 22, 0.08)';
    ctx.lineWidth = Math.max(1, 1.5 * scaleR);
    ctx.beginPath();
    for (let ry = 235 * scaleR; ry < cardH - 36 * scaleR; ry += 42 * scaleR) {
      ctx.moveTo(28 * scaleR, ry);
      ctx.lineTo(cardW - 28 * scaleR, ry);
    }
    ctx.stroke();

    ctx.fillStyle = '#C82B2B';
    ctx.font = `900 ${Math.round(24 * scaleR)}px Menlo, monospace`;
    ctx.fillText(String(c.label || c.kicker || `EXHIBIT 0${i + 1}`).toUpperCase(), 32 * scaleR, 58 * scaleR);

    // Accent divider under header
    ctx.fillStyle = '#C82B2B';
    ctx.fillRect(32 * scaleR, 72 * scaleR, 72 * scaleR, 4 * scaleR);

    if (c.value || c.metric) {
      ctx.fillStyle = '#141416';
      ctx.font = `900 ${Math.round(82 * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
      ctx.fillText(String(c.value || c.metric), 32 * scaleR, 170 * scaleR);
    }

    ctx.fillStyle = '#1E293B';
    ctx.font = `700 ${Math.round(30 * scaleR)}px Georgia, serif`;
    const body = String(c.title || c.headline || c.text || c.note || c.source || '');
    const words = body.split(/\s+/).filter(Boolean);
    let line = '';
    let ly = (c.value || c.metric ? 232 : 128) * scaleR;
    for (const wd of words) {
      const test = line ? `${line} ${wd}` : wd;
      if (ctx.measureText(test).width > cardW - 64 * scaleR) {
        ctx.fillText(line, 32 * scaleR, ly);
        line = wd;
        ly += 40 * scaleR;
      } else {
        line = test;
      }
    }
    if (line) ctx.fillText(line, 32 * scaleR, ly);

    if ((c.title || c.headline || c.text) && (c.note || c.source)) {
      ctx.fillStyle = '#475569';
      ctx.font = `700 ${Math.round(21 * scaleR)}px Menlo, monospace`;
      ctx.fillText(String(c.note || c.source), 32 * scaleR, cardH - 30 * scaleR);
    }
    ctx.restore();
  }
}

/**
 * Draw an inline or full-stage animated vector chart / evidence card (enables multi-style
 * "Actor pointing at live animated economic/science chart" in ONE unified shot at 150 FPS!).
 */
function drawInlineOrEditorialChart(ctx, chartSpec, art, w, h, sec, isFullStage = false) {
  if (!chartSpec) return;
  const appear = Number(chartSpec.appearAtSec ?? 0.15);
  if (sec < appear) return;
  const scaleR = w / 1920;
  const enterT = clamp((sec - appear) / 0.38, 0, 1);
  const pop = easeOutBack(enterT, 1.12);

  const boxW = (isFullStage ? 1420 : Number(chartSpec.widthPx ?? 640)) * scaleR;
  const boxH = (isFullStage ? 700 : Number(chartSpec.heightPx ?? 360)) * scaleR;
  const cx = (w * Number(chartSpec.xPct ?? (isFullStage ? 50 : 69))) / 100;
  const cy = (h * Number(chartSpec.yPct ?? (isFullStage ? 48 : 37))) / 100;

  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(pop, pop);
  ctx.translate(-boxW * 0.5, -boxH * 0.5);

  const isDark = chartSpec.theme === 'dark' || chartSpec.theme === 'kurzgesagt';
  const cardBg = isDark ? 'rgba(13, 19, 44, 0.94)' : '#F5EFE0';
  const ink = isDark ? '#F8FAFC' : '#141416';
  const borderCol = isDark ? '#38D9F5' : '#141416';
  const lineCol = chartSpec.accentColor || art?.accentPrimary || '#C82B2B';

  drawRoundedCard(ctx, 0, 0, boxW, boxH, {
    fill: cardBg,
    stroke: borderCol,
    radius: 18 * scaleR,
    lineWidth: 4 * scaleR,
    shadowOffset: 8 * scaleR,
  });

  // Title & Kicker (clipped cleanly so long titles NEVER collide with the right-side hero metric badge!)
  const pad = 34 * scaleR;
  const hasHeroMetric = Boolean(chartSpec.heroMetric || chartSpec.metric);
  const maxTitleW = hasHeroMetric ? boxW * 0.60 : boxW - pad * 2;
  if (chartSpec.kicker || chartSpec.eyebrow) {
    ctx.font = `700 ${Math.round(17 * scaleR)}px Menlo, monospace`;
    ctx.fillStyle = lineCol;
    ctx.fillText(String(chartSpec.kicker || chartSpec.eyebrow).toUpperCase(), pad, pad + 10 * scaleR, maxTitleW);
  }
  if (chartSpec.title || chartSpec.headline) {
    ctx.font = `900 ${Math.round((isFullStage ? 40 : 26) * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
    ctx.fillStyle = ink;
    ctx.fillText(String(chartSpec.title || chartSpec.headline), pad, pad + (isFullStage ? 56 : 42) * scaleR, maxTitleW);
  }

  const pts = Array.isArray(chartSpec.points) ? chartSpec.points : [];
  if (pts.length >= 2) {
    const plotX = pad + 24 * scaleR;
    const plotY = pad + (isFullStage ? 96 : 74) * scaleR;
    const plotW = boxW - pad * 2 - 36 * scaleR;
    const plotH = boxH - plotY - pad - 34 * scaleR;

    const vals = pts.map((p) => Number(typeof p === 'number' ? p : (p.value ?? p.y ?? 0)));
    const minV = Math.min(0, ...vals);
    const maxV = Math.max(minV + 1, ...vals) * 1.1;

    // Subtle grid lines
    ctx.strokeStyle = isDark ? 'rgba(148,163,184,0.18)' : 'rgba(20,20,22,0.14)';
    ctx.lineWidth = Math.max(1, 1.5 * scaleR);
    for (let g = 0; g <= 3; g++) {
      const gy = plotY + (g / 3) * plotH;
      ctx.beginPath();
      ctx.moveTo(plotX, gy);
      ctx.lineTo(plotX + plotW, gy);
      ctx.stroke();
    }

    const drawProgress = easeOutCubic(clamp((sec - appear - 0.12) / 0.85, 0, 1));
    const coords = vals.map((v, idx) => ({
      x: plotX + (idx / (vals.length - 1)) * plotW,
      y: plotY + plotH - ((v - minV) / (maxV - minV)) * plotH,
      label: typeof pts[idx] === 'object' ? String(pts[idx].label ?? '') : '',
      val: v,
    }));

    // Progressive animated line draw
    const maxSeg = (coords.length - 1) * drawProgress;
    ctx.strokeStyle = lineCol;
    ctx.lineWidth = Math.max(2.5, 6 * scaleR);
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.beginPath();
    for (let i = 0; i < coords.length; i++) {
      if (i === 0) {
        ctx.moveTo(coords[0].x, coords[0].y);
      } else if (i <= Math.floor(maxSeg)) {
        ctx.lineTo(coords[i].x, coords[i].y);
      } else if (i - 1 < maxSeg) {
        const frac = maxSeg - (i - 1);
        ctx.lineTo(lerp(coords[i - 1].x, coords[i].x, frac), lerp(coords[i - 1].y, coords[i].y, frac));
      }
    }
    ctx.stroke();

    // Nodes & labels
    ctx.font = `700 ${Math.round(16 * scaleR)}px Menlo, monospace`;
    for (let i = 0; i < coords.length; i++) {
      if (i > maxSeg + 0.05) continue;
      const c = coords[i];
      ctx.fillStyle = cardBg;
      ctx.strokeStyle = lineCol;
      ctx.lineWidth = Math.max(2, 4 * scaleR);
      ctx.beginPath();
      ctx.arc(c.x, c.y, 7 * scaleR, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      if (c.label) {
        ctx.fillStyle = ink;
        ctx.textAlign = 'center';
        ctx.fillText(c.label, c.x, plotY + plotH + 26 * scaleR);
      }
    }
    ctx.textAlign = 'left';
  }

  if (chartSpec.heroMetric) {
    ctx.font = `900 ${Math.round(44 * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
    ctx.fillStyle = lineCol;
    ctx.textAlign = 'right';
    ctx.fillText(String(chartSpec.heroMetric), boxW - pad, pad + 44 * scaleR);
    ctx.textAlign = 'left';
  }
  ctx.restore();
}

// ---------------------------------------------------------------------------
// 8. Unified Cinema Chrome: Cards, StampTitle, Transitions, Kinetic Captions
// ---------------------------------------------------------------------------
function drawRoundedCard(ctx, x, y, w, h, { fill, stroke = '#141416', radius = 12, lineWidth = 3.5, shadowOffset = 5 }) {
  if (shadowOffset > 0) {
    ctx.fillStyle = 'rgba(20, 20, 22, 0.85)';
    ctx.beginPath();
    ctx.roundRect(x + shadowOffset, y + shadowOffset, w, h, radius);
    ctx.fill();
  }
  ctx.fillStyle = fill;
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, radius);
  ctx.fill();
  if (lineWidth > 0 && stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }
}

function drawStampOverlay(ctx, overlay, art, w, h, sec, durSec, hasCaptions) {
  if (!overlay || !overlay.headline) return;
  const appear = Number(overlay.appearAtSec ?? 0.08);
  if (sec < appear) return;
  const scaleR = w / 1920;
  const style = overlay.style || 'editorial-bar';
  const enterT = clamp((sec - appear) / 0.22, 0, 1);
  const exitOp = durSec - sec < 0.25 ? clamp((durSec - sec) / 0.25, 0, 1) : 1;

  ctx.save();
  ctx.globalAlpha = exitOp;
  const accent = art?.accentPrimary || '#C82B2B';

  if (style === 'stamp-slam') {
    if (overlay.blurBackground !== false) {
      ctx.fillStyle = `rgba(10, 12, 18, ${(0.42 * enterT).toFixed(3)})`;
      ctx.fillRect(0, 0, w, h);
    }
    const sc = lerp(1.32, 1.0, easeOutBack(enterT, 1.25));
    ctx.translate(w * 0.5, h * 0.46);
    ctx.rotate(-0.035);
    ctx.scale(sc, sc);
    ctx.font = `900 ${Math.round(64 * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
    const tw = ctx.measureText(String(overlay.headline)).width;
    const bw = tw + 88 * scaleR;
    const bh = (overlay.subline ? 138 : 104) * scaleR;
    drawRoundedCard(ctx, -bw * 0.5, -bh * 0.5, bw, bh, {
      fill: '#F5EFE0',
      stroke: accent,
      radius: 14 * scaleR,
      lineWidth: 6 * scaleR,
      shadowOffset: 8 * scaleR,
    });
    ctx.fillStyle = '#141416';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(String(overlay.headline), 0, overlay.subline ? -14 * scaleR : 0);
    if (overlay.subline) {
      ctx.font = `700 ${Math.round(24 * scaleR)}px Menlo, monospace`;
      ctx.fillStyle = accent;
      ctx.fillText(String(overlay.subline), 0, 34 * scaleR);
    }
  } else if (style === 'source-tag') {
    const x = 48 * scaleR;
    const y = 42 * scaleR;
    ctx.font = `700 ${Math.round(20 * scaleR)}px Menlo, monospace`;
    const txt = String(overlay.headline);
    const tw = ctx.measureText(txt).width;
    drawRoundedCard(ctx, x, y, tw + 34 * scaleR, 42 * scaleR, {
      fill: 'rgba(15, 18, 26, 0.86)',
      stroke: 'rgba(255,255,255,0.22)',
      radius: 8 * scaleR,
      lineWidth: 1.5 * scaleR,
      shadowOffset: 0,
    });
    ctx.fillStyle = '#F5EFE0';
    ctx.textBaseline = 'middle';
    ctx.fillText(txt, x + 17 * scaleR, y + 21 * scaleR);
  } else {
    // editorial-bar / world-pinned
    const botPx = (hasCaptions ? Math.max(165, Number(overlay.editorialBarBottomPx ?? 165)) : 72) * scaleR;
    const slideX = lerp(-40 * scaleR, 0, easeOutCubic(enterT));
    const x = 68 * scaleR + slideX;
    const y = h - botPx - 86 * scaleR;
    ctx.font = `900 ${Math.round(36 * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
    const tw = ctx.measureText(String(overlay.headline)).width;
    const bw = tw + 54 * scaleR;
    const bh = (overlay.subline ? 84 : 62) * scaleR;
    drawRoundedCard(ctx, x, y, bw, bh, {
      fill: 'rgba(16, 19, 27, 0.92)',
      stroke: accent,
      radius: 10 * scaleR,
      lineWidth: 3 * scaleR,
      shadowOffset: 4 * scaleR,
    });
    ctx.fillStyle = '#F8FAFC';
    ctx.textBaseline = 'top';
    ctx.fillText(String(overlay.headline), x + 24 * scaleR, y + 12 * scaleR);
    if (overlay.subline) {
      ctx.font = `600 ${Math.round(18 * scaleR)}px Menlo, monospace`;
      ctx.fillStyle = '#CBD5E1';
      ctx.fillText(String(overlay.subline), x + 24 * scaleR, y + 52 * scaleR);
    }
  }
  ctx.restore();
}

function drawKineticCaptions(ctx, sec, captionWords, scaleR, accentHex) {
  if (!captionWords || captionWords.length === 0) return;
  let activeIdx = -1;
  for (let i = 0; i < captionWords.length; i++) {
    const w = captionWords[i];
    const st = Number(w.startSec ?? w.start_sec ?? 0);
    const en = Number(w.endSec ?? w.end_sec ?? st + 0.1);
    if (sec >= st - 0.04 && sec <= en + 0.08) {
      activeIdx = i;
      break;
    }
  }
  if (activeIdx < 0) return;

  const chunkSize = 4;
  const cStart = Math.floor(activeIdx / chunkSize) * chunkSize;
  const chunk = captionWords.slice(cStart, cStart + chunkSize);
  const localActive = activeIdx - cStart;

  const canvasW = ctx.canvas.width;
  const canvasH = ctx.canvas.height;
  const fontPx = Math.max(14, Math.round(44 * scaleR));
  ctx.save();
  ctx.font = `900 ${fontPx}px Inter, "Helvetica Neue", Arial, sans-serif`;
  ctx.textBaseline = 'middle';

  const gap = Math.round(14 * scaleR);
  const texts = chunk.map((item) => String(item.word || ''));
  const widths = texts.map((t) => ctx.measureText(t).width);
  const totalW = widths.reduce((a, b) => a + b, 0) + gap * Math.max(0, texts.length - 1);

  const padX = Math.round(26 * scaleR);
  const pillH = Math.round(68 * scaleR);
  const cx = canvasW * 0.5;
  const pillY = canvasH - Math.round(108 * scaleR);

  ctx.fillStyle = 'rgba(14, 16, 22, 0.84)';
  ctx.beginPath();
  ctx.roundRect(cx - totalW * 0.5 - padX, pillY, totalW + padX * 2, pillH, Math.round(15 * scaleR));
  ctx.fill();

  let xCur = cx - totalW * 0.5;
  const yMid = pillY + pillH * 0.52;
  for (let i = 0; i < texts.length; i++) {
    const isAct = i === localActive;
    ctx.save();
    if (isAct) {
      const wCenter = xCur + widths[i] * 0.5;
      ctx.translate(wCenter, yMid);
      ctx.scale(1.07, 1.07);
      ctx.translate(-wCenter, -yMid);
    }
    ctx.fillStyle = 'rgba(0, 0, 0, 0.86)';
    ctx.fillText(texts[i], xCur + 2 * scaleR, yMid + 2 * scaleR);
    ctx.fillStyle = isAct ? accentHex : '#F5EFE0';
    ctx.fillText(texts[i], xCur, yMid);
    ctx.restore();
    xCur += widths[i] + gap;
  }
  ctx.restore();
}

function drawTransitionOverlay(ctx, kind, sec, w, h) {
  if (!kind || kind === 'cut' || sec > 0.36) return;
  const p = sec / 0.32;
  if (p >= 1) return;
  ctx.save();
  if (kind === 'film-burn-flash') {
    const op = (1 - easeOutCubic(p)) * 0.78;
    const g = ctx.createRadialGradient(w * 0.7, h * 0.3, 10, w * 0.5, h * 0.5, w * 0.8);
    g.addColorStop(0, `rgba(255, 220, 140, ${op.toFixed(3)})`);
    g.addColorStop(0.5, `rgba(255, 95, 31, ${(op * 0.75).toFixed(3)})`);
    g.addColorStop(1, 'rgba(20, 10, 5, 0)');
    ctx.globalCompositeOperation = 'screen';
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  } else if (kind === 'solid-matte-wipe' || kind === 'card-whip-slide') {
    const wipeW = (1 - easeOutCubic(p)) * w;
    ctx.fillStyle = '#141416';
    ctx.fillRect(w - wipeW, 0, wipeW, h);
  } else if (kind === 'fadeblack' || kind === 'fade') {
    ctx.fillStyle = `rgba(10, 12, 16, ${(1 - easeOutCubic(p)).toFixed(3)})`;
    ctx.fillRect(0, 0, w, h);
  } else if (kind === 'whip-pan-blur' || kind === 'rgb-glitch-tear') {
    const op = (1 - p) * 0.45;
    ctx.fillStyle = `rgba(56, 217, 245, ${op.toFixed(3)})`;
    ctx.fillRect(0, h * 0.28, w * (1 - p), 14);
    ctx.fillStyle = `rgba(255, 77, 109, ${op.toFixed(3)})`;
    ctx.fillRect(w * p, h * 0.66, w * (1 - p), 10);
  }
  ctx.restore();
}

// ---------------------------------------------------------------------------
// 9. Camera, Backdrop, Grain & FFmpeg Backpressure-Safe Raw RGBA Streamer
// ---------------------------------------------------------------------------
function evaluateCamera(shot, payload, sec, durSec) {
  const kfs = payload.cameraKeyframes;
  // v33.0 Cinematic Framing Presets (`wide` | `medium` | `closeup`): auto-frames upper torso or face!
  const framing = String(payload.framing || 'wide').toLowerCase();
  const heroes = (payload.actors || []).filter((a) => String(a.role || 'hero').toLowerCase() !== 'crowd');
  const focusActor = heroes.find((a) => a.speaking) || heroes[0];
  let baseZoom = 1.0;
  let baseFx = 50;
  let baseFy = 50;
  if (framing === 'medium') {
    baseZoom = 1.36;
    baseFx = Number(payload.focusXPct ?? focusActor?.xPct ?? 50);
    baseFy = 60;
  } else if (framing === 'closeup') {
    baseZoom = 1.82;
    baseFx = Number(payload.focusXPct ?? focusActor?.xPct ?? 50);
    baseFy = 48;
  }

  let zoom = baseZoom;
  let fx = baseFx;
  let fy = baseFy;

  if (Array.isArray(kfs) && kfs.length > 0) {
    const sorted = [...kfs].sort((a, b) => Number(a.atSec ?? 0) - Number(b.atSec ?? 0));
    let idx = 0;
    for (let i = 0; i < sorted.length; i++) {
      if (sec >= Number(sorted[i].atSec ?? 0)) idx = i;
    }
    const cur = sorted[idx];
    const nxt = sorted[Math.min(sorted.length - 1, idx + 1)];
    if (idx === sorted.length - 1 || nxt.transition === 'cut') {
      zoom = baseZoom * Number(cur.zoom ?? 1);
      fx = Number(cur.focusXPct ?? cur.fx ?? baseFx);
      fy = Number(cur.focusYPct ?? cur.fy ?? baseFy);
    } else {
      const span = Math.max(0.05, Number(nxt.atSec ?? 0) - Number(cur.atSec ?? 0));
      const t = easeInOutCubic(clamp((sec - Number(cur.atSec ?? 0)) / span, 0, 1));
      zoom = baseZoom * lerp(Number(cur.zoom ?? 1), Number(nxt.zoom ?? 1), t);
      fx = lerp(Number(cur.focusXPct ?? cur.fx ?? baseFx), Number(nxt.focusXPct ?? nxt.fx ?? baseFx), t);
      fy = lerp(Number(cur.focusYPct ?? cur.fy ?? baseFy), Number(nxt.focusYPct ?? nxt.fy ?? baseFy), t);
    }
  } else {
    const move = shot.cameraMove || 'static';
    const p = clamp(sec / Math.max(0.5, durSec), 0, 1);
    if (move === 'dolly-in') zoom = baseZoom * lerp(1.0, 1.07, easeInOutQuad(p));
    else if (move === 'dolly-out') zoom = baseZoom * lerp(1.08, 1.0, easeInOutQuad(p));
    else if (move === 'pan-right') { zoom = baseZoom * 1.06; fx = lerp(baseFx - 4, baseFx + 4, p); }
    else if (move === 'pan-left') { zoom = baseZoom * 1.06; fx = lerp(baseFx + 4, baseFx - 4, p); }
    else if (move === 'snap-in') zoom = baseZoom * lerp(1.0, 1.12, easeOutBack(clamp(sec / 0.25, 0, 1), 1.2));
  }

  // Optional impactFx damped camera micro-shake
  let shakeX = 0;
  let shakeY = 0;
  const imp = payload.impactFx;
  if (imp && imp.atSec !== undefined) {
    const dt = sec - Number(imp.atSec);
    if (dt >= 0 && dt < 0.24) {
      const decay = Math.exp(-dt * 14);
      shakeX = Math.sin(dt * 175) * 9 * decay;
      shakeY = Math.cos(dt * 210) * 6.5 * decay;
    }
  }
  return { zoom, fx, fy, shakeX, shakeY };
}

async function loadCachedImage(filePath) {
  const abs = path.resolve(filePath);
  const stat = fs.statSync(abs);
  const key = `${abs}:${stat.mtimeMs}`;
  if (IMAGE_CACHE.has(key)) return IMAGE_CACHE.get(key);
  const img = await loadImage(abs);
  IMAGE_CACHE.set(key, img);
  return img;
}

async function loadPaperTiles(w, h) {
  const key = `${w}x${h}`;
  if (PAPER_TILE_CACHE.has(key)) return PAPER_TILE_CACHE.get(key);
  const tiles = [];
  for (let i = 0; i < 4; i++) {
    const p = path.join(TEXTURE_DIR, `paper_crumple_${i}.png`);
    if (!fs.existsSync(p)) continue;
    const img = await loadCachedImage(p);
    const tc = createCanvas(w, h);
    const tctx = tc.getContext('2d');
    for (let y = 0; y < h; y += img.height) {
      for (let x = 0; x < w; x += img.width) {
        tctx.drawImage(img, x, y);
      }
    }
    tiles.push(tc);
  }
  PAPER_TILE_CACHE.set(key, tiles);
  return tiles;
}

function findFfmpeg() {
  const candidates = [
    process.env.FFMPEG_BIN,
    path.join(os.homedir(), '.local', 'bin', 'ffmpeg'),
    '/opt/homebrew/bin/ffmpeg',
    '/usr/local/bin/ffmpeg',
    'ffmpeg',
  ].filter(Boolean);
  for (const c of candidates) {
    if (c === 'ffmpeg' || fs.existsSync(c)) return c;
  }
  return 'ffmpeg';
}

let _vtSupported = null;
function hasVideoToolbox(ffmpeg) {
  if (_vtSupported !== null) return _vtSupported;
  if (process.platform !== 'darwin' || process.env.STUDIO_DISABLE_HW_ENCODE === '1') {
    _vtSupported = false;
    return false;
  }
  try {
    const out = execFileSync(ffmpeg, ['-hide_banner', '-encoders'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
    _vtSupported = out.includes('h264_videotoolbox');
  } catch {
    _vtSupported = false;
  }
  return _vtSupported;
}

async function writeFrameWithBackpressure(stdin, buf) {
  if (!stdin.write(buf)) {
    await new Promise((resolve) => stdin.once('drain', resolve));
  }
}

// ---------------------------------------------------------------------------
// 10. Shot Renderer (Streams Skia RGBA Directly to FFmpeg VideoToolbox)
// ---------------------------------------------------------------------------
async function renderOneJob(job) {
  const t0 = performance.now();
  const {
    shot,
    artDirection = {},
    mediaPaths = {},
    svgPaths = {},
    output,
    fps = 30,
    width = 1920,
    height = 1080,
    draft = false,
    animatic = false,
  } = job;

  const shotId = String(shot.shotId || 'shot');
  const shotKind = String(shot.shotKind || 'svg_puppet_stage');
  const payload = shot.payload || {};
  const dur = Number(shot.renderDurationSec ?? shot.durationSec ?? 3.0);
  const totalFrames = Math.max(1, Math.round(dur * fps));
  const scaleR = width / 1920;
  const captionWords = shot.showKineticCaptions !== false ? shot.captionWords : null;
  const hasCaptions = Array.isArray(captionWords) && captionWords.length > 0;

  // Preload static backdrop (pre-composited with dim + radial vignette ONCE per shot!)
  let staticBgCanvas = null;
  const bgKey = payload.backdropImageKey || payload.mediaKey;
  if (bgKey && mediaPaths[bgKey] && fs.existsSync(mediaPaths[bgKey])) {
    const bgImg = await loadCachedImage(mediaPaths[bgKey]);
    staticBgCanvas = createCanvas(width, height);
    const bctx = staticBgCanvas.getContext('2d');
    const coverScale = Math.max(width / bgImg.width, height / bgImg.height);
    const dw = bgImg.width * coverScale;
    const dh = bgImg.height * coverScale;
    bctx.drawImage(bgImg, (width - dw) * 0.5, (height - dh) * 0.5, dw, dh);

    const dim = Number(payload.backdropDim ?? 0);
    if (dim > 0.01) {
      bctx.fillStyle = `rgba(0, 0, 0, ${Math.min(0.85, dim).toFixed(3)})`;
      bctx.fillRect(0, 0, width, height);
    }
    const vig = bctx.createRadialGradient(width * 0.5, height * 0.5, width * 0.26, width * 0.5, height * 0.5, width * 0.72);
    vig.addColorStop(0, 'rgba(0,0,0,0)');
    vig.addColorStop(1, 'rgba(16,14,12,0.34)');
    bctx.fillStyle = vig;
    bctx.fillRect(0, 0, width, height);
  } else if (shotKind === 'svg_puppet_stage' || shotKind === 'cutting_mat_evidence_stage' || shotKind === 'editorial_line_chart_stage') {
    staticBgCanvas = createCanvas(width, height);
    const bctx = staticBgCanvas.getContext('2d');
    bctx.fillStyle = artDirection.paperSurface || '#F5EFE0';
    bctx.fillRect(0, 0, width, height);
    const vig = bctx.createRadialGradient(width * 0.5, height * 0.5, width * 0.26, width * 0.5, height * 0.5, width * 0.72);
    vig.addColorStop(0, 'rgba(0,0,0,0)');
    vig.addColorStop(1, 'rgba(16,14,12,0.22)');
    bctx.fillStyle = vig;
    bctx.fillRect(0, 0, width, height);
  }

  // v35.0: Preload Pure-SVG 2.5D Paper-Cutout Diorama + Borderless Cutout Actors
  let paperDiorama = null;
  const paperActorRigs = new Map();
  if (shotKind === 'paper_diorama_stage') {
    const dKey = String(payload.dioramaKey || '');
    const dRawPath = svgPaths[dKey] || payload.dioramaSvg || '';
    const dResolved = dRawPath ? (path.isAbsolute(dRawPath) ? dRawPath : path.join(ROOT, dRawPath)) : '';
    if (!dResolved || !fs.existsSync(dResolved)) {
      throw new Error(`paper_diorama_stage '${shot.shotId}' missing diorama SVG (dioramaKey='${dKey}', dioramaSvg='${payload.dioramaSvg || ''}')`);
    }
    paperDiorama = await loadPaperDioramaSvg(dResolved, width, height);
    for (const act of (payload.actors || [])) {
      if (!act || typeof act !== 'object') continue;
      const aid = String(act.id || act.svgKey || 'actor');
      const aKey = String(act.svgKey || act.puppetId || aid);
      const aRaw = svgPaths[aKey] || act.actorSvg || '';
      const aResolved = aRaw ? (path.isAbsolute(aRaw) ? aRaw : path.join(ROOT, aRaw)) : '';
      if (aResolved && fs.existsSync(aResolved)) {
        paperActorRigs.set(aid, await loadPaperCutoutActorSvg(aResolved));
      }
    }
  }

  // Preload actors (SVG decomposed limb rigs OR in-process OpenBone sessions — auto-compiles SVG->.obone when rigMode='ik-mesh'!)
  const actors = shotKind === 'paper_diorama_stage' ? [] : [...(payload.actors || [])].sort((a, b) => Number(a.zIndex ?? 10) - Number(b.zIndex ?? 10));
  if (shotKind === 'openbone_rig_stage' && actors.length === 0 && (payload.obonePath || payload.svgKey || payload.puppetId)) {
    actors.push({
      id: 'obone_hero',
      obonePath: payload.obonePath,
      svgKey: payload.svgKey || payload.puppetId,
      rigMode: 'ik-mesh',
      animation: payload.animation || 'idle',
      stateMachine: payload.stateMachine,
      steps: payload.steps,
      skin: payload.skin,
      xPct: payload.xPct ?? 50,
      bottomPx: payload.bottomPx ?? 120,
      heightPx: payload.heightPx ?? 580,
    });
  }

  const actorRigs = new Map();
  const actorObones = new Map();
  for (const act of actors) {
    const aid = String(act.id || act.svgKey || 'actor');
    const key = String(act.svgKey || act.puppetId || aid);
    let obPath = act.obonePath || (payload.obonePath && actors.length === 1 ? payload.obonePath : null);
    if (!obPath && (shotKind === 'openbone_rig_stage' || act.rigMode === 'ik-mesh' || payload.rigMode === 'ik-mesh') && svgPaths[key] && OpenBoneCore) {
      const autoObone = path.join(os.tmpdir(), `studio_auto_v3_${key}_${createHash('sha1').update(svgPaths[key]).digest('hex').slice(0, 8)}.obone`);
      if (!fs.existsSync(autoObone)) {
        await compileSvgPuppetToOboneFile(svgPaths[key], autoObone);
      }
      obPath = autoObone;
    }
    if (obPath) {
      const resolvedOb = path.isAbsolute(obPath) ? obPath : path.join(ROOT, obPath);
      if (fs.existsSync(resolvedOb)) {
        const entry = await loadOpenBoneActor(resolvedOb);
        const inst = new OpenBoneRuntime.OpenBoneInstance(entry.doc);
        if (act.skin) inst.skeleton.setSkin(act.skin);
        const animName = act.animation || payload.animation || 'idle';
        if (entry.doc.animations?.some((a) => a.name === animName)) {
          inst.animationState.setAnimation(0, animName, true, 0);
          inst.advance(0);
        }
        actorObones.set(aid, { entry, inst, lastSec: 0 });
        continue;
      }
    }
    const sp = svgPaths[key];
    if (sp && fs.existsSync(sp)) {
      actorRigs.set(aid, await loadPuppetRig(sp));
    }
  }

  // Preload spring pop-in SVG props
  const propsList = Array.isArray(payload.props) ? payload.props : [];
  const propSprites = new Map();
  for (let i = 0; i < propsList.length; i++) {
    const pkey = String(propsList[i].svgKey || '');
    const sp = svgPaths[pkey];
    if (sp && fs.existsSync(sp)) {
      const raw = fs.readFileSync(sp, 'utf8');
      const vb = extractViewBox(raw);
      propSprites.set(i, await rasterizeTrimmedSlot(raw, vb, 2));
    }
  }

  const usePaper = payload.paperTexture !== false && (shotKind === 'svg_puppet_stage' || Boolean(staticBgCanvas));
  const paperTiles = usePaper ? await loadPaperTiles(width, height) : [];
  const paperStep = Math.max(1, Math.round(fps / 12));

  // Pre-bake 4 tactile paper grain backdrop variants ONCE per shot to eliminate per-frame full-canvas multiply blending
  let staticBgVariants = null;
  if (staticBgCanvas && paperTiles.length > 0) {
    staticBgVariants = paperTiles.map((tile) => {
      const vc = createCanvas(width, height);
      const vctx = vc.getContext('2d');
      vctx.drawImage(staticBgCanvas, 0, 0);
      vctx.globalCompositeOperation = 'multiply';
      vctx.globalAlpha = 0.075;
      vctx.drawImage(tile, 0, 0);
      return vc;
    });
  }

  // Spawn FFmpeg raw RGBA stdin encoder
  fs.mkdirSync(path.dirname(output), { recursive: true });
  const ffmpeg = findFfmpeg();
  const useVt = hasVideoToolbox(ffmpeg);
  const bitrate = draft || width < 1920 ? '4M' : '10M';
  const encArgs = useVt
    ? ['-c:v', 'h264_videotoolbox', '-b:v', bitrate]
    : ['-c:v', 'libx264', '-preset', draft ? 'veryfast' : 'fast', '-crf', draft ? '20' : '17'];

  const ffProc = spawn(
    ffmpeg,
    [
      '-y', '-hide_banner', '-loglevel', 'error',
      '-f', 'rawvideo', '-vcodec', 'rawvideo',
      '-s', `${width}x${height}`, '-pix_fmt', 'rgba', '-r', String(fps),
      '-i', '-',
      '-frames:v', String(totalFrames),
      ...encArgs,
      '-pix_fmt', 'yuv420p', '-color_range', 'tv', '-colorspace', 'bt709',
      '-movflags', '+faststart', '-an',
      output,
    ],
    { stdio: ['pipe', 'ignore', 'pipe'] },
  );

  let ffStderr = '';
  ffProc.stderr.on('data', (chunk) => { ffStderr += chunk.toString(); });
  const ffExit = new Promise((resolve, reject) => {
    ffProc.on('error', reject);
    ffProc.on('close', (code) => resolve(code));
  });

  const canvas = createCanvas(width, height);
  const ctx = canvas.getContext('2d');
  const obRenderer = OpenBoneRender ? new OpenBoneRender.CanvasRenderer(ctx, () => null) : null;
  const accentHex = artDirection.accentAlert || artDirection.accentPrimary || '#E5A823';
  const transitionKind = String(payload.transitionFx ?? shot.transitionIn ?? '');
  const isFullChartStage = shotKind === 'editorial_line_chart_stage' || shotKind === 'cutting_mat_evidence_stage';

  const frameIndices = animatic ? [Math.max(0, Math.round(totalFrames * 0.45))] : Array.from({ length: totalFrames }, (_, i) => i);
  let animaticBuf = null;

  for (let idx = 0; idx < frameIndices.length; idx++) {
    const f = frameIndices[idx];
    const sec = f / Math.max(1, fps);
    const cam = evaluateCamera(shot, payload, sec, dur);
    const camOffset = {
      x: ((cam.fx - 50) / 100) * width * Math.max(0, cam.zoom - 1),
      y: ((cam.fy - 50) / 100) * height * Math.max(0, cam.zoom - 1),
    };

    ctx.clearRect(0, 0, width, height);

    if (shotKind === 'paper_diorama_stage' && paperDiorama) {
      renderPaperDioramaFrame(ctx, {
        diorama: paperDiorama,
        actorRigs: paperActorRigs,
        payload,
        width,
        height,
        sec,
        dur,
        captionWords,
      });
    } else {
    // Camera-transformed world layer
    ctx.save();
    const originX = (cam.fx / 100) * width;
    const originY = (cam.fy / 100) * height;
    ctx.translate(originX + cam.shakeX * scaleR, originY + cam.shakeY * scaleR);
    ctx.scale(cam.zoom, cam.zoom);
    ctx.translate(-originX, -originY);

    if (staticBgVariants) {
      ctx.drawImage(staticBgVariants[Math.floor(f / paperStep) % staticBgVariants.length], 0, 0);
    } else if (staticBgCanvas) {
      ctx.drawImage(staticBgCanvas, 0, 0);
    } else {
      drawKurzgesagtWorld(ctx, payload, width, height, sec, camOffset);
    }

    // Kurzgesagt / Editorial spring pop-in vector props
    for (let pi = 0; pi < propsList.length; pi++) {
      const pSpec = propsList[pi];
      const appear = Number(pSpec.appearAtSec ?? 0);
      if (sec < appear) continue;
      const spr = propSprites.get(pi);
      if (!spr) continue;
      const popT = clamp((sec - appear) / Math.max(0.15, Number(pSpec.popSec ?? 0.35)), 0, 1);
      const sc = Math.max(0.04, easeOutBack(popT, 1.4));
      const sizePx = Number(pSpec.sizePx ?? 220) * scaleR * sc;
      const px = (Number(pSpec.xPct ?? 50) / 100) * width;
      const py = (Number(pSpec.yPct ?? 50) / 100) * height + Math.sin(sec * 2.2 + pi) * 5 * scaleR;
      if (pSpec.glow) {
        const g = getGlowSprite((pSpec.glowColor || '#38D9F5').slice(0, 7), Math.round(sizePx * 0.65));
        ctx.save();
        ctx.globalCompositeOperation = 'lighter';
        ctx.globalAlpha = 0.45;
        ctx.drawImage(g, px - g.width * 0.5, py - g.height * 0.5);
        ctx.restore();
      }
      ctx.drawImage(spr.canvas, px - sizePx * 0.5, py - sizePx * 0.5, sizePx, sizePx);
    }

    // v33.0 Visual Metaphor Setpiece (animated Kurzgesagt vault drain, bond iceberg, domino collapse, etc.)
    if (payload.metaphor) {
      drawVisualMetaphor(ctx, payload.metaphor, width, height, sec, dur, getGlowSprite);
    }

    // Inline or full-stage editorial chart / cutting-mat evidence card
    if (shotKind === 'cutting_mat_evidence_stage') {
      drawCuttingMatEvidence(ctx, payload, artDirection, width, height, sec);
    } else if (shotKind === 'editorial_line_chart_stage') {
      drawInlineOrEditorialChart(ctx, payload, artDirection, width, height, sec, true);
    } else if (payload.inlineChart) {
      drawInlineOrEditorialChart(ctx, payload.inlineChart, artDirection, width, height, sec, false);
    }

    // Depth-ordered Actors: background `crowd` plane (0.68x scale, atmospheric depth) rendered BEFORE foreground `hero` actors!
    const orderedActors = [...actors].sort((a, b) => {
      const ra = String(a.role || 'hero').toLowerCase() === 'crowd' ? 0 : 1;
      const rb = String(b.role || 'hero').toLowerCase() === 'crowd' ? 0 : 1;
      return ra - rb || Number(a.zIndex ?? 10) - Number(b.zIndex ?? 10);
    });
    const speakerActor = orderedActors.find((a) => String(a.role || 'hero').toLowerCase() !== 'crowd' && Boolean(a.speaking || (a.poses || []).some((p) => p.speaking)));
    const shotContext = {
      speakerXPct: speakerActor ? Number(speakerActor.xPct ?? 50) : null,
      metaphorXPct: payload.metaphor ? Number(payload.metaphor.xPct ?? 66) : null,
      chartXPct: payload.inlineChart ? Number(payload.inlineChart.xPct ?? 69) : null,
    };
    for (const act of orderedActors) {
      const isCrowd = String(act.role || 'hero').toLowerCase() === 'crowd';
      const aid = String(act.id || act.svgKey || 'actor');
      const rig = actorRigs.get(aid);
      const ob = actorObones.get(aid);
      const st = evaluateActorState(act, sec, captionWords, rig, shotContext);

      const depthScale = isCrowd ? 0.66 : 1.0;
      const hPx = Number(act.heightPx ?? 520) * depthScale * scaleR;
      const wPx = (hPx * 400) / 520;
      const cx = (st.xPct / 100) * width;
      // Keep foreground wide-shot actors safely above KineticCaptions (`bottomPx >= 145`) so captions NEVER overlap shoes!
      const safeBottomPx = isCrowd
        ? Math.max(195, st.bottomPx + 54)
        : (hasCaptions && String(payload.framing || 'wide').toLowerCase() === 'wide' ? Math.max(142, st.bottomPx) : st.bottomPx);
      const yBottom = height - safeBottomPx * scaleR;

      ctx.save();
      if (isCrowd) ctx.globalAlpha = 0.78;

      // Grounded contact shadow
      ctx.save();
      ctx.fillStyle = isCrowd ? 'rgba(10, 12, 22, 0.22)' : 'rgba(16, 14, 12, 0.34)';
      ctx.beginPath();
      ctx.ellipse(cx, yBottom + 3 * scaleR, wPx * 0.28 * st.scaleX, Math.max(3, 14 * scaleR * st.scaleY), 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      if (ob && obRenderer) {
        const dtAdv = Math.max(0, sec - ob.lastSec);
        ob.lastSec = sec;
        let rem = dtAdv;
        while (rem > 1e-6) {
          const step = Math.min(rem, 1 / 60);
          ob.inst.advance(step);
          rem -= step;
        }
        ob.inst.skeleton.updateWorldTransform();
        obRenderer.images = (imgId) => ob.entry.images.get(imgId);
        const obZoom = (hPx / Math.max(1, ob.entry.doc.height)) * st.scaleY * cam.zoom;
        const scrX = originX + cam.shakeX * scaleR + (cx - originX) * cam.zoom;
        const scrY = originY + cam.shakeY * scaleR + (yBottom - originY) * cam.zoom;
        ctx.save();
        obRenderer.render(ob.inst.skeleton, {
          clear: false,
          background: null,
          bones: false,
          boundingBoxes: false,
          view: {
            x: scrX - ob.entry.doc.originX * obZoom,
            y: scrY - ob.entry.doc.originY * obZoom,
            zoom: obZoom,
          },
        });
        ctx.restore();
      } else if (rig) {
        drawArticulatedPuppet(ctx, rig, st, cx, yBottom, wPx, hPx);
      }

      // Expressive timed acting emblem (fades cleanly after 1.4s; suppressed on background crowd!)
      if (!isCrowd && st.emblem) {
        drawActorEmblem(ctx, st.emblem, cx, yBottom - hPx * st.scaleY + st.rootDyPx * (hPx / 520), scaleR, sec, st.emblemAgeSec ?? 0);
      }
      ctx.restore();

      // Comic speech bubble pinned above actor
      if (st.speechBubble) {
        const btxt = String(st.speechBubble);
        ctx.save();
        ctx.font = `900 ${Math.round(28 * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
        const tw = ctx.measureText(btxt).width;
        const bw = tw + 40 * scaleR;
        const bh = 52 * scaleR;
        const bx = clamp(cx - bw * 0.5, 12 * scaleR, width - bw - 12 * scaleR);
        const by = Math.max(14 * scaleR, yBottom - hPx * st.scaleY - bh - 16 * scaleR);
        drawRoundedCard(ctx, bx, by, bw, bh, {
          fill: '#F5EFE0',
          stroke: '#141416',
          radius: 15 * scaleR,
          lineWidth: 3.8 * scaleR,
          shadowOffset: 5 * scaleR,
        });
        ctx.fillStyle = '#141416';
        ctx.textBaseline = 'middle';
        ctx.fillText(btxt, bx + 20 * scaleR, by + bh * 0.52);
        ctx.restore();
      }
    }

    // Foreground Additive HDR Particles / Swarms
    drawAdditiveParticles(ctx, payload, width, height, sec, camOffset);

    ctx.restore(); // end camera world

    // Unified subtle cotton-paper finish on editorial charts & evidence dossiers when paperFinish enabled
    if (isFullChartStage && payload.paperFinish !== false) {
      applyPaperFinishPass(ctx, width, height, { grainAlpha: 0.14, vignetteAlpha: 0.22 });
    }
    } // end non-paper_diorama_stage branch

    // 12fps tactile paper grain overlay (only needed when background was dynamic rather than pre-baked)
    if (!staticBgVariants && paperTiles.length > 0) {
      const tile = paperTiles[Math.floor(f / paperStep) % paperTiles.length];
      ctx.save();
      ctx.globalCompositeOperation = 'multiply';
      ctx.globalAlpha = 0.075;
      ctx.drawImage(tile, 0, 0);
      ctx.restore();
    }

    // Screen-pinned top emphasisText stamp
    const emph = payload.emphasisText;
    if (emph && emph.text && sec >= Number(emph.atSec ?? 0.25)) {
      const ePop = lerp(0.92, 1.0, easeOutCubic(clamp((sec - Number(emph.atSec ?? 0.25)) / 0.14, 0, 1)));
      const tone = emph.tone || 'crimson';
      const eBg = tone === 'gold' ? '#E5A823' : tone === 'navy' ? '#1E2D40' : '#C82B2B';
      const eInk = tone === 'gold' ? '#141416' : '#F5EFE0';

      ctx.save();
      ctx.translate(width * 0.5, 44 * scaleR);
      ctx.scale(ePop, ePop);
      ctx.font = `900 ${Math.round(34 * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
      const tw = ctx.measureText(String(emph.text)).width;
      let sw = 0;
      if (emph.subtext) {
        ctx.font = `700 ${Math.round(18 * scaleR)}px Menlo, monospace`;
        sw = ctx.measureText(String(emph.subtext)).width;
      }
      const bw = Math.max(tw, sw) + 56 * scaleR;
      const bh = (emph.subtext ? 84 : 58) * scaleR;
      drawRoundedCard(ctx, -bw * 0.5, 0, bw, bh, {
        fill: eBg,
        stroke: '#141416',
        radius: 10 * scaleR,
        lineWidth: 3.8 * scaleR,
        shadowOffset: 5.5 * scaleR,
      });
      ctx.fillStyle = eInk;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.font = `900 ${Math.round(34 * scaleR)}px Inter, Helvetica, Arial, sans-serif`;
      ctx.fillText(String(emph.text), 0, 11 * scaleR);
      if (emph.subtext) {
        ctx.font = `700 ${Math.round(18 * scaleR)}px Menlo, monospace`;
        ctx.fillText(String(emph.subtext), 0, 52 * scaleR);
      }
      ctx.restore();
    }

    // Unified StampTitle + KineticCaptions + TransitionOverlay
    drawStampOverlay(ctx, shot.overlay, artDirection, width, height, sec, dur, hasCaptions);
    drawKineticCaptions(ctx, sec, captionWords, scaleR, accentHex);
    drawTransitionOverlay(ctx, transitionKind, sec, width, height);

    const rawBytes = canvas.data();
    if (animatic) {
      animaticBuf = Buffer.from(rawBytes);
      break;
    }
    await writeFrameWithBackpressure(ffProc.stdin, rawBytes);
  }

  if (animatic && animaticBuf) {
    for (let i = 0; i < totalFrames; i++) {
      await writeFrameWithBackpressure(ffProc.stdin, animaticBuf);
    }
  }
  ffProc.stdin.end();
  const exitCode = await ffExit;
  if (exitCode !== 0 || !fs.existsSync(output)) {
    throw new Error(`Skia compositor FFmpeg failed for ${shotId} (rc=${exitCode}): ${ffStderr.trim()}`);
  }

  const elapsedSec = Number(((performance.now() - t0) / 1000).toFixed(2));
  return {
    ok: true,
    backend: 'skia-unified',
    shotId,
    frames: totalFrames,
    elapsedSec,
    effectiveFps: Number((totalFrames / Math.max(0.02, elapsedSec)).toFixed(2)),
    hwEncode: useVt,
    openboneActors: actorObones.size,
    outputPath: output,
  };
}

// ---------------------------------------------------------------------------
// 11. CLI Entrypoint (`--probe` | `--compile-obone` | `--job` | `--batch`)
// ---------------------------------------------------------------------------
function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k.startsWith('--')) {
      const key = k.slice(2);
      const nxt = argv[i + 1];
      if (!nxt || nxt.startsWith('--')) args[key] = true;
      else { args[key] = nxt; i++; }
    }
  }
  return args;
}

async function main() {
  const args = parseArgs(process.argv);
  if (args.probe) {
    const revHash = createHash('sha256')
      .update(fs.readFileSync(__filename))
      .update(fs.readFileSync(path.join(__dirname, 'motion_library.mjs')))
      .update(fs.readFileSync(path.join(__dirname, 'facial_logic.mjs')))
      .update(fs.readFileSync(path.join(__dirname, 'scenery_library.mjs')))
      .update(fs.readFileSync(path.join(__dirname, 'metaphor_stage.mjs')))
      .update(fs.readFileSync(path.join(__dirname, 'paper_craft_engine.mjs')))
      .update(fs.readFileSync(path.join(__dirname, 'paper_diorama_compositor.mjs')))
      .digest('hex');
    console.log(JSON.stringify({
      ok: true,
      skiaCanvas: true,
      openboneInProcess: Boolean(OpenBoneCore && OpenBoneRender && OpenBoneRuntime),
      videoToolbox: hasVideoToolbox(findFfmpeg()),
      poseCount: Object.keys(POSE_PRESETS).length,
      actionLoopCount: ACTION_LOOPS.length,
      composableAnimations: Object.keys(POSE_PRESETS).length * ACTION_LOOPS.length,
      scenePresetCount: SCENE_PRESETS.length,
      metaphorPresetCount: METAPHOR_PRESETS.length,
      expressionCount: CANONICAL_EXPRESSIONS.length,
      v34Kinematics: true,
      paperDioramaV35: true,
      revision: revHash,
    }));
    return;
  }

  if (args['compile-obone']) {
    if (!args.out) throw new Error('Missing --out <file.obone>');
    const res = await compileSvgPuppetToOboneFile(args['compile-obone'], args.out);
    console.log(JSON.stringify(res, null, 2));
    return;
  }

  if (args.batch || args.job) {
    if (
      process.env.STUDIO_BATCH_RUNNER !== '1' &&
      !process.env.PYTEST_CURRENT_TEST &&
      !args['unsafe-direct']
    ) {
      process.stderr.write(
        'REFUSED: Direct Skia compositor execution is blocked. Run through scripts/studio_batch_cli.py.\n',
      );
      process.exit(2);
    }
  }

  if (args.batch) {
    const jobs = JSON.parse(fs.readFileSync(args.batch, 'utf8'));
    const concurrency = Math.min(2, Math.max(1, jobs.length));
    const results = new Array(jobs.length);
    let nextIdx = 0;
    const workers = Array.from({ length: concurrency }, async () => {
      while (nextIdx < jobs.length) {
        const idx = nextIdx++;
        results[idx] = await renderOneJob(jobs[idx]);
      }
    });
    await Promise.all(workers);
    console.log(JSON.stringify({ ok: true, results }, null, 2));
    return;
  }

  if (args.job) {
    const job = JSON.parse(fs.readFileSync(args.job, 'utf8'));
    const res = await renderOneJob(job);
    console.log(JSON.stringify(res, null, 2));
    return;
  }

  throw new Error('Usage: skia_cinematic_compositor.mjs --probe | --batch <jobs.json> | --job <job.json> | --compile-obone <in.svg> --out <out.obone>');
}

if (process.argv[1] && path.resolve(process.argv[1]) === __filename) {
  main().catch((err) => {
    console.error('[skia-compositor] ERROR:', err);
    process.exit(1);
  });
}
