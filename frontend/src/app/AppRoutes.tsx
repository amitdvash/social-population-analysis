import { lazy, Suspense } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router";

import { AppShell, LoadingState, type NavItem } from "../design-system";

// The DataGrid only loads on pages that use it, so every page is a lazy route.
const DatasetsPage = lazy(() =>
  import("../features/datasets/pages/DatasetsPage").then((module) => ({
    default: module.DatasetsPage,
  })),
);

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

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<ProjectLayout />}>
        <Route index element={<Navigate to="/datasets" replace />} />
        <Route path="datasets" element={<DatasetsPage />} />
      </Route>
    </Routes>
  );
}
