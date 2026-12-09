/** Pure helpers, no React Native imports so they can be tested with plain Node. */

export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}

export function formatEta(seconds: number | null | undefined): string {
  if (seconds == null) return 'Estimating…';
  if (seconds < 60) return `~${Math.max(1, Math.round(seconds))}s`;
  const m = Math.round(seconds / 60);
  return `~${m} min`;
}

export type Orientation = '16:9' | '9:16' | '1:1';

/** Aspect ratios a model supports, derived from its "WxH" resolution list. */
export function supportedAspects(resolutions: string[]): Orientation[] {
  const out = new Set<Orientation>();
  for (const r of resolutions) {
    const [w, h] = r.split('x').map(Number);
    if (!w || !h) continue;
    out.add(w > h ? '16:9' : h > w ? '9:16' : '1:1');
  }
  return (['9:16', '16:9', '1:1'] as Orientation[]).filter((a) => out.has(a));
}

/** How many separate clips a total duration needs for a model's per-clip limit. */
export function clipCount(totalSeconds: number, maxClipSeconds: number): number {
  return Math.max(1, Math.ceil(totalSeconds / Math.max(1, maxClipSeconds)));
}

export function normalizeBaseUrl(input: string): string {
  let u = input.trim().replace(/\/+$/, '');
  if (!u) return '';
  if (!/^https?:\/\//i.test(u)) u = 'https://' + u;
  return u.replace(/\/api\/v1$/, '');
}

/** True for plain-http URLs that are not local development hosts. */
export function isInsecureRemote(url: string): boolean {
  if (!/^http:\/\//i.test(url)) return false;
  return !/^http:\/\/(localhost|127\.0\.0\.1|10\.0\.2\.2|192\.168\.\d+\.\d+)(:|\/|$)/i.test(url);
}

export function progressStep(status: string, stage: string, progress: number): number {
  if (status === 'completed') return 5;
  if (stage === 'merging') return 3;
  if (status === 'running' && stage.startsWith('scene') && progress > 0) return 2;
  if (status === 'running') return 1;
  return 0;
}
