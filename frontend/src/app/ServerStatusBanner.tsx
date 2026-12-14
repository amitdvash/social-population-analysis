import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import { onlineManager, useQueryClient } from "@tanstack/react-query";
import { useCallback, useSyncExternalStore } from "react";

import { ApiError, NetworkError } from "../api/client";
import { Callout } from "../design-system";
import { tokens } from "../design-system/theme";

// A 5xx that isn't the API's own error body comes from the proxy in front of it: nginx's
// 502-504 page, or Vite's 500 in development, while the API is down or restarting.
function isUnreachable(error: unknown): boolean {
  if (error instanceof NetworkError) return true;
  return error instanceof ApiError && error.code === "http_error" && error.status >= 500;
}

/**
 * True while a query on screen last failed because the server didn't answer. It reads the
 * cache, not the last event, so it survives a change of layout and ignores pages left behind.
 */
function useIsServerUnreachable(): boolean {
  const queryCache = useQueryClient().getQueryCache();
  const subscribe = useCallback(
    (listener: () => void) => queryCache.subscribe(listener),
    [queryCache],
  );
  return useSyncExternalStore(subscribe, () =>
    queryCache
      .getAll()
      .some(
        (query) =>
          query.isActive() && query.state.status === "error" && isUnreachable(query.state.error),
      ),
  );
}

const subscribeToOnline = (listener: () => void) => onlineManager.subscribe(listener);
const useIsOnline = () => useSyncExternalStore(subscribeToOnline, () => onlineManager.isOnline());

/** A bar above the page while the browser is offline or the server doesn't answer. */
export function ServerStatusBanner() {
  const queryClient = useQueryClient();
  const isOnline = useIsOnline();
  const isServerUnreachable = useIsServerUnreachable();

  if (isOnline && !isServerUnreachable) return null;
  return (
    <Box role="alert" sx={{ mb: tokens.space.md }}>
      <Callout tone="warning">
        <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
          <Box sx={{ flex: 1 }}>
            {isOnline
              ? "Can't reach the server. Check your connection, or try again in a minute."
              : "You're offline. The page will update when your connection is back."}
          </Box>
          {isOnline && (
            <Button
              variant="text"
              onClick={() => void queryClient.refetchQueries({ type: "active" })}
            >
              Try again
            </Button>
          )}
        </Box>
      </Callout>
    </Box>
  );
}
