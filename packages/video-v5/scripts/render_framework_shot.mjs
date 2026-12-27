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
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { openBrowser, renderFrames, renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PKG_ROOT = path.resolve(__dirname, '..');

function rendererRevision() {
  const hash = createHash('sha256');
  const add = (file) => {
    if (!fs.existsSync(file)) return;
    const stat = fs.statSync(file);
    if (stat.isDirectory()) {
      for (const name of fs.readdirSync(file).sort()) {
        if (name !== '.DS_Store') add(path.join(file, name));
      }
    } else if (stat.isFile()) {
      hash.update(path.relative(PKG_ROOT, file));
      hash.update('\0');
      hash.update(fs.readFileSync(file));
      hash.update('\0');
    }
  };
  for (const file of [
    'src', 'public', 'package.json', 'tsconfig.json', 'scripts/render_framework_shot.mjs',
    'package-lock.json', '../../package.json', '../../package-lock.json', '../../pnpm-lock.yaml',
    '../../yarn.lock', '../../bun.lock',
  ]) add(path.join(PKG_ROOT, file));
  return hash.digest('hex');
}

function latestSourceMtime() {
  const newest = (file) => {
    if (!fs.existsSync(file)) return 0;
    const stat = fs.statSync(file);
    if (!stat.isDirectory()) return stat.mtimeMs;
    return fs.readdirSync(file).reduce(
      (latest, name) => name === '.DS_Store' ? latest : Math.max(latest, newest(path.join(file, name))),
      stat.mtimeMs,
    );
  };
  return Math.max(...['src', 'public', 'package.json'].map((file) => newest(path.join(PKG_ROOT, file))));
}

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
  // Prefer Remotion's own downloaded chrome-headless-shell (return null so @remotion/renderer uses it natively;
  // avoids macOS < 15 full Google Chrome.app ANGLE GPU tile-drop corruption!).
  if (fs.existsSync(path.join(PKG_ROOT, 'node_modules', '.remotion', 'chrome-headless-shell'))) {
    return null;
  }
  const candidates = [
    // Playwright headless shell / Chromium is rock-solid on macOS 13 with zero GUI stalls
    '/Users/will/Library/Caches/ms-playwright/chromium_headless_shell-1148/chrome-mac/headless_shell',
    '/Users/will/Library/Caches/ms-playwright/chromium-1148/chrome-mac/Chromium.app/Contents/MacOS/Chromium',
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

function ensureChromiumWebm(absPath) {
  const ext = path.extname(absPath).toLowerCase();
  if (ext !== '.mp4' && ext !== '.mov') return absPath;
  const webmPath = `${absPath}.chromium.v2.webm`;
  const srcStat = fs.statSync(absPath);
  if (fs.existsSync(webmPath)) {
    const dstStat = fs.statSync(webmPath);
    if (dstStat.size > 10_000 && dstStat.mtimeMs >= srcStat.mtimeMs) {
      return webmPath;
    }
  }
  const ffmpeg = findLocalFfmpeg();
  const tmpWebm = `${webmPath}.tmp.webm`;
  console.error(`[v7-shot] Transcoding all-keyframe Chromium WebM proxy -> ${path.basename(webmPath)}`);
  execFileSync(
    ffmpeg,
    [
      '-y',
      '-v',
      'error',
      '-i',
      absPath,
      '-an',
      '-c:v',
      'libvpx',
      '-crf',
      '10',
      '-b:v',
      '8M',
      '-deadline',
      'realtime',
      '-cpu-used',
      '4',
      '-g',
      '1',
      '-pix_fmt',
      'yuv420p',
      tmpWebm,
    ],
    { stdio: 'pipe' },
  );
  fs.renameSync(tmpWebm, webmPath);
  return webmPath;
}

function ensureVideoPoster(absPath) {
  const ext = path.extname(absPath).toLowerCase();
  if (ext !== '.mp4' && ext !== '.mov' && ext !== '.webm') return null;
  const posterPath = `${absPath}.poster.jpg`;
  const srcStat = fs.statSync(absPath);
  if (fs.existsSync(posterPath)) {
    const dstStat = fs.statSync(posterPath);
    if (dstStat.size > 4_000 && dstStat.mtimeMs >= srcStat.mtimeMs) {
      return posterPath;
    }
  }
  const ffmpeg = findLocalFfmpeg();
  const tmpPoster = `${posterPath}.tmp.jpg`;
  execFileSync(
    ffmpeg,
    ['-y', '-v', 'error', '-ss', '0.04', '-i', absPath, '-frames:v', '1', '-q:v', '2', tmpPoster],
    { stdio: 'pipe' },
  );
  fs.renameSync(tmpPoster, posterPath);
  return posterPath;
}

function hydrateLocalMediaUrls(inputProps, fileTable, baseUrl, useWebmProxy = false) {
  const out = structuredClone(inputProps);
  const mediaPaths = out.mediaPaths || {};
  const mediaUrls = { ...(out.mediaUrls || {}) };
  for (const [key, localPath] of Object.entries(mediaPaths)) {
    if (!localPath) continue;
    const origAbs = path.resolve(String(localPath));
    if (fs.existsSync(origAbs)) {
      const posterAbs = ensureVideoPoster(origAbs);
      if (posterAbs && fs.existsSync(posterAbs)) {
        const pid = `${key}__poster_${Buffer.from(posterAbs).toString('base64url').slice(-16)}.jpg`;
        fileTable.set(pid, posterAbs);
        mediaUrls[`${key}__poster`] = `${baseUrl}/${encodeURIComponent(pid)}`;
      }
      const abs = useWebmProxy ? ensureChromiumWebm(origAbs) : origAbs;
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
      scale,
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
      const { assetsInfo } = await renderFrames({
        composition,
        serveUrl,
        outputDir: framesDir,
        inputProps: rawProps,
        concurrency,
        scale,
        imageFormat: 'jpeg',
        jpegQuality: scale < 1 ? 88 : 94,
        ...commonBrowserOpts,
        onStart: () => {},
        onFrameUpdate: () => {},
      });
      const ffmpeg = findLocalFfmpeg();
      execFileSync(
        ffmpeg,
        [
          '-y',
          '-hide_banner',
          '-loglevel',
          'error',
          '-framerate',
          String(composition.fps),
          '-start_number',
          String(assetsInfo.firstFrameIndex),
          '-i',
          assetsInfo.imageSequenceName,
          '-frames:v',
          String(totalFrames),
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
      const { assetsInfo } = await renderFrames({
        composition,
        serveUrl,
        outputDir: framesDir,
        inputProps: rawProps,
        concurrency,
        scale,
        imageFormat: 'jpeg',
        jpegQuality: scale < 1 ? 88 : 94,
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

      // Assign timestamps at the composition frame rate before encoding the image sequence.
      const ffmpeg = findLocalFfmpeg();
      execFileSync(
        ffmpeg,
        [
          '-y',
          '-hide_banner',
          '-loglevel',
          'error',
          '-framerate',
          String(composition.fps),
          '-start_number',
          String(assetsInfo.firstFrameIndex),
          '-i',
          assetsInfo.imageSequenceName,
          '-frames:v',
          String(totalFrames),
          '-c:v',
          'libx264',
          '-preset',
          scale >= 1 ? 'fast' : 'veryfast',
          '-crf',
          String(scale >= 1 ? Math.min(15, crf) : Math.min(19, crf)),
          '-pix_fmt',
          'yuv420p',
          '-color_range',
          'tv',
          '-colorspace',
          'bt709',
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
      jpegQuality: scale < 1 ? 88 : 94,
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
  const mode = args.mode || 'render';
  const revision = rendererRevision();
  if (mode === 'revision') {
    console.log(JSON.stringify({ rendererRevision: revision }));
    return;
  }
  if (args['expected-revision'] && args['expected-revision'] !== revision) {
    throw new Error('Renderer sources changed after shot planning. Retry with the current revision.');
  }
  const bundleDir = path.resolve(args['bundle-dir'] || path.join(PKG_ROOT, '.remotion-bundle-v7', revision));
  const rawConcurrency = Number(args.concurrency || 2);
  // Auto-cap concurrency to 2 on <= 8GB RAM hosts so headless Chromium never thrashes macOS SSD swap!
  const isLowRamHost = os.totalmem() <= 9 * 1024 * 1024 * 1024;
  const concurrency = isLowRamHost ? Math.min(rawConcurrency, 2) : rawConcurrency;
  const crf = Number(args.crf || 19);
  const scale = Number(args.scale || 1);
  const glMode = args.gl === 'null' ? null : (args.gl || 'angle');
  const entryPoint = path.join(PKG_ROOT, 'src', 'index.ts');

  let serveUrl = bundleDir;
  const revisionPath = path.join(bundleDir, '.renderer-revision');
  const indexPath = path.join(bundleDir, 'index.html');
  const currentBundle = fs.existsSync(indexPath) &&
    fs.statSync(indexPath).mtimeMs >= latestSourceMtime() &&
    fs.existsSync(revisionPath) && fs.readFileSync(revisionPath, 'utf8') === revision;
  if (mode === 'bundle' || !currentBundle || args.rebundle) {
    fs.rmSync(revisionPath, { force: true });
    console.error(`[v7-shot] Bundling Remotion Framework v7.0 -> ${bundleDir}`);
    serveUrl = await bundle({
      entryPoint,
      outDir: bundleDir,
      publicDir: path.join(PKG_ROOT, 'public'),
      onProgress: (p) => {
        if (p % 25 === 0) console.error(`[v7-shot] bundle ${p}%`);
      },
    });
    if (rendererRevision() !== revision) {
      throw new Error('Renderer sources changed during bundling. Retry the render.');
    }
    fs.writeFileSync(revisionPath, revision);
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

  const useWebmProxy = !browserExecutable || !browserExecutable.includes('Google Chrome');

  const fileTable = new Map();
  const { server, baseUrl } = await startMediaServer(fileTable);
  let stillBrowser;

  try {
    if (args.batch) {
      const jobs = JSON.parse(fs.readFileSync(args.batch, 'utf-8'));
      if (jobs.length && jobs.every((job) => (job.mode || mode) === 'still')) {
        stillBrowser = await openBrowser('chrome', {
          browserExecutable,
          chromiumOptions: commonBrowserOpts.chromiumOptions,
        });
      }
      const batchBrowserOpts = stillBrowser
        ? { ...commonBrowserOpts, puppeteerInstance: stillBrowser }
        : commonBrowserOpts;
      const results = [];
      for (const job of jobs) {
        const hydrated = hydrateLocalMediaUrls(job.props, fileTable, baseUrl, useWebmProxy);
        const res = await renderOneShot({
          serveUrl,
          rawProps: hydrated,
          outputPath: job.output,
          crf: Number(job.crf ?? crf),
          concurrency,
          commonBrowserOpts: batchBrowserOpts,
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
    const hydrated = hydrateLocalMediaUrls(raw, fileTable, baseUrl, useWebmProxy);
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
    try {
      await stillBrowser?.close({ silent: true });
    } finally {
      server.close();
    }
  }
}

main().catch((err) => {
  console.error('[v7-shot] ERROR:', err);
  process.exit(1);
});
