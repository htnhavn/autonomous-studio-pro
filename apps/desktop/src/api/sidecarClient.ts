/**
 * @file sidecarClient.ts
 * @description Typed HTTP client for the Python 3.12 + FFmpeg Sidecar (:8765).
 */

import type {
  AiCapabilities,
  BrollCandidate,
  KeepRange,
  MediaAsset,
  ProjectRecord,
  ProjectSummary,
  RenderJob,
  RenderPreset,
  StudioDocument,
  TimelineCommand,
} from '../types/studio';

const DEFAULT_BASE = 'http://127.0.0.1:8765';

export function getSidecarBaseUrl(): string {
  const winUrl =
    typeof window !== 'undefined'
      ? (window as unknown as { __SIDECAR_URL__?: string }).__SIDECAR_URL__
      : undefined;
  return (winUrl || DEFAULT_BASE).replace(/\/+$/, '');
}

export function resolveSidecarUrl(pathOrUrl: string | null | undefined): string {
  if (!pathOrUrl) return '';
  if (pathOrUrl.startsWith('http://') || pathOrUrl.startsWith('https://')) {
    return pathOrUrl;
  }
  const base = getSidecarBaseUrl();
  return `${base}${pathOrUrl.startsWith('/') ? '' : '/'}${pathOrUrl}`;
}

export function resolveMediaFileUrl(assetId: string): string {
  return `${getSidecarBaseUrl()}/api/media/${encodeURIComponent(assetId)}/file`;
}

export function resolveMediaThumbnailUrl(assetId: string): string {
  return `${getSidecarBaseUrl()}/api/media/${encodeURIComponent(assetId)}/thumbnail`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${getSidecarBaseUrl()}${path}`, init);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      } else if (body?.error) {
        detail = `${body.error}${body.installHint ? ` (${body.installHint})` : ''}`;
      }
    } catch {
      // ignore parse failure
    }
    const err = new Error(detail) as Error & { status?: number };
    err.status = res.status;
    throw err;
  }
  return (await res.json()) as T;
}

export interface HealthStatus {
  status: 'online' | 'degraded';
  version: string;
  ffmpeg: boolean;
  ffprobe: boolean;
  capabilities: AiCapabilities;
  activeWebSocketClients: number;
}

export const sidecarClient = {
  getHealth(): Promise<HealthStatus> {
    return requestJson<HealthStatus>('/health');
  },

  async listMedia(): Promise<MediaAsset[]> {
    const res = await requestJson<{ assets: MediaAsset[] }>('/api/media');
    return res.assets || [];
  },

  uploadMedia(file: File, source = 'upload'): Promise<MediaAsset> {
    const form = new FormData();
    form.append('file', file);
    form.append('source', source);
    return requestJson<MediaAsset>('/api/media/upload', {
      method: 'POST',
      body: form,
    });
  },

  deleteMedia(assetId: string): Promise<{ deleted: boolean; id: string }> {
    return requestJson(`/api/media/${encodeURIComponent(assetId)}`, {
      method: 'DELETE',
    });
  },

  async getWaveform(assetId: string, bins = 400): Promise<number[]> {
    const res = await requestJson<{ peaks: number[] }>(
      `/api/media/${encodeURIComponent(assetId)}/waveform?bins=${bins}`
    );
    return res.peaks || [];
  },

  async listProjects(): Promise<ProjectSummary[]> {
    const res = await requestJson<{ projects: ProjectSummary[] }>('/api/projects');
    return res.projects || [];
  },

  createProject(name: string, snapshot: StudioDocument): Promise<ProjectRecord> {
    return requestJson<ProjectRecord>('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, snapshot }),
    });
  },

  getProject(projectId: string): Promise<ProjectRecord> {
    return requestJson<ProjectRecord>(`/api/projects/${encodeURIComponent(projectId)}`);
  },

  updateProject(projectId: string, snapshot: StudioDocument, name?: string): Promise<ProjectRecord> {
    return requestJson<ProjectRecord>(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name ?? snapshot.projectName, snapshot }),
    });
  },

  deleteProject(projectId: string): Promise<{ deleted: boolean; id: string }> {
    return requestJson(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: 'DELETE',
    });
  },

  createRenderJob(params: {
    snapshot: StudioDocument;
    preset: RenderPreset;
    fps: number;
    crf: number;
    burnCaptions: boolean;
    outputName?: string;
  }): Promise<RenderJob> {
    return requestJson<RenderJob>('/api/render/jobs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
  },

  getRenderJob(jobId: string): Promise<RenderJob> {
    return requestJson<RenderJob>(`/api/render/jobs/${encodeURIComponent(jobId)}`);
  },

  cancelRenderJob(jobId: string): Promise<RenderJob> {
    return requestJson<RenderJob>(`/api/render/jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: 'POST',
    });
  },

  getAiCapabilities(): Promise<AiCapabilities> {
    return requestJson<AiCapabilities>('/api/ai/capabilities');
  },

  synthesizeTts(params: {
    text: string;
    voice?: string;
    rate?: string;
    engine?: string;
  }): Promise<{ asset: MediaAsset; engineUsed: string; wordTimings: Array<{ word: string; start: number; end: number }> }> {
    return requestJson('/api/ai/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
  },

  transcribeAsset(assetId: string, language?: string): Promise<{
    engine: string;
    language: string;
    segments: Array<{ start: number; end: number; text: string }>;
  }> {
    return requestJson('/api/ai/transcribe', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ assetId, language }),
    });
  },

  detectSilences(params: {
    assetId: string;
    noiseDb?: number;
    minSilenceSec?: number;
    paddingSec?: number;
  }): Promise<{
    assetId: string;
    duration: number;
    silences: Array<{ start: number; end: number; duration: number }>;
    keepRanges: KeepRange[];
  }> {
    return requestJson('/api/ai/silence-detect', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
  },

  async searchBroll(query: string, mediaType: 'all' | 'video' | 'image' = 'all', limit = 8): Promise<BrollCandidate[]> {
    const res = await requestJson<{ results: BrollCandidate[] }>('/api/ai/broll-search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, mediaType, limit }),
    });
    return res.results || [];
  },

  importBroll(candidate: { url: string; title: string; kind: 'video' | 'image' }): Promise<MediaAsset> {
    return requestJson<MediaAsset>('/api/ai/broll-import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(candidate),
    });
  },

  scriptToTimeline(params: {
    script: string;
    voice?: string;
    includeBroll?: boolean;
  }): Promise<{
    commands: TimelineCommand[];
    assets: MediaAsset[];
    duration: number;
    engineUsed: string;
    timingSource: string;
  }> {
    return requestJson('/api/ai/script-to-timeline', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
  },
};
