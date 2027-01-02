import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import { useEnabledFeatures } from "../../shared/features";
import { useLoad } from "../../shared/useLoad";

/** The version this installation runs. */
export type Version = components["schemas"]["VersionOut"];
/** A version that is newer than this installation. */
export type Release = components["schemas"]["ReleaseOut"];
/** What the last check found. */
export type Update = components["schemas"]["UpdateOut"];

// The key of the notice in the backend's features/constants.py.
const FEATURE = "update_notice";

export function getVersion(): Promise<Version> {
  return unwrap(api.GET("/api/admin/version"));
}

function getUpdate(): Promise<Update> {
  return unwrap(api.GET("/api/admin/update"));
}

/**
 * What the last check for a newer release found. Loads only while the notice is on, and for
 * admins only. `isOff` is true when an admin turned the notice off.
 */
export function useUpdate() {
  const features = useEnabledFeatures();
  const isOn =
    features.load.state === "done" && features.load.data.some((feature) => feature.key === FEATURE);
  const update = useLoad(["update"], getUpdate, { enabled: isOn });
  // Without the list of features the check never starts loading.
  const { load, retry } =
    features.load.state === "error" ? { ...features, load: features.load } : update;
  return {
    isOff: features.load.state === "done" && !isOn,
    load,
    retry,
  };
}
