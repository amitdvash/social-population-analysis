import { useEffect, useState } from "react";

/** The current time, updated every `intervalMs` while `isTicking`; for text like "running for". */
export function useNow(intervalMs: number, isTicking: boolean): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    if (!isTicking) return;
    const timer = setInterval(() => setNow(new Date()), intervalMs);
    return () => clearInterval(timer);
  }, [intervalMs, isTicking]);
  return now;
}
