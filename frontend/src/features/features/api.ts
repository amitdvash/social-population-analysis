import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import { useLoad } from "../../shared/useLoad";

/** An optional feature as the admin sees it: on or off, and whether the server is ready. */
export type Feature = components["schemas"]["FeatureOut"];
export type FeatureStatus = Feature["status"];

/** The keys of the features that are on and ready, e.g. ["emotions", "topics"]. */
export async function listUsableFeatures(): Promise<string[]> {
  return (await unwrap(api.GET("/api/features"))).keys;
}

/** The usable features, loaded once and shared by the menu and the routes. */
export function useUsableFeatures() {
  return useLoad(["usableFeatures"], listUsableFeatures);
}

export function listFeatures(): Promise<Feature[]> {
  return unwrap(api.GET("/api/admin/features"));
}

/** Turning on a feature that needs setup starts its setup on the server. */
export function setFeatureEnabled(key: string, enabled: boolean): Promise<Feature> {
  return unwrap(
    api.PATCH("/api/admin/features/{key}", { params: { path: { key } }, body: { enabled } }),
  );
}
