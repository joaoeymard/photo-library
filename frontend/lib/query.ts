"use client";

import { useEffect, useState } from "react";
import { errorMessage, request } from "./api";

type Result<T> = { key: string; data?: T; error?: string };

export function useQuery<T>(path: string, revision = 0) {
  const [result, setResult] = useState<Result<T>>();
  const [attempt, setAttempt] = useState(0);
  const key = JSON.stringify([path, revision, attempt]);

  useEffect(() => {
    const controller = new AbortController();
    request<T>(path, { signal: controller.signal })
      .then(data => {
        if (!controller.signal.aborted) setResult({ key, data });
      })
      .catch(error => {
        if (!controller.signal.aborted) setResult({ key, error: errorMessage(error) });
      });
    return () => controller.abort();
  }, [key, path]);

  const refresh = () => setAttempt(value => value + 1);
  return { data: result?.key === key ? result.data : undefined,
    error: result?.key === key ? result.error : undefined, refresh };
}
