import React from 'react';
import { ApiError } from '../services/api';

/** Tiny data-loading hook: runs `fn` on mount and on `reload`, exposes loading and a readable error. */
export function useLoad<T>(fn: () => Promise<T>, deps: React.DependencyList = []) {
  const [data, setData] = React.useState<T | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState(true);
  const alive = React.useRef(true);
  React.useEffect(() => () => { alive.current = false; }, []);

  const reload = React.useCallback(async () => {
    setLoading(true);
    try {
      const d = await fn();
      if (alive.current) { setData(d); setError(null); }
    } catch (e) {
      if (alive.current) setError(e instanceof ApiError ? e.message : 'Something went wrong');
    } finally {
      if (alive.current) setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  React.useEffect(() => { void reload(); }, [reload]);
  return { data, error, loading, reload };
}
