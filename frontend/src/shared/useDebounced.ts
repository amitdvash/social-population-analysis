import { useEffect, useState } from "react";

/**
 * `value` once it has stayed the same for `ms`, e.g. a form's request while the user types.
 * A string, so a value built anew on every render compares equal.
 */
export function useDebounced(value: string, ms: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}
