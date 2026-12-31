export interface AlmaStageShowProps {
  fps: number;
  width: number;
  height: number;
  durationSec: number;
  mediaUrls: {
    earthNight: string;
    almaEmblemWhiteNeon: string;
    satZ06: string;
    satZ08: string;
    satZ10: string;
    satZ12: string;
    satZ15: string;
    satZ17: string;
    satZ18: string;
  };
  /** Optional raw file paths hydrated by render_alma_show.mjs into mediaUrls */
  mediaPaths?: Record<string, string>;
}

/** Exact beat transients extracted from ref_audio_raw.wav (0..17s) */
export const ACT1_BEAT_HITS_SEC = [
  1.45, 1.90, 2.35, 2.70, 3.15, 3.55, 4.45, 4.80,
  6.15, 6.70, 8.40, 8.80, 9.80, 11.35, 11.80, 12.25, 12.95, 14.30,
];

/** Exact target coordinates: Alma Resort Cam Ranh (twin V-towers & cascading pools) */
export const ALMA_LAT_DEG = 12.0718;
export const ALMA_LON_DEG = 109.1972;

export function clamp01(v: number): number {
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

export function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = clamp01((x - edge0) / (edge1 - edge0));
  return t * t * (3 - 2 * t);
}

export function easeOutCubic(t: number): number {
  const c = clamp01(t);
  return 1 - Math.pow(1 - c, 3);
}

export function easeInOutCubic(t: number): number {
  const c = clamp01(t);
  return c < 0.5 ? 4 * c * c * c : 1 - Math.pow(-2 * c + 2, 3) / 2;
}

export function easeInOutQuart(t: number): number {
  const c = clamp01(t);
  return c < 0.5 ? 8 * c * c * c * c : 1 - Math.pow(-2 * c + 2, 4) / 2;
}
