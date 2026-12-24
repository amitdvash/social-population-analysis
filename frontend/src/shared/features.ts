import { api, unwrap } from "../api/client";
import type { components } from "../api/schema";
import { useLoad } from "./useLoad";

// While a feature waits (e.g. its local model downloads), the list is asked again, so a
// start button enables itself once the feature is ready.
const NOT_READY_REFRESH_MS = 10_000;

/** An optional feature that is on; a new run of it needs it ready too. */
export type EnabledFeature = components["schemas"]["EnabledFeatureOut"];

export function listEnabledFeatures(): Promise<EnabledFeature[]> {
  return unwrap(api.GET("/api/features"));
}

/** The features that are on, loaded once and shared by the menu, the routes and the pages. */
export function useEnabledFeatures() {
  return useLoad(["enabledFeatures"], listEnabledFeatures, {
    refreshAfter: (features) =>
      features.some((feature) => !feature.ready) ? NOT_READY_REFRESH_MS : false,
  });
}

/**
 * Why a new run of the feature cannot start yet, or null when it can. Null too while the
 * list loads: the server refuses such a run anyway, with the same reason.
 */
export function useNotReadyReason(feature: string): string | null {
  const { load } = useEnabledFeatures();
  if (load.state !== "done") return null;
  const found = load.data.find((item) => item.key === feature);
  return found && !found.ready ? (found.reason ?? null) : null;
}
