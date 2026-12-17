import type { components } from "../api/schema";

export type RunStatus = components["schemas"]["JobStatus"];

/** How often an open run page or list asks the server again while a run is active. */
export const REFRESH_MS = 5000;

export const isActive = (run: { status: RunStatus }) =>
  run.status === "queued" || run.status === "running";
