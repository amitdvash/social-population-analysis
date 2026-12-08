import { useEffect, useRef, useState } from "react";

export type Load<T> =
  { state: "loading" } | { state: "error"; error: unknown } | { state: "done"; data: T };

type Settled<T> = { request: string; load: Load<T> };

/**
 * Runs `fetch` when the page opens and again whenever `key` changes, e.g. the project id.
 * `retry` runs it again after an error. A response from an older call is ignored.
 */
export function useLoad<T>(fetch: () => Promise<T>, key = "") {
  const [attempt, setAttempt] = useState(0);
  const [settled, setSettled] = useState<Settled<T> | null>(null);
  // The latest `fetch` without making it an effect dependency: pages pass a new closure
  // on every render, and only `key` and `attempt` should start a new load.
  const fetchRef = useRef(fetch);
  useEffect(() => {
    fetchRef.current = fetch;
  });

  const request = `${attempt}:${key}`;

  useEffect(() => {
    let isStale = false;
    fetchRef.current().then(
      (data) => !isStale && setSettled({ request, load: { state: "done", data } }),
      (error: unknown) => !isStale && setSettled({ request, load: { state: "error", error } }),
    );
    return () => {
      isStale = true;
    };
  }, [request]);

  // Until the current request settles, the previous result is out of date.
  const load: Load<T> = settled?.request === request ? settled.load : { state: "loading" };
  return { load, retry: () => setAttempt((previous) => previous + 1) };
}
