/**
 * @file types.ts
 * @description Generic, Topic-Agnostic Video Production Framework v7.0 Schema.
 *
 * ZERO hardcoded episode content or rigid single-brand lock:
 * every episode defines its own `ArtDirectionTokens`, `FrameworkShot[]`, assets,
 * device screens, document highlights, and 4-bus audio cues purely as data.
 */

export interface ArtDirectionTokens {
  /** Primary display font stack for physical stamping / cinema titles */
  fontDisplay: string;
  /** Editorial serif stack for chapter theses / documentary authority */
  fontSerif: string;
  /** Monospace stack strictly for empirical metrics, timestamps, and source citations */
  fontMono: string;
  /** Primary ink / text color */
  inkPrimary: string;
  /** Muted secondary ink */
  inkMuted: string;
  /** Topic-chosen primary highlight accent (e.g. #F5A623 amber, #1D4ED8 cobalt, #22C55E emerald) */
  accentPrimary: string;
  /** Topic-chosen danger / alert accent */
  accentAlert: string;
  /** Surface backdrop tone for drafting/document scenes */
  paperSurface: string;
  /** Matte cinema dark tone (never harsh #000000 neon) */
  darkSurface: string;
}

export interface StampOverlaySpec {
  /** 'stamp-slam' (130ms physical stamp -> 100% rock-solid stillness) | 'world-pinned' (LEMMiNO drift) | 'editorial-bar' | 'source-tag' */
  style: 'stamp-slam' | 'world-pinned' | 'editorial-bar' | 'source-tag';
  headline: string;
  subline?: string;
  accentColor?: string;
  accentWords?: string[];
  /** Blur + darken background behind stamp for Focus Isolation (Vox/Kallaway law) */
  blurBackground?: boolean;
  appearAtSec?: number;
  fontSizePx?: number;
  yPct?: number;
}

export interface DeviceScreenSlide {
  atSec: number;
  /** Top app header (e.g. "INBOX", "BLOOMBERG", "GITHUB PR", "SLACK") */
  appHeader: string;
  subHeader?: string;
  /** Highlight hero status card inside device viewport */
  heroTitle: string;
  heroBody?: string;
  heroTone?: 'cyan' | 'amber' | 'danger' | 'neutral';
  /** Data rows shown below hero card */
  rows?: Array<{ title: string; meta: string; tone?: 'danger' | 'muted' | 'accent' }>;
  /** Short 2-4 word distilled status shown in split-focus side panel */
  sideLabel: string;
}

export interface DocumentFocusTarget {
  atSec: number;
  highlightDurSec: number;
  zoom: number;
  /** Exact normalized [0..1] bounding boxes extracted from real PDF via pypdfium2 */
  boxes: Array<{ x: number; y: number; w: number; h: number }>;
  /** Distilled 2-4 word stamped callout placed cleanly above the spotlight */
  stampCallout?: string;
  accentColor?: string;
}

export type FrameworkShotKind =
  | 'graded_footage'
  | 'multiframe_character'
  | 'device_hand_stage'
  | 'tilted_document_spotlight'
  | 'hero_video_slot';

export type UnidirectionalCameraMove =
  | 'dolly-in'
  | 'dolly-out'
  | 'pan-left'
  | 'pan-right'
  | 'snap-in'
  | 'static';

export interface FrameworkShot {
  shotId: string;
  shotKind: FrameworkShotKind;
  renderer: 'remotion-v7';
  startSec: number;
  endSec: number;
  durationSec: number;
  cameraMove?: UnidirectionalCameraMove;
  gradeMood?: 'warm-cinema' | 'cold-dystopia' | 'neutral-doc';
  transitionIn?: string;
  transitionDurSec?: number;
  overlay?: StampOverlaySpec;
  /** Generic payload specific to `shotKind` (100% data-driven, zero episode hardcoding) */
  payload: Record<string, unknown>;
}

export interface FrameworkShotRenderProps {
  artDirection: ArtDirectionTokens;
  shot: FrameworkShot;
  /** Resolved local HTTP URLs or data URIs for all referenced images/videos */
  mediaUrls: Record<string, string>;
}
