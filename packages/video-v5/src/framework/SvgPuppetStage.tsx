/**
 * @file SvgPuppetStage.tsx
 * @description Stack-3 Rigged Vector SVG Puppet Theater Stage (v29.0 — svg-puppet-rig.v1).
 *
 * Replaces fragile raster pixel-slicing & Canvas2D mesh warping with crisp 4K vector
 * ball-jointed SVG puppets authored by Helium (`assets/puppets/*.svg`):
 *   - 100% deterministic synchronous FK rotation via `data-pivot="x,y"` (zero useEffect lag)
 *   - Strict Pose-to-Pose Keyframes (`Easing.out(Easing.cubic)` + grounded holds; ZERO dizzy sin() wobble)
 *   - 10 built-in satirical comedy pose presets + optional custom joint overrides
 *   - Built-in 4-expression swapping (`calm`, `smug`, `shock`, `angry`)
 *   - Automatic South-Park / OverSimplified audio-synced mouth lip-flap (`mouth-open` / `mouth-closed`)
 *     driven directly by `captionWords` when `speaking: true`
 *   - Grounded contact shadow, optional camera keyframes (`glide` / `cut`), and `StampTitle` overlays
 */

import React, { useMemo } from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import type { TransitionOverlay } from './TransitionOverlay';
import type { ArtDirectionTokens, CaptionWordItem, StampOverlaySpec } from './types';

export type SvgPuppetPoseName =
  | 'idle-grounded'
  | 'point-accuse'
  | 'brag-arms-wide'
  | 'shrug-sarcastic'
  | 'panic-hands-up'
  | 'skeptic-tilt'
  | 'think-chin'
  | 'hand-on-hip'
  | 'bow-smug'
  | 'walk-stride';

export type SvgPuppetExpression = 'calm' | 'smug' | 'shock' | 'angry';

export type JointAngleMap = Partial<
  Record<
    | 'upper-body'
    | 'head'
    | 'arm-l'
    | 'forearm-l'
    | 'arm-r'
    | 'forearm-r'
    | 'leg-l'
    | 'shin-l'
    | 'leg-r'
    | 'shin-r',
    number
  >
>;

export interface SvgPuppetPoseKeyframe {
  atSec: number;
  pose?: SvgPuppetPoseName;
  expression?: SvgPuppetExpression;
  /** When true, drives lip-flap (`mouth-open` / `mouth-closed`) from active `captionWords` */
  speaking?: boolean;
  /** Horizontal stage position (% of 1920px width) */
  xPct?: number;
  /** Floor offset from bottom (px) */
  bottomPx?: number;
  /** Mirror puppet horizontally */
  flipX?: boolean;
  /** Scale multiplier (default 1.0) */
  scale?: number;
  /** Transition duration into this pose (default 0.30s ease-out, then rock-solid hold) */
  transitionSec?: number;
  /** Optional fine-tuned angle overrides merged on top of pose preset */
  joints?: JointAngleMap;
  /** Optional speech bubble text above character head */
  speechBubble?: string;
}

export interface SvgPuppetActorSpec {
  id: string;
  /** Key in `svgMarkups` (matches `assets/puppets/<svgKey>.svg` automatically via CLI) */
  svgKey?: string;
  /** Alias for `svgKey` so cheap models can write `puppetId: "royal_tailor"` */
  puppetId?: string;
  xPct?: number;
  bottomPx?: number;
  /** Rendered puppet height in px at 1080p (default 580px — true human scale against monumental rooms) */
  heightPx?: number;
  flipX?: boolean;
  zIndex?: number;
  poses: SvgPuppetPoseKeyframe[];
}

export interface SvgPuppetCameraKeyframe {
  atSec: number;
  zoom?: number;
  focusXPct?: number;
  focusYPct?: number;
  transition?: 'glide' | 'cut';
}

export interface SvgPuppetStagePayload {
  backdropImageKey?: string;
  backdropDim?: number;
  actors: SvgPuppetActorSpec[];
  cameraKeyframes?: SvgPuppetCameraKeyframe[];
  emphasisText?: {
    text: string;
    subtext?: string;
    atSec?: number;
    tone?: 'crimson' | 'gold' | 'navy';
  };
  paperTexture?: boolean;
  transitionFx?: React.ComponentProps<typeof TransitionOverlay>['kind'];
}

interface JointAnglesFull {
  'upper-body': number;
  head: number;
  'arm-l': number;
  'forearm-l': number;
  'arm-r': number;
  'forearm-r': number;
  'leg-l': number;
  'shin-l': number;
  'leg-r': number;
  'shin-r': number;
}

const ZERO_JOINTS: JointAnglesFull = {
  'upper-body': 0,
  head: 0,
  'arm-l': 0,
  'forearm-l': 0,
  'arm-r': 0,
  'forearm-r': 0,
  'leg-l': 0,
  'shin-l': 0,
  'leg-r': 0,
  'shin-r': 0,
};

const POSE_PRESETS: Record<SvgPuppetPoseName, JointAngleMap> = {
  'idle-grounded': {
    'upper-body': 0,
    head: 0,
    'arm-l': 4,
    'forearm-l': -10,
    'arm-r': -4,
    'forearm-r': 10,
  },
  'point-accuse': {
    'upper-body': 5,
    head: -6,
    'arm-l': 24,
    'forearm-l': -66,
    'arm-r': -86,
    'forearm-r': -22,
    'leg-l': -4,
    'leg-r': 5,
  },
  'brag-arms-wide': {
    'upper-body': -5,
    head: 4,
    'arm-l': 52,
    'forearm-l': 18,
    'arm-r': -52,
    'forearm-r': -18,
    'leg-l': -6,
    'leg-r': 6,
  },
  'shrug-sarcastic': {
    'upper-body': 2,
    head: 11,
    'arm-l': 38,
    'forearm-l': 56,
    'arm-r': -38,
    'forearm-r': -56,
  },
  'panic-hands-up': {
    'upper-body': -6,
    head: 8,
    'arm-l': 106,
    'forearm-l': 38,
    'arm-r': -106,
    'forearm-r': -38,
    'leg-l': 14,
    'shin-l': -22,
    'leg-r': -14,
    'shin-r': 22,
  },
  'skeptic-tilt': {
    'upper-body': -3,
    head: -12,
    'arm-l': 18,
    'forearm-l': -78,
    'arm-r': -22,
    'forearm-r': 72,
  },
  'think-chin': {
    'upper-body': 3,
    head: 7,
    'arm-l': 16,
    'forearm-l': -62,
    'arm-r': -62,
    'forearm-r': 88,
  },
  'hand-on-hip': {
    'upper-body': -4,
    head: 5,
    'arm-l': 32,
    'forearm-l': -76,
    'arm-r': -14,
    'forearm-r': 18,
    'leg-l': -5,
    'leg-r': 6,
  },
  'bow-smug': {
    'upper-body': 14,
    head: -10,
    'arm-l': 42,
    'forearm-l': 24,
    'arm-r': -36,
    'forearm-r': 74,
    'leg-l': -6,
    'leg-r': 8,
  },
  'walk-stride': {
    'upper-body': 8,
    head: -5,
    'arm-l': -28,
    'forearm-l': -42,
    'arm-r': 36,
    'forearm-r': -52,
    'leg-l': 24,
    'shin-l': -18,
    'leg-r': -26,
    'shin-r': 26,
  },
};

const JOINT_KEYS = Object.keys(ZERO_JOINTS) as Array<keyof JointAnglesFull>;
const EXPRESSION_IDS: Record<SvgPuppetExpression, string> = {
  calm: 'face-calm',
  smug: 'face-smug',
  shock: 'face-shock',
  angry: 'face-angry',
};

function resolveJoints(kf: SvgPuppetPoseKeyframe): JointAnglesFull {
  const preset = POSE_PRESETS[kf.pose ?? 'idle-grounded'] ?? POSE_PRESETS['idle-grounded'];
  return {
    ...ZERO_JOINTS,
    ...preset,
    ...(kf.joints ?? {}),
  };
}

function isSpeakingAtSec(sec: number, captionWords?: CaptionWordItem[]): boolean {
  if (!captionWords || captionWords.length === 0) {
    // Fallback crisp cartoon cadence (~5.5 syllables/sec) when word timings are unavailable
    return Math.floor(sec * 5.5) % 2 === 0;
  }
  for (const w of captionWords) {
    if (sec >= w.startSec - 0.02 && sec <= w.endSec + 0.03) {
      const dur = Math.max(0.08, w.endSec - w.startSec);
      // Close mouth briefly in final 25% of multi-syllable words so lip-flap reads clearly
      const localPhase = (sec - w.startSec) / dur;
      if (dur > 0.24) {
        return Math.floor(localPhase * 3) % 2 === 0;
      }
      return localPhase < 0.78;
    }
  }
  return false;
}

interface ParsedPuppetTemplate {
  svgEl: SVGSVGElement;
  baseTransforms: Record<string, string>;
  pivots: Record<string, [number, number]>;
  poseCache: Map<string, string>;
}

const PUPPET_TEMPLATE_CACHE = new Map<string, ParsedPuppetTemplate>();
const MAX_POSE_CACHE_PER_ACTOR = 256;
let _sharedXmlSerializer: XMLSerializer | null = null;

function getParsedPuppetTemplate(rawSvg: string, actorScope: string): ParsedPuppetTemplate | null {
  const cacheKey = `${actorScope}::${rawSvg.length}::${rawSvg.slice(0, 96)}`;
  const hit = PUPPET_TEMPLATE_CACHE.get(cacheKey);
  if (hit) return hit;

  const parser = new DOMParser();
  const doc = parser.parseFromString(rawSvg, 'image/svg+xml');
  const svgEl = doc.documentElement as unknown as SVGSVGElement | null;
  if (!svgEl || svgEl.tagName.toLowerCase() === 'parsererror') {
    return null;
  }

  // Ensure crisp responsive sizing without clipping raised arms
  svgEl.setAttribute('width', '100%');
  svgEl.setAttribute('height', '100%');
  svgEl.style.overflow = 'visible';

  // Scope IDs AND rewrite all url(#id) / href="#id" references so gradients, clipPaths & masks never break!
  const idMap = new Map<string, string>();
  svgEl.querySelectorAll('[id]').forEach((node) => {
    const oldId = node.getAttribute('id');
    if (oldId) {
      const newId = `${actorScope}__${oldId}`;
      idMap.set(oldId, newId);
      node.setAttribute('id', newId);
    }
  });
  if (idMap.size > 0) {
    const rewriteUrls = (val: string) =>
      val.replace(/url\(\s*#([^)\s]+)\s*\)/g, (match, refId) => {
        const mapped = idMap.get(refId);
        return mapped ? `url(#${mapped})` : match;
      });
    const allNodes = [svgEl, ...Array.from(svgEl.querySelectorAll('*'))];
    for (const node of allNodes) {
      for (const attr of Array.from(node.attributes)) {
        const v = attr.value;
        if (!v) continue;
        if (v.includes('url(#')) {
          node.setAttribute(attr.name, rewriteUrls(v));
        } else if ((attr.name === 'href' || attr.name === 'xlink:href') && v.startsWith('#')) {
          const mapped = idMap.get(v.slice(1));
          if (mapped) node.setAttribute(attr.name, `#${mapped}`);
        }
      }
    }
  }

  const baseTransforms: Record<string, string> = {};
  const pivots: Record<string, [number, number]> = {};
  const rootG = svgEl.querySelector(`[id="${actorScope}__puppet-root"]`);
  if (rootG) {
    baseTransforms['puppet-root'] = rootG.getAttribute('transform') || '';
  }
  for (const gid of JOINT_KEYS) {
    const el = svgEl.querySelector(`[id="${actorScope}__${gid}"]`);
    if (!el) continue;
    baseTransforms[gid] = el.getAttribute('transform') || '';
    const pvRaw = el.getAttribute('data-pivot') || '';
    const parts = pvRaw.split(',').map((s) => Number(s.trim()));
    if (parts.length === 2 && Number.isFinite(parts[0]) && Number.isFinite(parts[1])) {
      pivots[gid] = [parts[0], parts[1]];
    }
  }

  const tpl: ParsedPuppetTemplate = {
    svgEl,
    baseTransforms,
    pivots,
    poseCache: new Map<string, string>(),
  };
  if (PUPPET_TEMPLATE_CACHE.size > 32) {
    const oldest = PUPPET_TEMPLATE_CACHE.keys().next().value;
    if (oldest) PUPPET_TEMPLATE_CACHE.delete(oldest);
  }
  PUPPET_TEMPLATE_CACHE.set(cacheKey, tpl);
  return tpl;
}

/**
 * Pure synchronous SVG pose & expression transformer with parsed-template caching & quantized pose cache.
 * Static hold frames hit O(1) string cache (zero DOMParser, zero XMLSerializer, zero React innerHTML teardown);
 * moving frames clone the pre-parsed template instead of re-parsing XML every frame.
 */
function buildPosedSvgMarkup(
  rawSvg: string,
  actorScope: string,
  joints: JointAnglesFull,
  expression: SvgPuppetExpression,
  mouthOpen: boolean,
  rootDyPx: number
): string {
  if (!rawSvg) return '';
  if (typeof DOMParser === 'undefined' || typeof XMLSerializer === 'undefined') {
    return rawSvg;
  }

  const tpl = getParsedPuppetTemplate(rawSvg, actorScope);
  if (!tpl) return rawSvg;

  // Quantize pose angles to 0.25 deg and root bounce to 0.5px so static hold frames reuse exact string reference
  const qJoints = JOINT_KEYS.map((k) => Math.round(joints[k] * 4) / 4);
  const qDy = Math.round(rootDyPx * 2) / 2;
  const poseKey = `${expression}|${mouthOpen ? 1 : 0}|${qDy}|${qJoints.join(',')}`;
  const cached = tpl.poseCache.get(poseKey);
  if (cached !== undefined) {
    return cached;
  }

  const cloned = tpl.svgEl.cloneNode(true) as SVGSVGElement;
  const findScoped = (id: string) => cloned.querySelector(`[id="${actorScope}__${id}"]`);

  const activeFaceId = EXPRESSION_IDS[expression] ?? 'face-calm';
  for (const fid of Object.values(EXPRESSION_IDS)) {
    const el = findScoped(fid);
    if (el) el.setAttribute('display', fid === activeFaceId ? 'inline' : 'none');
  }

  const mClosed = findScoped('mouth-closed');
  const mOpen = findScoped('mouth-open');
  if (mClosed) mClosed.setAttribute('display', mouthOpen ? 'none' : 'inline');
  if (mOpen) mOpen.setAttribute('display', mouthOpen ? 'inline' : 'none');

  if (Math.abs(qDy) > 0.1) {
    const rootG = findScoped('puppet-root');
    if (rootG) {
      const base = tpl.baseTransforms['puppet-root'];
      const tr = `translate(0 ${qDy.toFixed(2)})`;
      rootG.setAttribute('transform', base ? `${base} ${tr}` : tr);
    }
  }

  for (let i = 0; i < JOINT_KEYS.length; i++) {
    const gid = JOINT_KEYS[i];
    const deg = qJoints[i];
    if (Math.abs(deg) < 0.05) continue;
    const pv = tpl.pivots[gid];
    if (!pv) continue;
    const el = findScoped(gid);
    if (!el) continue;
    const base = tpl.baseTransforms[gid];
    const rot = `rotate(${deg.toFixed(2)} ${pv[0]} ${pv[1]})`;
    el.setAttribute('transform', base ? `${base} ${rot}` : rot);
  }

  if (!_sharedXmlSerializer) _sharedXmlSerializer = new XMLSerializer();
  const serialized = _sharedXmlSerializer.serializeToString(cloned);
  if (tpl.poseCache.size >= MAX_POSE_CACHE_PER_ACTOR) {
    const first = tpl.poseCache.keys().next().value;
    if (first !== undefined) tpl.poseCache.delete(first);
  }
  tpl.poseCache.set(poseKey, serialized);
  return serialized;
}

function evaluateActorState(
  actor: SvgPuppetActorSpec,
  sec: number,
  captionWords?: CaptionWordItem[]
): {
  xPct: number;
  bottomPx: number;
  flipX: boolean;
  scale: number;
  joints: JointAnglesFull;
  expression: SvgPuppetExpression;
  mouthOpen: boolean;
  rootDyPx: number;
  speechBubble?: string;
} {
  const sorted = [...(actor.poses || [])].sort((a, b) => a.atSec - b.atSec);
  if (sorted.length === 0) {
    return {
      xPct: actor.xPct ?? 50,
      bottomPx: actor.bottomPx ?? 120,
      flipX: Boolean(actor.flipX),
      scale: 1,
      joints: { ...ZERO_JOINTS },
      expression: 'calm',
      mouthOpen: false,
      rootDyPx: 0,
    };
  }

  let curIdx = 0;
  for (let i = 0; i < sorted.length; i++) {
    if (sec >= sorted[i].atSec) curIdx = i;
  }
  const prevKf = sorted[Math.max(0, curIdx - 1)];
  const curKf = sorted[curIdx];
  const nextKf = sorted[Math.min(sorted.length - 1, curIdx + 1)];

  const transSec = Math.max(0.12, curKf.transitionSec ?? 0.3);
  const dt = Math.max(0, sec - curKf.atSec);
  const tRaw = curIdx === 0 ? 1 : Math.min(1, dt / transSec);
  const tPose = Easing.out(Easing.cubic)(tRaw);

  const prevJoints = resolveJoints(prevKf);
  const curJoints = resolveJoints(curKf);
  const joints: JointAnglesFull = { ...ZERO_JOINTS };
  for (const k of JOINT_KEYS) {
    joints[k] = prevJoints[k] + (curJoints[k] - prevJoints[k]) * tPose;
  }

  // Smooth stage locomotion between keyframes if xPct/bottomPx changes
  let xPct = curKf.xPct ?? actor.xPct ?? 50;
  let bottomPx = curKf.bottomPx ?? actor.bottomPx ?? 120;
  let isMovingHoriz = false;
  if (curIdx < sorted.length - 1 && nextKf.xPct !== undefined && nextKf.xPct !== xPct) {
    const segDur = Math.max(0.1, nextKf.atSec - curKf.atSec);
    const segT = Math.max(0, Math.min(1, (sec - curKf.atSec) / segDur));
    const easedMove = Easing.inOut(Easing.quad)(segT);
    xPct = xPct + (nextKf.xPct - xPct) * easedMove;
    if (nextKf.bottomPx !== undefined) {
      bottomPx = bottomPx + (nextKf.bottomPx - bottomPx) * easedMove;
    }
    if (segT > 0.02 && segT < 0.98) {
      isMovingHoriz = true;
    }
  } else if (curIdx > 0 && prevKf.xPct !== undefined && curKf.xPct !== undefined && prevKf.xPct !== curKf.xPct) {
    xPct = prevKf.xPct + (curKf.xPct - prevKf.xPct) * tPose;
    if (tPose < 0.98) isMovingHoriz = true;
  }

  // Purposeful walk stride cycle ONLY while actually translating or explicitly in `walk-stride`
  let rootDyPx = 0;
  if (isMovingHoriz || curKf.pose === 'walk-stride') {
    const phase = sec * Math.PI * 3.6;
    const stride = Math.sin(phase);
    joints['leg-l'] = stride * 24;
    joints['shin-l'] = stride > 0 ? -stride * 18 : -stride * 26;
    joints['leg-r'] = -stride * 24;
    joints['shin-r'] = stride < 0 ? stride * 18 : stride * 26;
    joints['arm-l'] = -stride * 22;
    joints['arm-r'] = stride * 22;
    rootDyPx = -Math.abs(stride) * 10;
  }

  const speaking = Boolean(curKf.speaking);
  const mouthOpen = speaking ? isSpeakingAtSec(sec, captionWords) : false;

  // Crisp subtle head emphasis ONLY on active speech syllables (zero dizzy continuous sway)
  if (mouthOpen) {
    joints.head += 2.2;
  }

  return {
    xPct,
    bottomPx,
    flipX: curKf.flipX ?? actor.flipX ?? false,
    scale: curKf.scale ?? 1,
    joints,
    expression: curKf.expression ?? 'calm',
    mouthOpen,
    rootDyPx,
    speechBubble: curKf.speechBubble,
  };
}

function evaluateCamera(
  keyframes: SvgPuppetCameraKeyframe[] | undefined,
  sec: number
): { zoom: number; focusXPct: number; focusYPct: number } {
  if (!keyframes || keyframes.length === 0) {
    return { zoom: 1, focusXPct: 50, focusYPct: 50 };
  }
  const sorted = [...keyframes].sort((a, b) => a.atSec - b.atSec);
  let idx = 0;
  for (let i = 0; i < sorted.length; i++) {
    if (sec >= sorted[i].atSec) idx = i;
  }
  const cur = sorted[idx];
  const next = sorted[Math.min(sorted.length - 1, idx + 1)];
  if (idx === sorted.length - 1 || next.transition === 'cut') {
    return {
      zoom: cur.zoom ?? 1,
      focusXPct: cur.focusXPct ?? 50,
      focusYPct: cur.focusYPct ?? 50,
    };
  }
  const span = Math.max(0.05, next.atSec - cur.atSec);
  const t = Easing.inOut(Easing.cubic)(Math.max(0, Math.min(1, (sec - cur.atSec) / span)));
  return {
    zoom: (cur.zoom ?? 1) + ((next.zoom ?? 1) - (cur.zoom ?? 1)) * t,
    focusXPct: (cur.focusXPct ?? 50) + ((next.focusXPct ?? 50) - (cur.focusXPct ?? 50)) * t,
    focusYPct: (cur.focusYPct ?? 50) + ((next.focusYPct ?? 50) - (cur.focusYPct ?? 50)) * t,
  };
}

export const SvgPuppetStage: React.FC<{
  art: ArtDirectionTokens;
  payload: SvgPuppetStagePayload;
  mediaUrls: Record<string, string>;
  svgMarkups?: Record<string, string>;
  captionWords?: CaptionWordItem[];
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}> = ({ art, payload, mediaUrls, svgMarkups = {}, captionWords, overlay, durationInFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = frame / Math.max(1, fps);

  const bgUrl = payload.backdropImageKey ? mediaUrls[payload.backdropImageKey] : undefined;
  const cam = evaluateCamera(payload.cameraKeyframes, sec);

  const actors = payload.actors || [];
  const posedActors = useMemo(
    () =>
      actors.map((actor) => {
        const key = actor.svgKey || actor.puppetId || actor.id;
        const rawSvg = svgMarkups[key] || '';
        const st = evaluateActorState(actor, sec, captionWords);
        const svgHtml = buildPosedSvgMarkup(
          rawSvg,
          `actor_${actor.id}`,
          st.joints,
          st.expression,
          st.mouthOpen,
          st.rootDyPx
        );
        return { actor, st, svgHtml };
      }),
    [actors, svgMarkups, sec, captionWords]
  );

  const emphasis = payload.emphasisText;
  const emphasisVisible = emphasis && sec >= (emphasis.atSec ?? 0.25);
  const emphasisBg =
    emphasis?.tone === 'gold'
      ? '#E5A823'
      : emphasis?.tone === 'navy'
        ? '#1E2D40'
        : '#C82B2B';
  const emphasisInk = emphasis?.tone === 'gold' ? '#141416' : '#F5EFE0';

  return (
    <AbsoluteFill style={{ backgroundColor: art.darkSurface || '#15171E', overflow: 'hidden' }}>
      {/* Camera-transformed world layer (backdrop + grounded SVG puppets) */}
      <AbsoluteFill
        style={{
          transformOrigin: `${cam.focusXPct}% ${cam.focusYPct}%`,
          transform: `scale(${cam.zoom.toFixed(4)})`,
        }}
      >
        {bgUrl ? (
          <Img
            src={bgUrl}
            style={{
              position: 'absolute',
              inset: 0,
              width: '100%',
              height: '100%',
              objectFit: 'cover',
            }}
          />
        ) : (
          <CinemaSurfaceBackdrop variant="paper-grain" baseColor={art.paperSurface || '#F5EFE0'} />
        )}

        {/* Subtle editorial vignette to spotlight central actors */}
        <AbsoluteFill
          style={{
            background: `radial-gradient(ellipse at center, rgba(0,0,0,${payload.backdropDim ?? 0}) 52%, rgba(16,14,12,0.34) 100%)`,
          }}
        />

        {/* Rigged Vector SVG Puppets */}
        {posedActors.map(({ actor, st, svgHtml }) => {
          const heightPx = actor.heightPx ?? 580;
          const widthPx = Math.round((heightPx * 400) / 520);
          return (
            <React.Fragment key={actor.id}>
              {/* Grounded floor contact shadow */}
              <div
                style={{
                  position: 'absolute',
                  left: `${st.xPct}%`,
                  bottom: `${Math.max(12, st.bottomPx - 8)}px`,
                  width: `${Math.round(widthPx * 0.56 * st.scale)}px`,
                  height: `${Math.round(32 * st.scale)}px`,
                  transform: 'translateX(-50%)',
                  borderRadius: '50%',
                  background: 'rgba(16, 14, 12, 0.34)',
                  filter: 'blur(4px)',
                  zIndex: (actor.zIndex ?? 10) - 1,
                }}
              />
              {/* Vector SVG Puppet Container */}
              <div
                style={{
                  position: 'absolute',
                  left: `${st.xPct}%`,
                  bottom: `${st.bottomPx}px`,
                  width: `${widthPx}px`,
                  height: `${heightPx}px`,
                  transform: `translateX(-50%) scale(${(st.flipX ? -1 : 1) * st.scale}, ${st.scale})`,
                  transformOrigin: '50% 93%',
                  filter: 'drop-shadow(0 10px 14px rgba(0,0,0,0.26))',
                  zIndex: actor.zIndex ?? 10,
                }}
              >
                {svgHtml ? (
                  <div
                    style={{ width: '100%', height: '100%' }}
                    dangerouslySetInnerHTML={{ __html: svgHtml }}
                  />
                ) : null}

                {/* Optional comic speech bubble pinned above actor */}
                {st.speechBubble ? (
                  <div
                    style={{
                      position: 'absolute',
                      top: -54,
                      left: '50%',
                      transform: `translateX(-50%) scaleX(${st.flipX ? -1 : 1})`,
                      background: '#F5EFE0',
                      color: '#141416',
                      border: '4px solid #141416',
                      borderRadius: 16,
                      padding: '10px 20px',
                      fontFamily: art.fontDisplay,
                      fontWeight: 900,
                      fontSize: 28,
                      whiteSpace: 'nowrap',
                      boxShadow: '5px 5px 0 #141416',
                    }}
                  >
                    {st.speechBubble}
                  </div>
                ) : null}
              </div>
            </React.Fragment>
          );
        })}
      </AbsoluteFill>

      {/* Subtle tactile paper grain (non-blurry, 12fps craft touch) */}
      {payload.paperTexture !== false ? <DualFpsCrumpleOverlay opacity={0.07} /> : null}

      {/* Optional top editorial emphasis stamp (pinned 1:1 to native 1080p) */}
      {emphasisVisible && emphasis ? (
        <div
          style={{
            position: 'absolute',
            top: 44,
            left: '50%',
            transform: `translateX(-50%) scale(${interpolate(
              sec - (emphasis.atSec ?? 0.25),
              [0, 0.14],
              [0.92, 1],
              { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
            )})`,
            background: emphasisBg,
            color: emphasisInk,
            border: '4px solid #141416',
            borderRadius: 10,
            padding: '10px 28px',
            boxShadow: '6px 6px 0 #141416',
            textAlign: 'center',
            zIndex: 40,
          }}
        >
          <div style={{ fontFamily: art.fontDisplay, fontWeight: 900, fontSize: 34, letterSpacing: 0.6 }}>
            {emphasis.text}
          </div>
          {emphasis.subtext ? (
            <div style={{ fontFamily: art.fontMono, fontWeight: 700, fontSize: 18, opacity: 0.9, marginTop: 2 }}>
              {emphasis.subtext}
            </div>
          ) : null}
        </div>
      ) : null}

      {overlay ? <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} /> : null}
    </AbsoluteFill>
  );
};
