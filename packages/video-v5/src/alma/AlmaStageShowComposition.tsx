import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { AlmaTypographyStage } from './AlmaTypographyStage';
import { NightEarthStage } from './NightEarthStage';
import { SatelliteDiveStage } from './SatelliteDiveStage';
import { TwinPortalsStage } from './TwinPortalsStage';
import type { AlmaStageShowProps } from './types';
import { WelcomeFinaleStage } from './WelcomeFinaleStage';

/**
 * Alma Resort Cam Ranh — 32:9 Stage LED Opening Show v2 (3840x1080 @ 30fps, 79.5s)
 * - Act 1 (0.0s - 15.65s): Explosive Audio-Reactive Soundwave Rings & 32:9 Starbursts
 * - Act 2 (15.4s - 33.4s): Fast 3D Night-Lights Earth Spin -> Vietnam & Khánh Hòa Neon Dashed Borders
 * - Act 3 (32.0s - 45.25s): Slow 12s Satellite Zoom with Pixel-Locked Neon Borders (Vietnam -> Khánh Hòa -> Cam Ranh -> Alma Resort)
 * - Act 4 (45.05s - 62.55s): White Neon Alma Logo (top center) + 150% Enlarged Cumulative 1-Line "Happiness | Harmony | Home" -> "Alma Resort Cam Ranh" -> "Your holiday home in Cam Ranh"
 * - Act 5 (62.25s - 79.5s): Pure Fiery Molten-Gold Light-Painting "Welcome" (no logo)
 */
export const AlmaStageShowComposition: React.FC<AlmaStageShowProps> = ({ mediaUrls }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const tSec = frame / fps;

  return (
    <AbsoluteFill style={{ backgroundColor: '#000000', overflow: 'hidden' }}>
      {/* Act 1: 0.00s - 15.65s */}
      {tSec <= 15.8 && <TwinPortalsStage tSec={tSec} width={width} height={height} />}

      {/* Act 2: 15.30s - 33.60s */}
      {tSec >= 15.3 && tSec <= 33.6 && (
        <NightEarthStage
          tSec={tSec}
          width={width}
          height={height}
          earthNightUrl={mediaUrls.earthNight}
        />
      )}

      {/* Act 3: 32.00s - 45.35s */}
      {tSec >= 32.0 && tSec <= 45.35 && (
        <SatelliteDiveStage
          tSec={tSec}
          width={width}
          height={height}
          satUrls={{
            z06: mediaUrls.satZ06,
            z08: mediaUrls.satZ08,
            z10: mediaUrls.satZ10,
            z12: mediaUrls.satZ12,
            z15: mediaUrls.satZ15,
            z17: mediaUrls.satZ17,
            z18: mediaUrls.satZ18,
          }}
        />
      )}

      {/* Act 4: 45.05s - 62.55s */}
      {tSec >= 45.05 && tSec <= 62.55 && (
        <AlmaTypographyStage
          tSec={tSec}
          width={width}
          height={height}
          almaWhiteNeonUrl={mediaUrls.almaEmblemWhiteNeon}
        />
      )}

      {/* Act 5: 62.25s - 79.50s */}
      {tSec >= 62.25 && <WelcomeFinaleStage tSec={tSec} width={width} height={height} />}
    </AbsoluteFill>
  );
};
