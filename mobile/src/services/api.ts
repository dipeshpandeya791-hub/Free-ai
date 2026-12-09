import { normalizeBaseUrl } from '../utils/format';

export type Task = 'text_to_video' | 'image_to_video';

export interface ModelInfo {
  id: string;
  name: string;
  version: string;
  license: { code: string; weights: string; reviewed: boolean };
  tasks: Task[];
  runnable_tasks: Task[];
  min_gpu_memory_gb: number;
  resolutions: string[];
  max_clip_seconds: number;
  enabled: boolean;
  status: string;
  available_now: Partial<Record<Task, boolean>>;
}

export interface WorkerStatus {
  workers_total: number;
  workers_online: number;
  available: boolean;
  message: string | null;
  queue_length: number;
}

export interface Scene {
  scene_number: number;
  prompt: string;
  seconds: number;
  status: string;
  error: string | null;
}

export interface Job {
  id: string;
  task: Task;
  prompt: string;
  model_id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled' | 'no_worker';
  duration: number;
  progress: number;
  stage: string;
  error: string | null;
  scenes: Scene[];
  video_id: string | null;
}

export interface Progress {
  job_id: string;
  status: Job['status'];
  stage: string;
  progress: number;
  queue_position: number;
  estimated_seconds: number | null;
  model_id: string;
  worker_id: string | null;
  scenes_done: number;
  scenes_total: number;
  error: string | null;
  video_id: string | null;
}

export interface VideoItem {
  id: string;
  job_id: string | null;
  title: string;
  duration: number;
  resolution: string;
  origin: 'generated' | 'edited';
  created_at: string;
}

export interface JobRequest {
  task: Task;
  prompt: string;
  negative_prompt?: string;
  model_id: string;
  duration: number;
  aspect_ratio: string;
  quality: string;
  style?: string | null;
  camera?: string | null;
  lighting?: string | null;
  character?: string | null;
  image_id?: string | null;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

let baseUrl = '';
let token = '';
let onUnauthorized: (() => void) | null = null;

export function configure(opts: { baseUrl?: string; token?: string; onUnauthorized?: () => void }) {
  if (opts.baseUrl !== undefined) baseUrl = normalizeBaseUrl(opts.baseUrl);
  if (opts.token !== undefined) token = opts.token;
  if (opts.onUnauthorized) onUnauthorized = opts.onUnauthorized;
}

export const authHeaders = (): Record<string, string> => (token ? { Authorization: `Bearer ${token}` } : {});
export const apiUrl = (path: string) => `${baseUrl}/api/v1${path}`;

function messageFrom(body: any, status: number): string {
  const d = body?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map((e) => e?.msg ?? 'Invalid input').join('; ');
  return `Request failed (${status})`;
}

async function request<T>(method: string, path: string, body?: unknown, form?: FormData): Promise<T> {
  if (!baseUrl) throw new ApiError('No server set. Open Profile and enter your server address.', 0);
  const headers: Record<string, string> = { ...authHeaders() };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      method,
      headers,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new ApiError('Cannot reach the server. Check your connection and the server address.', 0);
  }
  if (res.status === 401 && token) onUnauthorized?.();
  if (res.status === 204) return undefined as T;
  let data: any = null;
  try {
    data = await res.json();
  } catch {
    /* non-JSON error body */
  }
  if (!res.ok) throw new ApiError(messageFrom(data, res.status), res.status);
  return data as T;
}

export interface TokenResponse {
  access_token: string;
  user_id: string;
  username: string;
  is_guest: boolean;
}

export const api = {
  health: () => request<{ status: string; version: string; ffmpeg: boolean; models_enabled: string[] }>('GET', '/health'),
  guest: () => request<TokenResponse>('POST', '/auth/guest'),
  login: (username: string, password: string) => request<TokenResponse>('POST', '/auth/login', { username, password }),
  register: (username: string, password: string, email?: string) =>
    request<TokenResponse>('POST', '/auth/register', { username, password, email: email || null }),
  models: () => request<ModelInfo[]>('GET', '/models'),
  workersStatus: () => request<WorkerStatus>('GET', '/workers/status'),
  createJob: (req: JobRequest) => request<Job>('POST', '/jobs', req),
  job: (id: string) => request<Job>('GET', `/jobs/${id}`),
  progress: (id: string) => request<Progress>('GET', `/jobs/${id}/progress`),
  cancelJob: (id: string) => request<Job>('POST', `/jobs/${id}/cancel`),
  retryJob: (id: string) => request<Job>('POST', `/jobs/${id}/retry`),
  regenerateScene: (id: string, n: number) => request<Job>('POST', `/jobs/${id}/scenes/${n}/regenerate`),
  uploadImage: (uri: string, name: string, mime: string) => {
    const form = new FormData();
    // React Native's FormData accepts {uri,name,type} file descriptors.
    form.append('file', { uri, name, type: mime } as unknown as Blob);
    return request<{ image_id: string; size_bytes: number }>('POST', '/uploads/image', undefined, form);
  },
  videos: (origin?: 'generated' | 'edited') => request<VideoItem[]>('GET', `/videos${origin ? `?origin=${origin}` : ''}`),
  video: (id: string) => request<VideoItem>('GET', `/videos/${id}`),
  deleteVideo: (id: string) => request<void>('DELETE', `/videos/${id}`),
  mergeVideos: (video_ids: string[], title?: string) => request<VideoItem>('POST', '/videos/merge', { video_ids, title }),
  trimVideo: (id: string, start: number, end: number) => request<VideoItem>('POST', `/videos/${id}/trim`, { start, end }),
};

export const videoFileSource = (id: string) => ({ uri: apiUrl(`/videos/${id}/file`), headers: authHeaders() });
export const thumbSource = (id: string) => ({ uri: apiUrl(`/videos/${id}/thumbnail`), headers: authHeaders() });
