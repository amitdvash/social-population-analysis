import { createContext, useContext } from "react";

import type { DatasetOut, DatasetUpload } from "./api";

/** An upload in progress, as the top bar shows it. */
export type UploadProgress = { id: number; name: string; percent: number; isConverting: boolean };

export type StartedUpload = {
  result: Promise<DatasetOut>;
  /** The page that started it is gone: report the outcome with a toast instead. */
  detach: () => void;
};

type StartUpload = (projectId: number, upload: DatasetUpload) => StartedUpload;

// Two contexts: the progress changes every percent, and the page that only starts uploads
// shouldn't render again each time.
export const StartUploadContext = createContext<StartUpload | null>(null);
export const UploadProgressContext = createContext<UploadProgress[] | null>(null);

/** Starts a dataset upload that keeps going when the user opens another page. */
export function useStartUpload(): StartUpload {
  const start = useContext(StartUploadContext);
  if (!start) throw new Error("useStartUpload is used outside DatasetUploadsProvider");
  return start;
}

/** The dataset uploads in progress. */
export function useUploadProgress(): UploadProgress[] {
  const uploads = useContext(UploadProgressContext);
  if (!uploads) throw new Error("useUploadProgress is used outside DatasetUploadsProvider");
  return uploads;
}
