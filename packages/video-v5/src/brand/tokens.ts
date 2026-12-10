/**
 * @file tokens.ts
 * @description 30% Locked Brand Design System (`Obsidian Signal` for Track #1 Tech/AI).
 *
 * Deliberately engineered to avoid generic "Claude + Remotion" Tailwind dark-slate cards:
 *   - True matte cinema charcoal (#07080A), NOT Tailwind #0f172a
 *   - Archival warm bone typography (#EDEAE2) for physical editorial contrast
 *   - Surgical hairline rules (1px, 10% ink) instead of thick rounded borders
 *   - Signal Amber (#F5A623) + Cryo Cyan (#38D9F5) semantic duality
 */

import type { BrandKitId } from '../types/v5-brief';

export interface BrandTokens {
  id: BrandKitId;
  name: string;
  bgVoid: string;
  bgSurface: string;
  bgElevated: string;
  inkPrimary: string;
  inkSecondary: string;
  inkMuted: string;
  hairline: string;
  hairlineStrong: string;
  accentPrimary: string; // Signal Amber
  accentSecondary: string; // Cryo Cyan
  accentDanger: string; // Alert Crimson
  accentSuccess: string; // Emerald
  fontDisplay: string;
  fontBody: string;
  fontMono: string;
  fontSerif: string;
  springConfig: {
    damping: number;
    stiffness: number;
    mass: number;
  };
}

export const BRAND_KITS: Record<BrandKitId, BrandTokens> = {
  'obsidian-signal': {
    id: 'obsidian-signal',
    name: 'Obsidian Signal — Track #1 Tech & AI Architecture',
    bgVoid: '#07080A',
    bgSurface: '#0E1015',
    bgElevated: '#151821',
    inkPrimary: '#EDEAE2',
    inkSecondary: '#B6B3A9',
    inkMuted: '#6F7582',
    hairline: 'rgba(237, 234, 226, 0.11)',
    hairlineStrong: 'rgba(237, 234, 226, 0.24)',
    accentPrimary: '#F5A623',
    accentSecondary: '#38D9F5',
    accentDanger: '#F04438',
    accentSuccess: '#2DD4BF',
    fontDisplay: '"Space Grotesk", "Avenir Next", "Helvetica Neue", -apple-system, sans-serif',
    fontBody: '"Inter", "Helvetica Neue", -apple-system, sans-serif',
    fontMono: '"JetBrains Mono", "SF Mono", Menlo, Monaco, monospace',
    fontSerif: 'Georgia, "Iowan Old Style", "Times New Roman", serif',
    springConfig: {
      damping: 22,
      stiffness: 115,
      mass: 0.9,
    },
  },
  'archival-ledger': {
    id: 'archival-ledger',
    name: 'Archival Ledger — Track #2 Systems Economics',
    bgVoid: '#11100E',
    bgSurface: '#1A1815',
    bgElevated: '#24211D',
    inkPrimary: '#F3EFE6',
    inkSecondary: '#C5BEB0',
    inkMuted: '#7E786D',
    hairline: 'rgba(243, 239, 230, 0.12)',
    hairlineStrong: 'rgba(243, 239, 230, 0.28)',
    accentPrimary: '#E8A838',
    accentSecondary: '#58C4DC',
    accentDanger: '#E05245',
    accentSuccess: '#4ADE80',
    fontDisplay: '"Space Grotesk", "Helvetica Neue", sans-serif',
    fontBody: '"Inter", "Helvetica Neue", sans-serif',
    fontMono: '"JetBrains Mono", "SF Mono", Menlo, monospace',
    fontSerif: 'Georgia, "Times New Roman", serif',
    springConfig: {
      damping: 24,
      stiffness: 105,
      mass: 1.0,
    },
  },
};

export function getBrandKit(id: BrandKitId): BrandTokens {
  return BRAND_KITS[id] ?? BRAND_KITS['obsidian-signal'];
}
