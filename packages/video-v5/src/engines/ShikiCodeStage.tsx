/**
 * @file ShikiCodeStage.tsx
 * @description Engine D2 — VS Code-Grade Shiki Syntax Highlighted Code Diff & Live
 * Engineering Telemetry Stage (Fireship × ByteByteGo craft).
 *
 * Features:
 *   - Real Shiki AST tokenization (`vitesse-dark`) loaded deterministically with `delayRender`
 *   - Focus-line spotlight (non-focus lines dim + blur so viewer eyes lock on the exact kernel/code)
 *   - Animated `+`/`-` diff reveal + real bottom terminal telemetry bar
 */

import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  Easing,
  interpolate,
  useCurrentFrame,
} from 'remotion';
import { createHighlighterCore, type HighlighterCore, type ThemedToken } from 'shiki/core';
import { createJavaScriptRegexEngine } from 'shiki/engine/javascript';
import vitesseDark from 'shiki/themes/vitesse-dark.mjs';
import langPython from 'shiki/langs/python.mjs';
import langTs from 'shiki/langs/typescript.mjs';
import langCpp from 'shiki/langs/cpp.mjs';
import langBash from 'shiki/langs/bash.mjs';
import langJson from 'shiki/langs/json.mjs';
import type { BrandTokens } from '../brand/tokens';

let _highlighterPromise: Promise<HighlighterCore> | null = null;
function getLightHighlighter(): Promise<HighlighterCore> {
  if (!_highlighterPromise) {
    _highlighterPromise = createHighlighterCore({
      themes: [vitesseDark],
      langs: [langPython, langTs, langCpp, langBash, langJson],
      engine: createJavaScriptRegexEngine(),
    });
  }
  return _highlighterPromise;
}

export const ShikiCodeStage: React.FC<{
  brand: BrandTokens;
  payload: Record<string, unknown>;
  durationInFrames: number;
}> = ({ brand, payload, durationInFrames }) => {
  const frame = useCurrentFrame();
  const [handle] = useState(() => delayRender('shiki-tokenize'));
  const [lines, setLines] = useState<ThemedToken[][]>([]);

  const filename = String(payload.filename ?? 'paged_attention_kernel.cu');
  const lang = String(payload.lang ?? 'python');
  const code = String(payload.code ?? '');
  const eyebrow = String(payload.eyebrow ?? 'KERNEL DIFF // PRODUCTION IMPLEMENTATION');
  const title = String(payload.title ?? 'VIRTUAL MEMORY TABLES FOR LLM SERVING');
  const focusLines = (payload.focusLines as number[] | undefined) ?? [];
  const addedLines = (payload.addedLines as number[] | undefined) ?? [];
  const removedLines = (payload.removedLines as number[] | undefined) ?? [];
  const terminalLine = String(payload.terminalLine ?? 'throughput: 2,410 tok/s (+3.8x) | kv_waste: 3.7%');

  useEffect(() => {
    let cancelled = false;
    getLightHighlighter()
      .then((hl) => {
        const res = hl.codeToTokens(code, {
          lang: lang as never,
          theme: 'vitesse-dark',
        });
        if (!cancelled) {
          setLines(res.tokens);
          continueRender(handle);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setLines(
            code.split('\n').map((l) => [{ content: l, color: '#EDEAE2', offset: 0 } as ThemedToken]),
          );
          continueRender(handle);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [code, handle, lang]);

  // Progressive line reveal across first 45% of beat, then spotlight tightens on focusLines
  const totalLines = Math.max(1, lines.length);
  const revealedCount = Math.ceil(
    interpolate(frame, [4, Math.min(54, durationInFrames * 0.48)], [1, totalLines], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.quad),
    }),
  );
  const spotlightStrength = interpolate(
    frame,
    [Math.min(40, durationInFrames * 0.35), Math.min(62, durationInFrames * 0.55)],
    [0, 1],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' },
  );

  return (
    <AbsoluteFill style={{ padding: '88px 104px 72px 104px', justifyContent: 'space-between' }}>
      <div>
        <div
          style={{
            fontFamily: brand.fontMono,
            fontSize: 14,
            letterSpacing: '0.2em',
            color: brand.accentPrimary,
            textTransform: 'uppercase',
            marginBottom: 8,
          }}
        >
          {eyebrow}
        </div>
        <div
          style={{
            fontFamily: brand.fontDisplay,
            fontSize: 44,
            fontWeight: 700,
            letterSpacing: '-0.03em',
            color: brand.inkPrimary,
          }}
        >
          {title}
        </div>
      </div>

      {/* Surgical sharp-edged engineering editor frame (NO cheap rounded Tailwind SaaS mockup) */}
      <div
        style={{
          flex: 1,
          marginTop: 28,
          marginBottom: 24,
          backgroundColor: '#0B0D12',
          borderTop: `2px solid ${brand.accentSecondary}`,
          borderBottom: `1px solid ${brand.hairlineStrong}`,
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
          boxShadow: '0 28px 80px rgba(0, 0, 0, 0.65)',
        }}
      >
        {/* Minimal tab bar */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: '12px 24px',
            borderBottom: `1px solid ${brand.hairline}`,
            fontFamily: brand.fontMono,
            fontSize: 14,
            color: brand.inkMuted,
          }}
        >
          <span style={{ color: brand.inkPrimary }}>{filename}</span>
          <span style={{ color: brand.accentSecondary }}>{lang.toUpperCase()} // SHIKI AST</span>
        </div>

        {/* Tokenized code lines */}
        <div
          style={{
            flex: 1,
            padding: '24px 0',
            fontFamily: brand.fontMono,
            fontSize: 22,
            lineHeight: 1.62,
            overflow: 'hidden',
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
                : interpolate(spotlightStrength, [0, 1], [0.95, 0.28]);

            const bg = isAdded
              ? 'rgba(45, 212, 191, 0.11)'
              : isRemoved
                ? 'rgba(240, 68, 56, 0.13)'
                : isFocus && focusLines.length > 0 && spotlightStrength > 0.2
                  ? 'rgba(245, 166, 35, 0.08)'
                  : 'transparent';

            return (
              <div
                key={idx}
                style={{
                  display: 'flex',
                  padding: '2px 28px',
                  backgroundColor: bg,
                  borderLeft: isAdded
                    ? `3px solid ${brand.accentSuccess}`
                    : isRemoved
                      ? `3px solid ${brand.accentDanger}`
                      : isFocus && focusLines.length > 0
                        ? `3px solid ${brand.accentPrimary}`
                        : '3px solid transparent',
                  opacity,
                }}
              >
                <span
                  style={{
                    width: 44,
                    color: brand.inkMuted,
                    userSelect: 'none',
                    fontSize: 16,
                    paddingTop: 3,
                  }}
                >
                  {String(lineNum).padStart(2, '0')}
                </span>
                <span style={{ width: 22, color: isAdded ? brand.accentSuccess : isRemoved ? brand.accentDanger : brand.inkMuted }}>
                  {isAdded ? '+' : isRemoved ? '-' : ' '}
                </span>
                <span style={{ whiteSpace: 'pre' }}>
                  {tokens.map((tok, tIdx) => (
                    <span key={tIdx} style={{ color: tok.color ?? brand.inkPrimary }}>
                      {tok.content}
                    </span>
                  ))}
                </span>
              </div>
            );
          })}
        </div>

        {/* Live telemetry benchmark footer bar */}
        <div
          style={{
            padding: '14px 28px',
            backgroundColor: '#07080B',
            borderTop: `1px solid ${brand.hairline}`,
            fontFamily: brand.fontMono,
            fontSize: 16,
            color: brand.accentSuccess,
            display: 'flex',
            justifyContent: 'space-between',
          }}
        >
          <span>$ bench --verify-kernel &gt; {terminalLine}</span>
          <span style={{ color: brand.inkMuted }}>PASS</span>
        </div>
      </div>
    </AbsoluteFill>
  );
};
