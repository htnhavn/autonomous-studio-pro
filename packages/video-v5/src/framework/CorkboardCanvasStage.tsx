/**
 * @file CorkboardCanvasStage.tsx
 * @description Framework v12.0 Physical Detective Corkboard & Living Camera Stage.
 *
 * Inspired directly by Bee Sự Thật & Johnny Harris:
 * - Warm tactile corkboard / detective desk / editorial paper virtual world (3840x2160)
 * - Smooth 2.5D virtual camera (`cameraPath`) gliding smoothly from card #1 -> #2 -> #3 -> zoom out!
 * - Supports LIVE `<OffthreadVideo>` OR crisp `<Img>` inside taped, pushpinned Polaroid frames
 * - Attached index/sticky notes with kinetic word-by-word reveal + yellow `#FACC15` marker highlight wipe
 * - Optional crimson detective string links & blurred focus-callout thesis reveals
 * - ZERO slow `<feTurbulence>` filters (100% GPU CSS + pre-baked paper grain tiles)
 */

import React from 'react';
import {
  AbsoluteFill,
  Easing,
  Img,
  Video,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { MARKER_CLIP_PATH } from './TactileFX';
import { TransitionOverlay } from './TransitionOverlay';
import type { ArtDirectionTokens } from './types';

export interface CorkboardCameraKeyframe {
  atSec: number;
  /** Virtual board focus X in px (center of 1920x1080 board is 960) */
  x: number;
  /** Virtual board focus Y in px (center is 540) */
  y: number;
  /** Camera zoom factor (e.g. 1.0 = full board, 1.85 = close-up on 1 polaroid) */
  zoom: number;
  rotateDeg?: number;
}

export interface CorkboardCardItem {
  id: string;
  /** Center X on 1920x1080 board coordinate system */
  x: number;
  /** Center Y on 1920x1080 board coordinate system */
  y: number;
  widthPx?: number;
  mediaHeightPx?: number;
  rotateDeg?: number;
  /** Optional media key (supports BOTH video mp4/webm AND image jpg/png!) */
  mediaKey: string;
  isVideo?: boolean;
  videoStartFromSec?: number;
  mediaFit?: 'cover' | 'contain';
  appearAtSec?: number;
  /** Sticky note / index card pinned right below the Polaroid */
  noteTag?: string;
  noteText?: string;
  noteRevealAtSec?: number;
  noteRevealDurSec?: number;
  highlightPhrase?: string;
  highlightAtSec?: number;
  highlightColor?: string;
  noteRotateDeg?: number;
}

export interface CorkboardHeaderNote {
  text: string;
  highlightPhrase?: string;
  x: number;
  y: number;
  widthPx?: number;
  revealAtSec?: number;
  highlightAtSec?: number;
}

export interface CorkboardFocusCallout {
  atSec: number;
  endSec?: number;
  line1: string;
  line2?: string;
  subline?: string;
  accentColor?: string;
}

export interface CorkboardCanvasStageProps {
  art: ArtDirectionTokens;
  surface?: 'corkboard' | 'detective-dark' | 'editorial-paper';
  topicBadge?: string;
  cameraPath: CorkboardCameraKeyframe[];
  headerNote?: CorkboardHeaderNote;
  items: CorkboardCardItem[];
  strings?: Array<{ fromId: string; toId: string; appearAtSec?: number }>;
  focusCallout?: CorkboardFocusCallout;
  mediaUrls: Record<string, string>;
  transitionFx?: string;
  durationInFrames: number;
}

const isVideoUrl = (url: string, explicit?: boolean): boolean => {
  if (explicit !== undefined) return explicit;
  return /\.(mp4|mov|webm|m4v)(\?|$)/i.test(url);
};

function interpolateCamera(
  keyframes: CorkboardCameraKeyframe[],
  t: number,
): { x: number; y: number; zoom: number; rotateDeg: number } {
  if (!keyframes || keyframes.length === 0) {
    return { x: 960, y: 540, zoom: 1, rotateDeg: 0 };
  }
  const sorted = [...keyframes].sort((a, b) => a.atSec - b.atSec);
  if (t <= sorted[0].atSec) {
    return {
      x: sorted[0].x,
      y: sorted[0].y,
      zoom: sorted[0].zoom,
      rotateDeg: sorted[0].rotateDeg ?? 0,
    };
  }
  const last = sorted[sorted.length - 1];
  if (t >= last.atSec) {
    return {
      x: last.x,
      y: last.y,
      zoom: last.zoom,
      rotateDeg: last.rotateDeg ?? 0,
    };
  }
  for (let i = 0; i < sorted.length - 1; i++) {
    const a = sorted[i];
    const b = sorted[i + 1];
    if (t >= a.atSec && t <= b.atSec) {
      const span = Math.max(0.01, b.atSec - a.atSec);
      const p = interpolate(t, [a.atSec, b.atSec], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.inOut(Easing.cubic),
      });
      return {
        x: a.x + (b.x - a.x) * p,
        y: a.y + (b.y - a.y) * p,
        zoom: a.zoom + (b.zoom - a.zoom) * p,
        rotateDeg: (a.rotateDeg ?? 0) + ((b.rotateDeg ?? 0) - (a.rotateDeg ?? 0)) * p,
      };
    }
  }
  return { x: 960, y: 540, zoom: 1, rotateDeg: 0 };
}

const renderHighlightedKineticText = (
  fullText: string,
  revealProgress: number,
  highlightPhrase: string | undefined,
  highlightProgress: number,
  highlightColor: string,
) => {
  const words = fullText.split(/\s+/);
  const visibleCount = Math.max(0, Math.ceil(words.length * revealProgress));
  const shown = words.slice(0, visibleCount).join(' ');

  if (!highlightPhrase || highlightProgress <= 0.01) {
    return <span>{shown}</span>;
  }

  const idx = shown.toLowerCase().indexOf(highlightPhrase.toLowerCase());
  if (idx === -1) {
    // Check partial prefix of highlightPhrase already typed
    const hlWords = highlightPhrase.split(/\s+/);
    const firstWordIdx = shown.toLowerCase().indexOf(hlWords[0].toLowerCase());
    if (firstWordIdx === -1) return <span>{shown}</span>;
    const before = shown.slice(0, firstWordIdx);
    const partial = shown.slice(firstWordIdx);
    return (
      <>
        <span>{before}</span>
        <span style={{ position: 'relative', display: 'inline-block', padding: '0 6px' }}>
          <span
            style={{
              position: 'absolute',
              left: 0,
              top: '12%',
              height: '80%',
              width: `${Math.min(100, highlightProgress * 100).toFixed(1)}%`,
              backgroundColor: highlightColor,
              clipPath: MARKER_CLIP_PATH,
              zIndex: 0,
              borderRadius: 3,
            }}
          />
          <span style={{ position: 'relative', zIndex: 1 }}>{partial}</span>
        </span>
      </>
    );
  }

  const before = shown.slice(0, idx);
  const match = shown.slice(idx, idx + highlightPhrase.length);
  const after = shown.slice(idx + highlightPhrase.length);

  return (
    <>
      <span>{before}</span>
      <span style={{ position: 'relative', display: 'inline-block', padding: '0 6px' }}>
        <span
          style={{
            position: 'absolute',
            left: 0,
            top: '10%',
            height: '82%',
            width: `${(highlightProgress * 100).toFixed(1)}%`,
            backgroundColor: highlightColor,
            clipPath: MARKER_CLIP_PATH,
            zIndex: 0,
            borderRadius: 3,
          }}
        />
        <span style={{ position: 'relative', zIndex: 1 }}>{match}</span>
      </span>
      <span>{after}</span>
    </>
  );
};

const RedPushpin: React.FC = () => (
  <div
    style={{
      position: 'absolute',
      top: -9,
      left: '50%',
      transform: 'translateX(-50%)',
      width: 22,
      height: 22,
      borderRadius: '50%',
      background: 'radial-gradient(circle at 32% 30%, #FF6B6B 0%, #DC2626 55%, #7F1D1D 100%)',
      boxShadow: '0 6px 10px rgba(0,0,0,0.48), inset 0 2px 3px rgba(255,255,255,0.45)',
      zIndex: 20,
    }}
  />
);

const MaskingTape: React.FC<{ side: 'left' | 'right' }> = ({ side }) => (
  <div
    style={{
      position: 'absolute',
      top: -18,
      ...(side === 'left' ? { left: -26, transform: 'rotate(-34deg)' } : { right: -26, transform: 'rotate(31deg)' }),
      width: 92,
      height: 28,
      background: 'linear-gradient(92deg, rgba(238,226,188,0.82) 0%, rgba(248,240,210,0.74) 52%, rgba(232,218,176,0.84) 100%)',
      // Physically torn ragged tape ends instead of sharp CSS rectangles
      clipPath: 'polygon(3% 0%, 96% 2%, 100% 18%, 95% 38%, 99% 62%, 94% 84%, 97% 100%, 4% 98%, 0% 78%, 5% 54%, 1% 30%, 6% 12%)',
      boxShadow: '0 4px 8px rgba(0,0,0,0.28)',
      zIndex: 18,
    }}
  />
);

export const CorkboardCanvasStage: React.FC<CorkboardCanvasStageProps> = ({
  art,
  surface = 'corkboard',
  topicBadge,
  cameraPath,
  headerNote,
  items,
  strings = [],
  focusCallout,
  mediaUrls,
  transitionFx,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const cam = interpolateCamera(cameraPath, t);
  const paperTile = staticFile('textures/paper_grain_tile.png');

  const calloutActive =
    focusCallout &&
    t >= focusCallout.atSec &&
    (focusCallout.endSec === undefined || t <= focusCallout.endSec);

  const calloutBlurP = focusCallout
    ? interpolate(t, [focusCallout.atSec, focusCallout.atSec + 0.3], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 0;

  // Surface styling (v15: cohesive warm archival espresso-cork desk with overhead lamp — ZERO repeating 18px tile grid!)
  const surfaceStyle: React.CSSProperties =
    surface === 'corkboard'
      ? {
          backgroundColor: '#2B1D14',
          backgroundImage: `
            radial-gradient(ellipse 58% 54% at 46% 40%, rgba(255, 206, 142, 0.22) 0%, rgba(92, 58, 34, 0.14) 52%, rgba(10, 8, 7, 0.78) 100%),
            url(${paperTile})
          `,
          backgroundSize: '100% 100%, 760px 760px',
          backgroundBlendMode: 'normal, soft-light',
        }
      : surface === 'editorial-paper'
        ? {
            backgroundColor: '#EFECE3',
            backgroundImage: `url(${paperTile})`,
            backgroundSize: '420px 420px',
            backgroundBlendMode: 'multiply',
          }
        : {
            backgroundColor: '#0F131C',
            backgroundImage: `
              linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px),
              linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px),
              url(${paperTile})
            `,
            backgroundSize: '56px 56px, 56px 56px, 420px 420px',
          };

  const itemMap = new Map(items.map((it) => [it.id, it]));

  // Virtual camera transform: translate board point (cam.x, cam.y) to viewport center (960, 540)
  const boardTransform = `translate3d(960px, 540px, 0) scale(${cam.zoom.toFixed(4)}) rotate(${cam.rotateDeg.toFixed(2)}deg) translate3d(${(-cam.x).toFixed(1)}px, ${(-cam.y).toFixed(1)}px, 0)`;

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#120D09' }}>
      {/* Virtual 2.5D Corkboard World */}
      <div
        style={{
          position: 'absolute',
          left: 0,
          top: 0,
          width: 1920,
          height: 1080,
          filter: calloutActive ? `blur(${(calloutBlurP * 14).toFixed(1)}px) brightness(${(1 - calloutBlurP * 0.45).toFixed(2)})` : 'none',
        }}
      >
        <div
          style={{
            position: 'absolute',
            left: -960,
            top: -540,
            width: 3840,
            height: 2160,
            transformOrigin: '960px 540px',
            transform: boardTransform,
            ...surfaceStyle,
          }}
        >
          {/* Coordinate anchor offset so item (x, y) maps directly onto 1920x1080 board space */}
          <div style={{ position: 'absolute', left: 960, top: 540, width: 1920, height: 1080 }}>
            {/* Crimson detective string connections */}
            {strings.length > 0 && (
              <svg
                width={1920}
                height={1080}
                style={{ position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 4 }}
              >
                {strings.map((st, idx) => {
                  const a = itemMap.get(st.fromId);
                  const b = itemMap.get(st.toId);
                  if (!a || !b) return null;
                  const startSec = st.appearAtSec ?? 0;
                  if (t < startSec) return null;
                  const p = interpolate(t, [startSec, startSec + 0.45], [0, 1], {
                    extrapolateLeft: 'clamp',
                    extrapolateRight: 'clamp',
                    easing: Easing.out(Easing.cubic),
                  });
                  const x1 = a.x;
                  const y1 = a.y - (a.mediaHeightPx ?? 260) / 2 - 12;
                  const x2 = b.x;
                  const y2 = b.y - (b.mediaHeightPx ?? 260) / 2 - 12;
                  const mx = x1 + (x2 - x1) * p;
                  const my = y1 + (y2 - y1) * p;
                  return (
                    <g key={idx}>
                      <line
                        x1={x1}
                        y1={y1 + 5}
                        x2={mx}
                        y2={my + 5}
                        stroke="rgba(0,0,0,0.44)"
                        strokeWidth={6}
                        strokeLinecap="round"
                      />
                      <line
                        x1={x1}
                        y1={y1}
                        x2={mx}
                        y2={my}
                        stroke="#EF4444"
                        strokeWidth={4.2}
                        strokeLinecap="round"
                      />
                      {p > 0.85 &&
                        [0, 0.5].map((off, bIdx) => {
                          const ph = ((t * 0.55 + off) % 1 + 1) % 1;
                          const bx = x1 + (x2 - x1) * ph;
                          const by = y1 + (y2 - y1) * ph;
                          return (
                            <g key={`bead-${bIdx}`} opacity={Math.sin(ph * Math.PI) * 0.92}>
                              <circle cx={bx} cy={by} r={9} fill="#FACC15" fillOpacity={0.32} />
                              <circle cx={bx} cy={by} r={3.6} fill="#FFFFFF" stroke="#FACC15" strokeWidth={1.6} />
                            </g>
                          );
                        })}
                    </g>
                  );
                })}
              </svg>
            )}

            {/* Top Pinned Header Note */}
            {headerNote && (
              <div
                style={{
                  position: 'absolute',
                  left: headerNote.x,
                  top: headerNote.y,
                  width: headerNote.widthPx ?? 640,
                  transform: 'translate(-50%, -50%) rotate(-0.6deg)',
                  backgroundColor: '#FBF8EF',
                  padding: '26px 38px',
                  borderRadius: 4,
                  boxShadow: '0 14px 32px rgba(0,0,0,0.38)',
                  zIndex: 6,
                  textAlign: 'center',
                }}
              >
                <RedPushpin />
                <div
                  style={{
                    fontFamily: art.fontDisplay,
                    fontSize: 40,
                    fontWeight: 800,
                    color: '#18181B',
                    letterSpacing: '-0.01em',
                    lineHeight: 1.2,
                  }}
                >
                  {renderHighlightedKineticText(
                    headerNote.text,
                    interpolate(t, [headerNote.revealAtSec ?? 0.0, (headerNote.revealAtSec ?? 0.0) + 0.7], [0, 1], {
                      extrapolateLeft: 'clamp',
                      extrapolateRight: 'clamp',
                    }),
                    headerNote.highlightPhrase ?? (headerNote as unknown as { highlightWord?: string }).highlightWord,
                    interpolate(
                      t,
                      [headerNote.highlightAtSec ?? 0.75, (headerNote.highlightAtSec ?? 0.75) + 0.42],
                      [0, 1],
                      { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' },
                    ),
                    '#FACC15',
                  )}
                </div>
              </div>
            )}

            {/* Polaroid Evidence Cards + Attached Kinetic Sticky Notes */}
            {items.map((item) => {
              const appearAt = item.appearAtSec ?? 0;
              if (t < appearAt - 0.02) return null;
              const popP = interpolate(t, [appearAt, appearAt + 0.28], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.out(Easing.back(1.2)),
              });

              const w = item.widthPx ?? 480;
              const mh = item.mediaHeightPx ?? 285;
              const url = mediaUrls[item.mediaKey] ?? '';
              const videoFlag = isVideoUrl(url, item.isVideo);
              const fit = item.mediaFit ?? 'cover';

              const noteStart = item.noteRevealAtSec ?? (item as unknown as { noteStartSec?: number }).noteStartSec ?? appearAt + 0.25;
              const noteDur = item.noteRevealDurSec ?? 1.4;
              const noteP = interpolate(t, [noteStart, noteStart + noteDur], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });
              const hlPhrase = item.highlightPhrase ?? (item as unknown as { highlightWord?: string }).highlightWord;
              const hlStart = item.highlightAtSec ?? noteStart + noteDur * 0.55;
              const hlP = interpolate(t, [hlStart, hlStart + 0.42], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.out(Easing.cubic),
              });

              return (
                <div
                  key={item.id}
                  style={{
                    position: 'absolute',
                    left: item.x,
                    top: item.y,
                    width: w,
                    transform: `translate(-50%, -50%) scale(${(0.86 + 0.14 * popP).toFixed(4)}) rotate(${(item.rotateDeg ?? 0).toFixed(2)}deg)`,
                    opacity: Math.min(1, popP * 1.4),
                    zIndex: 10,
                  }}
                >
                  {/* Polaroid Frame */}
                  <div
                    style={{
                      position: 'relative',
                      backgroundColor: '#FAF9F5',
                      padding: '14px 14px 22px 14px',
                      borderRadius: 4,
                      boxShadow: '0 22px 44px rgba(0,0,0,0.48), 0 4px 10px rgba(0,0,0,0.28)',
                    }}
                  >
                    <MaskingTape side="left" />
                    <MaskingTape side="right" />
                    <div
                      style={{
                        width: '100%',
                        height: mh,
                        overflow: 'hidden',
                        backgroundColor: fit === 'contain' ? '#F8F9FA' : '#0D1017',
                        borderRadius: 2,
                      }}
                    >
                      {url &&
                        (videoFlag ? (
                          <div style={{ position: 'relative', width: '100%', height: '100%' }}>
                            {mediaUrls[`${item.mediaKey}__poster`] && (
                              <Img
                                src={mediaUrls[`${item.mediaKey}__poster`]}
                                style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: fit }}
                              />
                            )}
                            <Video
                              src={url}
                              muted
                              startFrom={Math.max(1, Math.round((item.videoStartFromSec ?? 0) * fps))}
                              style={{ position: 'relative', width: '100%', height: '100%', objectFit: fit }}
                            />
                          </div>
                        ) : (
                          <Img
                            src={url}
                            style={{ width: '100%', height: '100%', objectFit: fit }}
                          />
                        ))}
                    </div>
                  </div>

                  {/* Pinned Sticky / Index Note right below the Polaroid */}
                  {item.noteText && (
                    <div
                      style={{
                        position: 'relative',
                        marginTop: 22,
                        marginLeft: 'auto',
                        marginRight: 'auto',
                        width: '88%',
                        backgroundColor: '#FBF8ED',
                        padding: '22px 24px 20px 24px',
                        borderRadius: 3,
                        boxShadow: '0 14px 28px rgba(0,0,0,0.36)',
                        transform: `rotate(${(item.noteRotateDeg ?? -(item.rotateDeg ?? 0) * 0.5).toFixed(2)}deg)`,
                      }}
                    >
                      <RedPushpin />
                      {(item.noteTag ?? (item as unknown as { tag?: string }).tag) && (
                        <div
                          style={{
                            fontFamily: art.fontMono,
                            fontSize: 16,
                            fontWeight: 800,
                            letterSpacing: '0.1em',
                            color: '#B91C1C',
                            marginBottom: 6,
                            textTransform: 'uppercase',
                          }}
                        >
                          {item.noteTag ?? (item as unknown as { tag?: string }).tag}
                        </div>
                      )}
                      <div
                        style={{
                          fontFamily: art.fontDisplay,
                          fontSize: 27,
                          fontWeight: 800,
                          color: '#18181B',
                          lineHeight: 1.32,
                          minHeight: 72,
                        }}
                      >
                        {renderHighlightedKineticText(
                          item.noteText,
                          noteP,
                          hlPhrase,
                          hlP,
                          item.highlightColor ?? '#FACC15',
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Subtle Warm Film Vignette on Camera Lens */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background:
            'radial-gradient(ellipse 84% 80% at 50% 50%, rgba(0,0,0,0) 58%, rgba(18,9,3,0.52) 100%)',
        }}
      />

      {/* Persistent Minimal Topic Badge (top-left editorial anchor) */}
      {topicBadge && (
        <div
          style={{
            position: 'absolute',
            left: 44,
            top: 34,
            fontFamily: art.fontMono,
            fontSize: 18,
            fontWeight: 800,
            letterSpacing: '0.12em',
            color: '#F8FAFC',
            textTransform: 'uppercase',
            textShadow: '0 2px 10px rgba(0,0,0,0.8)',
          }}
        >
          {topicBadge}
        </div>
      )}

      {/* Dramatic Blurred Thesis Callout (Bee Sự Thật 0:17 / 0:30 focus-shift move!) */}
      {calloutActive && focusCallout && (
        <AbsoluteFill
          style={{
            justifyContent: 'center',
            alignItems: 'center',
            padding: '0 140px',
            textAlign: 'center',
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              opacity: calloutBlurP,
              transform: `scale(${(0.92 + 0.08 * calloutBlurP).toFixed(4)})`,
            }}
          >
            <div
              style={{
                fontFamily: art.fontSerif,
                fontSize: 64,
                fontWeight: 900,
                color: '#FFFFFF',
                lineHeight: 1.18,
                textShadow: '0 10px 34px rgba(0,0,0,0.9)',
              }}
            >
              {focusCallout.line1}
            </div>
            {focusCallout.line2 && (
              <div
                style={{
                  marginTop: 12,
                  fontFamily: art.fontDisplay,
                  fontSize: 74,
                  fontWeight: 900,
                  color: focusCallout.accentColor ?? '#FACC15',
                  letterSpacing: '-0.02em',
                  textShadow: '0 10px 36px rgba(0,0,0,0.92)',
                }}
              >
                {focusCallout.line2}
              </div>
            )}
            {focusCallout.subline && (
              <div
                style={{
                  marginTop: 18,
                  fontFamily: art.fontMono,
                  fontSize: 22,
                  fontWeight: 700,
                  letterSpacing: '0.14em',
                  color: '#E2E8F0',
                  textTransform: 'uppercase',
                }}
              >
                {focusCallout.subline}
              </div>
            )}
          </div>
        </AbsoluteFill>
      )}

      <TransitionOverlay kind={transitionFx} />
    </AbsoluteFill>
  );
};
