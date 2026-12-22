"use client";

import { useCallback, useEffect, useState } from "react";
import { api, message } from "./api";

/** Load a path, and again when it changes. The previous data stays while the next loads. */
export function useLoad<T>(path: string) {
  const [state, setState] = useState<{ key?: string; data?: T; error?: string }>({});
  const [attempt, setAttempt] = useState(0);
  const key = `${path}#${attempt}`;

  useEffect(() => {
    const controller = new AbortController();
    api.get<T>(path, controller.signal).then(
      (data) => setState({ key, data }),
      (error) => {
        if (!controller.signal.aborted) setState({ key, error: message(error) });
      },
    );
    return () => controller.abort();
  }, [path, key]);

  const setData = useCallback((data: T) => setState((now) => ({ key: now.key, data })), []);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { data: state.data, error: state.error, loading: state.key !== key, setData, retry };
}
