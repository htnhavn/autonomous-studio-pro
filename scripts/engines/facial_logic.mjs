/**
 * @file facial_logic.mjs
 * @description StudioAnimCore v34.0 — Dialogue-Synced Facial Expression, Gaze, Blink & 4-State Lip-Sync Engine.
 *
 * Built from empirical frame-by-frame analysis of 13 real 2D animation clips (Kurzgesagt, OverSimplified,
 * TED-Ed, Gravity Falls, Regular Show, Kuzillon, Papagayo, WN Video, Aaron Blaise):
 *   - 12 Canonical Expressions + 75+ deterministic synonym aliases (fallback = flat `neutral`, NEVER smiling `calm`!)
 *   - 6 Mood-Matched Mouth Sets (`neutral`, `warm`, `smirk`, `tense`, `shock`, `angry`) x 4 Lip-Sync States
 *     (`closed`, `small`, `wide`, `o`) — characters NEVER smile during crisis, anger, worry, or despair!
 *   - 120ms Face-Before-Body anticipation lead + 140ms Gaze Saccade lead
 *   - Psychological Blink Grammar (0% blink on shock/panic, slow 220ms on despair, blink-on-swap, blink-on-turn)
 *   - Archetype-Safe Rendering (`humanoid`, `humanoid-visor`, `kurz-duck`, `kurz-robot` OLED scanline blink!)
 */

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

export const FACE_LEAD_SEC = 0.12;
export const GAZE_LEAD_SEC = 0.14;

export const CANONICAL_EXPRESSIONS = [
  'neutral',
  'calm',
  'explaining',
  'skeptic',
  'worried',
  'serious',
  'smug',
  'happy',
  'shock',
  'panic',
  'angry',
  'despair',
];

export const EXPRESSION_ALIASES = {
  // neutral
  default: 'neutral', deadpan: 'neutral', blank: 'neutral', idle: 'neutral',
  // serious
  focused: 'serious', determined: 'serious', stern: 'serious', grim: 'serious',
  solemn: 'serious', somber: 'serious', analytical: 'serious', intense: 'serious',
  // calm
  relaxed: 'calm', serene: 'calm', reassuring: 'calm', warm: 'calm', gentle: 'calm', hopeful: 'calm',
  // explaining
  curious: 'explaining', talking: 'explaining', presenting: 'explaining',
  teaching: 'explaining', inquisitive: 'explaining', thoughtful: 'explaining', thinking: 'explaining',
  // skeptic
  confused: 'skeptic', doubtful: 'skeptic', suspicious: 'skeptic',
  cynical: 'skeptic', 'side-eye': 'skeptic', unimpressed: 'skeptic', skeptical: 'skeptic',
  // worried
  awkward: 'worried', nervous: 'worried', anxious: 'worried',
  concerned: 'worried', uneasy: 'worried', tense: 'worried', stressed: 'worried',
  // smug
  confident: 'smug', arrogant: 'smug', sarcastic: 'smug',
  cocky: 'smug', gleeful: 'smug', boastful: 'smug',
  // happy
  excited: 'happy', joy: 'happy', joyful: 'happy', cheerful: 'happy',
  smile: 'happy', smiling: 'happy', celebrate: 'happy', celebrating: 'happy', proud: 'happy',
  // shock
  surprised: 'shock', shocked: 'shock', stunned: 'shock', gasping: 'shock',
  amazed: 'shock', disbelief: 'shock', alarmed: 'shock',
  // panic
  terrified: 'panic', panicked: 'panic', scared: 'panic', afraid: 'panic',
  fear: 'panic', horror: 'panic', 'freaking-out': 'panic',
  // angry
  furious: 'angry', mad: 'angry', rage: 'angry', enraged: 'angry',
  annoyed: 'angry', frustrated: 'angry', irritated: 'angry', indignant: 'angry',
  // despair
  sad: 'despair', devastated: 'despair', hopeless: 'despair', defeated: 'despair',
  grief: 'despair', exhausted: 'despair', 'exhausted-sad': 'despair', crying: 'despair', heartbroken: 'despair',
};

export const EXPRESSION_META = {
  neutral:    { mouthSet: 'neutral', blinkMode: 'normal',     defaultGazeDy: 0.0,  valence: 0.0 },
  calm:       { mouthSet: 'warm',    blinkMode: 'normal',     defaultGazeDy: 0.0,  valence: 0.6 },
  explaining: { mouthSet: 'neutral', blinkMode: 'normal',     defaultGazeDy: 0.0,  valence: 0.2 },
  skeptic:    { mouthSet: 'neutral', blinkMode: 'normal',     defaultGazeDy: 0.0,  valence: -0.3 },
  worried:    { mouthSet: 'tense',   blinkMode: 'normal',     defaultGazeDy: 0.4,  valence: -0.7 },
  serious:    { mouthSet: 'neutral', blinkMode: 'slow-rare',  defaultGazeDy: 0.0,  valence: -0.5 },
  smug:       { mouthSet: 'smirk',   blinkMode: 'normal',     defaultGazeDy: 0.0,  valence: 0.5 },
  happy:      { mouthSet: 'warm',    blinkMode: 'normal',     defaultGazeDy: -0.2, valence: 1.0 },
  shock:      { mouthSet: 'shock',   blinkMode: 'suppressed', defaultGazeDy: 0.0,  valence: -0.4 },
  panic:      { mouthSet: 'tense',   blinkMode: 'suppressed', defaultGazeDy: 0.0,  valence: -1.0 },
  angry:      { mouthSet: 'angry',   blinkMode: 'slow-rare',  defaultGazeDy: 0.0,  valence: -0.9 },
  despair:    { mouthSet: 'tense',   blinkMode: 'heavy',      defaultGazeDy: 2.2,  valence: -1.0 },
};

export const LEGACY_FACE_MAP = {
  neutral: 'face-calm',
  calm: 'face-calm',
  explaining: 'face-calm',
  happy: 'face-calm',
  skeptic: 'face-smug',
  smug: 'face-smug',
  serious: 'face-angry',
  angry: 'face-angry',
  worried: 'face-shock',
  shock: 'face-shock',
  panic: 'face-shock',
  despair: 'face-shock',
};

export function normalizeExpression(raw) {
  if (!raw) return 'neutral';
  const key = String(raw).trim().toLowerCase().replace(/[\s_]+/g, '-');
  if (CANONICAL_EXPRESSIONS.includes(key)) return key;
  if (EXPRESSION_ALIASES[key]) return EXPRESSION_ALIASES[key];
  return 'neutral';
}

/**
 * 4-state audio/phonetic lip-sync (`closed` | `small` | `wide` | `o`) + scalar energy (`0..1`).
 */
export function evaluateMouthState(sec, captionWords, speaking) {
  if (!speaking || !captionWords || captionWords.length === 0) {
    return { mouthState: 'closed', mouthEnergy: 0, mouthOpen: false };
  }
  for (let i = 0; i < captionWords.length; i++) {
    const w = captionWords[i];
    const start = Number(w.startSec ?? 0);
    const end = Number(w.endSec ?? start + 0.2);
    if (sec >= start - 0.01 && sec <= end + 0.015) {
      const dur = Math.max(0.06, end - start);
      const phase = clamp((sec - start) / dur, 0, 1);
      // Optional measured audio RMS envelope if precomputed
      if (Number.isFinite(w.audioRms)) {
        const rms = Number(w.audioRms);
        if (rms < 0.14) return { mouthState: 'closed', mouthEnergy: 0, mouthOpen: false };
        if (rms < 0.38) return { mouthState: 'small', mouthEnergy: 0.45, mouthOpen: true };
        return { mouthState: 'wide', mouthEnergy: 0.9, mouthOpen: true };
      }
      // Natural consonant closure at very start/end of word
      const txt = String(w.word || w.text || '').toLowerCase();
      if (phase < 0.07 || phase > 0.93) {
        if (/^[mbp]/.test(txt) && phase < 0.12) {
          return { mouthState: 'closed', mouthEnergy: 0.05, mouthOpen: false };
        }
        return { mouthState: 'small', mouthEnergy: 0.3, mouthOpen: true };
      }
      // Rounded vowel detection (Vietnamese & English o/ô/ơ/u/ư/oo/w)
      const isRounded = /[oôơuưw]|oo|ou|ow|ô|ơ|ộ|ổ|ố|ồ|ớ|ờ|ở|ợ|ú|ù|ủ|ụ|ứ|ừ|ử|ự/i.test(txt);
      const syllWave = Math.abs(Math.sin(phase * Math.PI * (dur > 0.45 ? 2 : 1)));
      if (syllWave < 0.16) {
        return { mouthState: 'closed', mouthEnergy: 0.1, mouthOpen: false };
      }
      if (isRounded && syllWave > 0.50) {
        return { mouthState: 'o', mouthEnergy: 0.72, mouthOpen: true };
      }
      if (syllWave > 0.46 && txt.length >= 2) {
        return { mouthState: 'wide', mouthEnergy: 0.88, mouthOpen: true };
      }
      return { mouthState: 'small', mouthEnergy: 0.45, mouthOpen: true };
    }
  }
  return { mouthState: 'closed', mouthEnergy: 0, mouthOpen: false };
}

/**
 * Compute smooth blink closure progress (`0` = open, `1` = fully closed) using psychological blink grammar:
 *  - `shock` / `panic`: 0% blink (frozen stare)
 *  - `despair`: slow heavy 220ms blink every 4.5-6.5s
 *  - `serious` / `angry`: rare focused blink every 5.0-7.5s
 *  - `neutral` / `calm` / `explaining`: natural 130ms blink every 3.2-4.8s
 *  - Event triggers: deliberate 110ms blink on expression swap & head/flipX turn!
 */
export function evaluateBlinkProgress({ sec, seed, expr, swapSec, prevExpr, turnSec, blinkCue }) {
  const meta = EXPRESSION_META[expr] || EXPRESSION_META.neutral;
  if (meta.blinkMode === 'suppressed') return 0;

  let p = 0;
  // 1. Periodic psychological blink
  const period =
    meta.blinkMode === 'slow-rare' ? 5.0 + ((seed % 250) / 100) :
    meta.blinkMode === 'heavy' ? 4.5 + ((seed % 200) / 100) :
    3.2 + ((seed % 160) / 100);
  const blinkDur = meta.blinkMode === 'heavy' ? 0.22 : (meta.blinkMode === 'slow-rare' ? 0.11 : 0.13);
  const phase = (sec + ((seed % 97) / 100) * period) % period;
  if (phase < blinkDur) {
    const u = phase / blinkDur;
    p = Math.max(p, u < 0.35 ? u / 0.35 : (u < 0.65 ? 1.0 : (1 - u) / 0.35));
  }

  // 2. Event blink on expression swap (masking 2D art swap like OverSimplified!)
  if (swapSec !== null && prevExpr && prevExpr !== expr) {
    const dtSwap = sec - (swapSec - 0.04);
    if (dtSwap >= 0 && dtSwap < 0.11) {
      const u = dtSwap / 0.11;
      p = Math.max(p, u < 0.4 ? u / 0.4 : (u < 0.65 ? 1.0 : (1 - u) / 0.35));
    }
  }

  // 3. Event blink on flipX turn (Aaron Blaise blink-on-turn!)
  if (turnSec !== null) {
    const dtTurn = sec - (turnSec - 0.05);
    if (dtTurn >= 0 && dtTurn < 0.12) {
      const u = dtTurn / 0.12;
      p = Math.max(p, u < 0.4 ? u / 0.4 : (u < 0.65 ? 1.0 : (1 - u) / 0.35));
    }
  }

  // 4. Optional double-blink comedic cue
  if (blinkCue === 'double' && swapSec !== null) {
    for (const off of [0.25, 0.53]) {
      const dtD = sec - (swapSec + off);
      if (dtD >= 0 && dtD < 0.10) {
        const u = dtD / 0.10;
        p = Math.max(p, Math.sin(u * Math.PI));
      }
    }
  }

  return clamp(p, 0, 1);
}

/**
 * Evaluate full facial acting state (`expr`, `mouthState`, `blinkProgress`, `gazeDx/Dy`, `swapPulse`)
 * with 120ms face-before-body lead and 140ms gaze saccade lead!
 */
export function evaluateFacialState({
  actor,
  poses,
  sec,
  seed,
  captionWords,
  speaking,
  actorXPct = 50,
  flipX = false,
  shotContext = null,
}) {
  const sorted = poses || [];
  // Sample expression 120ms ahead of body clock (Disney facial anticipation!)
  const faceSec = sec + FACE_LEAD_SEC;
  let faceIdx = 0;
  for (let i = 0; i < sorted.length; i++) {
    if (faceSec >= Number(sorted[i].atSec ?? 0)) faceIdx = i;
  }
  const faceKf = sorted[faceIdx] || {};
  const prevFaceKf = faceIdx > 0 ? sorted[faceIdx - 1] : null;
  const rawExpr = faceKf.expression ?? actor.expression ?? (speaking ? 'explaining' : 'neutral');
  const expr = normalizeExpression(rawExpr);
  const prevExpr = prevFaceKf ? normalizeExpression(prevFaceKf.expression ?? actor.expression ?? 'neutral') : null;
  const swapSec = faceIdx > 0 ? Number(faceKf.atSec ?? 0) - FACE_LEAD_SEC : null;
  const turnSec =
    prevFaceKf && faceKf.flipX !== undefined && prevFaceKf.flipX !== undefined && faceKf.flipX !== prevFaceKf.flipX
      ? Number(faceKf.atSec ?? 0)
      : null;

  // Sample gaze 140ms ahead of head rotation
  const gazeSec = sec + GAZE_LEAD_SEC;
  let gazeKf = sorted[0] || {};
  for (let i = 0; i < sorted.length; i++) {
    if (gazeSec >= Number(sorted[i].atSec ?? 0)) gazeKf = sorted[i];
  }
  const meta = EXPRESSION_META[expr] || EXPRESSION_META.neutral;
  let gazeDx = 0;
  let gazeDy = meta.defaultGazeDy || 0;
  const gazeSpec = gazeKf.gaze || actor.gaze || null;
  const gazeTarget = gazeKf.gazeTarget || actor.gazeTarget || null;

  if (gazeSpec === 'left') gazeDx = -3.2;
  else if (gazeSpec === 'right') gazeDx = 3.2;
  else if (gazeSpec === 'up') gazeDy = -2.5;
  else if (gazeSpec === 'down') gazeDy = 2.4;
  else if (gazeSpec === 'target' && gazeTarget && typeof gazeTarget === 'object') {
    const tx = Number(gazeTarget.xPct ?? 50);
    const ty = Number(gazeTarget.yPct ?? 45);
    gazeDx = clamp((tx - actorXPct) * 0.12, -3.5, 3.5);
    gazeDy = clamp((ty - 50) * 0.08, -2.6, 2.6);
  } else if (!gazeSpec) {
    // Smart auto-gaze: look toward visual metaphor/chart or speaker when present; side-eye on skeptic
    if (expr === 'skeptic') {
      gazeDx = -2.8;
    } else if (shotContext) {
      const focalX =
        shotContext.speakerXPct !== null && !speaking ? shotContext.speakerXPct :
        shotContext.metaphorXPct !== null ? shotContext.metaphorXPct :
        shotContext.chartXPct !== null ? shotContext.chartXPct : null;
      if (focalX !== null && Math.abs(focalX - actorXPct) > 12) {
        gazeDx = clamp(Math.sign(focalX - actorXPct) * 2.8, -3.2, 3.2);
      }
    }
  }
  // Account for horizontal actor flip so world-space gaze looks in the right screen direction!
  if (flipX && (gazeSpec === 'target' || !gazeSpec)) {
    gazeDx = -gazeDx;
  }
  gazeDx = clamp(gazeDx, -3.6, 3.6);
  gazeDy = clamp(gazeDy, -2.8, 2.8);

  const blinkProgress = evaluateBlinkProgress({
    sec,
    seed,
    expr,
    swapSec,
    prevExpr,
    turnSec,
    blinkCue: faceKf.blinkCue || actor.blinkCue || null,
  });

  const { mouthState, mouthEnergy, mouthOpen } = evaluateMouthState(sec, captionWords, speaking);

  return {
    expr,
    mouthSet: meta.mouthSet,
    mouthState,
    mouthEnergy,
    mouthOpen,
    blinkProgress,
    blinking: blinkProgress > 0.5,
    gazeDx,
    gazeDy,
  };
}

// ---------------------------------------------------------------------------
// Procedural High-Craft Skia Face Renderer (All 12 Expressions x 3 Families)
// ---------------------------------------------------------------------------
function drawSweatDrop(ctx, x, y, scale = 1) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);
  ctx.beginPath();
  ctx.moveTo(0, -10);
  ctx.bezierCurveTo(6, -1, 7, 7, 0, 9);
  ctx.bezierCurveTo(-7, 7, -6, -1, 0, -10);
  ctx.closePath();
  ctx.fillStyle = '#38BDF8';
  ctx.fill();
  ctx.strokeStyle = '#0F172A';
  ctx.lineWidth = 2.2;
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(-1.8, 1.5, 1.6, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(255,255,255,0.85)';
  ctx.fill();
  ctx.restore();
}

function drawEyewearOverlay(ctx, eyewear, accent) {
  if (!eyewear || eyewear === 'none') return;
  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  if (eyewear === 'glasses') {
    ctx.fillStyle = 'rgba(255,255,255,0.12)';
    ctx.strokeStyle = '#141416';
    ctx.lineWidth = 3.2;
    ctx.beginPath();
    ctx.roundRect(162, 82, 34, 28, 7);
    ctx.roundRect(204, 82, 34, 28, 7);
    ctx.fill();
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(196, 95);
    ctx.lineTo(204, 95);
    ctx.stroke();
  } else if (eyewear === 'round-glasses') {
    ctx.fillStyle = 'rgba(255,255,255,0.12)';
    ctx.strokeStyle = '#141416';
    ctx.lineWidth = 3.2;
    for (const cx of [179, 221]) {
      ctx.beginPath();
      ctx.arc(cx, 96, 17.0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.moveTo(196, 96);
    ctx.lineTo(204, 96);
    ctx.stroke();
  } else if (eyewear === 'goggles') {
    ctx.fillStyle = 'rgba(56,217,245,0.18)';
    ctx.strokeStyle = accent || '#38D9F5';
    ctx.lineWidth = 4.2;
    for (const cx of [179, 221]) {
      ctx.beginPath();
      ctx.arc(cx, 96, 17.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    ctx.strokeStyle = '#141416';
    ctx.lineWidth = 3.6;
    ctx.beginPath();
    ctx.moveTo(196, 96);
    ctx.lineTo(204, 96);
    ctx.stroke();
  } else if (eyewear === 'sunglasses') {
    ctx.fillStyle = '#0F172A';
    ctx.strokeStyle = '#141416';
    ctx.lineWidth = 3.2;
    ctx.beginPath();
    ctx.roundRect(161, 84, 34, 22, 6);
    ctx.roundRect(205, 84, 34, 22, 6);
    ctx.fill();
    ctx.stroke();
    ctx.strokeStyle = '#38D9F5';
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    ctx.moveTo(167, 90);
    ctx.lineTo(179, 90);
    ctx.moveTo(211, 90);
    ctx.lineTo(223, 90);
    ctx.stroke();
    ctx.strokeStyle = '#141416';
    ctx.lineWidth = 3.4;
    ctx.beginPath();
    ctx.moveTo(195, 94);
    ctx.lineTo(205, 94);
    ctx.stroke();
  } else if (eyewear === 'monocle') {
    ctx.fillStyle = 'rgba(255,255,255,0.10)';
    ctx.strokeStyle = '#F59E0B';
    ctx.lineWidth = 3.4;
    ctx.beginPath();
    ctx.arc(221, 96, 17.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    ctx.moveTo(237, 104);
    ctx.bezierCurveTo(243, 120, 241, 140, 232, 154);
    ctx.stroke();
  }
  ctx.restore();
}

export function drawMoodMouth(ctx, { cx, cy, mouthSet, mouthState, inkColor = '#141416', isBird = false }) {
  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  if (mouthState === 'closed') {
    ctx.strokeStyle = inkColor;
    ctx.lineWidth = isBird ? 3.4 : 3.8;
    if (mouthSet === 'warm') {
      ctx.beginPath();
      ctx.moveTo(cx - 13, cy - 1);
      ctx.quadraticCurveTo(cx, cy + 7, cx + 13, cy - 1);
      ctx.stroke();
    } else if (mouthSet === 'smirk') {
      ctx.beginPath();
      ctx.moveTo(cx - 12, cy + 2);
      ctx.quadraticCurveTo(cx + 3, cy + 4, cx + 14, cy - 5);
      ctx.stroke();
    } else if (mouthSet === 'tense') {
      ctx.beginPath();
      ctx.moveTo(cx - 13, cy + 4);
      ctx.quadraticCurveTo(cx, cy - 4, cx + 13, cy + 4);
      ctx.stroke();
    } else if (mouthSet === 'shock') {
      ctx.fillStyle = '#3B0F18';
      ctx.strokeStyle = inkColor;
      ctx.lineWidth = 3.0;
      ctx.beginPath();
      ctx.ellipse(cx, cy + 1, 6.2, 8.0, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    } else if (mouthSet === 'angry') {
      // Clenched grit-teeth box (humanoid) or sharp scowl (bird)
      if (isBird) {
        ctx.beginPath();
        ctx.moveTo(cx - 16, cy + 4);
        ctx.lineTo(cx, cy - 2);
        ctx.lineTo(cx + 16, cy + 4);
        ctx.stroke();
      } else {
        ctx.fillStyle = '#F8FAFC';
        ctx.strokeStyle = inkColor;
        ctx.lineWidth = 3.0;
        ctx.beginPath();
        ctx.roundRect(cx - 15, cy - 4, 30, 10, 3);
        ctx.fill();
        ctx.stroke();
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(cx - 14, cy + 1);
        ctx.lineTo(cx + 14, cy + 1);
        ctx.moveTo(cx - 5, cy - 4);
        ctx.lineTo(cx - 5, cy + 6);
        ctx.moveTo(cx + 5, cy - 4);
        ctx.lineTo(cx + 5, cy + 6);
        ctx.stroke();
      }
    } else {
      // neutral / serious / explaining / skeptic -> crisp horizontal line (ZERO smile!)
      ctx.beginPath();
      ctx.moveTo(cx - 12, cy + 1);
      ctx.lineTo(cx + 12, cy + 1);
      ctx.stroke();
    }
    ctx.restore();
    return;
  }

  // Open mouth states: `small`, `wide`, `o`
  const cavity = '#4B101A';
  ctx.fillStyle = cavity;
  ctx.strokeStyle = inkColor;
  ctx.lineWidth = 3.0;

  if (mouthState === 'o') {
    const rx = mouthSet === 'shock' ? 9.5 : 7.5;
    const ry = mouthSet === 'shock' ? 12.0 : 9.2;
    ctx.beginPath();
    ctx.ellipse(cx, cy + 1, rx, ry, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
    return;
  }

  const isWide = mouthState === 'wide';
  const rx = isWide ? (mouthSet === 'warm' ? 14 : 12.5) : 9.0;
  const ry = isWide ? (mouthSet === 'angry' || mouthSet === 'shock' ? 10.5 : 8.5) : 5.5;

  if (mouthSet === 'warm') {
    // D-shaped friendly talking mouth
    ctx.beginPath();
    ctx.moveTo(cx - rx, cy - 2);
    ctx.quadraticCurveTo(cx, cy - 4, cx + rx, cy - 2);
    ctx.bezierCurveTo(cx + rx, cy + ry * 1.4, cx - rx, cy + ry * 1.4, cx - rx, cy - 2);
    ctx.closePath();
    ctx.fill();
    if (isWide && !isBird) {
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(cx - rx + 3, cy - 2, (rx - 3) * 2, 4.2);
    }
    ctx.stroke();
  } else if (mouthSet === 'angry') {
    // Fierce flat-top / downward-corner shouting mouth
    ctx.beginPath();
    ctx.moveTo(cx - rx, cy + 5);
    ctx.lineTo(cx - rx + 3, cy - ry * 0.7);
    ctx.lineTo(cx + rx - 3, cy - ry * 0.7);
    ctx.lineTo(cx + rx, cy + 5);
    ctx.quadraticCurveTo(cx, cy + ry * 0.9, cx - rx, cy + 5);
    ctx.closePath();
    ctx.fill();
    if (!isBird) {
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(cx - rx + 4, cy - ry * 0.65, (rx - 4) * 2, 3.8);
    }
    ctx.stroke();
  } else if (mouthSet === 'tense') {
    // Downturned worried/despair/panic speaking mouth
    ctx.beginPath();
    ctx.moveTo(cx - rx, cy + 5);
    ctx.quadraticCurveTo(cx, cy - ry * 1.1, cx + rx, cy + 5);
    ctx.quadraticCurveTo(cx, cy + ry * 0.8, cx - rx, cy + 5);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } else if (mouthSet === 'shock') {
    ctx.beginPath();
    ctx.ellipse(cx, cy + 1, rx * 0.85, ry * 1.2, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else {
    // neutral / smirk clean vowel oval
    ctx.beginPath();
    ctx.ellipse(cx, cy + 1, rx, ry, mouthSet === 'smirk' ? -0.1 : 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }
  ctx.restore();
}

function drawRobotOledFace(ctx, { expr, mouthState, blinkProgress, gazeDx, gazeDy, accentColor, sec }) {
  const accent = accentColor || '#38D9F5';
  const col =
    expr === 'angry' || expr === 'panic' || expr === 'shock' ? '#F43F5E' :
    expr === 'worried' ? '#F59E0B' :
    expr === 'happy' ? '#34D399' :
    expr === 'despair' ? '#64748B' : accent;

  const yEye = expr === 'despair' ? 104 : 100;
  const exL = 180 + gazeDx * 0.7;
  const exR = 220 + gazeDx * 0.7;
  const ey = yEye + gazeDy * 0.6;
  const scaleY = Math.max(0.12, 1 - blinkProgress * 0.88);
  const jitter = expr === 'panic' ? Math.sin(sec * 36) * 1.2 : 0;

  ctx.save();
  ctx.fillStyle = col;
  ctx.strokeStyle = col;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Eyes (horizontal OLED scanline blink when blinkProgress > 0!)
  for (let side = 0; side < 2; side++) {
    const cx = (side === 0 ? exL : exR) + jitter;
    ctx.save();
    ctx.translate(cx, ey);
    ctx.scale(1, scaleY);

    if (expr === 'angry') {
      ctx.beginPath();
      if (side === 0) {
        ctx.moveTo(-11, -8); ctx.lineTo(11, 2); ctx.lineTo(-11, 8);
      } else {
        ctx.moveTo(11, -8); ctx.lineTo(-11, 2); ctx.lineTo(11, 8);
      }
      ctx.closePath();
      ctx.fill();
    } else if (expr === 'happy') {
      ctx.lineWidth = 5.2;
      ctx.beginPath();
      ctx.moveTo(-10, 4); ctx.quadraticCurveTo(0, -10, 10, 4);
      ctx.stroke();
    } else if (expr === 'smug') {
      ctx.lineWidth = 4.6;
      ctx.beginPath();
      ctx.moveTo(-10, 2); ctx.quadraticCurveTo(0, -6, 10, 2);
      ctx.stroke();
    } else if (expr === 'shock' || expr === 'panic') {
      ctx.lineWidth = 4.4;
      ctx.beginPath();
      ctx.arc(0, 0, 12.2, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(0, 0, expr === 'panic' ? 2.8 : 3.6, 0, Math.PI * 2);
      ctx.fill();
    } else if (expr === 'skeptic' && side === 0) {
      ctx.beginPath();
      ctx.roundRect(-11, -3.5, 22, 7, 3);
      ctx.fill();
    } else if (expr === 'serious') {
      ctx.beginPath();
      ctx.roundRect(-11, -5, 22, 10, 3);
      ctx.fill();
    } else if (expr === 'worried' || expr === 'despair') {
      ctx.rotate((side === 0 ? -0.28 : 0.28));
      ctx.globalAlpha = expr === 'despair' ? 0.75 : 1;
      ctx.beginPath();
      ctx.ellipse(0, 0, 10, 7.5, 0, 0, Math.PI * 2);
      ctx.fill();
    } else {
      // neutral, calm, explaining
      ctx.beginPath();
      if (expr === 'neutral') ctx.roundRect(-8, -9, 16, 18, 7);
      else ctx.arc(0, 0, 10.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath();
      ctx.arc(3, -3, 2.8, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = col;
    }
    ctx.restore();
  }

  // OLED Mouth (`y=125`) — strictly mood-matched!
  ctx.lineWidth = 3.8;
  const my = 125;
  if (mouthState === 'closed') {
    if (expr === 'calm' || expr === 'happy') {
      ctx.beginPath(); ctx.moveTo(186, my - 2); ctx.quadraticCurveTo(200, my + 7, 214, my - 2); ctx.stroke();
    } else if (expr === 'smug') {
      ctx.beginPath(); ctx.moveTo(187, my + 1); ctx.quadraticCurveTo(203, my + 3, 215, my - 5); ctx.stroke();
    } else if (expr === 'despair' || expr === 'worried') {
      ctx.beginPath(); ctx.moveTo(186, my + 4); ctx.quadraticCurveTo(200, my - 4, 214, my + 4); ctx.stroke();
    } else if (expr === 'shock') {
      ctx.beginPath(); ctx.arc(200, my, 5.5, 0, Math.PI * 2); ctx.stroke();
    } else if (expr === 'panic') {
      ctx.beginPath();
      ctx.moveTo(184, my + 2); ctx.lineTo(190, my - 3); ctx.lineTo(196, my + 2);
      ctx.lineTo(204, my - 3); ctx.lineTo(210, my + 2); ctx.lineTo(216, my - 2);
      ctx.stroke();
    } else {
      // neutral, serious, explaining, skeptic, angry -> flat glowing bar
      ctx.beginPath(); ctx.moveTo(186, my); ctx.lineTo(214, my); ctx.stroke();
    }
  } else {
    // Glowing 3-bar voice equalizer / O pulse
    if (mouthState === 'o') {
      ctx.beginPath(); ctx.ellipse(200, my, 7.5, 8.5, 0, 0, Math.PI * 2); ctx.stroke();
    } else {
      const hMid = mouthState === 'wide' ? 11 : 6;
      const hSide = mouthState === 'wide' ? 7 : 4;
      ctx.beginPath();
      ctx.roundRect(184, my - hSide / 2, 7, hSide, 2);
      ctx.roundRect(195, my - hMid / 2, 10, hMid, 3);
      ctx.roundRect(209, my - hSide / 2, 7, hSide, 2);
      ctx.fill();
    }
  }

  ctx.restore();
}

/**
 * Draw full `v34.0` procedural face for `humanoid`, `humanoid-visor`, `kurz-duck`, and `kurz-robot`.
 * Runs inside the `head` pivot coordinate frame (`400x520` puppet viewBox).
 */
export function drawProceduralFaceV34(ctx, {
  expr,
  mouthSet,
  mouthState,
  blinkProgress,
  gazeDx,
  gazeDy,
  faceFamily,
  lidColor,
  inkColor,
  accentColor,
  eyewear,
  sec,
}) {
  if (faceFamily === 'kurz-robot') {
    drawRobotOledFace(ctx, { expr, mouthState, blinkProgress, gazeDx, gazeDy, accentColor, sec });
    return;
  }

  const isBird = faceFamily === 'kurz-duck';
  const isVisor = faceFamily === 'humanoid-visor';
  const exL = isBird ? 176 : 179;
  const exR = isBird ? 224 : 221;
  const ey = isBird ? 108 : 96;
  const mouthY = isBird ? 137 : 139;
  const lidFill = lidColor || (isVisor ? '#1E293B' : '#F2D8B5');
  const browCol = inkColor || (isVisor ? '#F8FAFC' : '#141416');
  const hasGlass = Boolean(eyewear && eyewear !== 'none' && !isBird && !isVisor);

  // Eye geometry per expression (strictly respecting eyewear clearance!)
  const isWideEye = expr === 'shock' || expr === 'panic';
  const rx = isWideEye ? (hasGlass ? 12.2 : 13.4) : 11.5;
  const ry = isWideEye ? (hasGlass ? 12.8 : 13.8) : (expr === 'serious' ? 10.2 : 11.5);
  const pupilR =
    expr === 'panic' ? 2.4 :
    expr === 'shock' ? 3.1 :
    expr === 'worried' || expr === 'despair' ? 4.0 :
    expr === 'happy' ? 5.2 : 4.7;
  const jitter = expr === 'panic' ? Math.sin(sec * 34) * 0.9 : 0;

  // Base upper-eyelid coverage ratio (0..1) per eye before blink
  let lidL = 0.0;
  let lidR = 0.0;
  let lidTiltL = 0; // radians
  let lidTiltR = 0;
  if (expr === 'neutral') { lidL = 0.08; lidR = 0.08; }
  else if (expr === 'calm') { lidL = 0.12; lidR = 0.12; }
  else if (expr === 'serious') { lidL = 0.28; lidR = 0.28; lidTiltL = 0.10; lidTiltR = -0.10; }
  else if (expr === 'smug') { lidL = 0.44; lidR = 0.44; }
  else if (expr === 'skeptic') { lidL = 0.44; lidR = 0.16; }
  else if (expr === 'angry') { lidL = 0.34; lidR = 0.34; lidTiltL = 0.30; lidTiltR = -0.30; }
  else if (expr === 'worried') { lidL = 0.20; lidR = 0.20; lidTiltL = -0.22; lidTiltR = 0.22; }
  else if (expr === 'despair') { lidL = 0.40; lidR = 0.40; lidTiltL = -0.26; lidTiltR = 0.26; }

  const effLidL = Math.max(lidL, blinkProgress);
  const effLidR = Math.max(lidR, blinkProgress);

  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // 1. Eyes (sclera + movable gaze pupil + clipped upper eyelid + happy cheek push)
  const eyes = [
    { cx: exL, lid: effLidL, tilt: lidTiltL },
    { cx: exR, lid: effLidR, tilt: lidTiltR },
  ];
  for (const e of eyes) {
    // Sclera
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(e.cx, ey, rx, ry, 0, 0, Math.PI * 2);
    ctx.fillStyle = '#FFFFFF';
    ctx.fill();
    ctx.clip();

    // Movable pupil (clamped cleanly inside sclera)
    const px = e.cx + clamp(gazeDx, -(rx - pupilR - 2), rx - pupilR - 2) + jitter;
    const py = ey + clamp(gazeDy, -(ry - pupilR - 2), ry - pupilR - 2);
    ctx.fillStyle = '#141416';
    ctx.beginPath();
    ctx.arc(px, py, pupilR, 0, Math.PI * 2);
    ctx.fill();
    if (expr !== 'shock' && expr !== 'panic') {
      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath();
      ctx.arc(px + pupilR * 0.36, py - pupilR * 0.36, Math.max(1.3, pupilR * 0.32), 0, Math.PI * 2);
      ctx.fill();
    }

    // Happy subtle bottom cheek push
    if (expr === 'happy' && blinkProgress < 0.3) {
      ctx.fillStyle = lidFill;
      ctx.beginPath();
      ctx.ellipse(e.cx, ey + ry * 1.15, rx * 1.2, ry * 0.55, 0, 0, Math.PI * 2);
      ctx.fill();
    }

    // Upper eyelid sweep (archetype-matched fill color!)
    if (e.lid > 0.02) {
      ctx.save();
      ctx.translate(e.cx, ey);
      ctx.rotate(blinkProgress > 0.5 ? 0 : e.tilt);
      const lidBottomY = -ry + e.lid * (ry * 2.08);
      ctx.fillStyle = lidFill;
      ctx.fillRect(-rx - 8, -ry - 10, (rx + 8) * 2, lidBottomY + ry + 10);
      ctx.strokeStyle = isVisor ? '#F8FAFC' : '#141416';
      ctx.lineWidth = 3.2;
      ctx.beginPath();
      ctx.moveTo(-rx - 4, lidBottomY);
      ctx.lineTo(rx + 4, lidBottomY);
      ctx.stroke();
      ctx.restore();
    }
    ctx.restore();

    // Outer eye stroke
    ctx.strokeStyle = '#141416';
    ctx.lineWidth = isWideEye ? 3.4 : 3.2;
    ctx.beginPath();
    ctx.ellipse(e.cx, ey, rx, ry, 0, 0, Math.PI * 2);
    ctx.stroke();
  }

  // 2. Eyebrows (expressive FACS geometry)
  ctx.strokeStyle = browCol;
  ctx.lineWidth = expr === 'angry' ? 4.6 : 3.8;
  const by = isBird ? 90 : 79;
  const drawBrows = () => {
    if (isBird && (expr === 'neutral' || expr === 'smug')) return; // clean bird dot eyes
    ctx.beginPath();
    if (expr === 'angry') {
      ctx.moveTo(exL - 14, by - 4); ctx.lineTo(exL + 14, by + 7);
      ctx.moveTo(exR + 14, by - 4); ctx.lineTo(exR - 14, by + 7);
    } else if (expr === 'worried') {
      ctx.moveTo(exL - 12, by + 4); ctx.lineTo(exL + 12, by - 5);
      ctx.moveTo(exR + 12, by + 4); ctx.lineTo(exR - 12, by - 5);
    } else if (expr === 'despair') {
      ctx.moveTo(exL - 14, by + 6); ctx.lineTo(exL + 12, by - 6);
      ctx.moveTo(exR + 14, by + 6); ctx.lineTo(exR - 12, by - 6);
    } else if (expr === 'shock' || expr === 'panic') {
      ctx.moveTo(exL - 13, by - 6); ctx.quadraticCurveTo(exL, by - 14, exL + 12, by - 7);
      ctx.moveTo(exR - 12, by - 7); ctx.quadraticCurveTo(exR, by - 14, exR + 13, by - 6);
    } else if (expr === 'skeptic') {
      ctx.moveTo(exL - 12, by + 3); ctx.lineTo(exL + 12, by + 1);
      ctx.moveTo(exR - 12, by - 3); ctx.quadraticCurveTo(exR, by - 11, exR + 13, by - 3);
    } else if (expr === 'smug') {
      ctx.moveTo(exL - 12, by); ctx.lineTo(exL + 12, by - 1);
      ctx.moveTo(exR - 12, by - 3); ctx.quadraticCurveTo(exR, by - 10, exR + 13, by - 2);
    } else if (expr === 'serious') {
      ctx.moveTo(exL - 13, by + 3); ctx.lineTo(exL + 12, by + 5);
      ctx.moveTo(exR + 13, by + 3); ctx.lineTo(exR - 12, by + 5);
    } else if (expr === 'happy') {
      ctx.moveTo(exL - 12, by - 4); ctx.quadraticCurveTo(exL, by - 10, exL + 12, by - 4);
      ctx.moveTo(exR - 12, by - 4); ctx.quadraticCurveTo(exR, by - 10, exR + 12, by - 4);
    } else if (expr === 'explaining') {
      ctx.moveTo(exL - 12, by - 3); ctx.quadraticCurveTo(exL, by - 7, exL + 12, by - 2);
      ctx.moveTo(exR - 12, by - 1); ctx.quadraticCurveTo(exR, by - 5, exR + 12, by - 1);
    } else if (expr === 'calm') {
      ctx.moveTo(exL - 12, by); ctx.quadraticCurveTo(exL, by - 4, exL + 12, by);
      ctx.moveTo(exR - 12, by); ctx.quadraticCurveTo(exR, by - 4, exR + 12, by);
    } else {
      // neutral
      ctx.moveTo(exL - 11, by + 1); ctx.lineTo(exL + 11, by + 1);
      ctx.moveTo(exR - 11, by + 1); ctx.lineTo(exR + 11, by + 1);
    }
    ctx.stroke();
  };
  drawBrows();

  // 3. Subtle Micro-FX (cheek blush on happy, sweat on worried/panic, glabella crease on angry/serious)
  if (expr === 'happy' && !isVisor) {
    ctx.fillStyle = 'rgba(251, 113, 133, 0.24)';
    ctx.beginPath();
    ctx.ellipse(exL - 8, ey + 18, 9, 5, 0, 0, Math.PI * 2);
    ctx.ellipse(exR + 8, ey + 18, 9, 5, 0, 0, Math.PI * 2);
    ctx.fill();
  } else if (expr === 'worried' || expr === 'panic') {
    drawSweatDrop(ctx, 238, isBird ? 86 : 74, expr === 'panic' ? 1.0 : 0.82);
  } else if ((expr === 'angry' || expr === 'serious') && !isBird) {
    ctx.strokeStyle = browCol;
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    ctx.moveTo(197, by + 1); ctx.lineTo(197, by + 8);
    ctx.moveTo(203, by + 1); ctx.lineTo(203, by + 8);
    ctx.stroke();
  }

  // 4. Mood-matched 4-state Mouth
  drawMoodMouth(ctx, {
    cx: 200,
    cy: mouthY,
    mouthSet,
    mouthState,
    inkColor: isBird ? '#141416' : browCol,
    isBird,
  });

  // 5. Eyewear drawn cleanly OVER eyes/lids (zero rim collision!)
  if (hasGlass) {
    drawEyewearOverlay(ctx, eyewear, accentColor);
  }

  ctx.restore();
}
