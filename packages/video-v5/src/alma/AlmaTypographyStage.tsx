import React from 'react';
import { Img } from 'remotion';
import { clamp01, easeOutCubic, smoothstep } from './types';

interface AlmaTypographyStageProps {
  tSec: number;
  width: number;
  height: number;
  almaWhiteNeonUrl: string;
}

/**
 * Act 4 (45.05s - 62.55s): Atmospheric Midnight-Blue Stage & Backlit Typography Choreography
 *
 * Exact revised choreography per user direction:
 *   1. Line 2 (bottom row, 150% enlarged ~124px) — 3 words appear sequentially ON ONE SINGLE LINE
 *      and STAY ON SCREEN until all 3 vanish TOGETHER:
 *        48.85s: "Happiness" appears & stays
 *        50.40s: "Harmony"   appears beside it & stays
 *        51.95s: "Home"      appears beside it & stays  -> all 3 visible together!
 *   2. BEFORE "Alma Resort Cam Ranh":
 *        53.45s: Pure WHITE NEON Alma Logo blooms at TOP CENTER (stays locked through 62.30s!)
 *   3. Line 1 (middle hero row, 150% enlarged ~140px):
 *        55.00s: "Alma Resort Cam Ranh" blooms directly beneath logo (stays locked through 62.30s!)
 *   4. Simultaneous vanish of all 3 Line-2 words:
 *        57.30s - 57.90s: "Happiness  |  Harmony  |  Home" vanish ALL AT ONCE!
 *        (White Neon Alma Logo + "Alma Resort Cam Ranh" stay 100% solid!)
 *   5. Final Line 2 (150% enlarged ~118px, harmonized scale):
 *        58.15s - 62.30s: "Your holiday home in Cam Ranh" blooms beneath "Alma Resort Cam Ranh"!
 */
export const AlmaTypographyStage: React.FC<AlmaTypographyStageProps> = ({
  tSec,
  width,
  height,
  almaWhiteNeonUrl,
}) => {
  if (tSec < 45.05 || tSec > 62.55) return null;

  const hazeIn = smoothstep(45.50, 48.20, tSec);
  const hazeOut = 1 - smoothstep(62.20, 62.55, tSec);
  const stageOpacity = hazeIn * hazeOut;

  // Shared fade-out for ALL 3 cumulative words at once (57.30s - 57.90s)
  const trioOut = 1 - smoothstep(57.30, 57.90, tSec);
  const w1In = smoothstep(48.85, 49.40, tSec);
  const w2In = smoothstep(50.40, 50.95, tSec);
  const w3In = smoothstep(51.95, 52.50, tSec);

  const w1Alpha = w1In * trioOut;
  const w2Alpha = w2In * trioOut;
  const w3Alpha = w3In * trioOut;

  // White Neon Alma Logo appears at TOP CENTER *BEFORE* "Alma Resort Cam Ranh"!
  const logoIn = smoothstep(53.45, 54.20, tSec);
  const finalOut = 1 - smoothstep(61.95, 62.35, tSec);
  const logoAlpha = logoIn * finalOut;
  const logoScale = 0.88 + easeOutCubic(logoIn) * 0.12;

  // Line 1: "Alma Resort Cam Ranh" appears AFTER logo, stays locked!
  const l1In = smoothstep(55.00, 55.65, tSec);
  const l1Alpha = l1In * finalOut;
  const l1Hold = clamp01((tSec - 55.0) / 7.3);
  const l1Scale = 0.95 + easeOutCubic(l1In) * 0.05 + l1Hold * 0.02;

  // Line 2 final tagline after trio disappears
  const tagIn = smoothstep(58.15, 58.85, tSec);
  const tagAlpha = tagIn * finalOut;
  const tagScale = 0.95 + easeOutCubic(tagIn) * 0.05;

  // Reactive backlit spotlight blooms behind each entrance cue
  const burstGlow =
    Math.max(
      smoothstep(48.8, 49.25, tSec) * (1 - smoothstep(49.5, 50.2, tSec)),
      smoothstep(50.35, 50.8, tSec) * (1 - smoothstep(51.0, 51.7, tSec)),
      smoothstep(51.9, 52.35, tSec) * (1 - smoothstep(52.6, 53.3, tSec)),
      smoothstep(53.4, 53.9, tSec) * (1 - smoothstep(54.2, 54.9, tSec)),
      smoothstep(54.95, 55.4, tSec) * (1 - smoothstep(55.8, 56.9, tSec)),
      smoothstep(58.1, 58.6, tSec) * (1 - smoothstep(59.0, 60.4, tSec)),
    ) * 0.58;

  const activePresence = clamp01(Math.max(w1Alpha, logoAlpha, l1Alpha, tagAlpha));

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        width,
        height,
        backgroundColor: '#000000',
        overflow: 'hidden',
        pointerEvents: 'none',
      }}
    >
      {/* Deep Velvet Midnight-Indigo Stage Backdrop */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          opacity: stageOpacity,
          background:
            'radial-gradient(ellipse 72% 76% at 50% 52%, rgba(16, 28, 82, 0.76) 0%, rgba(7, 14, 46, 0.90) 54%, rgba(2, 5, 18, 0.98) 100%)',
        }}
      />

      {/* Subtle Side-Wall Royal Blue Atmospheric Wash */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          opacity: stageOpacity * 0.58,
          background:
            'radial-gradient(ellipse 18% 55% at 8% 55%, rgba(28, 50, 142, 0.52) 0%, transparent 100%), ' +
            'radial-gradient(ellipse 18% 55% at 92% 55%, rgba(28, 50, 142, 0.52) 0%, transparent 100%)',
        }}
      />

      {/* Backlit Stage Spotlight Halo */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          opacity: clamp01((0.20 * activePresence + burstGlow) * stageOpacity),
          background:
            'radial-gradient(ellipse 36% 42% at 50% 50%, rgba(215, 234, 255, 0.54) 0%, rgba(110, 155, 255, 0.22) 50%, transparent 100%)',
        }}
      />

      {/* TOP CENTER: Pure WHITE NEON Alma Resort Logo (appears BEFORE "Alma Resort Cam Ranh"!) */}
      {logoAlpha > 0.004 && (
        <div
          style={{
            position: 'absolute',
            left: '50%',
            top: '21.5%',
            width: 310,
            height: 295,
            transform: `translate(-50%, -50%) scale(${logoScale.toFixed(4)})`,
            opacity: logoAlpha,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <Img
            src={almaWhiteNeonUrl}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'contain',
              display: 'block',
            }}
          />
        </div>
      )}

      {/* LINE 1 (Middle Hero Slot, 150% enlarged): "Alma Resort Cam Ranh" */}
      {l1Alpha > 0.002 && (
        <div
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            top: '49.5%',
            transform: `translateY(-50%) scale(${l1Scale.toFixed(4)})`,
            textAlign: 'center',
            fontFamily: '"Avenir Next", "Helvetica Neue", Arial, sans-serif',
            fontSize: 138,
            fontWeight: 600,
            letterSpacing: '0.07em',
            color: '#FFFFFF',
            opacity: l1Alpha,
            textShadow:
              '0 0 36px rgba(225, 240, 255, 0.72), 0 0 88px rgba(130, 180, 255, 0.38)',
          }}
        >
          Alma Resort Cam Ranh
        </div>
      )}

      {/* Subtle delicate hair-line divider between Line 1 and Line 2 */}
      {l1Alpha > 0.05 && (
        <div
          style={{
            position: 'absolute',
            left: '50%',
            top: '60.8%',
            width: `${(340 * smoothstep(55.1, 55.8, tSec)).toFixed(1)}px`,
            height: 2,
            transform: 'translateX(-50%)',
            background:
              'linear-gradient(90deg, transparent 0%, rgba(220, 236, 255, 0.62) 50%, transparent 100%)',
            opacity: l1Alpha * 0.72,
          }}
        />
      )}

      {/* LINE 2A: "Happiness  |  Harmony  |  Home" — ONE SINGLE LINE, cumulative reveal, vanish ALL AT ONCE! */}
      {trioOut > 0.002 && w1In > 0.002 && (
        <div
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            top: '73.5%',
            transform: 'translateY(-50%)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 56,
            fontFamily: '"Avenir Next", "Helvetica Neue", Arial, sans-serif',
            fontSize: 122,
            fontWeight: 500,
            letterSpacing: '0.10em',
            color: '#FFFFFF',
          }}
        >
          <span
            style={{
              opacity: w1Alpha,
              transform: `scale(${(0.92 + easeOutCubic(w1In) * 0.08).toFixed(4)})`,
              textShadow:
                '0 0 32px rgba(210, 232, 255, 0.65), 0 0 74px rgba(130, 175, 255, 0.34)',
            }}
          >
            Happiness
          </span>

          <span
            style={{
              opacity: w2Alpha * 0.55,
              fontWeight: 300,
              fontSize: 96,
              color: 'rgba(195, 224, 255, 0.85)',
            }}
          >
            |
          </span>

          <span
            style={{
              opacity: w2Alpha,
              transform: `scale(${(0.92 + easeOutCubic(w2In) * 0.08).toFixed(4)})`,
              textShadow:
                '0 0 32px rgba(210, 232, 255, 0.65), 0 0 74px rgba(130, 175, 255, 0.34)',
            }}
          >
            Harmony
          </span>

          <span
            style={{
              opacity: w3Alpha * 0.55,
              fontWeight: 300,
              fontSize: 96,
              color: 'rgba(195, 224, 255, 0.85)',
            }}
          >
            |
          </span>

          <span
            style={{
              opacity: w3Alpha,
              transform: `scale(${(0.92 + easeOutCubic(w3In) * 0.08).toFixed(4)})`,
              textShadow:
                '0 0 32px rgba(210, 232, 255, 0.65), 0 0 74px rgba(130, 175, 255, 0.34)',
            }}
          >
            Home
          </span>
        </div>
      )}

      {/* LINE 2B: "Your holiday home in Cam Ranh" — 150% enlarged & harmonized with Line 1 & trio! */}
      {tagAlpha > 0.002 && (
        <div
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            top: '73.5%',
            transform: `translateY(-50%) scale(${tagScale.toFixed(4)})`,
            textAlign: 'center',
            fontFamily: '"Avenir Next", "Helvetica Neue", Arial, sans-serif',
            fontSize: 116,
            fontWeight: 400,
            letterSpacing: '0.07em',
            color: '#FFFFFF',
            opacity: tagAlpha,
            textShadow:
              '0 0 32px rgba(210, 232, 255, 0.65), 0 0 74px rgba(130, 175, 255, 0.34)',
          }}
        >
          Your holiday home in Cam Ranh
        </div>
      )}
    </div>
  );
};
