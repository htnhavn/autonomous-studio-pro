#!/usr/bin/env node
/**
 * Zero-dependency Node 24 Chrome DevTools Protocol (CDP) real webpage capture.
 * Replaces fake HTML press-cards with genuine publication screenshots + pixel-exact
 * normalized [0..1] DOM text highlight bounding boxes for RealEvidence / TiltedDocumentSpotlight.
 *
 * Usage:
 *   node scripts/core/media_sourcing/chromium_capture.mjs \
 *     --url "https://en.wikipedia.org/wiki/Submarine_communications_cable" \
 *     --out "/abs/path/capture.png" \
 *     --focus "99%" \
 *     --highlight "99% of intercontinental" \
 *     --width 1600 --height 1000
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

function parseArgs(argv) {
  const out = { highlights: [] };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k === '--highlight' && argv[i + 1]) {
      out.highlights.push(argv[++i]);
    } else if (k.startsWith('--')) {
      const name = k.slice(2);
      const next = argv[i + 1];
      if (!next || next.startsWith('--')) out[name] = true;
      else {
        out[name] = next;
        i++;
      }
    }
  }
  return out;
}

function findLocalChromium() {
  const cacheDir = path.join(os.homedir(), 'Library', 'Caches', 'ms-playwright');
  if (fs.existsSync(cacheDir)) {
    const dirs = fs.readdirSync(cacheDir).filter((d) => d.startsWith('chromium-')).sort().reverse();
    for (const d of dirs) {
      const cands = [
        path.join(cacheDir, d, 'chrome-mac', 'Chromium.app', 'Contents', 'MacOS', 'Chromium'),
        path.join(cacheDir, d, 'chrome-mac-arm64', 'Chromium.app', 'Contents', 'MacOS', 'Chromium'),
        path.join(cacheDir, d, 'chrome-linux', 'chrome'),
      ];
      for (const c of cands) {
        if (fs.existsSync(c)) return c;
      }
    }
  }
  const sys = [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
  ];
  for (const s of sys) {
    if (fs.existsSync(s)) return s;
  }
  throw new Error('No Chromium/Chrome binary found for web capture');
}

class CDPClient {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
  }
  async connect() {
    this.ws = new WebSocket(this.wsUrl);
    await new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', reject, { once: true });
    });
    this.ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(String(ev.data));
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
        else resolve(msg.result);
      } else if (msg.method && this.listeners.has(msg.method)) {
        for (const fn of this.listeners.get(msg.method)) fn(msg.params);
      }
    });
  }
  on(method, fn) {
    if (!this.listeners.has(method)) this.listeners.set(method, []);
    this.listeners.get(method).push(fn);
  }
  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    try { this.ws?.close(); } catch {}
  }
}

async function launchChromium(binary, width, height) {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-cdp-'));
  const proc = spawn(
    binary,
    [
      '--headless=new',
      '--disable-gpu',
      '--no-sandbox',
      '--disable-dev-shm-usage',
      '--disable-blink-features=AutomationControlled',
      `--window-size=${width},${height}`,
      '--remote-debugging-port=0',
      `--user-data-dir=${userDataDir}`,
      'about:blank',
    ],
    { stdio: ['ignore', 'ignore', 'pipe'] },
  );

  const wsBrowserUrl = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Timed out waiting for Chromium DevTools port')), 20000);
    let buf = '';
    proc.stderr.on('data', (chunk) => {
      buf += chunk.toString();
      const m = buf.match(/DevTools listening on (ws:\/\/[^\s]+)/);
      if (m) {
        clearTimeout(timer);
        resolve(m[1]);
      }
    });
    proc.on('exit', (code) => {
      clearTimeout(timer);
      reject(new Error(`Chromium exited early with code ${code}: ${buf.slice(-400)}`));
    });
  });

  const port = new URL(wsBrowserUrl).port;
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const pageTarget = targets.find((t) => t.type === 'page') || targets[0];
  if (!pageTarget?.webSocketDebuggerUrl) {
    proc.kill('SIGKILL');
    throw new Error('Could not obtain page target WebSocket URL');
  }
  return { proc, userDataDir, pageWsUrl: pageTarget.webSocketDebuggerUrl };
}

async function main() {
  const args = parseArgs(process.argv);
  if (!args.url || !args.out) {
    throw new Error('Required: --url <url> --out <pngPath>');
  }
  const width = Number(args.width || 1040);
  const height = Number(args.height || 540);
  const dpr = Number(args.dpr || 2);
  const articleMode = args['full-page'] ? false : true;
  const timeoutMs = Number(args.timeout || 25000);
  const focusText = String(args.focus || '');
  const highlights = args.highlights.length ? args.highlights : (focusText ? [focusText] : []);

  const binary = findLocalChromium();
  const { proc, userDataDir, pageWsUrl } = await launchChromium(binary, width, height);
  const client = new CDPClient(pageWsUrl);

  try {
    await client.connect();
    await client.send('Page.enable');
    await client.send('Runtime.enable');
    await client.send('Network.enable');
    await client.send('Network.setUserAgentOverride', {
      userAgent:
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    });
    await client.send('Emulation.setDeviceMetricsOverride', {
      width,
      height,
      deviceScaleFactor: dpr,
      mobile: false,
    });

    const loadDone = new Promise((resolve) => {
      const t = setTimeout(resolve, timeoutMs);
      client.on('Page.loadEventFired', () => {
        clearTimeout(t);
        resolve();
      });
    });

    await client.send('Page.navigate', { url: args.url });
    await loadDone;
    await new Promise((r) => setTimeout(r, 1400));

    // Dismiss cookie/consent/paywall nuisance overlays + optionally scroll to focusText + measure exact text rects
    const evalExpr = `(() => {
      const vw = window.innerWidth;
      const vh = window.innerHeight;

      // 1. Strip browser chrome, sidebars, Donate/Log-in headers, and enlarge readable article typography!
      const articleMode = ${JSON.stringify(articleMode)};
      if (articleMode) {
        const st = document.createElement('style');
        st.textContent = \`
          header, nav, aside, footer,
          .vector-header-container, .vector-column-start, .vector-column-end,
          .vector-page-toolbar, .vector-sitenotice-container, .mw-editsection,
          .infobox, .navbox, .metadata, .hatnote, .shortdescription, .reference,
          #mw-panel, #mw-head, #siteNotice, #centralNotice, .mw-jump-link,
          [id*="cookie" i], [class*="cookie" i], [class*="consent" i], [role="dialog"] {
            display: none !important;
          }
          html, body, .mw-page-container, .mw-content-container, #content, .mw-body {
            background: #FAF6EE !important;
            color: #16181F !important;
            margin: 0 !important;
            padding: 0 !important;
            max-width: 100% !important;
            width: 100% !important;
            border: none !important;
            box-shadow: none !important;
          }
          .mw-body-content, article, main {
            max-width: 960px !important;
            margin: 0 auto !important;
            padding: 28px 44px !important;
            font-family: Georgia, "Times New Roman", serif !important;
            font-size: 27px !important;
            line-height: 1.54 !important;
            color: #16181F !important;
          }
          h1, .mw-first-heading {
            font-family: Georgia, "Times New Roman", serif !important;
            font-size: 36px !important;
            font-weight: 700 !important;
            border-bottom: 2px solid #1E2430 !important;
            padding-bottom: 8px !important;
            margin: 0 0 16px 0 !important;
          }
          p { margin: 0 0 18px 0 !important; font-size: 27px !important; line-height: 1.54 !important; }
          a { color: #16181F !important; text-decoration: none !important; }
        \`;
        document.head.appendChild(st);
      } else {
        const noisySelectors = [
          '[id*="cookie" i]', '[class*="cookie" i]', '[id*="consent" i]', '[class*="consent" i]',
          '[class*="paywall" i]', '[class*="newsletter" i]', '[class*="banner" i]', '[role="dialog"]',
          '.mw-dismissable-notice', '#centralNotice', '.vector-sticky-header', '.cn-fundraising'
        ];
        for (const sel of noisySelectors) {
          try {
            document.querySelectorAll(sel).forEach((el) => {
              const s = getComputedStyle(el);
              if (s.position === 'fixed' || s.position === 'sticky' || el.matches('[role="dialog"],#centralNotice,.mw-dismissable-notice')) {
                el.style.display = 'none';
              }
            });
          } catch {}
        }
      }

      // 2. Find a text phrase across DOM text nodes OR across inline tags inside a block element
      function findTextRects(needle) {
        const cleanNeedle = (needle || '').trim().toLowerCase();
        if (!cleanNeedle) return null;
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        let node;
        while ((node = walker.nextNode())) {
          const val = node.nodeValue || '';
          const idx = val.toLowerCase().indexOf(cleanNeedle);
          if (idx >= 0) {
            const parent = node.parentElement;
            if (!parent) continue;
            const st = getComputedStyle(parent);
            if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) continue;
            const range = document.createRange();
            range.setStart(node, idx);
            range.setEnd(node, Math.min(val.length, idx + cleanNeedle.length));
            const rects = Array.from(range.getClientRects()).filter((r) => r.width > 4 && r.height > 4);
            if (rects.length > 0) return { el: parent, rects };
          }
        }
        // Fallback: match across inline <a>/<b>/<span> children within a <p>/<li>/<td>/<h2>/<h3>
        const blocks = document.querySelectorAll('p, li, td, h1, h2, h3, blockquote');
        for (const el of blocks) {
          const st = getComputedStyle(el);
          if (st.display === 'none' || st.visibility === 'hidden') continue;
          const txt = (el.innerText || '').toLowerCase();
          if (txt.includes(cleanNeedle)) {
            const rect = el.getBoundingClientRect();
            if (rect.width > 40 && rect.height > 12) {
              return { el, rects: [rect] };
            }
          }
        }
        return null;
      }

      const focus = ${JSON.stringify(focusText)};
      if (focus) {
        const hit = findTextRects(focus);
        if (hit && hit.el) {
          hit.el.scrollIntoView({ behavior: 'instant', block: 'center' });
        }
      }

      // Re-measure after scroll so rects are exact viewport coordinates
      const phrases = ${JSON.stringify(highlights)};
      const highlightBoxes = [];
      for (const ph of phrases) {
        const hit = findTextRects(ph);
        if (hit && hit.rects) {
          const norm = hit.rects
            .filter((r) => r.bottom >= 0 && r.top <= vh && r.right >= 0 && r.left <= vw)
            .map((r) => ({
              x: Number(Math.max(0, r.left / vw).toFixed(4)),
              y: Number(Math.max(0, r.top / vh).toFixed(4)),
              w: Number(Math.min(1, r.width / vw).toFixed(4)),
              h: Number(Math.min(1, r.height / vh).toFixed(4)),
            }));
          if (norm.length) highlightBoxes.push({ phrase: ph, boxes: norm });
        }
      }

      return {
        title: document.title || '',
        url: location.href,
        width: vw,
        height: vh,
        highlightBoxes,
      };
    })()`;

    const evalRes = await client.send('Runtime.evaluate', {
      expression: evalExpr,
      returnByValue: true,
    });
    const meta = evalRes?.result?.value || { title: '', url: args.url, width, height, highlightBoxes: [] };

    await new Promise((r) => setTimeout(r, 250));
    const shot = await client.send('Page.captureScreenshot', { format: 'png' });
    const outPath = path.resolve(args.out);
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    fs.writeFileSync(outPath, Buffer.from(shot.data, 'base64'));

    console.log(
      JSON.stringify(
        {
          ok: true,
          imagePath: outPath,
          width: width * dpr,
          height: height * dpr,
          aspectRatio: Number((width / height).toFixed(4)),
          title: meta.title,
          url: meta.url,
          highlightBoxes: meta.highlightBoxes || [],
        },
        null,
        2,
      ),
    );
  } finally {
    client.close();
    try { proc.kill('SIGKILL'); } catch {}
    try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {}
  }
  process.exit(0);
}

main().catch((err) => {
  console.error('[chromium_capture] ERROR:', err?.message || err);
  process.exit(1);
});
