import { useParams } from "react-router";

/** The project in the URL, `/projects/:projectId/…`. */
export function useProjectId(): number {
  return Number(useParams().projectId);
}
