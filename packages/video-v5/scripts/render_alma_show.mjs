#!/usr/bin/env node
/**
 * Dedicated Remotion renderer for the Alma Resort Cam Ranh 32:9 Stage LED Show.
 * Supports:
 *   --mode stills   : Render 12 keyframe QA stills across all 5 acts in ~15s!
 *   --mode draft    : Fast 1280x360 @ 24fps draft video with audio for full self-watch!
 *   --mode master   : Full broadcast 3840x1080 @ 30fps H.264 High Profile + 256k AAC audio!
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { openBrowser, renderFrames, renderStill, selectComposition } from '@remotion/renderer';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PKG_ROOT = path.resolve(__dirname, '..');
const REPO_ROOT = path.resolve(PKG_ROOT, '..', '..');
const ASSETS_DIR = path.join(REPO_ROOT, 'projects', 'alma_resort_stage_show', 'assets');
const OUT_DIR = path.join(REPO_ROOT, 'exports', 'alma_resort_stage_show');

function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k.startsWith('--')) {
      const key = k.slice(2);
      const next = argv[i + 1];
      if (!next || next.startsWith('--')) args[key] = true;
      else {
        args[key] = next;
        i++;
      }
    }
  }
  return args;
}

function findFfmpeg() {
  for (const c of [path.join(os.homedir(), '.local', 'bin', 'ffmpeg'), '/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg', 'ffmpeg']) {
    if (c === 'ffmpeg' || fs.existsSync(c)) return c;
  }
  return 'ffmpeg';
}

const MIME = {
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
};

async function startAssetServer(fileMap) {
  const server = http.createServer((req, res) => {
    const id = decodeURIComponent((req.url || '').split('?')[0].replace(/^\/media\//, ''));
    const fp = fileMap.get(id);
    if (!fp || !fs.existsSync(fp)) {
      res.writeHead(404);
      res.end('Not found');
      return;
    }
    const ext = path.extname(fp).toLowerCase();
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Content-Type', MIME[ext] || 'application/octet-stream');
    res.setHeader('Content-Length', fs.statSync(fp).size);
    fs.createReadStream(fp).pipe(res);
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  return { server, baseUrl: `http://127.0.0.1:${server.address().port}/media` };
}

async function main() {
  const args = parseArgs(process.argv);
  const mode = String(args.mode || 'stills');
  const concurrency = Number(args.concurrency || 4);
  fs.mkdirSync(OUT_DIR, { recursive: true });

  const localFiles = {
    earthNight: path.join(ASSETS_DIR, 'earth_night_stage.jpg'),
    almaEmblemWhiteNeon: path.join(ASSETS_DIR, 'alma_emblem_white_neon.png'),
    satZ06: path.join(ASSETS_DIR, 'sat_graded', 'z06_vietnam.jpg'),
    satZ08: path.join(ASSETS_DIR, 'sat_graded', 'z08_central_vn.jpg'),
    satZ10: path.join(ASSETS_DIR, 'sat_graded', 'z10_khanhhoa.jpg'),
    satZ12: path.join(ASSETS_DIR, 'sat_graded', 'z12_camranh.jpg'),
    satZ15: path.join(ASSETS_DIR, 'sat_graded', 'z15_baidai.jpg'),
    satZ17: path.join(ASSETS_DIR, 'sat_graded', 'z17_alma.jpg'),
    satZ18: path.join(ASSETS_DIR, 'sat_graded', 'z18_alma_close.jpg'),
  };

  for (const [k, fp] of Object.entries(localFiles)) {
    if (!fs.existsSync(fp)) throw new Error(`Missing required asset ${k}: ${fp}`);
  }

  const fileMap = new Map();
  const { server, baseUrl } = await startAssetServer(fileMap);
  const mediaUrls = {};
  for (const [k, fp] of Object.entries(localFiles)) {
    const id = `${k}${path.extname(fp)}`;
    fileMap.set(id, fp);
    mediaUrls[k] = `${baseUrl}/${id}`;
  }

  console.error(`[alma-render] Bundling Remotion project...`);
  const serveUrl = await bundle({
    entryPoint: path.join(PKG_ROOT, 'src', 'index.ts'),
    onProgress: () => {},
  });

  const browser = await openBrowser('chrome');

  const browserOpts = {
    puppeteerInstance: browser,
  };

  try {
    const fps = mode === 'draft' ? 24 : 30;
    const scale = mode === 'draft' ? 1 / 3 : mode === 'stills' ? 0.5 : 1.0;
    const inputProps = {
      fps,
      width: 3840,
      height: 1080,
      durationSec: 79.5,
      mediaUrls,
    };

    const composition = await selectComposition({
      serveUrl,
      id: 'AlmaStageShow',
      inputProps,
      ...browserOpts,
    });

    if (mode === 'stills') {
      const stillsDir = path.join(OUT_DIR, 'qa_stills');
      fs.mkdirSync(stillsDir, { recursive: true });
      const timestamps = [
        ['01_portals_explosive', 4.82],
        ['02_earth_vietnam_neon', 30.8],
        ['03_sat_vietnam_neon', 33.8],
        ['04_sat_khanhhoa_neon', 37.2],
        ['05_sat_camranh', 40.0],
        ['06_sat_alma_neon', 43.1],
        ['07_txt_trio_cumul', 52.8],
        ['08_txt_logo_first', 54.4],
        ['09_txt_logo_alma_trio', 56.2],
        ['10_txt_logo_alma_tag', 60.2],
        ['11_welcome_clean', 76.5],
      ];
      const filter = args.filter ? String(args.filter).split(',') : null;
      for (const [label, sec] of timestamps) {
        if (filter && !filter.some((f) => label.includes(f))) continue;
        const frame = Math.min(composition.durationInFrames - 1, Math.round(sec * fps));
        const outPng = path.join(stillsDir, `${label}.png`);
        await renderStill({
          composition,
          serveUrl,
          output: outPng,
          frame,
          inputProps,
          imageFormat: 'png',
          scale,
          ...browserOpts,
        });
        console.error(`[alma-render] Still saved -> ${label}.png (t=${sec}s)`);
      }
      console.log(JSON.stringify({ ok: true, mode, stillsDir }));
    } else {
      const isDraft = mode === 'draft';
      const outMp4 = path.join(
        OUT_DIR,
        isDraft ? 'alma_resort_stage_show_draft.mp4' : 'alma_resort_stage_show_3840x1080.mp4',
      );
      const framesDir = path.join(OUT_DIR, `.frames_${mode}_${Date.now()}`);
      fs.mkdirSync(framesDir, { recursive: true });
      const t0 = Date.now();
      let lastPct = -1;
      try {
        console.error(
          `[alma-render] Rendering ${composition.durationInFrames} frames (${Math.round(3840 * scale)}x${Math.round(1080 * scale)} @ ${fps}fps, concurrency=${concurrency})...`,
        );
        const { assetsInfo } = await renderFrames({
          composition,
          serveUrl,
          outputDir: framesDir,
          inputProps,
          concurrency,
          scale,
          imageFormat: 'jpeg',
          jpegQuality: isDraft ? 86 : 95,
          ...browserOpts,
          onStart: () => {},
          onFrameUpdate: (rendered) => {
            const pct = Math.floor((rendered / composition.durationInFrames) * 100);
            if (pct >= lastPct + 10) {
              lastPct = pct;
              const elapsed = ((Date.now() - t0) / 1000).toFixed(1);
              console.error(`[alma-render] ${pct}% (${rendered}/${composition.durationInFrames}) [${elapsed}s]`);
            }
          },
        });

        const ffmpeg = findFfmpeg();
        const audioPath = path.join(ASSETS_DIR, 'alma_show_audio.wav');
        console.error(`[alma-render] Muxing video + clean mastered audio -> ${outMp4}`);
        execFileSync(
          ffmpeg,
          [
            '-y',
            '-hide_banner',
            '-loglevel',
            'error',
            '-framerate',
            String(fps),
            '-start_number',
            String(assetsInfo.firstFrameIndex),
            '-i',
            assetsInfo.imageSequenceName,
            '-i',
            audioPath,
            '-frames:v',
            String(composition.durationInFrames),
            '-c:v',
            'libx264',
            '-preset',
            isDraft ? 'veryfast' : 'medium',
            '-crf',
            isDraft ? '21' : '16',
            '-pix_fmt',
            'yuv420p',
            '-c:a',
            'aac',
            '-b:a',
            '256k',
            '-shortest',
            '-movflags',
            '+faststart',
            outMp4,
          ],
          { stdio: 'pipe' },
        );
      } finally {
        fs.rmSync(framesDir, { recursive: true, force: true });
      }
      const elapsedSec = Number(((Date.now() - t0) / 1000).toFixed(1));
      console.log(JSON.stringify({ ok: true, mode, outMp4, elapsedSec }));
    }
  } finally {
    await browser.close({ silent: false });
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
