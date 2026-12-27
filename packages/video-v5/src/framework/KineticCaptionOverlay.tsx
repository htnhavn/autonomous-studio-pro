/**
 * @file KineticCaptionOverlay.tsx
 * @description Framework v15.0 Full-Sentence Documentary Captions (Remotion native).
 *
 * Driven by ElevenLabs millisecond word timestamps (`shot.captionWords[]`):
 *   - Displays complete, natural sentences / clauses (1-2 clean lines) instead of choppy 3-word popups.
 *   - Never splits currency/number phrases across caption boundaries.
 *   - Navigates strictly by illuminating the currently spoken word in crisp gold (`#FACC15`) —
 *     ZERO underline, ZERO scale-collision spacing bugs, ZERO dim unreadable future words.
 */

import React, { useMemo } from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import type { ArtDirectionTokens, CaptionWordItem } from './types';

interface CaptionSentence {
  startSec: number;
  endSec: number;
  words: CaptionWordItem[];
}

const NUMBER_CONNECTORS = new Set([
  'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten',
  'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety',
  'hundred', 'thousand', 'million', 'billion', 'dollars', 'dollar', 'percent',
]);

function isNumericContinuation(prevWord: string, nextWord: string): boolean {
  const a = prevWord.toLowerCase().replace(/[^a-z0-9$-]/g, '');
  const b = nextWord.toLowerCase().replace(/[^a-z0-9$-]/g, '');
  if (!a || !b) return false;
  return (
    (NUMBER_CONNECTORS.has(a) || /^\$?\d/.test(a)) &&
    (NUMBER_CONNECTORS.has(b) || /^\$?\d/.test(b))
  );
}

function groupIntoSentences(rawWords: CaptionWordItem[]): CaptionSentence[] {
  if (!rawWords || rawWords.length === 0) return [];
  // Normalize standalone punctuation tokens (e.g. lone "—" from TTS alignment) so they never wrap onto an orphan line
  const words: CaptionWordItem[] = [];
  for (const w of rawWords) {
    const trimmed = (w.word ?? '').trim();
    if (!trimmed) continue;
    if (/^[—–\-]+$/.test(trimmed)) {
      if (words.length > 0) {
        words[words.length - 1] = {
          ...words[words.length - 1],
          word: `${words[words.length - 1].word}\u00A0—`,
          endSec: Math.max(words[words.length - 1].endSec, w.endSec),
        };
      }
      continue;
    }
    words.push({ ...w, word: trimmed });
  }
  if (words.length === 0) return [];
  const sentences: CaptionSentence[] = [];
  let buf: CaptionWordItem[] = [];

  const flush = (nextStartSec?: number) => {
    if (!buf.length) return;
    // Strip dangling trailing em-dash at the end of a caption chunk
    const lastIdx = buf.length - 1;
    if (/\s?[—–]$/.test(buf[lastIdx].word)) {
      buf[lastIdx] = { ...buf[lastIdx], word: buf[lastIdx].word.replace(/[\u00A0\s]?[—–]+$/, '') };
    }
    const rawEnd = buf[buf.length - 1].endSec + 0.16;
    const endSec =
      nextStartSec !== undefined
        ? Math.min(rawEnd, Math.max(buf[buf.length - 1].endSec + 0.02, nextStartSec - 0.03))
        : rawEnd;
    sentences.push({
      startSec: buf[0].startSec,
      endSec: Math.max(buf[0].startSec + 0.35, endSec),
      words: [...buf],
    });
    buf = [];
  };

  for (let i = 0; i < words.length; i++) {
    const w = words[i];
    if (buf.length > 0) {
      const prev = buf[buf.length - 1];
      const charCount = buf.reduce((acc, x) => acc + x.word.length + 1, 0);
      const endsSentence = /[.!?]["”’]?$/.test(prev.word);
      const endsClause = /[;:—–]$/.test(prev.word);
      const gap = w.startSec - prev.endSec;
      const remaining = words.length - i;
      const numCont = isNumericContinuation(prev.word, w.word);

      const shouldBreak =
        endsSentence ||
        gap > 0.62 ||
        (endsClause && charCount >= 42) ||
        (!numCont && (charCount + w.word.length > 86 || buf.length >= 15));

      // Never leave a tiny 1-2 word orphan fragment at the end of a sentence/shot
      const wouldOrphan = !endsSentence && remaining <= 2 && charCount + w.word.length <= 104;
      if (shouldBreak && !wouldOrphan) {
        flush(w.startSec);
      }
    }
    buf.push(w);
  }
  flush();

  // Merge any accidental 1-2 word tail orphan if it belongs closely to previous chunk
  if (sentences.length >= 2) {
    const last = sentences[sentences.length - 1];
    const prev = sentences[sentences.length - 2];
    const prevText = prev.words.map((x) => x.word).join(' ');
    if (
      last.words.length <= 2 &&
      !/[.!?]["”’]?$/.test(prev.words[prev.words.length - 1].word) &&
      last.startSec - prev.endSec < 0.45 &&
      prevText.length < 78
    ) {
      prev.words.push(...last.words);
      prev.endSec = last.endSec;
      sentences.pop();
    }
  }
  return sentences;
}

export interface KineticCaptionOverlayProps {
  words?: CaptionWordItem[];
  art: ArtDirectionTokens;
  enabled?: boolean;
}

export const KineticCaptionOverlay: React.FC<KineticCaptionOverlayProps> = ({
  words,
  art,
  enabled = true,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const sentences = useMemo(() => groupIntoSentences(words ?? []), [words]);
  if (!enabled || sentences.length === 0) return null;

  const active = sentences.find((s) => t >= s.startSec - 0.04 && t <= s.endSec);
  if (!active) return null;

  const fadeIn = interpolate(t, [active.startSec - 0.03, active.startSec + 0.05], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const fadeOut = interpolate(t, [active.endSec - 0.06, active.endSec], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const alpha = Math.min(fadeIn, fadeOut);
  const accent = art.accentPrimary || '#FACC15';

  // Pick single cleanest active word index (prevents two adjacent words lighting up simultaneously)
  let currentIdx = -1;
  for (let i = 0; i < active.words.length; i++) {
    const w = active.words[i];
    const nextStart = i + 1 < active.words.length ? active.words[i + 1].startSec : w.endSec + 0.18;
    if (t >= w.startSec - 0.02 && t < Math.max(w.endSec + 0.02, nextStart - 0.02)) {
      currentIdx = i;
      break;
    }
  }

  // Uniform broadcast outlined subtitle style (zero inconsistent box pill flicker, crisp on both light & dark scenes!)
  const captionOutline =
    '0 0 2px #05070C, -2px -2px 0 #05070C, 2px -2px 0 #05070C, -2px 2px 0 #05070C, 2px 2px 0 #05070C, 0 4px 16px rgba(0,0,0,0.92)';

  return (
    <AbsoluteFill
      style={{
        pointerEvents: 'none',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'flex-end',
        alignItems: 'center',
        paddingBottom: 42,
        paddingLeft: 110,
        paddingRight: 110,
        zIndex: 90,
      }}
    >
      <div
        style={{
          opacity: alpha,
          maxWidth: 1520,
          textAlign: 'center',
          fontFamily: art.fontDisplay,
          fontSize: 38,
          fontWeight: 800,
          lineHeight: 1.34,
          letterSpacing: '-0.005em',
          wordSpacing: '0.05em',
        }}
      >
        {active.words.map((w, idx) => {
          const isCurrent = idx === currentIdx;
          const hasSpoken = currentIdx !== -1 ? idx < currentIdx : t > w.endSec;

          return (
            <React.Fragment key={`${idx}-${w.startSec}`}>
              <span
                style={{
                  color: isCurrent
                    ? accent
                    : hasSpoken
                      ? '#FFFFFF'
                      : 'rgba(241, 245, 249, 0.90)',
                  fontWeight: isCurrent ? 900 : 800,
                  textShadow: captionOutline,
                }}
              >
                {w.word}
              </span>
              {idx < active.words.length - 1 ? ' ' : ''}
            </React.Fragment>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
