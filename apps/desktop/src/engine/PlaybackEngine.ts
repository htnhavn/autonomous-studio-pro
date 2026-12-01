/**
 * @file PlaybackEngine.ts
 * @description Real Multi-Track Canvas Compositor + Anti-Stutter Audio/Video Pool.
 * Syncs multiple <video>/<audio>/<img> elements by clipId -> assetId over HTTP Range URLs,
 * draws layered visual tracks bottom-to-top onto one <canvas>, applies colorGrade/transforms/captions,
 * and previews -14dB music auto-ducking during voiceover clips.
 */

import { resolveMediaFileUrl } from '../api/sidecarClient';
import { computeDocumentDuration } from '../store/trimMath';
import type { Clip, StudioDocument, Track } from '../types/studio';

interface PoolEntry {
  readonly clipId: string;
  readonly assetId: string;
  readonly kind: 'video' | 'audio' | 'image';
  readonly element: HTMLVideoElement | HTMLAudioElement | HTMLImageElement;
  pendingSeek: number | null;
  ready: boolean;
}

function buildCssFilter(clip: Clip): string {
  const cg = clip.colorGrade;
  if (!cg?.enabled) return 'none';
  const brightness = Math.max(0.1, 1 + cg.brightness);
  const contrast = Math.max(0.1, cg.contrast);
  const saturate = Math.max(0, cg.saturation);
  const parts = [
    `brightness(${brightness.toFixed(3)})`,
    `contrast(${contrast.toFixed(3)})`,
    `saturate(${saturate.toFixed(3)})`,
  ];
  if (cg.temperature > 0.02) {
    parts.push(`sepia(${Math.min(0.6, cg.temperature * 0.6).toFixed(3)})`);
  } else if (cg.temperature < -0.02) {
    parts.push(`hue-rotate(${Math.max(-35, cg.temperature * 35).toFixed(1)}deg)`);
  }
  return parts.join(' ');
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
): void {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

export class PlaybackEngine {
  private pool = new Map<string, PoolEntry>();
  private canvas: HTMLCanvasElement | null = null;
  private rafId: number | null = null;
  private lastTickMs: number | null = null;
  private playheadRef = 0;
  private lastUiSyncMs = 0;
  private needleCallback: ((sec: number) => void) | null = null;

  attachCanvas(canvas: HTMLCanvasElement | null): void {
    this.canvas = canvas;
  }

  setNeedleCallback(cb: ((sec: number) => void) | null): void {
    this.needleCallback = cb;
  }

  setPlayhead(sec: number): void {
    this.playheadRef = Math.max(0, sec);
    this.needleCallback?.(this.playheadRef);
  }

  getPlayhead(): number {
    return this.playheadRef;
  }

  private ensurePoolEntry(clip: Clip): PoolEntry | null {
    const existing = this.pool.get(clip.id);
    if (existing && existing.assetId === clip.assetId && existing.kind === clip.kind) {
      return existing;
    }

    if (existing) {
      this.disposeEntry(existing);
      this.pool.delete(clip.id);
    }

    if (typeof document === 'undefined' || !clip.assetId) return null;

    const url = resolveMediaFileUrl(clip.assetId);
    if (!url) return null;

    let element: HTMLVideoElement | HTMLAudioElement | HTMLImageElement;
    let entry: PoolEntry;

    if (clip.kind === 'video') {
      const vid = document.createElement('video');
      vid.crossOrigin = 'anonymous';
      vid.preload = 'auto';
      vid.playsInline = true;
      vid.src = url;
      element = vid;
      entry = { clipId: clip.id, assetId: clip.assetId, kind: 'video', element: vid, pendingSeek: null, ready: false };
      vid.addEventListener('loadeddata', () => {
        entry.ready = true;
      });
      vid.addEventListener('seeked', () => {
        if (entry.pendingSeek !== null) {
          const next = entry.pendingSeek;
          entry.pendingSeek = null;
          vid.currentTime = next;
        }
      });
    } else if (clip.kind === 'audio') {
      const aud = document.createElement('audio');
      aud.crossOrigin = 'anonymous';
      aud.preload = 'auto';
      aud.src = url;
      element = aud;
      entry = { clipId: clip.id, assetId: clip.assetId, kind: 'audio', element: aud, pendingSeek: null, ready: false };
      aud.addEventListener('loadeddata', () => {
        entry.ready = true;
      });
      aud.addEventListener('seeked', () => {
        if (entry.pendingSeek !== null) {
          const next = entry.pendingSeek;
          entry.pendingSeek = null;
          aud.currentTime = next;
        }
      });
    } else {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.src = url;
      element = img;
      entry = { clipId: clip.id, assetId: clip.assetId, kind: 'image', element: img, pendingSeek: null, ready: img.complete };
      img.addEventListener('load', () => {
        entry.ready = true;
      });
    }

    this.pool.set(clip.id, entry);
    return entry;
  }

  private disposeEntry(entry: PoolEntry): void {
    if (entry.element instanceof HTMLMediaElement) {
      entry.element.pause();
      entry.element.removeAttribute('src');
      entry.element.load();
    }
  }

  prunePool(doc: StudioDocument): void {
    const validIds = new Set(doc.clips.map((c) => c.id));
    for (const [clipId, entry] of this.pool.entries()) {
      if (!validIds.has(clipId)) {
        this.disposeEntry(entry);
        this.pool.delete(clipId);
      }
    }
  }

  private seekMediaCoalesced(entry: PoolEntry, targetSec: number): void {
    if (!(entry.element instanceof HTMLMediaElement)) return;
    const el = entry.element;
    if (el.readyState < 1) return;
    const bounded = Number.isFinite(el.duration) && el.duration > 0
      ? Math.max(0, Math.min(el.duration - 0.02, targetSec))
      : Math.max(0, targetSec);

    if (el.seeking) {
      entry.pendingSeek = bounded;
      return;
    }
    if (Math.abs(el.currentTime - bounded) > 0.04) {
      el.currentTime = bounded;
    }
  }

  syncMediaAndRender(doc: StudioDocument, playheadSec: number, isPlaying: boolean): void {
    this.prunePool(doc);

    const trackById = new Map<string, Track>();
    for (const track of doc.tracks) {
      trackById.set(track.id, track);
    }

    const anySolo = doc.tracks.some((t) => t.solo);
    const visualTracks = doc.tracks
      .filter((t) => t.kind === 'video' && t.visible)
      .slice()
      .sort((a, b) => a.order - b.order);

    // Check if any voice clip is active for live auto-ducking preview
    let voiceActive = false;
    if (doc.audioMix.autoDucking) {
      for (const clip of doc.clips) {
        if (!clip.enabled || clip.audio.mute) continue;
        const track = trackById.get(clip.trackId);
        if (!track || track.muted || (anySolo && !track.solo)) continue;
        const isVoice = track.kind === 'audio-voice' || clip.audio.duckingRole === 'voice-trigger';
        if (isVoice && playheadSec >= clip.startTime && playheadSec < clip.startTime + clip.duration) {
          voiceActive = true;
          break;
        }
      }
    }

    // Sync playback/seeking for every clip in the pool
    for (const clip of doc.clips) {
      const entry = this.ensurePoolEntry(clip);
      if (!entry) continue;

      const track = trackById.get(clip.trackId);
      const isActive =
        clip.enabled &&
        track !== undefined &&
        playheadSec >= clip.startTime &&
        playheadSec < clip.startTime + clip.duration;

      if (entry.element instanceof HTMLMediaElement) {
        const el = entry.element;
        const trackAudible = track && !track.muted && (!anySolo || track.solo);
        const clipAudible = !clip.audio.mute && trackAudible;

        if (!isActive) {
          if (!el.paused) el.pause();
          continue;
        }

        const localSec = playheadSec - clip.startTime;
        const targetTime = Math.max(0, clip.sourceStart + localSec * clip.speed);

        let vol = Math.max(0, Math.min(1, clip.audio.volume * doc.audioMix.masterVolume));
        if (clip.audio.fadeIn > 0 && localSec < clip.audio.fadeIn) {
          vol *= Math.max(0, localSec / clip.audio.fadeIn);
        }
        const remaining = clip.duration - localSec;
        if (clip.audio.fadeOut > 0 && remaining < clip.audio.fadeOut) {
          vol *= Math.max(0, remaining / clip.audio.fadeOut);
        }
        const isMusic = track?.kind === 'audio-music' || clip.audio.duckingRole === 'music-ducked';
        if (voiceActive && isMusic) {
          vol *= 0.2;
        }

        el.muted = !clipAudible;
        el.volume = vol;
        el.playbackRate = Math.max(0.25, Math.min(4, clip.speed));

        if (isPlaying) {
          if (Math.abs(el.currentTime - targetTime) > 0.25 && el.readyState >= 1) {
            el.currentTime = targetTime;
          }
          if (el.paused) {
            el.play().catch(() => {});
          }
        } else {
          if (!el.paused) el.pause();
          this.seekMediaCoalesced(entry, targetTime);
        }
      }
    }

    // Render composite frame to canvas
    if (!this.canvas) return;
    const ctx = this.canvas.getContext('2d');
    if (!ctx) return;

    const W = doc.canvas.width || 1920;
    const H = doc.canvas.height || 1080;
    if (this.canvas.width !== W || this.canvas.height !== H) {
      this.canvas.width = W;
      this.canvas.height = H;
    }

    ctx.save();
    ctx.fillStyle = '#090b10';
    ctx.fillRect(0, 0, W, H);

    for (const track of visualTracks) {
      const activeClips = doc.clips
        .filter(
          (c) =>
            c.trackId === track.id &&
            c.enabled &&
            c.kind !== 'audio' &&
            playheadSec >= c.startTime &&
            playheadSec < c.startTime + c.duration
        )
        .sort((a, b) => a.startTime - b.startTime);

      for (const clip of activeClips) {
        const entry = this.pool.get(clip.id);
        if (!entry) continue;

        let srcW = 0;
        let srcH = 0;
        if (entry.element instanceof HTMLVideoElement) {
          if (entry.element.readyState < 2) continue;
          srcW = entry.element.videoWidth;
          srcH = entry.element.videoHeight;
        } else if (entry.element instanceof HTMLImageElement) {
          if (!entry.element.complete || entry.element.naturalWidth === 0) continue;
          srcW = entry.element.naturalWidth;
          srcH = entry.element.naturalHeight;
        }
        if (srcW <= 0 || srcH <= 0) continue;

        const scaleBase =
          clip.transform.fit === 'cover'
            ? Math.max(W / srcW, H / srcH)
            : Math.min(W / srcW, H / srcH);
        const drawW = srcW * scaleBase * clip.transform.scaleX;
        const drawH = srcH * scaleBase * clip.transform.scaleY;

        ctx.save();
        ctx.globalAlpha = Math.max(0, Math.min(1, clip.transform.opacity));
        ctx.filter = buildCssFilter(clip);
        ctx.translate(W / 2 + clip.transform.x, H / 2 + clip.transform.y);
        if (Math.abs(clip.transform.rotationDeg) > 0.001) {
          ctx.rotate((clip.transform.rotationDeg * Math.PI) / 180);
        }
        if (!(entry.element instanceof HTMLVideoElement || entry.element instanceof HTMLImageElement)) {
          continue;
        }
        ctx.drawImage(entry.element, -drawW / 2, -drawH / 2, drawW, drawH);
        ctx.restore();
      }
    }

    // Draw active caption cue
    const activeCaption = doc.captions.find(
      (cap) => playheadSec >= cap.startTime && playheadSec <= cap.endTime && cap.text.trim()
    );
    if (activeCaption) {
      const fontSize = Math.round((activeCaption.style?.fontSize || 46) * (W / 1920));
      const yMargin = Math.round((activeCaption.style?.yMargin || 95) * (H / 1080));
      ctx.save();
      ctx.font = `700 ${Math.max(18, fontSize)}px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';

      const text = activeCaption.text.trim();
      const metrics = ctx.measureText(text);
      const padX = 24;
      const boxW = Math.min(W - 80, metrics.width + padX * 2);
      const boxH = Math.max(36, fontSize * 1.45);
      const boxX = (W - boxW) / 2;
      const boxY = H - yMargin - boxH / 2;

      ctx.fillStyle = 'rgba(0, 0, 0, 0.68)';
      drawRoundedRect(ctx, boxX, boxY, boxW, boxH, 10);
      ctx.fill();

      ctx.lineWidth = Math.max(3, fontSize * 0.08);
      ctx.strokeStyle = activeCaption.style?.outlineColor || '#000000';
      ctx.strokeText(text, W / 2, boxY + boxH / 2, W - 110);

      ctx.fillStyle = activeCaption.style?.color || '#ffffff';
      ctx.fillText(text, W / 2, boxY + boxH / 2, W - 110);
      ctx.restore();
    }

    ctx.restore();
  }

  startLoop(params: {
    getDocument: () => StudioDocument;
    onPlayheadTick: (sec: number) => void;
    onEnded: () => void;
  }): void {
    this.stopLoop();
    this.lastTickMs = null;

    const step = (now: number) => {
      const doc = params.getDocument();
      const totalDur = Math.max(0.5, computeDocumentDuration(doc));

      if (this.lastTickMs === null) {
        this.lastTickMs = now;
      } else {
        const dt = Math.min(0.1, (now - this.lastTickMs) / 1000);
        this.lastTickMs = now;
        this.playheadRef += dt;

        if (this.playheadRef >= totalDur) {
          this.playheadRef = totalDur;
          this.needleCallback?.(this.playheadRef);
          params.onPlayheadTick(this.playheadRef);
          this.syncMediaAndRender(doc, this.playheadRef, false);
          params.onEnded();
          return;
        }
      }

      this.needleCallback?.(this.playheadRef);
      this.syncMediaAndRender(doc, this.playheadRef, true);

      if (now - this.lastUiSyncMs >= 50) {
        this.lastUiSyncMs = now;
        params.onPlayheadTick(this.playheadRef);
      }

      this.rafId = requestAnimationFrame(step);
    };

    this.rafId = requestAnimationFrame(step);
  }

  stopLoop(): void {
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    this.lastTickMs = null;
  }

  disposeAll(): void {
    this.stopLoop();
    for (const entry of this.pool.values()) {
      this.disposeEntry(entry);
    }
    this.pool.clear();
  }
}

export const sharedPlaybackEngine = new PlaybackEngine();
