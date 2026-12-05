import { ErrorState, LoadingState } from "../design-system";
import type { Load } from "./useLoad";

type LoadedProps<T> = {
  load: Load<T>;
  onRetry: () => void;
  /** What failed, e.g. "The runs didn't load." The retry advice is added. */
  errorMessage: string;
  /** `table` shows skeleton rows while loading. */
  loadingVariant?: "table" | "spinner";
  children: (data: T) => React.ReactNode;
};

/** The design system's loading and error states around content that loads. */
export function Loaded<T>({
  load,
  onRetry,
  errorMessage,
  loadingVariant = "table",
  children,
}: LoadedProps<T>) {
  if (load.state === "loading") return <LoadingState variant={loadingVariant} />;
  if (load.state === "error") {
    return (
      <ErrorState
        description={`${errorMessage} Check your connection and try again.`}
        onRetry={onRetry}
      />
    );
  }
  return <>{children(load.data)}</>;
}
