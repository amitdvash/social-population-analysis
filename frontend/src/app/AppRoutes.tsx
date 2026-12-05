import Button from "@mui/material/Button";
import { lazy, Suspense } from "react";
import { Link, Navigate, Outlet, Route, Routes } from "react-router";

import { AppShell, LoadingState, PageHeader, type NavItem } from "../design-system";

// The DataGrid only loads on pages that use it, so every page is a lazy route.
const DatasetsPage = lazy(() =>
  import("../features/datasets/pages/DatasetsPage").then((module) => ({
    default: module.DatasetsPage,
  })),
);
const UploadDatasetPage = lazy(() =>
  import("../features/datasets/pages/UploadDatasetPage").then((module) => ({
    default: module.UploadDatasetPage,
  })),
);

// The gallery is a development tool. Importing it only when DEV is true keeps its code
// out of the production build, not just its route.
const KitPage = import.meta.env.DEV
  ? lazy(() => import("./kit/KitPage").then((module) => ({ default: module.KitPage })))
  : null;

// One entry per project page. Add yours here when its page exists.
const PROJECT_NAV: NavItem[] = [{ label: "Datasets", to: "/datasets" }];

function ProjectLayout() {
  return (
    <AppShell navItems={PROJECT_NAV}>
      <Suspense fallback={<LoadingState variant="table" />}>
        <Outlet />
      </Suspense>
    </AppShell>
  );
}

function NotFound() {
  return (
    <PageHeader
      title="Page not found"
      description="This page doesn't exist, or hasn't been built yet."
      action={
        <Button variant="outlined" component={Link} to="/datasets">
          Back to Datasets
        </Button>
      }
    />
  );
}

export function AppRoutes() {
  return (
    <Routes>
      {KitPage && (
        <Route
          path="kit"
          element={
            <Suspense fallback={<LoadingState />}>
              <KitPage />
            </Suspense>
          }
        />
      )}
      <Route element={<ProjectLayout />}>
        <Route index element={<Navigate to="/datasets" replace />} />
        <Route path="datasets" element={<DatasetsPage />} />
        <Route path="datasets/upload" element={<UploadDatasetPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
