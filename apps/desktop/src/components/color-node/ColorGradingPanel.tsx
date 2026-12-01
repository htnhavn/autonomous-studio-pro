/**
 * @file ColorGradingPanel.tsx
 * @description Transaction-wrapped Color Grading controls + real numeric presets
 * synchronized identically between Canvas preview and FFmpeg eq + colorbalance.
 */

import React, { useCallback } from 'react';
import { Palette, RotateCcw } from 'lucide-react';
import { useStudioStore } from '../../store/useStudioStore';
import { DEFAULT_COLOR_GRADE, type ColorGrade } from '../../types/studio';

interface ColorPreset {
  readonly name: string;
  readonly grade: ColorGrade;
}

const COLOR_PRESETS: readonly ColorPreset[] = [
  {
    name: 'Natural',
    grade: {
      enabled: true,
      brightness: 0.02,
      contrast: 1.05,
      saturation: 1.08,
      gamma: 1.0,
      temperature: 0.0,
      tint: 0.0,
    },
  },
  {
    name: 'Cinematic Warm',
    grade: {
      enabled: true,
      brightness: -0.02,
      contrast: 1.18,
      saturation: 1.12,
      gamma: 0.95,
      temperature: 0.28,
      tint: 0.03,
    },
  },
  {
    name: 'Cool Tech',
    grade: {
      enabled: true,
      brightness: 0.0,
      contrast: 1.15,
      saturation: 0.92,
      gamma: 1.02,
      temperature: -0.28,
      tint: -0.05,
    },
  },
  {
    name: 'High Contrast B&W',
    grade: {
      enabled: true,
      brightness: 0.02,
      contrast: 1.45,
      saturation: 0.0,
      gamma: 0.92,
      temperature: 0.0,
      tint: 0.0,
    },
  },
];

interface SliderField {
  readonly key: keyof Omit<ColorGrade, 'enabled'>;
  readonly label: string;
  readonly min: number;
  readonly max: number;
  readonly step: number;
}

const SLIDER_FIELDS: readonly SliderField[] = [
  { key: 'brightness', label: 'Brightness', min: -0.5, max: 0.5, step: 0.01 },
  { key: 'contrast', label: 'Contrast', min: 0.2, max: 2.0, step: 0.01 },
  { key: 'saturation', label: 'Saturation', min: 0.0, max: 2.5, step: 0.01 },
  { key: 'gamma', label: 'Gamma', min: 0.3, max: 2.5, step: 0.01 },
  { key: 'temperature', label: 'Temperature', min: -0.5, max: 0.5, step: 0.01 },
  { key: 'tint', label: 'Tint', min: -0.5, max: 0.5, step: 0.01 },
];

export const ColorGradingPanel: React.FC = () => {
  const document = useStudioStore((s) => s.document);
  const selectedClipIds = useStudioStore((s) => s.selectedClipIds);

  const executeCommand = useStudioStore((s) => s.executeCommand);
  const beginTransaction = useStudioStore((s) => s.beginTransaction);
  const commitTransaction = useStudioStore((s) => s.commitTransaction);

  const clip = document.clips.find((c) => c.id === selectedClipIds[0]) ?? null;

  const startTx = useCallback(
    (label: string) => () => {
      beginTransaction(label);
    },
    [beginTransaction]
  );

  const endTx = useCallback(
    (label: string) => () => {
      commitTransaction(label);
    },
    [commitTransaction]
  );

  if (!clip || clip.kind === 'audio') {
    return (
      <div className="flex flex-col items-center justify-center h-full px-6 text-center text-zinc-400">
        <Palette className="w-7 h-7 text-zinc-600 mb-2.5" />
        <p className="text-xs font-medium text-zinc-300">
          {clip ? 'Audio Clip Selected' : 'No Visual Clip Selected'}
        </p>
        <p className="text-[11px] text-zinc-500 mt-1">
          Select a video or image clip on the timeline to adjust color grading.
        </p>
      </div>
    );
  }

  const grade = clip.colorGrade;

  return (
    <div className="capcut-scroll h-full p-3 space-y-4 text-xs">
      {/* Enable + Reset Header */}
      <div className="flex items-center justify-between">
        <label className="flex items-center gap-2 cursor-pointer text-zinc-200 font-medium">
          <input
            type="checkbox"
            checked={grade.enabled}
            onChange={(e) =>
              executeCommand(
                {
                  type: 'UPDATE_CLIP',
                  clipId: clip.id,
                  patch: { colorGrade: { enabled: e.target.checked } },
                },
                { label: 'Toggle color grade' }
              )
            }
            className="accent-[#00e5cc] rounded"
          />
          <span>Enable Color Grade</span>
        </label>

        <button
          type="button"
          onClick={() =>
            executeCommand(
              {
                type: 'UPDATE_CLIP',
                clipId: clip.id,
                patch: { colorGrade: DEFAULT_COLOR_GRADE },
              },
              { label: 'Reset color grade' }
            )
          }
          className="flex items-center gap-1 px-2 py-1 rounded bg-[#181c28] hover:bg-[#23293a] border border-[#293044] text-[11px] text-zinc-300"
        >
          <RotateCcw className="w-3 h-3" />
          <span>Reset Color</span>
        </button>
      </div>

      {/* Numeric Sliders */}
      <div className="space-y-3 pt-2 border-t border-[#1e2332]">
        {SLIDER_FIELDS.map((field) => {
          const val = grade[field.key];
          return (
            <div key={field.key} className="space-y-1">
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-zinc-400">{field.label}</span>
                <span className="font-mono text-zinc-200">{val.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={field.min}
                max={field.max}
                step={field.step}
                value={val}
                onPointerDown={startTx(`Adjust ${field.label}`)}
                onChange={(e) =>
                  executeCommand(
                    {
                      type: 'UPDATE_CLIP',
                      clipId: clip.id,
                      patch: {
                        colorGrade: {
                          enabled: true,
                          [field.key]: Number(e.target.value),
                        },
                      },
                    },
                    { recordHistory: false }
                  )
                }
                onPointerUp={endTx(`Adjust ${field.label}`)}
                onPointerCancel={endTx(`Adjust ${field.label}`)}
                className="w-full"
              />
            </div>
          );
        })}
      </div>

      {/* Real One-Click Presets */}
      <div className="pt-3 border-t border-[#1e2332] space-y-2">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          Presets
        </h3>
        <div className="grid grid-cols-2 gap-2">
          {COLOR_PRESETS.map((preset) => (
            <button
              key={preset.name}
              type="button"
              onClick={() =>
                executeCommand(
                  {
                    type: 'UPDATE_CLIP',
                    clipId: clip.id,
                    patch: { colorGrade: preset.grade },
                  },
                  { label: `Preset: ${preset.name}` }
                )
              }
              className="px-2.5 py-2 rounded bg-[#151924] hover:bg-[#1e2434] border border-[#262c3f] hover:border-[#00e5cc]/50 text-left text-[11px] font-medium text-zinc-200 transition-colors"
            >
              {preset.name}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
