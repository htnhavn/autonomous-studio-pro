/**
 * @file types.ts
 * @description Generic, Topic-Agnostic Video Production Framework v8.0 Schema.
 *
 * ZERO hardcoded episode content, ZERO rigid single-brand lock, ZERO AI full-frame slop:
 * every episode defines its own `ArtDirectionTokens`, `FrameworkShot[]`, free commercial-safe
 * footage, pre-animated SVGs, Lottie JSONs, modular character rigs, real PDFs, maps, and charts purely as data.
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
  /** Optional key into `svgMarkups` (pre-animated Iconify SVG!) or `lottieAssets` */
  iconSvgKey?: string;
  iconLottieKey?: string;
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

export interface SkeletalPoseKeyframe {
  atSec: number;
  expression?: string;
  leanDeg?: number;
  headTiltDeg?: number;
  armLeftDeg?: number;
  armRightDeg?: number;
  bobOffsetPx?: number;
  propSvgKey?: string;
  propLottieKey?: string;
  captionBadge?: string;
}

export interface MapPinSpec {
  id: string;
  label: string;
  lon: number;
  lat: number;
  tone?: 'primary' | 'alert' | 'cyan';
  appearAtSec?: number;
}

export interface MapRouteSpec {
  fromLon: number;
  fromLat: number;
  toLon: number;
  toLat: number;
  appearAtSec?: number;
  drawDurSec?: number;
  color?: string;
}

export interface DataChartPoint {
  label: string;
  value: number;
  displayValue?: string;
  tone?: 'primary' | 'alert' | 'muted' | 'cyan';
  iconSvgKey?: string;
}

export type FrameworkShotKind =
  | 'graded_footage'
  | 'multiframe_character'
  | 'device_hand_stage'
  | 'clean_device_3d'
  | 'skeletal_rig_stage'
  | 'tilted_document_spotlight'
  | 'animated_map_stage'
  | 'data_story_chart'
  | 'evidence_cutout_stage'
  | 'animated_svg_stage'
  | 'photo_burst_stage'
  | 'escalation_chain_stage'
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
  renderer: 'remotion-v7' | 'remotion-v8' | 'remotion-v9';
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
  /** Pre-fetched inline SVG markups (including pre-animated SMIL SVGs from Iconify `line-md` / `meteocons`) */
  svgMarkups?: Record<string, string>;
  /** Pre-fetched commercial-safe Lottie JSON animation payloads (Google Noto / LottieFiles) */
  lottieAssets?: Record<string, Record<string, unknown>>;
}
