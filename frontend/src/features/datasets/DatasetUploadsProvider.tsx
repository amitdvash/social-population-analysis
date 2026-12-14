import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { useToast } from "../../design-system";
import { formatCount } from "../../shared/format";
import { uploadDataset, type DatasetUpload } from "./api";
import { describeUploadError } from "./uploadErrors";
import { StartUploadContext, UploadProgressContext, type UploadProgress } from "./uploads";

/**
 * Runs dataset uploads above the routes, so opening another page doesn't cancel one. While
 * files are being sent, closing the tab asks first: sending can't continue without the page.
 */
export function DatasetUploadsProvider({ children }: { children: React.ReactNode }) {
  const [uploads, setUploads] = useState<UploadProgress[]>([]);
  const lastId = useRef(0);
  // AppRoutes mounts this only for a logged-in user. After Log out an upload still in
  // flight says nothing, so the next user on this tab never sees it.
  const isMounted = useRef(true);
  const queryClient = useQueryClient();
  const showToast = useToast();
  // Only while files are still being sent: once they're all on the server, it finishes
  // converting and saves the dataset even if the tab closes.
  const isSending = uploads.some((upload) => !upload.isConverting);

  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);

  useEffect(() => {
    if (!isSending) return;
    const askFirst = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      // Older Chromium asks only when returnValue is set.
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", askFirst);
    return () => window.removeEventListener("beforeunload", askFirst);
  }, [isSending]);

  const start = useCallback(
    (projectId: number, upload: DatasetUpload) => {
      const id = ++lastId.current;
      let isDetached = false;
      let shownPercent = 0;
      setUploads((current) => [
        ...current,
        { id, name: upload.name, percent: 0, isConverting: false },
      ]);

      const result = uploadDataset(projectId, upload, (sentFraction) => {
        const percent = Math.floor(sentFraction * 100);
        // Progress events come every few milliseconds; the top bar shows whole percents.
        if (percent === shownPercent || !isMounted.current) return;
        shownPercent = percent;
        setUploads((current) =>
          current.map((progress) =>
            progress.id === id ? { ...progress, percent, isConverting: percent === 100 } : progress,
          ),
        );
      });
      result
        .then(
          (dataset) => {
            void queryClient.invalidateQueries({ queryKey: ["datasets", projectId] });
            if (isDetached && isMounted.current) {
              showToast({
                tone: "success",
                message: `Dataset ${dataset.name} uploaded. ${formatCount(dataset.report.posts_kept)} posts kept.`,
              });
            }
          },
          (error: unknown) => {
            if (isDetached && isMounted.current) {
              showToast({
                tone: "error",
                message: `Upload of ${upload.name} failed. ${describeUploadError(error) ?? "Check your connection and upload it again."}`,
              });
            }
          },
        )
        .finally(
          () =>
            isMounted.current &&
            setUploads((current) => current.filter((progress) => progress.id !== id)),
        );

      return {
        result,
        detach: () => {
          isDetached = true;
        },
      };
    },
    [queryClient, showToast],
  );

  return (
    <StartUploadContext value={start}>
      <UploadProgressContext value={uploads}>{children}</UploadProgressContext>
    </StartUploadContext>
  );
}
