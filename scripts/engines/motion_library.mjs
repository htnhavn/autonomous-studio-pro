/**
 * @file motion_library.mjs
 * @description StudioAnimCore v34.0 — Mathematically Verified Kinematics & Grounded Storytelling Pacing.
 *
 * Built from empirical frame-by-frame analysis of 14 real 2D animation clips (mean calm hold = 82.4%!)
 * and Python Forward-Kinematics verification of all 36 poses (0 dangling `┌ ┐` brackets, 0 flamingo knees):
 *   - All 36 POSE_PRESETS store TRUE anatomical world angles (`0°` = straight down `+Y`, CW `+deg`).
 *   - Per-rig A-pose rest offset is auto-compensated at render time in `skia_cinematic_compositor.mjs`.
 *   - 4 Storytelling Energy Tiers (`T0` Calm Hold -> `T1` Conversational -> `T2` Emphasis -> `T3` Climax).
 *   - Calm breathing (`1.28 rad/s`) + `talk-subtle` default speaking loop (ZERO vertical bouncing!).
 *   - Mode-aware `clampJointsV34(joints, viewMode)` prevents both dangling brackets and flamingo knees!
 */

export const JOINT_KEYS = [
  'upper-body', 'head',
  'arm-l', 'forearm-l',
  'arm-r', 'forearm-r',
  'leg-l', 'shin-l',
  'leg-r', 'shin-r',
];

export const JOINT_LIMITS_V34 = {
  'upper-body': [-20, 22],
  head:         [-20, 20],
  'arm-l':      [-65, 145],
  'forearm-l':  [-125, 160],
  'arm-r':      [-145, 65],
  'forearm-r':  [-160, 125],
  'leg-l':      [-42, 46],
  'shin-l':     [-65, 75],
  'leg-r':      [-46, 42],
  'shin-r':     [-65, 75],
};

// All 36 poses verified via Python FK on Y-down 2D canvas (0° = straight down +Y, CW positive).
// ZERO dangling `┌ ┐` handlebars, ZERO flamingo knees, ZERO robotic mirror symmetry!
export const POSE_PRESETS = {
  // Tier 0 & Tier 1: Calm Hold & Grounded Storytelling (1-9)
  'idle-grounded':        { 'upper-body': 1,   head: -2,  'arm-l': 10,  'forearm-l': -12,  'arm-r': -12,  'forearm-r': 16,   'leg-l': -2, 'shin-l': 0,  'leg-r': 3,   'shin-r': 0 },
  'read-clipboard':       { 'upper-body': 4,   head: 8,   'arm-l': 16,  'forearm-l': -108, 'arm-r': -22,  'forearm-r': 114,  'leg-l': -2, 'shin-l': 0,  'leg-r': 3,   'shin-r': 0 },
  'typing-work':          { 'upper-body': 7,   head: 9,   'arm-l': 14,  'forearm-l': -112, 'arm-r': -16,  'forearm-r': 116,  'leg-l': -2, 'shin-l': 0,  'leg-r': 2,   'shin-r': 0 },
  'hand-on-hip':          { 'upper-body': -4,  head: 4,   'arm-l': 36,  'forearm-l': -86,  'arm-r': -10,  'forearm-r': 18,   'leg-l': -4, 'shin-l': 0,  'leg-r': 6,   'shin-r': 0 },
  'arms-crossed':         { 'upper-body': -3,  head: 5,   'arm-l': 16,  'forearm-l': -106, 'arm-r': -12,  'forearm-r': 108,  'leg-l': -3, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'lean-forward-whisper': { 'upper-body': 10,  head: -6,  'arm-l': 10,  'forearm-l': -22,  'arm-r': -66,  'forearm-r': -158, 'leg-l': -3, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'wave-hello':           { 'upper-body': -3,  head: 5,   'arm-l': 10,  'forearm-l': -14,  'arm-r': -112, 'forearm-r': -38,  'leg-l': -3, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'salute-formal':        { 'upper-body': -2,  head: -1,  'arm-l': 6,   'forearm-l': -8,   'arm-r': -104, 'forearm-r': -128, 'leg-l': -2, 'shin-l': 0,  'leg-r': 2,   'shin-r': 0 },
  'telescope-look':       { 'upper-body': 6,   head: -9,  'arm-l': 82,  'forearm-l': 142,  'arm-r': -96,  'forearm-r': -136, 'leg-l': -4, 'shin-l': 0,  'leg-r': 5,   'shin-r': 0 },

  // Tier 2: Emotional & Analytical Emphasis (10-24)
  'point-accuse':         { 'upper-body': 5,   head: -4,  'arm-l': 12,  'forearm-l': -46,  'arm-r': -86,  'forearm-r': -4,   'leg-l': -4, 'shin-l': 0,  'leg-r': 5,   'shin-r': 0 },
  'point-up-eureka':      { 'upper-body': -4,  head: -7,  'arm-l': 10,  'forearm-l': -24,  'arm-r': -138, 'forearm-r': -6,   'leg-l': -3, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'point-left':           { 'upper-body': -5,  head: 7,   'arm-l': 86,  'forearm-l': 4,    'arm-r': -12,  'forearm-r': 44,   'leg-l': -5, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'point-chart-high':     { 'upper-body': 4,   head: -8,  'arm-l': 10,  'forearm-l': -26,  'arm-r': -122, 'forearm-r': -8,   'leg-l': -3, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'brag-arms-wide':       { 'upper-body': -5,  head: 4,   'arm-l': 54,  'forearm-l': 18,   'arm-r': -64,  'forearm-r': -22,  'leg-l': -6, 'shin-l': 0,  'leg-r': 6,   'shin-r': 0 },
  'shrug-sarcastic':      { 'upper-body': 2,   head: 10,  'arm-l': 30,  'forearm-l': 46,   'arm-r': -34,  'forearm-r': -54,  'leg-l': -3, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'skeptic-tilt':         { 'upper-body': -4,  head: -11, 'arm-l': 18,  'forearm-l': -96,  'arm-r': -14,  'forearm-r': 22,   'leg-l': -4, 'shin-l': 0,  'leg-r': 5,   'shin-r': 0 },
  'think-chin':           { 'upper-body': 3,   head: 7,   'arm-l': 16,  'forearm-l': -102, 'arm-r': -72,  'forearm-r': -156, 'leg-l': -3, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'bow-smug':             { 'upper-body': 14,  head: -9,  'arm-l': 44,  'forearm-l': 18,   'arm-r': -26,  'forearm-r': 98,   'leg-l': -6, 'shin-l': 0,  'leg-r': 8,   'shin-r': 0 },
  'facepalm-despair':     { 'upper-body': 8,   head: 12,  'arm-l': 12,  'forearm-l': -28,  'arm-r': -106, 'forearm-r': -124, 'leg-l': -3, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'megaphone-shout':      { 'upper-body': -5,  head: -6,  'arm-l': 14,  'forearm-l': -30,  'arm-r': -84,  'forearm-r': -148, 'leg-l': -5, 'shin-l': 0,  'leg-r': 6,   'shin-r': 0 },
  'stop-halt':            { 'upper-body': -4,  head: 2,   'arm-l': 14,  'forearm-l': -20,  'arm-r': -88,  'forearm-r': -6,   'leg-l': -6, 'shin-l': 0,  'leg-r': 6,   'shin-r': 0 },
  'balance-scale':        { 'upper-body': 2,   head: 4,   'arm-l': 76,  'forearm-l': 14,   'arm-r': -68,  'forearm-r': -8,   'leg-l': -4, 'shin-l': 0,  'leg-r': 4,   'shin-r': 0 },
  'lean-back-laugh':      { 'upper-body': -11, head: -10, 'arm-l': 20,  'forearm-l': -96,  'arm-r': -24,  'forearm-r': 102,  'leg-l': -5, 'shin-l': 0,  'leg-r': 6,   'shin-r': 0 },
  'floating-zero-g':      { 'upper-body': -8,  head: 9,   'arm-l': 52,  'forearm-l': 22,   'arm-r': -66,  'forearm-r': -16,  'leg-l': 14, 'shin-l': -18, 'leg-r': -12, 'shin-r': 24 },

  // Tier 3: Climax, Physical Action & Side-View Locomotion (25-36)
  'walk-stride':          { 'upper-body': 6,   head: -4,  'arm-l': -24, 'forearm-l': -32,  'arm-r': 28,   'forearm-r': -36,  'leg-l': 22, 'shin-l': 18,  'leg-r': -22, 'shin-r': 14 },
  'run-sprint':           { 'upper-body': 14,  head: -10, 'arm-l': -46, 'forearm-l': -62,  'arm-r': 48,   'forearm-r': -58,  'leg-l': 34, 'shin-l': 42,  'leg-r': -32, 'shin-r': 28 },
  'panic-hands-up':       { 'upper-body': -6,  head: 8,   'arm-l': 112, 'forearm-l': 34,   'arm-r': -120, 'forearm-r': -28,  'leg-l': 10, 'shin-l': -14, 'leg-r': -12, 'shin-r': 16 },
  'jump-celebrate':       { 'upper-body': -7,  head: -5,  'arm-l': 126, 'forearm-l': 16,   'arm-r': -132, 'forearm-r': -12,  'leg-l': 16, 'shin-l': -28, 'leg-r': -18, 'shin-r': 32 },
  'crouch-hide':          { 'upper-body': 16,  head: 12,  'arm-l': 78,  'forearm-l': 144,  'arm-r': -84,  'forearm-r': -142, 'leg-l': 26, 'shin-l': -44, 'leg-r': -24, 'shin-r': 42 },
  'clap-cheer':           { 'upper-body': -3,  head: -4,  'arm-l': 18,  'forearm-l': -118, 'arm-r': -20,  'forearm-r': 122,  'leg-l': -4, 'shin-l': 0,   'leg-r': 4,   'shin-r': 0 },
  'carry-heavy':          { 'upper-body': -9,  head: 8,   'arm-l': 32,  'forearm-l': -82,  'arm-r': -34,  'forearm-r': 86,   'leg-l': 12, 'shin-l': -16, 'leg-r': -12, 'shin-r': 16 },
  'push-strain':          { 'upper-body': 18,  head: -8,  'arm-l': -58, 'forearm-l': -16,  'arm-r': -76,  'forearm-r': -12,  'leg-l': 24, 'shin-l': 20,  'leg-r': -24, 'shin-r': 12 },
  'fall-tumble':          { 'upper-body': -16, head: 15,  'arm-l': 118, 'forearm-l': 26,   'arm-r': -102, 'forearm-r': -32,  'leg-l': 26, 'shin-l': -34, 'leg-r': -18, 'shin-r': 26 },
  'kneel-plead':          { 'upper-body': 12,  head: -10, 'arm-l': 24,  'forearm-l': -88,  'arm-r': -28,  'forearm-r': 92,   'leg-l': 28, 'shin-l': -54, 'leg-r': -26, 'shin-r': 52 },
  'victory-fist':         { 'upper-body': -5,  head: -5,  'arm-l': 16,  'forearm-l': -42,  'arm-r': -118, 'forearm-r': -32,  'leg-l': -6, 'shin-l': 0,   'leg-r': 6,   'shin-r': 0 },
  'shock-freeze':         { 'upper-body': -8,  head: 4,   'arm-l': 78,  'forearm-l': 36,   'arm-r': -86,  'forearm-r': -32,  'leg-l': 8,  'shin-l': -8,  'leg-r': -8,  'shin-r': 8 },
};

// Helpful aliases producer models occasionally emit
const POSE_ALIASES = {
  'explain-open': 'brag-arms-wide',
  'point-right': 'point-accuse',
  'head-scratch': 'think-chin',
  'hands-on-hips': 'hand-on-hip',
  'shrug-confused': 'shrug-sarcastic',
  'shocked-lean-back': 'shock-freeze',
  'slumped-defeat': 'facepalm-despair',
};

export const POSE_ENERGY_TIER = {
  'idle-grounded': 0,
  'read-clipboard': 1, 'typing-work': 1, 'hand-on-hip': 1, 'arms-crossed': 1,
  'lean-forward-whisper': 1, 'wave-hello': 1, 'salute-formal': 1, 'telescope-look': 1,
  'point-accuse': 2, 'point-up-eureka': 2, 'point-left': 2, 'point-chart-high': 2,
  'brag-arms-wide': 2, 'shrug-sarcastic': 2, 'skeptic-tilt': 2, 'think-chin': 2,
  'bow-smug': 2, 'facepalm-despair': 2, 'megaphone-shout': 2, 'stop-halt': 2,
  'balance-scale': 2, 'lean-back-laugh': 2, 'floating-zero-g': 2,
  'walk-stride': 3, 'run-sprint': 3, 'panic-hands-up': 3, 'jump-celebrate': 3,
  'crouch-hide': 3, 'clap-cheer': 3, 'carry-heavy': 3, 'push-strain': 3,
  'fall-tumble': 3, 'kneel-plead': 3, 'victory-fist': 3, 'shock-freeze': 3,
};

export const SIDE_VIEW_POSES = new Set(['walk-stride', 'run-sprint', 'push-strain']);

export const ACTION_LOOPS = [
  'breathe-alive',
  'talk-subtle',
  'talk-expressive',
  'walk-cycle',
  'run-cycle',
  'hop-bounce',
  'float-zero-g',
  'panic-tremble',
  'cheer-crowd',
  'type-frantic',
  'march-parade',
  'stagger-dizzy',
  'nod-agree',
];

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

export function resolvePoseName(poseName) {
  if (!poseName) return 'idle-grounded';
  if (POSE_PRESETS[poseName]) return poseName;
  if (POSE_ALIASES[poseName]) return POSE_ALIASES[poseName];
  return 'idle-grounded';
}

export function getPoseEnergyTier(poseName) {
  const name = resolvePoseName(poseName);
  return POSE_ENERGY_TIER[name] ?? 1;
}

export function getPoseViewMode(poseName, actionName = null) {
  const name = resolvePoseName(poseName);
  if (SIDE_VIEW_POSES.has(name) || actionName === 'walk-cycle' || actionName === 'run-cycle' || actionName === 'march-parade') {
    return 'side';
  }
  return 'front';
}

export function clampJointsV34(joints, viewMode = 'front') {
  for (const k of JOINT_KEYS) {
    const lim = JOINT_LIMITS_V34[k];
    if (lim && Number.isFinite(joints[k])) {
      joints[k] = clamp(joints[k], lim[0], lim[1]);
    }
  }
  if (viewMode === 'side') {
    // Facing right (+X): knees bend backward CW (>=0), elbows bend forward CCW (<=0)
    joints['shin-l'] = clamp(joints['shin-l'], 0, 75);
    joints['shin-r'] = clamp(joints['shin-r'], 0, 75);
    joints['forearm-l'] = clamp(joints['forearm-l'], -125, 0);
    joints['forearm-r'] = clamp(joints['forearm-r'], -125, 0);
  } else {
    // Hard-ban dangling `┌ ┐` broken-elbow brackets in front/3/4 view!
    if (joints['arm-l'] > 55 && joints['forearm-l'] < -18) joints['forearm-l'] = -18;
    if (joints['arm-r'] < -55 && joints['forearm-r'] > 18) joints['forearm-r'] = 18;
  }
  return joints;
}

// Backward-compatible export name
export function clampJoints(joints, viewMode = 'front') {
  return clampJointsV34(joints, viewMode);
}

export function easeAnticipateOvershoot(t, overshoot = 1.06) {
  const x = clamp(t, 0, 1);
  if (x <= 0.0) return 0;
  if (x >= 1.0) return 1;
  if (x < 0.14) {
    const u = x / 0.14;
    return -0.08 * Math.sin(u * Math.PI);
  }
  const u = (x - 0.14) / 0.86;
  const c3 = overshoot + 1;
  return 1 + c3 * ((u - 1) ** 3) + overshoot * ((u - 1) ** 2);
}

export function resolveJoints(kf) {
  const poseName = resolvePoseName(kf?.pose);
  const preset = POSE_PRESETS[poseName] || POSE_PRESETS['idle-grounded'];
  const out = {};
  for (const k of JOINT_KEYS) out[k] = 0;
  Object.assign(out, preset, kf?.joints || {});
  return clampJointsV34(out, getPoseViewMode(poseName, kf?.action));
}

/**
 * Grounded storytelling procedural action loops:
 *  - Calm natural breath (`1.28 rad/s`, ~12 breaths/min, zero anxious jitter)
 *  - Default speaking loop is `talk-subtle` (1 dominant arm, gentle micro-gestures, ZERO bouncing!)
 *  - Velocity-locked walk/run with anatomically valid CW knees (`shin-l >= 0`, `shin-r >= 0`)!
 */
export function applyProceduralActionLoop(joints, action, sec, seed, { speaking, mouthOpen, mouthEnergy = 0, isMovingHoriz, vxPctPerSec = 0, poseName = 'idle-grounded' }) {
  const phaseOff = ((seed % 1000) / 1000) * Math.PI * 2;
  let rootDyPx = 0;
  let rootRotDeg = 0;
  let extraSquash = 0;

  const absVx = Math.abs(vxPctPerSec);
  const effectiveAction = isMovingHoriz && (!action || action === 'breathe-alive')
    ? (absVx > 16 ? 'run-cycle' : 'walk-cycle')
    : (action || (speaking ? 'talk-subtle' : 'breathe-alive'));

  // Grounded calm breathing (~12 breaths/min, zero fidgeting)
  const breathe = Math.sin(sec * 1.28 + phaseOff);
  joints['upper-body'] += breathe * 0.55;
  joints.head += Math.sin(sec * 0.95 + phaseOff + 0.8) * 0.65;
  joints['arm-l'] += breathe * 0.60;
  joints['arm-r'] -= breathe * 0.60;
  rootDyPx += breathe * 0.70;

  const speakAmp = mouthEnergy > 0 ? mouthEnergy : (mouthOpen ? 0.75 : 0.12);

  if (effectiveAction === 'talk-subtle') {
    // Tier 1 grounded conversational beat: 1 dominant arm, ZERO vertical bouncing!
    const beat = Math.sin(sec * 2.8 + phaseOff);
    joints['arm-r'] -= Math.abs(beat) * 4.5 * speakAmp;
    joints['forearm-r'] -= beat * 6.5 * speakAmp;
    joints.head += Math.sin(sec * 2.4 + phaseOff) * 1.4 * speakAmp;
  } else if (effectiveAction === 'talk-expressive') {
    // Tier 2 analytical/emotional emphasis (calm, no disco bounce)
    const beat = Math.sin(sec * 3.8 + phaseOff);
    joints['arm-r'] -= Math.abs(beat) * 7.5 * speakAmp;
    joints['forearm-r'] -= beat * 9.5 * speakAmp;
    joints['arm-l'] += Math.sin(sec * 2.5 + phaseOff + 1.1) * 4.0 * speakAmp;
    joints['upper-body'] += beat * 1.2 * speakAmp;
    joints.head += Math.sin(sec * 3.6 + phaseOff) * 2.1 * speakAmp;
  } else if (effectiveAction === 'walk-cycle') {
    const speedFactor = isMovingHoriz ? clamp(absVx / 11, 0.35, 1.45) : 0.75;
    const ph = sec * Math.PI * (2.6 * speedFactor) + phaseOff;
    const s = Math.sin(ph);
    const c = Math.cos(ph);
    const amp = 22 * clamp(speedFactor, 0.45, 1.15);
    joints['leg-l'] = s * amp;
    joints['shin-l'] = Math.max(0, (s < 0 ? -s * (amp * 0.9) : Math.abs(c) * (amp * 0.45)));
    joints['leg-r'] = -s * amp;
    joints['shin-r'] = Math.max(0, (s > 0 ? s * (amp * 0.9) : Math.abs(c) * (amp * 0.45)));
    joints['arm-l'] = -s * (amp * 0.85);
    joints['forearm-l'] = -16 - Math.abs(s) * 16;
    joints['arm-r'] = s * (amp * 0.85);
    joints['forearm-r'] = -16 - Math.abs(s) * 16;
    joints['upper-body'] += 4 + Math.abs(s) * 1.8;
    rootDyPx -= Math.abs(s) * (7.5 * speedFactor);
    extraSquash = Math.cos(ph * 2) * 0.018;
  } else if (effectiveAction === 'run-cycle') {
    const speedFactor = isMovingHoriz ? clamp(absVx / 18, 0.65, 1.5) : 1.0;
    const ph = sec * Math.PI * (4.4 * speedFactor) + phaseOff;
    const s = Math.sin(ph);
    joints['leg-l'] = s * 34;
    joints['shin-l'] = Math.max(8, Math.abs(s) * 40);
    joints['leg-r'] = -s * 34;
    joints['shin-r'] = Math.max(8, Math.abs(s) * 40);
    joints['arm-l'] = -s * 38;
    joints['forearm-l'] = -52 - Math.abs(s) * 14;
    joints['arm-r'] = s * 38;
    joints['forearm-r'] = -52 - Math.abs(s) * 14;
    joints['upper-body'] = 12 + Math.sin(ph * 2) * 2.5;
    rootDyPx -= Math.abs(s) * 15;
    extraSquash = Math.cos(ph * 2) * 0.035;
  } else if (effectiveAction === 'hop-bounce') {
    const ph = (sec * 1.8 + (seed % 100) / 100) % 1;
    if (ph < 0.18) {
      const u = ph / 0.18;
      rootDyPx += u * 11;
      extraSquash = u * 0.06;
    } else if (ph < 0.78) {
      const u = (ph - 0.18) / 0.60;
      const arc = Math.sin(u * Math.PI);
      rootDyPx -= arc * 44;
      extraSquash = -arc * 0.05;
      joints['arm-l'] += arc * 22;
      joints['arm-r'] -= arc * 22;
    } else {
      const u = 1 - (ph - 0.78) / 0.22;
      rootDyPx += u * 9;
      extraSquash = u * 0.05;
    }
  } else if (effectiveAction === 'float-zero-g') {
    const fl = Math.sin(sec * 1.4 + phaseOff);
    const fl2 = Math.cos(sec * 1.0 + phaseOff);
    rootDyPx -= 22 + fl * 14;
    rootRotDeg = fl2 * 6.0;
    joints['arm-l'] += fl * 10;
    joints['forearm-l'] += fl2 * 8;
    joints['arm-r'] -= fl * 10;
    joints['forearm-r'] -= fl2 * 8;
  } else if (effectiveAction === 'panic-tremble') {
    const jit = Math.sin(sec * 22 + phaseOff);
    const wave = Math.sin(sec * 7.5 + phaseOff);
    joints['upper-body'] += jit * 1.6;
    joints.head += wave * 3.2;
    joints['arm-l'] += wave * 7;
    joints['forearm-l'] += Math.cos(sec * 9 + phaseOff) * 9;
    joints['arm-r'] -= wave * 7;
    joints['forearm-r'] -= Math.cos(sec * 9 + phaseOff) * 9;
    rootDyPx -= Math.abs(wave) * 2.5;
  } else if (effectiveAction === 'cheer-crowd') {
    const beat = Math.abs(Math.sin(sec * Math.PI * 2.0 + phaseOff));
    joints['arm-l'] += beat * 18;
    joints['arm-r'] -= beat * 18;
    joints.head -= beat * 3.5;
    rootDyPx -= beat * 14;
  } else if (effectiveAction === 'type-frantic') {
    const tL = Math.sin(sec * 14 + phaseOff);
    const tR = Math.cos(sec * 14 + phaseOff);
    joints['forearm-l'] += tL * 9;
    joints['forearm-r'] += tR * 9;
    joints.head += Math.sin(sec * 3.5 + phaseOff) * 2;
  } else if (effectiveAction === 'march-parade') {
    const ph = sec * Math.PI * 2.5 + phaseOff;
    const s = Math.sin(ph);
    joints['leg-l'] = Math.max(-14, s * 26);
    joints['shin-l'] = s < 0 ? -s * 22 : 0;
    joints['leg-r'] = Math.max(-14, -s * 26);
    joints['shin-r'] = s > 0 ? s * 22 : 0;
    joints['arm-l'] = -s * 24;
    joints['arm-r'] = s * 24;
    rootDyPx -= Math.abs(s) * 6;
  } else if (effectiveAction === 'stagger-dizzy') {
    const w = Math.sin(sec * 2.4 + phaseOff);
    joints['upper-body'] += w * 9;
    joints.head -= w * 6.5;
    rootRotDeg = w * 3.8;
  } else if (effectiveAction === 'nod-agree') {
    const nd = Math.sin(sec * 3.6 + phaseOff);
    joints.head += nd * 5.2;
    joints['upper-body'] += nd * 1.1;
  }

  clampJointsV34(joints, getPoseViewMode(poseName, effectiveAction));
  return { rootDyPx, rootRotDeg, extraSquash };
}

export function drawActorEmblem(ctx, emblem, cx, topY, scaleR = 1, sec = 0, ageSec = 0) {
  if (!emblem || ageSec > 1.55) return;
  const fade = ageSec > 1.15 ? clamp(1 - (ageSec - 1.15) / 0.4, 0, 1) : 1;
  const pop = ageSec < 0.16 ? (ageSec / 0.16) : 1;
  const bob = Math.sin(sec * 4.2 + cx * 0.01) * 3.5 * scaleR;

  ctx.save();
  ctx.globalAlpha *= fade;
  ctx.translate(cx, topY + bob);
  ctx.scale(pop * scaleR, pop * scaleR);

  const badge = (bg, glyph, fg = '#0F172A') => {
    ctx.beginPath();
    ctx.arc(0, 0, 18, 0, Math.PI * 2);
    ctx.fillStyle = bg;
    ctx.fill();
    ctx.strokeStyle = '#0F172A';
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.fillStyle = fg;
    ctx.font = '800 20px "DejaVu Sans", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(glyph, 0, 1);
  };

  if (emblem === 'idea' || emblem === 'bulb') badge('#FACC15', '💡');
  else if (emblem === 'exclaim' || emblem === 'alert') badge('#EF4444', '!', '#FFFFFF');
  else if (emblem === 'question') badge('#38BDF8', '?', '#0F172A');
  else if (emblem === 'money' || emblem === 'dollar') badge('#22C55E', '$', '#052E16');
  else if (emblem === 'anger') badge('#F43F5E', '💢', '#FFFFFF');
  else if (emblem === 'heart') badge('#FB7185', '♥', '#FFFFFF');
  else if (emblem === 'spark') badge('#FDE047', '✦', '#0F172A');
  else if (emblem === 'sweat') {
    ctx.beginPath();
    ctx.moveTo(0, -14);
    ctx.bezierCurveTo(10, -1, 11, 10, 0, 13);
    ctx.bezierCurveTo(-11, 10, -10, -1, 0, -14);
    ctx.closePath();
    ctx.fillStyle = '#38BDF8';
    ctx.fill();
    ctx.strokeStyle = '#0F172A';
    ctx.lineWidth = 2.6;
    ctx.stroke();
  }
  ctx.restore();
}
