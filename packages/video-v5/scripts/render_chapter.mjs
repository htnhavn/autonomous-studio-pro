#!/usr/bin/env node
/**
 * @file render_chapter.mjs
 * @description Engine v5.0 Programmatic Remotion Chapter Renderer & Single-Frame QA Prober.
 *
 * Uses local Playwright Chromium (`chromium-1148`) or Remotion's browser with `--gl=angle`
 * for GPU-accelerated Three.js + GLSL shader rendering, chunked per-chapter to support
 * 16-22 minute documentaries without RAM blowup or monolithic crash loss.
 */

import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { renderFrames, renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PKG_ROOT = path.resolve(__dirname, '..');

function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k.startsWith('--')) {
      const key = k.slice(2);
      const next = argv[i + 1];
      if (!next || next.startsWith('--')) {
        args[key] = true;
      } else {
        args[key] = next;
        i++;
      }
    }
  }
  return args;
}

function findLocalFfmpeg() {
  const candidates = [
    path.join(os.homedir(), '.local', 'bin', 'ffmpeg'),
    '/opt/homebrew/bin/ffmpeg',
    '/usr/local/bin/ffmpeg',
    'ffmpeg',
  ];
  for (const c of candidates) {
    if (c === 'ffmpeg' || fs.existsSync(c)) return c;
  }
  return 'ffmpeg';
}

function needsNativeFfmpegPath() {
  if (process.platform !== 'darwin') return false;
  // Darwin 24.x == macOS 15 Sequoia; Remotion 4.0.549 Rust compositor requires macOS 15+
  const major = Number(os.release().split('.')[0] || '0');
  return major < 24;
}

function findLocalChromium() {
  const home = os.homedir();
  const candidates = [
    path.join(home, 'Library', 'Caches', 'ms-playwright', 'chromium-1148', 'chrome-mac', 'Chromium.app', 'Contents', 'MacOS', 'Chromium'),
    path.join(home, 'Library', 'Caches', 'ms-playwright', 'chromium_headless_shell-1148', 'chrome-mac', 'headless_shell'),
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return null;
}

async function main() {
  const args = parseArgs(process.argv);
  const mode = args.mode || 'render'; // 'bundle' | 'probe' | 'render'
  const propsPath = args.props;
  const outputPath = args.output;
  const bundleDir = path.resolve(args['bundle-dir'] || path.join(PKG_ROOT, '.remotion-bundle'));
  const concurrency = Number(args.concurrency || 4);
  const glMode = args.gl || 'angle';

  const entryPoint = path.join(PKG_ROOT, 'src', 'index.ts');

  let serveUrl = bundleDir;
  if (mode === 'bundle' || !fs.existsSync(path.join(bundleDir, 'index.html')) || args.rebundle) {
    console.error(`[v5-renderer] Bundling Remotion project -> ${bundleDir}`);
    serveUrl = await bundle({
      entryPoint,
      outDir: bundleDir,
      onProgress: (p) => {
        if (p % 25 === 0) console.error(`[v5-renderer] bundle ${p}%`);
      },
    });
    if (mode === 'bundle') {
      console.log(JSON.stringify({ ok: true, bundleDir: serveUrl }));
      return;
    }
  }

  if (!propsPath || !fs.existsSync(propsPath)) {
    throw new Error(`Missing --props JSON file: ${propsPath}`);
  }
  const inputProps = JSON.parse(fs.readFileSync(propsPath, 'utf-8'));

  // Detect browser executable (prefer full Chromium or let Remotion manage headless shell)
  const browserExecutable = args['browser-executable'] || findLocalChromium();
  const commonBrowserOpts = {
    ...(browserExecutable ? { browserExecutable } : {}),
    chromiumOptions: {
      gl: glMode,
    },
  };

  const composition = await selectComposition({
    serveUrl,
    id: 'EpisodeChapter',
    inputProps,
    ...commonBrowserOpts,
  });

  if (mode === 'probe') {
    const outDir = outputPath || path.join(PKG_ROOT, 'probe_out');
    fs.mkdirSync(outDir, { recursive: true });
    const fps = composition.fps;
    const chStart = inputProps.chapterTiming.start_sec;
    const stills = [];

    for (const beat of inputProps.chapter.beats) {
      const bt = inputProps.chapterTiming.beats.find((b) => b.beat_id === beat.id);
      if (!bt) continue;
      const startFrame = Math.max(0, Math.round((bt.start_sec - chStart) * fps));
      const durFrames = Math.max(15, Math.round(bt.duration_sec * fps));
      // Capture at 58% progress so animations, charts, and simulations are fully legible
      const probeFrame = Math.min(
        composition.durationInFrames - 1,
        startFrame + Math.round(durFrames * 0.58),
      );
      const outPng = path.join(outDir, `${inputProps.chapter.id}_${beat.id}.png`);
      await renderStill({
        composition,
        serveUrl,
        output: outPng,
        frame: probeFrame,
        inputProps,
        imageFormat: 'png',
        ...commonBrowserOpts,
      });
      stills.push({ beatId: beat.id, engine: beat.engine, frame: probeFrame, path: outPng });
    }
    console.log(JSON.stringify({ ok: true, mode: 'probe', chapterId: inputProps.chapter.id, stills }, null, 2));
    return;
  }

  // Full chapter H.264 render (video-only; FFmpeg muxes our -14 LUFS broadcast audio master)
  if (!outputPath) {
    throw new Error('Missing --output path for render mode');
  }
  fs.mkdirSync(path.dirname(outputPath), { recursive: true });

  const t0 = Date.now();
  const crf = Number(args.crf || 19);
  const frameRange = args['frame-range']
    ? args['frame-range'].split('-').map((n) => Number(n))
    : null;
  const totalRenderFrames = frameRange
    ? frameRange[1] - frameRange[0] + 1
    : composition.durationInFrames;

  if (needsNativeFfmpegPath() || args['native-ffmpeg']) {
    // Cross-OS safe path (works on macOS 13/14, Windows, Linux without macOS 15 compositor binary)
    const framesDir = path.join(path.dirname(outputPath), `.frames_${inputProps.chapter.id}_${Date.now()}`);
    fs.mkdirSync(framesDir, { recursive: true });
    let lastPct = -1;
    try {
      await renderFrames({
        composition,
        serveUrl,
        outputDir: framesDir,
        inputProps,
        concurrency,
        imageFormat: 'jpeg',
        jpegQuality: 92,
        frameRange,
        ...commonBrowserOpts,
        onStart: () => {},
        onFrameUpdate: (rendered) => {
          const pct = Math.floor((rendered / Math.max(1, totalRenderFrames)) * 100);
          if (pct >= lastPct + 10) {
            lastPct = pct;
            console.error(`[v5-renderer] ${inputProps.chapter.id}: ${pct}% (${rendered}/${totalRenderFrames})`);
          }
        },
      });

      const files = fs
        .readdirSync(framesDir)
        .filter((f) => f.endsWith('.jpeg') || f.endsWith('.jpg'))
        .sort();
      if (files.length === 0) {
        throw new Error(`renderFrames produced 0 frames in ${framesDir}`);
      }
      const listFile = path.join(framesDir, 'frames.txt');
      const frameDur = (1 / composition.fps).toFixed(6);
      const listBody =
        files.map((f) => `file '${path.join(framesDir, f).replace(/'/g, "'\\''")}'\nduration ${frameDur}`).join('\n') +
        `\nfile '${path.join(framesDir, files[files.length - 1]).replace(/'/g, "'\\''")}'\n`;
      fs.writeFileSync(listFile, listBody, 'utf-8');

      const ffmpeg = findLocalFfmpeg();
      execFileSync(
        ffmpeg,
        [
          '-y',
          '-hide_banner',
          '-loglevel',
          'error',
          '-f',
          'concat',
          '-safe',
          '0',
          '-i',
          listFile,
          '-fps_mode',
          'cfr',
          '-r',
          String(composition.fps),
          '-c:v',
          'libx264',
          '-preset',
          'veryfast',
          '-crf',
          String(crf),
          '-pix_fmt',
          'yuv420p',
          '-movflags',
          '+faststart',
          outputPath,
        ],
        { stdio: 'pipe' },
      );
    } finally {
      fs.rmSync(framesDir, { recursive: true, force: true });
    }
  } else {
    await renderMedia({
      composition,
      serveUrl,
      codec: 'h264',
      pixelFormat: 'yuv420p',
      crf,
      outputLocation: outputPath,
      inputProps,
      muted: true,
      concurrency,
      imageFormat: 'jpeg',
      jpegQuality: 92,
      ...(frameRange ? { frameRange } : {}),
      ...commonBrowserOpts,
      onProgress: ({ progress }) => {
        const pct = Math.round(progress * 100);
        if (pct % 20 === 0) {
          console.error(`[v5-renderer] ${inputProps.chapter.id}: ${pct}%`);
        }
      },
    });
  }

  const elapsedSec = ((Date.now() - t0) / 1000).toFixed(2);
  console.log(
    JSON.stringify({
      ok: true,
      mode: 'render',
      chapterId: inputProps.chapter.id,
      frames: totalRenderFrames,
      fps: composition.fps,
      elapsedSec: Number(elapsedSec),
      effectiveFps: Number((totalRenderFrames / Math.max(0.1, Number(elapsedSec))).toFixed(2)),
      outputPath,
    }),
  );
}

main().catch((err) => {
  console.error('[v5-renderer] ERROR:', err);
  process.exit(1);
});
