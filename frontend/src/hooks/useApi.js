import { useCallback, useEffect, useState } from 'react';

/**
 * Runs `fetcher()` on mount (and whenever `deps` change), tracking
 * loading/error/data state consistently across every page so we never
 * ship a blank white screen on failure.
 */
export function useApi(fetcher, deps = []) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadToken, setReloadToken] = useState(0);

  const reload = useCallback(() => setReloadToken((t) => t + 1), []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    const promise = fetcher ? fetcher() : null;
    if (!promise || typeof promise.then !== 'function') {
      setData(null);
      setLoading(false);
      return;
    }
    promise
      .then((result) => { if (!cancelled) setData(result); })
      .catch((err) => { if (!cancelled) setError(err); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, reloadToken]);

  return { data, loading, error, reload, setData };
}
