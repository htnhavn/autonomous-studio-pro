/**
 * @file ShikiCodeDiffStage.tsx
 * @description Framework v17 — Fireship × ByteByteGo Shiki AST Syntax-Highlighted Code & Diff Stage.
 *
 * Features:
 *   - Deterministic Shiki Core tokenization (`vitesse-dark` / `vitesse-light`) via `delayRender`
 *   - Multi-language support: Python, TypeScript, JavaScript, C++, SQL, Bash, JSON, YAML, Go, Rust
 *   - Focus-line optical blur spotlight (`focusLines[]` + `focusAtSec`): non-focus lines dim & blur
 *   - Animated `+` / `-` diff reveal (`addedLines[]`, `removedLines[]`, `diffRevealAtSec`)
 *   - Optional inline callout annotation badge + bottom terminal benchmark/verification bar
 */

import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  Easing,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { createHighlighterCore, type HighlighterCore, type ThemedToken } from 'shiki/core';
import { createJavaScriptRegexEngine } from 'shiki/engine/javascript';
import vitesseDark from 'shiki/themes/vitesse-dark.mjs';
import vitesseLight from 'shiki/themes/vitesse-light.mjs';
import langPython from 'shiki/langs/python.mjs';
import langTs from 'shiki/langs/typescript.mjs';
import langJs from 'shiki/langs/javascript.mjs';
import langCpp from 'shiki/langs/cpp.mjs';
import langBash from 'shiki/langs/bash.mjs';
import langJson from 'shiki/langs/json.mjs';
import langSql from 'shiki/langs/sql.mjs';
import langYaml from 'shiki/langs/yaml.mjs';
import langGo from 'shiki/langs/go.mjs';
import langRust from 'shiki/langs/rust.mjs';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { DualFpsCrumpleOverlay } from './TactileFX';
import { TransitionOverlay } from './TransitionOverlay';
import type { ArtDirectionTokens, StampOverlaySpec } from './types';

const SUPPORTED_LANGS = new Set([
  'python',
  'typescript',
  'javascript',
  'cpp',
  'bash',
  'json',
  'sql',
  'yaml',
  'go',
  'rust',
]);

const LANG_ALIASES: Record<string, string> = {
  py: 'python',
  ts: 'typescript',
  tsx: 'typescript',
  js: 'javascript',
  jsx: 'javascript',
  c: 'cpp',
  cu: 'cpp',
  cuda: 'cpp',
  sh: 'bash',
  shell: 'bash',
  yml: 'yaml',
  rs: 'rust',
  golang: 'go',
  postgres: 'sql',
  postgresql: 'sql',
};

let _v17HighlighterPromise: Promise<HighlighterCore> | null = null;
function getV17Highlighter(): Promise<HighlighterCore> {
  if (!_v17HighlighterPromise) {
    _v17HighlighterPromise = createHighlighterCore({
      themes: [vitesseDark, vitesseLight],
      langs: [
        langPython,
        langTs,
        langJs,
        langCpp,
        langBash,
        langJson,
        langSql,
        langYaml,
        langGo,
        langRust,
      ],
      engine: createJavaScriptRegexEngine(),
    });
  }
  return _v17HighlighterPromise;
}

export interface ShikiCodeDiffStageProps {
  art: ArtDirectionTokens;
  eyebrow?: string;
  title: string;
  filename?: string;
  lang?: string;
  code: string;
  focusLines?: number[];
  addedLines?: number[];
  removedLines?: number[];
  focusAtSec?: number;
  diffRevealAtSec?: number;
  calloutText?: string;
  calloutLine?: number;
  terminalCommand?: string;
  terminalLine?: string;
  terminalStatus?: 'PASS' | 'FAIL' | 'WARN' | 'LIVE';
  sourceLabel?: string;
  theme?: 'dark-editorial' | 'paper-editorial';
  backdropImageUrl?: string;
  transitionFx?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

export const ShikiCodeDiffStage: React.FC<ShikiCodeDiffStageProps> = ({
  art,
  eyebrow = 'CODE & CONFIG DIFF // PRODUCTION IMPLEMENTATION',
  title,
  filename = 'service.ts',
  lang = 'typescript',
  code,
  focusLines = [],
  addedLines = [],
  removedLines = [],
  focusAtSec,
  diffRevealAtSec = 0.45,
  calloutText,
  calloutLine,
  terminalCommand = '$ verify --bench',
  terminalLine,
  terminalStatus = 'PASS',
  sourceLabel,
  theme = 'dark-editorial',
  backdropImageUrl,
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const totalSec = Math.max(0.5, (durationInFrames - 1) / fps);
  const [handle] = useState(() => delayRender('shiki-v17-tokenize'));
  const [lines, setLines] = useState<ThemedToken[][]>([]);

  const isPaper = theme === 'paper-editorial';
  const shikiTheme = isPaper ? 'vitesse-light' : 'vitesse-dark';
  const normalizedLang = (() => {
    const raw = lang.toLowerCase().trim();
    const mapped = LANG_ALIASES[raw] ?? raw;
    return SUPPORTED_LANGS.has(mapped) ? mapped : 'typescript';
  })();

  useEffect(() => {
    let cancelled = false;
    getV17Highlighter()
      .then((hl) => {
        const res = hl.codeToTokens(code, {
          lang: normalizedLang as never,
          theme: shikiTheme,
        });
        if (!cancelled) {
          setLines(res.tokens);
          continueRender(handle);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setLines(
            code.split('\n').map((l) => [
              { content: l, color: isPaper ? '#181B22' : '#EDEAE2', offset: 0 } as ThemedToken,
            ]),
          );
          continueRender(handle);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [code, handle, isPaper, normalizedLang, shikiTheme]);

  const totalLines = Math.max(1, lines.length);
  const revealEndSec = Math.min(totalSec * 0.42, Math.max(0.45, totalLines * 0.055));
  const revealedCount = Math.ceil(
    interpolate(t, [0, revealEndSec], [Math.min(3, totalLines), totalLines], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.quad),
    }),
  );

  const effectiveFocusAt = focusAtSec ?? Math.min(totalSec * 0.38, revealEndSec + 0.15);
  const spotlightStrength =
    focusLines.length > 0
      ? interpolate(t, [effectiveFocusAt, effectiveFocusAt + 0.35], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        })
      : 0;

  const diffStrength = interpolate(t, [diffRevealAtSec, diffRevealAtSec + 0.3], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const cyanCol = isPaper ? '#0E7490' : '#38D9F5';
  const successCol = isPaper ? '#0F766E' : '#2DD4BF';
  const textCol = isPaper ? '#181B22' : art.inkPrimary;
  const mutedCol = isPaper ? '#5A6270' : art.inkMuted;
  const editorBg = isPaper ? '#FAF7F0' : '#0A0D14';
  const editorFooterBg = isPaper ? '#EFE9DB' : '#06080D';
  const hairline = isPaper ? 'rgba(24,27,34,0.14)' : 'rgba(255,255,255,0.11)';

  // Dynamic font size so 8..18 lines always fit comfortably with zero vertical overflow
  const codeFontSize = totalLines > 15 ? 18 : totalLines > 11 ? 20 : 23;
  const statusCol =
    terminalStatus === 'FAIL'
      ? art.accentAlert
      : terminalStatus === 'WARN'
        ? art.accentPrimary
        : successCol;

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <CinemaSurfaceBackdrop
        variant={backdropImageUrl ? 'photo-blur' : isPaper ? 'paper-grain' : 'cinema-grain'}
        baseColor={isPaper ? art.paperSurface : art.darkSurface}
        backdropImageUrl={backdropImageUrl}
      />

      <AbsoluteFill
        style={{
          padding: '72px 104px 108px 104px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
        }}
      >
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <div>
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 15,
                fontWeight: 700,
                letterSpacing: '0.2em',
                color: art.accentPrimary,
                textTransform: 'uppercase',
                marginBottom: 8,
              }}
            >
              {eyebrow}
            </div>
            <div
              style={{
                fontFamily: art.fontDisplay,
                fontSize: 46,
                fontWeight: 800,
                letterSpacing: '-0.03em',
                color: textCol,
                lineHeight: 1.08,
              }}
            >
              {title}
            </div>
          </div>

          {sourceLabel && (
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 14,
                letterSpacing: '0.1em',
                color: mutedCol,
                textTransform: 'uppercase',
                borderTop: `2px solid ${hairline}`,
                paddingTop: 8,
                maxWidth: 420,
                textAlign: 'right',
              }}
            >
              {sourceLabel}
            </div>
          )}
        </div>

        {/* Sharp Editorial Engineering Code Window */}
        <div
          style={{
            flex: 1,
            marginTop: 26,
            marginBottom: 8,
            backgroundColor: editorBg,
            borderTop: `3px solid ${cyanCol}`,
            borderLeft: `1px solid ${hairline}`,
            borderRight: `1px solid ${hairline}`,
            borderBottom: `1px solid ${hairline}`,
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
            boxShadow: isPaper
              ? '0 22px 54px rgba(20, 18, 14, 0.16)'
              : '0 28px 80px rgba(0, 0, 0, 0.65)',
          }}
        >
          {/* Minimal File Header */}
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              padding: '12px 26px',
              borderBottom: `1px solid ${hairline}`,
              fontFamily: art.fontMono,
              fontSize: 15,
              color: mutedCol,
            }}
          >
            <span style={{ color: textCol, fontWeight: 700 }}>{filename}</span>
            <div style={{ display: 'flex', gap: 18, alignItems: 'center' }}>
              {addedLines.length > 0 && (
                <span style={{ color: successCol, fontWeight: 700 }}>+{addedLines.length}</span>
              )}
              {removedLines.length > 0 && (
                <span style={{ color: art.accentAlert, fontWeight: 700 }}>-{removedLines.length}</span>
              )}
              <span style={{ color: cyanCol }}>{normalizedLang.toUpperCase()}</span>
            </div>
          </div>

          {/* Syntax-Highlighted Lines with Blur Spotlight & Diff Rail */}
          <div
            style={{
              flex: 1,
              padding: '20px 0',
              fontFamily: art.fontMono,
              fontSize: codeFontSize,
              lineHeight: 1.58,
              overflow: 'hidden',
              position: 'relative',
            }}
          >
            {lines.map((tokens, idx) => {
              const lineNum = idx + 1;
              const visible = lineNum <= revealedCount;
              const isFocus = focusLines.length === 0 || focusLines.includes(lineNum);
              const isAdded = addedLines.includes(lineNum);
              const isRemoved = removedLines.includes(lineNum);

              const opacity = !visible
                ? 0
                : isFocus
                  ? 1
                  : interpolate(spotlightStrength, [0, 1], [0.95, 0.25]);
              const blurPx = !isFocus && focusLines.length > 0 ? spotlightStrength * 2.2 : 0;

              const bg =
                isAdded && diffStrength > 0.05
                  ? `rgba(45, 212, 191, ${(0.13 * diffStrength).toFixed(3)})`
                  : isRemoved && diffStrength > 0.05
                    ? `rgba(240, 68, 56, ${(0.15 * diffStrength).toFixed(3)})`
                    : isFocus && focusLines.length > 0 && spotlightStrength > 0.15
                      ? `rgba(245, 166, 35, ${(0.09 * spotlightStrength).toFixed(3)})`
                      : 'transparent';

              const showCallout =
                Boolean(calloutText) &&
                spotlightStrength > 0.4 &&
                (calloutLine ? calloutLine === lineNum : focusLines[0] === lineNum);

              return (
                <div
                  key={idx}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    padding: '2px 28px',
                    backgroundColor: bg,
                    borderLeft: isAdded
                      ? `4px solid ${successCol}`
                      : isRemoved
                        ? `4px solid ${art.accentAlert}`
                        : isFocus && focusLines.length > 0 && spotlightStrength > 0.2
                          ? `4px solid ${art.accentPrimary}`
                          : '4px solid transparent',
                    opacity,
                    filter: blurPx > 0.1 ? `blur(${blurPx.toFixed(2)}px)` : 'none',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'baseline', minWidth: 0 }}>
                    <span
                      style={{
                        width: 44,
                        flexShrink: 0,
                        color: mutedCol,
                        userSelect: 'none',
                        fontSize: Math.max(14, codeFontSize - 5),
                      }}
                    >
                      {String(lineNum).padStart(2, '0')}
                    </span>
                    <span
                      style={{
                        width: 24,
                        flexShrink: 0,
                        fontWeight: 700,
                        color: isAdded ? successCol : isRemoved ? art.accentAlert : mutedCol,
                      }}
                    >
                      {isAdded ? '+' : isRemoved ? '-' : ' '}
                    </span>
                    <span
                      style={{
                        whiteSpace: 'pre',
                        textDecoration: isRemoved && diffStrength > 0.5 ? 'line-through' : 'none',
                        textDecorationColor: art.accentAlert,
                      }}
                    >
                      {tokens.map((tok, tIdx) => (
                        <span key={tIdx} style={{ color: tok.color ?? textCol }}>
                          {tok.content}
                        </span>
                      ))}
                    </span>
                  </div>

                  {showCallout && (
                    <span
                      style={{
                        marginLeft: 20,
                        flexShrink: 0,
                        padding: '4px 12px',
                        backgroundColor: art.accentPrimary,
                        color: '#0A0D14',
                        fontFamily: art.fontMono,
                        fontSize: 14,
                        fontWeight: 800,
                        letterSpacing: '0.06em',
                        textTransform: 'uppercase',
                        opacity: interpolate(spotlightStrength, [0.4, 1], [0, 1]),
                      }}
                    >
                      {calloutText}
                    </span>
                  )}
                </div>
              );
            })}
          </div>

          {/* Optional Live Telemetry / Benchmark Terminal Footer */}
          {terminalLine && (
            <div
              style={{
                padding: '14px 28px',
                backgroundColor: editorFooterBg,
                borderTop: `1px solid ${hairline}`,
                fontFamily: art.fontMono,
                fontSize: 16,
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
              }}
            >
              <span style={{ color: statusCol, fontWeight: 600 }}>
                {terminalCommand} &gt; {terminalLine}
              </span>
              <span
                style={{
                  color: statusCol,
                  fontWeight: 800,
                  letterSpacing: '0.14em',
                  padding: '2px 10px',
                  border: `1px solid ${statusCol}`,
                }}
              >
                {terminalStatus}
              </span>
            </div>
          )}
        </div>
      </AbsoluteFill>

      <DualFpsCrumpleOverlay mode={isPaper ? 'paper' : 'film'} opacity={isPaper ? 0.16 : 0.09} stepFps={12} />
      {transitionFx && <TransitionOverlay kind={transitionFx} />}
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
