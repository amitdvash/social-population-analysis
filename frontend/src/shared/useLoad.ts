import {
  useQuery,
  useQueryClient,
  type QueryKey,
  type UseQueryResult,
} from "@tanstack/react-query";

export type Load<T> =
  { state: "loading" } | { state: "error"; error: unknown } | { state: "done"; data: T };

type LoadOptions<T> = {
  /**
   * Milliseconds until the next automatic refresh, given the data loaded last, or false
   * to stop. It is not called before the first load succeeds.
   */
  refreshAfter?: (data: T) => number | false;
  /** False waits, showing loading, until what the fetch needs is known, e.g. a chosen dataset. */
  enabled?: boolean;
};

/**
 * Runs `fetch` through the app's query cache under `key`, e.g. `["members", projectId]`, and
 * again whenever `key` changes. Pages that use the same key share one result, so a key
 * names one piece of data. `retry` runs it again after an error. With `refreshAfter`, the
 * data also reloads by itself while that function returns a number, e.g. while a run is active.
 * `isFetching` is true while a request is out, also when cached data is already on screen.
 */
export function useLoad<T>(key: QueryKey, fetch: () => Promise<T>, options: LoadOptions<T> = {}) {
  const { refreshAfter, enabled } = options;
  const query = useQuery({
    queryKey: key,
    queryFn: fetch,
    enabled,
    refetchInterval: ({ state }) =>
      refreshAfter && state.data !== undefined ? refreshAfter(state.data) : false,
  });
  return { load: toLoad(query), retry: () => void query.refetch(), isFetching: query.isFetching };
}

/**
 * After a change is saved: marks all loaded data out of date and loads again what is on
 * screen. Refreshing only the page's own key isn't enough, since one change shows up on
 * several pages, e.g. a cancelled run in Runs, on its own page and in the menu's count.
 */
export function useReloadAfterChange(): () => Promise<void> {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries();
}

function toLoad<T>(query: UseQueryResult<T>): Load<T> {
  // Data that loaded stays on screen if a later refresh fails.
  if (query.data !== undefined) return { state: "done", data: query.data };
  // A retry after an error shows loading again, not the error it is replacing.
  if (query.status === "error" && !query.isFetching) return { state: "error", error: query.error };
  return { state: "loading" };
}
