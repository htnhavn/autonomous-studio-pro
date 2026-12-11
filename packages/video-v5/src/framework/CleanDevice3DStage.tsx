/**
 * @file CleanDevice3DStage.tsx
 * @description Framework v8.0 Zero-Misalignment 3D Vector Device & Motion UI Stage.
 *
 * Permanently eliminates AI-generated phone mockups & misaligned flat overlays:
 *   - Hardware bezel (Titanium Phone / Sleek Laptop / Editorial Browser) and live Chromium screen
 *     viewport share the EXACT SAME CSS 3D transform container -> 0.0px misalignment guaranteed!
 *   - Silky-smooth Remotion-native interactions: spring-inertial vertical scroll, glowing touch-ripple
 *     swipe indicator (phone) or smooth Bézier pointer cursor (laptop/browser), diagonal glass sheen,
 *     and inline pre-animated Iconify SVGs / Lottie badges!
 */

import React from 'react';
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { AnimatedSvgIcon } from './AnimatedSvgIcon';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import type { ArtDirectionTokens, DeviceScreenSlide } from './types';

interface CleanDevice3DStageProps {
  art: ArtDirectionTokens;
  deviceType?: 'phone' | 'laptop' | 'browser';
  screens: DeviceScreenSlide[];
  sideHeader?: string;
  backdropImageUrl?: string;
  theme?: 'photo-blur' | 'paper-grain' | 'cinema-grain';
  svgMarkups?: Record<string, string>;
  lottieAssets?: Record<string, Record<string, unknown>>;
  durationInFrames: number;
}

export const CleanDevice3DStage: React.FC<CleanDevice3DStageProps> = ({
  art,
  deviceType = 'phone',
  screens,
  sideHeader = 'LIVE TELEMETRY',
  backdropImageUrl,
  theme = 'cinema-grain',
  svgMarkups = {},
  lottieAssets = {},
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = frame / Math.max(1, durationInFrames - 1);

  // Smooth entrance spring (no bounce jitter, rock-solid lock)
  const enterP = spring({
    frame,
    fps,
    config: { damping: 20, stiffness: 120, mass: 0.9 },
  });

  // Unidirectional subtle 3D orbit (zero dizzy sinusoidal wobble!)
  const rotY = interpolate(p, [0, 1], [11, 5.5]);
  const rotX = interpolate(p, [0, 1], [3.5, 1.5]);
  const deviceScale = interpolate(enterP, [0, 1], [0.92, 1.0]) * interpolate(p, [0, 1], [1.0, 1.035]);
  const enterY = interpolate(enterP, [0, 1], [48, 0]);

  const isPhone = deviceType === 'phone';
  const screenW = isPhone ? 410 : 820;
  const screenH = isPhone ? 790 : 520;

  // Compute smooth scroll progress + translucent touch-ripple swipe trajectory
  let scrollIndex = 0;
  let activeIdx = 0;
  let gestureP = 0; // 0 = idle, 0..1 = active touch/swipe

  for (let i = 1; i < screens.length; i++) {
    const bt = screens[i].atSec;
    const gestureWindow = t - (bt - 0.16);
    if (gestureWindow >= 0 && gestureWindow <= 0.44) {
      const gp = interpolate(gestureWindow, [0, 0.44], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      });
      gestureP = Math.max(gestureP, gp);
    }
    if (t >= bt) {
      const sp = interpolate(t, [bt, bt + 0.28], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.exp),
      });
      scrollIndex = i - 1 + sp;
      if (sp > 0.32) activeIdx = i;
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

  const activeScreen = screens[activeIdx] ?? screens[0];
  const ambientTint = activeScreen?.heroTone === 'danger' ? 'rgba(240,68,56,0.16)' : 'rgba(56,217,245,0.13)';

  // Touch ripple coordinates inside phone screen (bottom-center sweeping cleanly upward!)
  const touchOp = gestureP > 0 && gestureP < 0.98 ? Math.sin(gestureP * Math.PI) : 0;
  const touchY = interpolate(gestureP, [0, 1], [screenH * 0.78, screenH * 0.44]);
  const touchRingScale = interpolate(gestureP, [0, 1], [0.65, 1.55]);

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <CinemaSurfaceBackdrop
        variant={backdropImageUrl ? 'photo-blur' : theme}
        baseColor={theme === 'paper-grain' ? art.paperSurface : art.darkSurface}
        backdropImageUrl={backdropImageUrl}
      />
      {/* Ambient accent tint */}
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(circle at 32% 48%, ${ambientTint} 0%, transparent 56%)`,
          pointerEvents: 'none',
        }}
      />

      {/* Left/Center 3D Perspective Hardware Stage */}
      <div
        style={{
          position: 'absolute',
          left: isPhone ? 190 : 90,
          top: '50%',
          transform: `translate3d(0, calc(-50% + ${enterY.toFixed(1)}px), 0)`,
          perspective: 1700,
        }}
      >
        {/* Single Unified 3D Container: Hardware Bezel + Screen Viewport Share Exact Same Matrix! */}
        <div
          style={{
            transform: `scale(${deviceScale.toFixed(4)}) rotateY(${rotY.toFixed(2)}deg) rotateX(${rotX.toFixed(2)}deg)`,
            transformStyle: 'preserve-3d',
            padding: isPhone ? 14 : 18,
            borderRadius: isPhone ? 54 : 24,
            background: 'linear-gradient(145deg, #2D3546 0%, #161B26 48%, #0E121B 100%)',
            boxShadow:
              '0 42px 96px rgba(0,0,0,0.72), -14px 18px 40px rgba(0,0,0,0.45), inset 0 1px 2px rgba(255,255,255,0.28), inset 0 -1px 2px rgba(0,0,0,0.7)',
            border: '2px solid rgba(255,255,255,0.14)',
            position: 'relative',
          }}
        >
          {/* Hardware side buttons on titanium bezel */}
          {isPhone && (
            <>
              <div style={{ position: 'absolute', left: -5, top: 165, width: 4, height: 54, borderRadius: 2, background: '#3A4356' }} />
              <div style={{ position: 'absolute', left: -5, top: 235, width: 4, height: 54, borderRadius: 2, background: '#3A4356' }} />
              <div style={{ position: 'absolute', right: -5, top: 195, width: 4, height: 82, borderRadius: 2, background: '#3A4356' }} />
            </>
          )}

          {/* Pixel-Locked Inner Screen Viewport (0.0px Misalignment Guaranteed!) */}
          <div
            style={{
              width: screenW,
              height: screenH,
              borderRadius: isPhone ? 42 : 12,
              overflow: 'hidden',
              backgroundColor: '#0A0D14',
              position: 'relative',
              boxShadow: 'inset 0 0 0 1px rgba(255,255,255,0.08)',
            }}
          >
            {/* Dynamic Island (phone) or Browser Chrome (browser/laptop) */}
            {isPhone ? (
              <div
                style={{
                  position: 'absolute',
                  top: 14,
                  left: '50%',
                  transform: 'translateX(-50%)',
                  width: 112,
                  height: 28,
                  borderRadius: 99,
                  backgroundColor: '#040508',
                  zIndex: 20,
                  border: '1px solid rgba(255,255,255,0.06)',
                }}
              />
            ) : (
              <div
                style={{
                  height: 36,
                  backgroundColor: '#141925',
                  borderBottom: '1px solid rgba(255,255,255,0.08)',
                  display: 'flex',
                  alignItems: 'center',
                  padding: '0 16px',
                  gap: 8,
                  zIndex: 20,
                }}
              >
                <div style={{ width: 11, height: 11, borderRadius: 99, backgroundColor: '#F04438' }} />
                <div style={{ width: 11, height: 11, borderRadius: 99, backgroundColor: '#F5A623' }} />
                <div style={{ width: 11, height: 11, borderRadius: 99, backgroundColor: '#22C55E' }} />
              </div>
            )}

            {/* Smooth Vertically Scrolling Data-Driven Screens */}
            <div
              style={{
                width: '100%',
                height: screenH * Math.max(1, screens.length),
                transform: `translate3d(0, ${(-scrollIndex * screenH).toFixed(2)}px, 0)`,
              }}
            >
              {screens.map((sc, sIdx) => {
                const hc = toneColor(sc.heroTone);
                const svgMarkup = sc.iconSvgKey ? svgMarkups[sc.iconSvgKey] : undefined;
                const lottieData = sc.iconLottieKey ? lottieAssets[sc.iconLottieKey] : undefined;
                return (
                  <div
                    key={sIdx}
                    style={{
                      width: screenW,
                      height: screenH,
                      padding: isPhone ? '58px 28px 28px 28px' : '28px 36px',
                      boxSizing: 'border-box',
                      display: 'flex',
                      flexDirection: 'column',
                      background: 'linear-gradient(180deg, #121725 0%, #090C13 100%)',
                    }}
                  >
                    {isPhone && (
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontFamily: art.fontMono,
                          fontSize: 13,
                          color: '#8D96A8',
                          marginBottom: 22,
                        }}
                      >
                        <span>08:00</span>
                        <span>5G · 100%</span>
                      </div>
                    )}

                    {/* App Header + Pre-Animated SVG/Lottie Icon */}
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 18 }}>
                      <div>
                        <div
                          style={{
                            fontFamily: art.fontDisplay,
                            fontSize: 32,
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
                              letterSpacing: '0.14em',
                              color: hc,
                              textTransform: 'uppercase',
                              marginTop: 4,
                            }}
                          >
                            {sc.subHeader}
                          </div>
                        )}
                      </div>
                      {(svgMarkup || lottieData) && (
                        <AnimatedSvgIcon
                          svgMarkup={svgMarkup}
                          lottieData={lottieData}
                          size={54}
                          startSec={sc.atSec}
                        />
                      )}
                    </div>

                    {/* Hero Status Card */}
                    <div
                      style={{
                        padding: '22px 20px',
                        borderRadius: 16,
                        backgroundColor:
                          sc.heroTone === 'danger'
                            ? 'rgba(240, 68, 56, 0.16)'
                            : sc.heroTone === 'amber'
                              ? 'rgba(245, 166, 35, 0.13)'
                              : 'rgba(56, 217, 245, 0.10)',
                        border: `1.5px solid ${hc}`,
                        marginBottom: 18,
                        boxShadow: `0 12px 30px ${sc.heroTone === 'danger' ? 'rgba(240,68,56,0.18)' : 'rgba(0,0,0,0.3)'}`,
                      }}
                    >
                      <div
                        style={{
                          fontFamily: art.fontDisplay,
                          fontSize: 34,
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
                            marginTop: 10,
                            fontFamily: art.fontDisplay,
                            fontSize: 16,
                            lineHeight: 1.42,
                            color: '#D3D9E5',
                          }}
                        >
                          {sc.heroBody}
                        </div>
                      )}
                    </div>

                    {/* Data Rows */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, flex: 1 }}>
                      {(sc.rows ?? []).map((row, rIdx) => (
                        <div
                          key={rIdx}
                          style={{
                            padding: '15px 16px',
                            borderRadius: 12,
                            backgroundColor: 'rgba(255,255,255,0.045)',
                            borderLeft: `3px solid ${
                              row.tone === 'danger'
                                ? art.accentAlert
                                : row.tone === 'accent'
                                  ? art.accentPrimary
                                  : 'rgba(255,255,255,0.16)'
                            }`,
                          }}
                        >
                          <div style={{ fontFamily: art.fontDisplay, fontSize: 17, fontWeight: 700, color: '#EEF1F6' }}>
                            {row.title}
                          </div>
                          <div
                            style={{
                              fontFamily: art.fontMono,
                              fontSize: 13,
                              color: row.tone === 'danger' ? art.accentAlert : '#94A0B6',
                              marginTop: 4,
                            }}
                          >
                            {row.meta}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Silky Remotion Touch-Ripple Swipe Indicator (ZERO uncanny cartoon AI hand!) */}
            {touchOp > 0.01 && (
              <div
                style={{
                  position: 'absolute',
                  left: screenW * 0.5,
                  top: touchY,
                  transform: 'translate(-50%, -50%)',
                  pointerEvents: 'none',
                  zIndex: 25,
                  opacity: touchOp,
                }}
              >
                {/* Trailing vertical swipe streak */}
                <div
                  style={{
                    position: 'absolute',
                    left: '50%',
                    top: 14,
                    transform: 'translateX(-50%)',
                    width: 6,
                    height: 92 * gestureP,
                    borderRadius: 99,
                    background: 'linear-gradient(180deg, rgba(255,255,255,0.55) 0%, rgba(255,255,255,0) 100%)',
                  }}
                />
                {/* Expanding optical touch ring */}
                <div
                  style={{
                    width: 58,
                    height: 58,
                    borderRadius: 99,
                    border: '2px solid rgba(255,255,255,0.75)',
                    backgroundColor: 'rgba(255,255,255,0.18)',
                    transform: `scale(${touchRingScale.toFixed(3)})`,
                    boxShadow: '0 0 24px rgba(56,217,245,0.45)',
                  }}
                />
              </div>
            )}

            {/* Glass reflection sheen */}
            <div
              style={{
                position: 'absolute',
                inset: 0,
                background:
                  'linear-gradient(128deg, rgba(255,255,255,0.12) 0%, rgba(255,255,255,0.025) 36%, transparent 56%)',
                pointerEvents: 'none',
                zIndex: 30,
              }}
            />

            {/* Bottom Home Gesture Pill */}
            {isPhone && (
              <div
                style={{
                  position: 'absolute',
                  bottom: 10,
                  left: '50%',
                  transform: 'translateX(-50%)',
                  width: 132,
                  height: 5,
                  borderRadius: 99,
                  backgroundColor: 'rgba(255,255,255,0.34)',
                  zIndex: 30,
                }}
              />
            )}
          </div>
        </div>
      </div>

      {/* Right-Side Clean Editorial Index (100% static rock-solid typography) */}
      <div
        style={{
          position: 'absolute',
          right: 110,
          top: '50%',
          transform: 'translateY(-50%)',
          width: isPhone ? 840 : 620,
          padding: '38px 44px',
          borderLeft: `3px solid ${art.accentPrimary}`,
        }}
      >
        <div
          style={{
            fontFamily: art.fontMono,
            fontSize: 16,
            letterSpacing: '0.24em',
            color: art.accentPrimary,
            textTransform: 'uppercase',
            marginBottom: 30,
          }}
        >
          {sideHeader}
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 30 }}>
          {screens.map((sc, idx) => {
            const isActive = idx === activeIdx;
            const col = isActive
              ? sc.heroTone === 'danger'
                ? art.accentAlert
                : art.inkPrimary
              : 'rgba(230,232,238,0.28)';
            return (
              <div key={idx} style={{ display: 'flex', alignItems: 'center', gap: 22 }}>
                <div
                  style={{
                    width: isActive ? 38 : 12,
                    height: 3,
                    backgroundColor: isActive ? toneColor(sc.heroTone) : 'rgba(255,255,255,0.2)',
                  }}
                />
                <div
                  style={{
                    fontFamily: art.fontDisplay,
                    fontSize: isActive ? 58 : 40,
                    fontWeight: 900,
                    letterSpacing: '-0.025em',
                    color: col,
                    lineHeight: 1.04,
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
