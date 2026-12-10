/**
 * @file DeviceHandStage.tsx
 * @description Generic Animated Hand + Real-Styled Device Stage (ZERO episode hardcoding, ZERO PIL ovals!).
 *
 * Accepts ANY:
 *   - Generated/real `deviceBackdropUrl` (hand holding sleek titanium smartphone/tablet/laptop)
 *   - Alpha-keyed `thumbHandUrl` (stylized animated foreground hand & thumb that PHYSICALLY swipes up!)
 *   - Generic `screens[]` array (`DeviceScreenSlide[]`) composited cleanly inside `screenRect`
 *     with true Chromium subpixel typography, subtle glass reflection sheen, and 220ms vertical
 *     motion-blurred swipe animations synchronized directly to the animated foreground thumb!
 */

import React from 'react';
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import type { ArtDirectionTokens, DeviceScreenSlide } from './types';

interface ScreenRect {
  xPct: number;
  yPct: number;
  wPct: number;
  hPct: number;
  rotateDeg?: number;
  borderRadiusPx?: number;
}

interface DeviceHandStageProps {
  art: ArtDirectionTokens;
  deviceBackdropUrl: string;
  thumbHandUrl?: string;
  screenRect: ScreenRect;
  screens: DeviceScreenSlide[];
  sideHeader?: string;
  durationInFrames: number;
}

export const DeviceHandStage: React.FC<DeviceHandStageProps> = ({
  art,
  deviceBackdropUrl,
  thumbHandUrl,
  screenRect,
  screens,
  sideHeader = 'LIVE FEED',
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  // Subtle unidirectional slow push-in (1.00 -> 1.045, zero dizzy sway!)
  const camScale = interpolate(p, [0, 1], [1.0, 1.045]);

  // Compute screen viewport pixel dimensions
  const sw = Math.round((screenRect.wPct / 100) * width);
  const sh = Math.round((screenRect.hPct / 100) * height);
  const sx = Math.round((screenRect.xPct / 100) * width);
  const sy = Math.round((screenRect.yPct / 100) * height);

  // Compute smooth vertical scroll progress & animated thumb swipe trajectory across screens[]
  let scrollIndex = 0;
  let activeIdx = 0;
  let thumbSwipeProgress = 0; // 0 = resting bottom, 1 = peak upward swipe

  for (let i = 1; i < screens.length; i++) {
    const bt = screens[i].atSec;
    if (t >= bt - 0.14) {
      // Thumb starts lifting slightly BEFORE screen scrolls, then returns smoothly
      const swipeWindow = t - (bt - 0.14);
      if (swipeWindow >= 0 && swipeWindow <= 0.42) {
        const up = interpolate(swipeWindow, [0, 0.20, 0.42], [0, 1, 0], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.inOut(Easing.cubic),
        });
        thumbSwipeProgress = Math.max(thumbSwipeProgress, up);
      }
    }
    if (t >= bt) {
      const sp = interpolate(t, [bt, bt + 0.24], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.exp),
      });
      scrollIndex = i - 1 + sp;
      if (sp > 0.35) activeIdx = i;
    }
  }

  const toneColor = (tone?: string) =>
    tone === 'danger'
      ? art.accentAlert
      : tone === 'amber'
        ? art.accentPrimary
        : tone === 'cyan'
          ? '#38D9F5'
          : art.inkMuted;

  return (
    <AbsoluteFill style={{ backgroundColor: art.darkSurface, overflow: 'hidden' }}>
      {/* Unidirectional smooth camera container */}
      <AbsoluteFill
        style={{
          transform: `scale(${camScale.toFixed(4)})`,
          transformOrigin: '45% 50%',
        }}
      >
        {/* Layer 1: Real Generated Editorial POV Hand Holding Sleek Titanium Smartphone */}
        <Img
          src={deviceBackdropUrl}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
          }}
        />

        {/* Layer 2: Crisp Subpixel Remotion UI Composited Directly Inside the Device Screen Quad */}
        <div
          style={{
            position: 'absolute',
            left: sx,
            top: sy,
            width: sw,
            height: sh,
            borderRadius: screenRect.borderRadiusPx ?? 28,
            overflow: 'hidden',
            transform: `rotate(${screenRect.rotateDeg ?? 0}deg)`,
            backgroundColor: '#0C0F16',
            boxShadow: 'inset 0 0 0 1px rgba(255,255,255,0.08)',
          }}
        >
          {/* Vertically stacked generic data-driven screens scrolling smoothly */}
          <div
            style={{
              width: '100%',
              height: sh * Math.max(1, screens.length),
              transform: `translate3d(0, ${(-scrollIndex * sh).toFixed(2)}px, 0)`,
            }}
          >
            {screens.map((sc, sIdx) => {
              const hc = toneColor(sc.heroTone);
              return (
                <div
                  key={sIdx}
                  style={{
                    width: sw,
                    height: sh,
                    padding: '34px 26px 26px 26px',
                    boxSizing: 'border-box',
                    display: 'flex',
                    flexDirection: 'column',
                    background: 'linear-gradient(180deg, #111622 0%, #0A0D14 100%)',
                  }}
                >
                  {/* Realistic iOS/2036 minimal status header */}
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      fontFamily: art.fontMono,
                      fontSize: 13,
                      color: '#8D96A8',
                      marginBottom: 18,
                    }}
                  >
                    <span>08:00</span>
                    <span>5G · 100%</span>
                  </div>

                  <div
                    style={{
                      fontFamily: art.fontDisplay,
                      fontSize: 28,
                      fontWeight: 800,
                      letterSpacing: '-0.02em',
                      color: art.inkPrimary,
                    }}
                  >
                    {sc.appHeader}
                  </div>
                  {sc.subHeader && (
                    <div
                      style={{
                        fontFamily: art.fontMono,
                        fontSize: 12,
                        letterSpacing: '0.12em',
                        color: hc,
                        textTransform: 'uppercase',
                        marginTop: 4,
                        marginBottom: 16,
                      }}
                    >
                      {sc.subHeader}
                    </div>
                  )}

                  {/* Hero Status Card */}
                  <div
                    style={{
                      padding: '18px 18px',
                      borderRadius: 12,
                      backgroundColor: sc.heroTone === 'danger' ? 'rgba(240, 68, 56, 0.16)' : 'rgba(56, 217, 245, 0.10)',
                      border: `1.5px solid ${hc}`,
                      marginBottom: 16,
                    }}
                  >
                    <div
                      style={{
                        fontFamily: art.fontDisplay,
                        fontSize: 30,
                        fontWeight: 900,
                        color: hc,
                        lineHeight: 1.05,
                      }}
                    >
                      {sc.heroTitle}
                    </div>
                    {sc.heroBody && (
                      <div
                        style={{
                          marginTop: 8,
                          fontFamily: art.fontDisplay,
                          fontSize: 15,
                          lineHeight: 1.38,
                          color: '#CBD2DF',
                        }}
                      >
                        {sc.heroBody}
                      </div>
                    )}
                  </div>

                  {/* Generic Data Rows */}
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10, flex: 1 }}>
                    {(sc.rows ?? []).map((row, rIdx) => (
                      <div
                        key={rIdx}
                        style={{
                          padding: '12px 14px',
                          borderRadius: 10,
                          backgroundColor: 'rgba(255,255,255,0.04)',
                          borderLeft: `3px solid ${
                            row.tone === 'danger' ? art.accentAlert : row.tone === 'accent' ? art.accentPrimary : 'rgba(255,255,255,0.12)'
                          }`,
                        }}
                      >
                        <div style={{ fontFamily: art.fontDisplay, fontSize: 16, fontWeight: 700, color: '#E6E9F0' }}>
                          {row.title}
                        </div>
                        <div style={{ fontFamily: art.fontMono, fontSize: 12, color: row.tone === 'danger' ? art.accentAlert : '#8892A4', marginTop: 3 }}>
                          {row.meta}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Subtle diagonal glass screen reflection sheen */}
          <div
            style={{
              position: 'absolute',
              inset: 0,
              background:
                'linear-gradient(125deg, rgba(255,255,255,0.11) 0%, rgba(255,255,255,0.02) 38%, transparent 55%)',
              pointerEvents: 'none',
            }}
          />
        </div>

        {/* Layer 3: REAL ANIMATED FOREGROUND THUMB & HAND SWIPING UP OVER THE GLASS! */}
        {thumbHandUrl && (
          <Img
            src={thumbHandUrl}
            style={{
              position: 'absolute',
              left: sx + sw * 0.36,
              top: sy + sh * 0.58,
              width: sw * 0.96,
              transform: `translate3d(${(-thumbSwipeProgress * 32).toFixed(1)}px, ${(-thumbSwipeProgress * 135).toFixed(1)}px, 0) rotate(${(-thumbSwipeProgress * 10).toFixed(2)}deg)`,
              filter: 'drop-shadow(0 18px 28px rgba(0,0,0,0.58))',
              pointerEvents: 'none',
            }}
          />
        )}
      </AbsoluteFill>

      {/* Opaque cinema split-curtain from x=50.5% onward so right-side backdrop is 100% clean behind index */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'linear-gradient(90deg, rgba(8,10,15,0) 0%, rgba(8,10,15,0) 45%, rgba(8,10,15,0.96) 50.5%, rgba(8,10,15,1) 54%, rgba(8,10,15,1) 100%)',
          pointerEvents: 'none',
        }}
      />

      {/* Right-Side Clean Split-Focus Editorial Index (zero rounded SaaS pills, rock-solid stillness!) */}
      <div
        style={{
          position: 'absolute',
          right: 84,
          top: '50%',
          transform: 'translateY(-50%)',
          width: 680,
          padding: '32px 36px',
          borderLeft: `2px solid ${art.accentPrimary}`,
        }}
      >
        <div
          style={{
            fontFamily: art.fontMono,
            fontSize: 15,
            letterSpacing: '0.22em',
            color: art.accentPrimary,
            textTransform: 'uppercase',
            marginBottom: 26,
          }}
        >
          {sideHeader}
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 26 }}>
          {screens.map((sc, idx) => {
            const isActive = idx === activeIdx;
            const col = isActive ? (sc.heroTone === 'danger' ? art.accentAlert : art.inkPrimary) : 'rgba(230,232,238,0.32)';
            return (
              <div key={idx} style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
                <div
                  style={{
                    width: isActive ? 28 : 10,
                    height: 3,
                    backgroundColor: isActive ? toneColor(sc.heroTone) : 'rgba(255,255,255,0.2)',
                  }}
                />
                <div
                  style={{
                    fontFamily: art.fontDisplay,
                    fontSize: isActive ? 48 : 36,
                    fontWeight: 800,
                    letterSpacing: '-0.02em',
                    color: col,
                    lineHeight: 1.05,
                  }}
                >
                  {sc.sideLabel}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};
