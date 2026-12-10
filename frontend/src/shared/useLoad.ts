import { useQuery, type QueryKey, type UseQueryResult } from "@tanstack/react-query";

export type Load<T> = { state: "loading" } | { state: "error" } | { state: "done"; data: T };

/**
 * Runs `fetch` through the app's query cache under `key`, e.g. `["members", projectId]`, and
 * again whenever `key` changes. Pages that use the same key share one result, so a key
 * names one piece of data. `retry` runs it again, after an error or after a change.
 */
export function useLoad<T>(key: QueryKey, fetch: () => Promise<T>) {
  const query = useQuery({ queryKey: key, queryFn: fetch });
  return { load: toLoad(query), retry: () => void query.refetch() };
}

function toLoad<T>(query: UseQueryResult<T>): Load<T> {
  if (query.status === "success") return { state: "done", data: query.data };
  // A retry after an error shows loading again, not the error it is replacing.
  if (query.status === "error" && !query.isFetching) return { state: "error" };
  return { state: "loading" };
}
