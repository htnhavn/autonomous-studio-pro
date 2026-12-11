#!/usr/bin/env node
/**
 * @file render_framework_shot.mjs
 * @description Autonomous Studio Framework v7.0 — Atomic Per-Shot Remotion Renderer.
 *
 * Features:
 *   - Supports rendering a single shot (`--props <json> --output <mp4>`) OR a batch manifest
 *     (`--batch <json>`) reusing one bundle + one local HTTP Range media server across all shots.
 *   - Serves local workspace assets (PNG/JPG/MP4/WebM) over an ephemeral 127.0.0.1 HTTP server
 *     with `Accept-Ranges: bytes` (`206 Partial Content`) so `<Video>` and `<Img>` stream fast
 *     in headless Chromium without bloating JSON props with base64 strings.
 *   - Cross-OS safe: automatically uses `renderFrames()` + local FFmpeg (`-fps_mode cfr`) on
 *     macOS < 15 (Darwin < 24) and `renderMedia()` on macOS 15+ / Windows / Linux.
 */

import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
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
  const major = Number(os.release().split('.')[0] || '0');
  return major < 24;
}

function findLocalChromium() {
  const candidates = [
    // Playwright headless shell / Chromium is rock-solid on macOS 13 with zero GUI stalls
    // (real video footage uses the 75x faster hybrid FFmpeg compositor, so H.264 in Chromium is not needed)
    '/Users/will/Library/Caches/ms-playwright/chromium-1148/chrome-mac/Chromium.app/Contents/MacOS/Chromium',
    '/Users/will/Library/Caches/ms-playwright/chromium_headless_shell-1148/chrome-mac/headless_shell',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return null;
}

const MIME_MAP = {
  '.mp4': 'video/mp4',
  '.webm': 'video/webm',
  '.mov': 'video/quicktime',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.svg': 'image/svg+xml',
};

/**
 * Start ephemeral local HTTP server mapping media IDs -> absolute local file paths
 * with full HTTP Range (`206 Partial Content`) support for Chromium `<Video>` seeking.
 */
async function startMediaServer(fileTable) {
  const server = http.createServer((req, res) => {
    const urlPath = (req.url || '').split('?')[0];
    const id = decodeURIComponent(urlPath.replace(/^\/media\//, ''));
    const filePath = fileTable.get(id);
    if (!filePath || !fs.existsSync(filePath)) {
      res.writeHead(404);
      res.end('Not found');
      return;
    }

    const stat = fs.statSync(filePath);
    const ext = path.extname(filePath).toLowerCase();
    const contentType = MIME_MAP[ext] || 'application/octet-stream';
    const total = stat.size;
    const range = req.headers.range;

    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Accept-Ranges', 'bytes');

    if (range) {
      const m = /bytes=(\d+)-(\d*)/.exec(range);
      if (m) {
        const start = parseInt(m[1], 10);
        const end = m[2] ? Math.min(parseInt(m[2], 10), total - 1) : total - 1;
        res.writeHead(206, {
          'Content-Range': `bytes ${start}-${end}/${total}`,
          'Content-Length': end - start + 1,
          'Content-Type': contentType,
        });
        fs.createReadStream(filePath, { start, end }).pipe(res);
        return;
      }
    }

    res.writeHead(200, {
      'Content-Length': total,
      'Content-Type': contentType,
    });
    fs.createReadStream(filePath).pipe(res);
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  return { server, baseUrl: `http://127.0.0.1:${port}/media` };
}

function hydrateLocalMediaUrls(inputProps, fileTable, baseUrl) {
  const out = structuredClone(inputProps);
  const mediaPaths = out.mediaPaths || {};
  const mediaUrls = { ...(out.mediaUrls || {}) };
  for (const [key, localPath] of Object.entries(mediaPaths)) {
    if (!localPath) continue;
    const abs = path.resolve(String(localPath));
    if (fs.existsSync(abs)) {
      const id = `${key}_${Buffer.from(abs).toString('base64url').slice(-16)}${path.extname(abs)}`;
      fileTable.set(id, abs);
      mediaUrls[key] = `${baseUrl}/${encodeURIComponent(id)}`;
    }
  }
  out.mediaUrls = mediaUrls;
  delete out.mediaPaths;

  // Hydrate inline SVG markups (for deterministic SMIL scrubbing via SVGSVGElement.setCurrentTime)
  const svgPaths = out.svgPaths || {};
  const svgMarkups = { ...(out.svgMarkups || {}) };
  for (const [key, localPath] of Object.entries(svgPaths)) {
    if (!localPath) continue;
    const abs = path.resolve(String(localPath));
    if (fs.existsSync(abs)) {
      svgMarkups[key] = fs.readFileSync(abs, 'utf-8');
    }
  }
  out.svgMarkups = svgMarkups;
  delete out.svgPaths;

  // Hydrate Lottie JSON animation payloads for @remotion/lottie
  const lottiePaths = out.lottiePaths || {};
  const lottieAssets = { ...(out.lottieAssets || {}) };
  for (const [key, localPath] of Object.entries(lottiePaths)) {
    if (!localPath) continue;
    const abs = path.resolve(String(localPath));
    if (fs.existsSync(abs)) {
      lottieAssets[key] = JSON.parse(fs.readFileSync(abs, 'utf-8'));
    }
  }
  out.lottieAssets = lottieAssets;
  delete out.lottiePaths;

  return out;
}

async function renderOneShot({ serveUrl, rawProps, outputPath, crf, concurrency, commonBrowserOpts, mode, probeFrame, transparent, scale = 1 }) {
  const shotId = rawProps.shot?.shotId || 'shot';
  const composition = await selectComposition({
    serveUrl,
    id: 'FrameworkShot',
    inputProps: rawProps,
    ...commonBrowserOpts,
  });

  fs.mkdirSync(path.dirname(outputPath), { recursive: true });

  if (mode === 'still') {
    const f = Math.min(composition.durationInFrames - 1, Math.max(0, Number(probeFrame ?? Math.floor(composition.durationInFrames * 0.55))));
    await renderStill({
      composition,
      serveUrl,
      output: outputPath,
      frame: f,
      inputProps: rawProps,
      imageFormat: 'png',
      ...commonBrowserOpts,
    });
    return { ok: true, shotId, mode: 'still', frame: f, outputPath };
  }

  const t0 = Date.now();
  const totalFrames = composition.durationInFrames;

  if (transparent) {
    // Fast transparent RGBA PNG sequence -> ProRes 4444 / PNG-in-MOV alpha overlay stream for hybrid footage compositing
    const framesDir = path.join(path.dirname(outputPath), `.alpha_${shotId}_${Date.now()}`);
    fs.mkdirSync(framesDir, { recursive: true });
    try {
      await renderFrames({
        composition,
        serveUrl,
        outputDir: framesDir,
        inputProps: rawProps,
        concurrency,
        scale,
        imageFormat: 'png',
        ...commonBrowserOpts,
        onStart: () => {},
        onFrameUpdate: () => {},
      });
      const files = fs
        .readdirSync(framesDir)
        .filter((f) => f.endsWith('.png'))
        .sort();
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
          'qtrle',
          '-pix_fmt',
          'argb',
          outputPath,
        ],
        { stdio: 'pipe' },
      );
    } finally {
      fs.rmSync(framesDir, { recursive: true, force: true });
    }
    const elapsedSec = Number(((Date.now() - t0) / 1000).toFixed(2));
    return { ok: true, shotId, mode: 'alpha-overlay', frames: totalFrames, elapsedSec, outputPath };
  }

  if (needsNativeFfmpegPath()) {
    const framesDir = path.join(path.dirname(outputPath), `.frames_${shotId}_${Date.now()}`);
    fs.mkdirSync(framesDir, { recursive: true });
    let lastPct = -1;
    try {
      await renderFrames({
        composition,
        serveUrl,
        outputDir: framesDir,
        inputProps: rawProps,
        concurrency,
        scale,
        imageFormat: 'jpeg',
        jpegQuality: scale < 1 ? 86 : 92,
        ...commonBrowserOpts,
        onStart: () => {},
        onFrameUpdate: (rendered) => {
          const pct = Math.floor((rendered / Math.max(1, totalFrames)) * 100);
          if (pct >= lastPct + 25) {
            lastPct = pct;
            console.error(`[v7-shot] ${shotId}: ${pct}% (${rendered}/${totalFrames})`);
          }
        },
      });

      const files = fs
        .readdirSync(framesDir)
        .filter((f) => f.endsWith('.jpeg') || f.endsWith('.jpg'))
        .sort();
      if (files.length === 0) {
        throw new Error(`renderFrames produced 0 frames for ${shotId}`);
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
      inputProps: rawProps,
      muted: true,
      concurrency,
      imageFormat: 'jpeg',
      jpegQuality: 92,
      ...commonBrowserOpts,
    });
  }

  const elapsedSec = Number(((Date.now() - t0) / 1000).toFixed(2));
  return {
    ok: true,
    shotId,
    frames: totalFrames,
    fps: composition.fps,
    elapsedSec,
    effectiveFps: Number((totalFrames / Math.max(0.1, elapsedSec)).toFixed(2)),
    outputPath,
  };
}

async function main() {
  const args = parseArgs(process.argv);
  const mode = args.mode || 'render'; // 'bundle' | 'render' | 'still'
  const bundleDir = path.resolve(args['bundle-dir'] || path.join(PKG_ROOT, '.remotion-bundle-v7'));
  const concurrency = Number(args.concurrency || 4);
  const crf = Number(args.crf || 19);
  const scale = Number(args.scale || 1);
  const glMode = args.gl || 'angle';
  const entryPoint = path.join(PKG_ROOT, 'src', 'index.ts');

  let serveUrl = bundleDir;
  if (mode === 'bundle' || !fs.existsSync(path.join(bundleDir, 'index.html')) || args.rebundle) {
    console.error(`[v7-shot] Bundling Remotion Framework v7.0 -> ${bundleDir}`);
    serveUrl = await bundle({
      entryPoint,
      outDir: bundleDir,
      onProgress: (p) => {
        if (p % 25 === 0) console.error(`[v7-shot] bundle ${p}%`);
      },
    });
    if (mode === 'bundle') {
      console.log(JSON.stringify({ ok: true, bundleDir: serveUrl }));
      return;
    }
  }

  const browserExecutable = args['browser-executable'] || findLocalChromium();
  const commonBrowserOpts = {
    ...(browserExecutable ? { browserExecutable } : {}),
    chromiumOptions: { gl: glMode },
    timeoutInMilliseconds: 60000,
  };

  const fileTable = new Map();
  const { server, baseUrl } = await startMediaServer(fileTable);

  try {
    if (args.batch) {
      const jobs = JSON.parse(fs.readFileSync(args.batch, 'utf-8'));
      const results = [];
      for (const job of jobs) {
        const hydrated = hydrateLocalMediaUrls(job.props, fileTable, baseUrl);
        const res = await renderOneShot({
          serveUrl,
          rawProps: hydrated,
          outputPath: job.output,
          crf: Number(job.crf ?? crf),
          concurrency,
          commonBrowserOpts,
          mode: job.mode || mode,
          probeFrame: job.frame,
          transparent: Boolean(job.transparent),
          scale: Number(job.scale ?? scale),
        });
        results.push(res);
      }
      console.log(JSON.stringify({ ok: true, results }, null, 2));
      return;
    }

    if (!args.props || !fs.existsSync(args.props)) {
      throw new Error(`Missing --props JSON file: ${args.props}`);
    }
    if (!args.output) {
      throw new Error('Missing --output path');
    }
    const raw = JSON.parse(fs.readFileSync(args.props, 'utf-8'));
    const hydrated = hydrateLocalMediaUrls(raw, fileTable, baseUrl);
    const res = await renderOneShot({
      serveUrl,
      rawProps: hydrated,
      outputPath: args.output,
      crf,
      concurrency,
      commonBrowserOpts,
      mode,
      probeFrame: args.frame,
    });
    console.log(JSON.stringify(res, null, 2));
  } finally {
    server.close();
  }
}

main().catch((err) => {
  console.error('[v7-shot] ERROR:', err);
  process.exit(1);
});
