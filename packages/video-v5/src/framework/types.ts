/**
 * @file types.ts
 * @description Generic, Topic-Agnostic Video Production Framework v8.0 Schema.
 *
 * ZERO hardcoded episode content, ZERO rigid single-brand lock, ZERO AI full-frame slop:
 * every episode defines its own `ArtDirectionTokens`, `FrameworkShot[]`, free commercial-safe
 * footage, pre-animated SVGs, Lottie JSONs, modular character rigs, real PDFs, maps, and charts purely as data.
 */

export interface EpisodeArtBible {
  /** Global palette lock: 1 base + 1 accent + 1 alert (prevents 7-preset fragmentation) */
  paletteName?: string;
  /** Consistent light source direction across all scenes */
  lightDirection?: 'top-left' | 'overhead' | 'top-right';
  /** Minimum legible px size at 1080p for mobile screens */
  minMobileReadablePx?: number;
  /** Max distinct visual mood worlds permitted in short-form (<90s) */
  maxVisualWorlds?: number;
}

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
  /** Optional v13 global episode art bible */
  artBible?: EpisodeArtBible;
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
  durationSec?: number;
  fontSizePx?: number;
  yPct?: number;
  editorialBarBottomPx?: number;
}

export interface ImpactFxSpec {
  kind: 'drop-slam' | 'shatter-break' | 'firework-confetti';
  atSec?: number;
  atAnchor?: string;
  atOffsetSec?: number;
  targetText?: string;
  shockwave?: boolean;
  /** Landing position in the 1920×1080 design space for a drop-slam badge. */
  centerY?: number;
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

export type CharacterActingMotion =
  | 'idle-breathe'
  | 'panic-shake'
  | 'laugh-bounce'
  | 'head-despair'
  | 'robot-glitch'
  | 'hop-excited'
  | 'walk-enter'
  | 'snooze-sway';

export type CharacterEmotionFx =
  | 'sweat-drops'
  | 'tears'
  | 'anger-vein'
  | 'steam-ears'
  | 'question-marks'
  | 'laugh-lines'
  | 'spark-glitch'
  | 'zzz';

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
  actingMotion?: CharacterActingMotion;
  emotionFx?: CharacterEmotionFx;
  speechBubble?: string;
  speechTone?: 'light' | 'alert' | 'accent';
  secondaryExpression?: string;
  secondaryMotion?: CharacterActingMotion;
  secondaryEmotionFx?: CharacterEmotionFx;
  secondarySpeechBubble?: string;
}

export interface MapPinSpec {
  id: string;
  label: string;
  lon: number;
  lat: number;
  tone?: 'primary' | 'alert' | 'cyan';
  appearAtSec?: number;
  durationSec?: number;
}

export interface GlobeCameraStop {
  atSec: number;
  lon: number;
  lat: number;
  zoom?: number;
  holdSec?: number;
}

export interface HighlightedCountrySpec {
  name?: string;
  isoNumeric?: string;
  color?: string;
  appearAtSec?: number;
  durationSec?: number;
}

export interface MapLegendItem {
  label: string;
  color: string;
}

export interface MapRouteSpec {
  fromLon: number;
  fromLat: number;
  toLon: number;
  toLat: number;
  appearAtSec?: number;
  durationSec?: number;
  drawDurSec?: number;
  color?: string;
  label?: string;
}

export interface DataChartPoint {
  label: string;
  value: number;
  displayValue?: string;
  callout?: string;
  tone?: 'primary' | 'alert' | 'muted' | 'cyan';
  iconSvgKey?: string;
}

export interface ArchitectureNodeSpec {
  id: string;
  label: string;
  sublabel?: string;
  metric?: string;
  badge?: string;
  x: number;
  y: number;
  w?: number;
  h?: number;
  tone?: 'amber' | 'cyan' | 'danger' | 'success' | 'neutral';
  /** Relative reveal time in seconds (preferred in v17, compiled from revealAtAnchor) */
  revealAtSec?: number;
  /** Legacy normalized [0..1] reveal fraction */
  revealAt?: number;
  /** Optional relative second when node flips into highlighted bottleneck state */
  bottleneckAtSec?: number;
  bottleneck?: boolean;
  iconSvgKey?: string;
}

export interface ArchitectureEdgeSpec {
  from: string;
  to: string;
  label?: string;
  tone?: 'amber' | 'cyan' | 'danger' | 'success';
  revealAtSec?: number;
  revealAt?: number;
  packets?: number;
  speed?: number;
  bottleneck?: boolean;
}

export interface SimulationRequestSpec {
  name: string;
  used: number;
  reserved: number;
  blocked?: boolean;
  blockedText?: string;
  color?: string;
}

export interface UnitEconomicsBucketSpec {
  label: string;
  sharePct: number;
  valueText: string;
  sublabel?: string;
  tone?: 'amber' | 'cyan' | 'success' | 'alert' | 'muted';
}

export interface HardwareCalloutSpec {
  label: string;
  value: string;
  side: 'left' | 'right';
  accent?: 'amber' | 'cyan' | 'danger' | 'success';
  appearAtSec?: number;
  durationSec?: number;
}

export interface ThreeCameraBeatSpec {
  atSec: number;
  preset?: 'wide-hero' | 'macro-die' | 'low-angle' | 'top-down' | 'orbit-right';
  angleDeg?: number;
  radius?: number;
  height?: number;
  lookAtY?: number;
  /** 'cut' = crisp hard camera angle switch on beat; 'glide' = smooth cubic dolly */
  transition?: 'cut' | 'glide';
}

export interface BenchmarkColumnSpec {
  key: string;
  label: string;
  unit?: string;
  align?: 'left' | 'right' | 'center';
  better?: 'higher' | 'lower';
}

export interface BenchmarkRowSpec {
  id?: string;
  label: string;
  sublabel?: string;
  badge?: string;
  values: Record<string, string | number>;
  tones?: Record<string, 'primary' | 'cyan' | 'success' | 'alert' | 'muted'>;
  highlight?: boolean;
  winner?: boolean;
}

export interface CaptionWordItem {
  word: string;
  startSec: number;
  endSec: number;
}

export type FrameworkShotKind =
  | 'graded_footage'
  | 'alpha_overlay_stage'
  | 'smooth_still_stage'
  | 'two_clock_card_stage'
  | 'corkboard_canvas_stage'
  | 'kinetic_beat_montage'
  | 'flow_ledger_stage'
  | 'document_proof_stage'
  | 'mystery_tease_stage'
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
  | 'hero_video_slot'
  | 'progressive_architecture_stage'
  | 'shiki_code_diff_stage'
  | 'systems_simulation_stage'
  | 'three_hardware_topology_stage'
  | 'benchmark_matrix_stage'
  | 'visual_explainer_stage'
  | 'paper_cutout_puppet_stage'
  | 'torn_paper_collage_stage'
  | 'cutting_mat_evidence_stage'
  | 'editorial_line_chart_stage'
  | 'svg_puppet_stage';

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
  renderer:
    | 'remotion-v7'
    | 'remotion-v8'
    | 'remotion-v9'
    | 'remotion-v10'
    | 'remotion-v11'
    | 'remotion-v12'
    | 'remotion-v13'
    | 'remotion-v14'
    | 'remotion-v15'
    | 'remotion-v16'
    | 'remotion-v17'
    | 'remotion-v18'
    | 'remotion-v19'
    | 'remotion-v20'
    | 'remotion-v21'
    | 'remotion-v29';
  startSec: number;
  endSec: number;
  durationSec: number;
  cognitiveLoad?: 'low' | 'medium' | 'high';
  cameraMove?: UnidirectionalCameraMove;
  gradeMood?: 'warm-cinema' | 'cold-dystopia' | 'neutral-doc';
  transitionIn?: string;
  transitionDurSec?: number;
  overlay?: StampOverlaySpec;
  /** Optional word-level timestamps relative to shot start for living KineticCaptionOverlay */
  captionWords?: CaptionWordItem[];
  showKineticCaptions?: boolean;
  /** Generic payload specific to `shotKind` (100% data-driven, zero episode hardcoding) */
  payload: Record<string, unknown> & { impactFx?: ImpactFxSpec };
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
