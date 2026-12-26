import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";

/** An optional feature as the admin sees it: on or off, and whether the server is ready. */
export type Feature = components["schemas"]["FeatureOut"];
export type FeatureStatus = Feature["status"];

export function listFeatures(): Promise<Feature[]> {
  return unwrap(api.GET("/api/admin/features"));
}

/** Turning on a feature that needs setup starts its setup on the server. */
export function setFeatureEnabled(key: string, enabled: boolean): Promise<Feature> {
  return unwrap(
    api.PATCH("/api/admin/features/{key}", { params: { path: { key } }, body: { enabled } }),
  );
}
