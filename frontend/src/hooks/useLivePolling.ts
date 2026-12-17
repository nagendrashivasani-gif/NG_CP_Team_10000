"use client";

import { useCallback, useEffect, useRef, useState } from "react";

interface UseLivePollingOptions {
  intervalMs: number;
  enabled?: boolean;
  maxBackoffMs?: number;
}

export function useLivePolling(
  fetcher: (signal: AbortSignal) => Promise<void>,
  { intervalMs, enabled = true, maxBackoffMs = 120_000 }: UseLivePollingOptions
) {
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<Date | null>(null);

  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const inFlightRef = useRef(false);
  const hasSucceededRef = useRef(false);
  const failureCountRef = useRef(0);
  const requestIdRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimer = () => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  };

  const executeFetch = useCallback(async (isInitial = false) => {
    if (!enabled || inFlightRef.current) return;
    if (typeof document !== "undefined" && document.visibilityState === "hidden") return;

    inFlightRef.current = true;
    const reqId = ++requestIdRef.current;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    if (isInitial && !hasSucceededRef.current) setLoading(true);
    else setRefreshing(true);

    try {
      await fetcherRef.current(controller.signal);
      if (reqId !== requestIdRef.current || controller.signal.aborted) return;
      hasSucceededRef.current = true;
      failureCountRef.current = 0;
      setError(null);
      setIsStale(false);
      setLastUpdatedAt(new Date());
    } catch (err) {
      if (controller.signal.aborted || reqId !== requestIdRef.current) return;
      failureCountRef.current += 1;
      setError(err instanceof Error ? err.message : "Unable to refresh live data.");
      if (hasSucceededRef.current) setIsStale(true);
    } finally {
      if (reqId === requestIdRef.current) {
        inFlightRef.current = false;
        setLoading(false);
        setRefreshing(false);
      }
    }
  }, [enabled]);

  useEffect(() => {
    if (!enabled) {
      clearTimer();
      abortRef.current?.abort();
      setLoading(false);
      return;
    }

    let cancelled = false;

    const scheduleNext = () => {
      clearTimer();
      if (cancelled) return;
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      const delay =
        failureCountRef.current > 0
          ? Math.min(maxBackoffMs, intervalMs * Math.pow(2, failureCountRef.current))
          : intervalMs;
      timerRef.current = setTimeout(async () => {
        await executeFetch(false);
        scheduleNext();
      }, delay);
    };

    const runNowAndSchedule = async () => {
      await executeFetch(true);
      scheduleNext();
    };

    runNowAndSchedule();

    const onVisibilityChange = () => {
      if (document.visibilityState === "hidden") {
        clearTimer();
      } else if (!cancelled) {
        executeFetch(false).then(scheduleNext);
      }
    };

    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      cancelled = true;
      clearTimer();
      abortRef.current?.abort();
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [enabled, intervalMs, maxBackoffMs, executeFetch]);

  const refresh = useCallback(() => executeFetch(false), [executeFetch]);

  return { loading, refreshing, error, isStale, lastUpdatedAt, refresh };
}
