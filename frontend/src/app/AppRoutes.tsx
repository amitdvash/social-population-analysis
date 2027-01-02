import Button from "@mui/material/Button";
import { lazy, Suspense, type ComponentType, type ReactNode } from "react";
import { Link, Navigate, Outlet, Route, Routes } from "react-router";

import { LoadingState, PageHeader } from "../design-system";
import { DatasetUploadsProvider } from "../features/datasets/DatasetUploadsProvider";
import { RequireAdmin, RequireFeature, RequirePasswordChanged, RequireSession } from "./guards";
import { AdminLayout, GlobalLayout, ProjectLayout } from "./layouts";

// The DataGrid only loads on pages that use it, so every page is a lazy route.
function lazyPage<Name extends string>(
  load: () => Promise<Record<Name, ComponentType>>,
  name: Name,
) {
  return lazy(() => load().then((module) => ({ default: module[name] })));
}

const LoginPage = lazyPage(() => import("../features/accounts/pages/LoginPage"), "LoginPage");
const ForgotPasswordPage = lazyPage(
  () => import("../features/accounts/pages/ForgotPasswordPage"),
  "ForgotPasswordPage",
);
const ResetPasswordPage = lazyPage(
  () => import("../features/accounts/pages/ResetPasswordPage"),
  "ResetPasswordPage",
);
const ChangePasswordPage = lazyPage(
  () => import("../features/accounts/pages/ChangePasswordPage"),
  "ChangePasswordPage",
);
const ProjectsPage = lazyPage(
  () => import("../features/projects/pages/ProjectsPage"),
  "ProjectsPage",
);
const MembersPage = lazyPage(() => import("../features/projects/pages/MembersPage"), "MembersPage");
const StatisticsPage = lazyPage(
  () => import("../features/datasets/pages/StatisticsPage"),
  "StatisticsPage",
);
const DatasetsPage = lazyPage(
  () => import("../features/datasets/pages/DatasetsPage"),
  "DatasetsPage",
);

const DatasetPage = lazyPage(() => import("../features/datasets/pages/DatasetPage"), "DatasetPage");
const UploadDatasetPage = lazyPage(
  () => import("../features/datasets/pages/UploadDatasetPage"),
  "UploadDatasetPage",
);
const RunsPage = lazyPage(() => import("../features/jobs/pages/RunsPage"), "RunsPage");
const RunDetailPage = lazyPage(
  () => import("../features/jobs/pages/RunDetailPage"),
  "RunDetailPage",
);

const QuestionnaireRunsPage = lazyPage(
  () => import("../features/questionnaires/pages/QuestionnaireRunsPage"),
  "QuestionnaireRunsPage",
);
const QuestionnaireResultsPage = lazyPage(
  () => import("../features/questionnaires/pages/QuestionnaireResultsPage"),
  "QuestionnaireResultsPage",
);
const QuestionnaireLibraryPage = lazyPage(
  () => import("../features/questionnaires/pages/QuestionnaireLibraryPage"),
  "QuestionnaireLibraryPage",
);
const AddQuestionnairePage = lazyPage(
  () => import("../features/questionnaires/pages/AddQuestionnairePage"),
  "AddQuestionnairePage",
);

const EmotionRunsPage = lazyPage(
  () => import("../features/emotions/pages/EmotionRunsPage"),
  "EmotionRunsPage",
);
const EmotionResultsPage = lazyPage(
  () => import("../features/emotions/pages/EmotionResultsPage"),
  "EmotionResultsPage",
);
const TopicsPage = lazyPage(() => import("../features/topics/pages/TopicsPage"), "TopicsPage");
const RunTopicModelingPage = lazyPage(
  () => import("../features/topics/pages/RunTopicModelingPage"),
  "RunTopicModelingPage",
);

const SettingsPage = lazyPage(
  () => import("../features/accounts/pages/SettingsPage"),
  "SettingsPage",
);
const UsersPage = lazyPage(() => import("../features/accounts/pages/UsersPage"), "UsersPage");
const FeaturesPage = lazyPage(
  () => import("../features/features/pages/FeaturesPage"),
  "FeaturesPage",
);

const VersionPage = lazyPage(() => import("../features/updates/pages/VersionPage"), "VersionPage");

// The gallery is a development tool. Importing it only when DEV is true keeps its code
// out of the production build, not just its route.
const KitPage = import.meta.env.DEV
  ? lazy(() => import("./kit/KitPage").then((module) => ({ default: module.KitPage })))
  : null;

// A page outside the app shell, which has no Suspense of its own.
const standalone = (page: ReactNode) => <Suspense fallback={<LoadingState />}>{page}</Suspense>;

function NotFound() {
  return (
    <PageHeader
      title="Page not found"
      description="This page doesn't exist, or hasn't been built yet."
      action={
        <Button variant="outlined" component={Link} to="/">
          Back to Projects
        </Button>
      }
    />
  );
}

// Uploads belong to the logged-in user: Log out unmounts them with the pages.
function WithUploads() {
  return (
    <DatasetUploadsProvider>
      <Outlet />
    </DatasetUploadsProvider>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      {KitPage && <Route path="kit" element={standalone(<KitPage />)} />}
      <Route path="login" element={standalone(<LoginPage />)} />
      <Route path="forgot-password" element={standalone(<ForgotPasswordPage />)} />
      <Route path="reset-password" element={standalone(<ResetPasswordPage />)} />
      <Route element={<RequireSession />}>
        <Route path="change-password" element={standalone(<ChangePasswordPage />)} />
        <Route element={<RequirePasswordChanged />}>
          <Route element={<WithUploads />}>
            <Route path="projects/:projectId" element={<ProjectLayout />}>
              <Route index element={<StatisticsPage />} />
              <Route path="datasets" element={<DatasetsPage />} />
              <Route path="datasets/upload" element={<UploadDatasetPage />} />
              <Route path="datasets/:datasetId" element={<DatasetPage />} />
              <Route element={<RequireFeature feature="questionnaires" />}>
                <Route path="questionnaires" element={<QuestionnaireRunsPage />} />
                <Route path="questionnaires/library" element={<QuestionnaireLibraryPage />} />
                <Route path="questionnaires/library/new" element={<AddQuestionnairePage />} />
                {/* The address of the old run form, still in bookmarks and browser history. */}
                <Route
                  path="questionnaires/new"
                  element={<Navigate to="../questionnaires" replace />}
                />
                <Route path="questionnaires/:runId" element={<QuestionnaireResultsPage />} />
              </Route>
              <Route element={<RequireFeature feature="emotions" />}>
                <Route path="emotions" element={<EmotionRunsPage />} />
                <Route path="emotions/:runId" element={<EmotionResultsPage />} />
              </Route>
              <Route element={<RequireFeature feature="topics" />}>
                <Route path="topics" element={<TopicsPage />} />
                <Route path="topics/new" element={<RunTopicModelingPage />} />
              </Route>
              <Route path="runs" element={<RunsPage />} />
              <Route path="runs/:runId" element={<RunDetailPage />} />
              <Route path="members" element={<MembersPage />} />
              <Route path="*" element={<NotFound />} />
            </Route>
            <Route element={<GlobalLayout />}>
              <Route index element={<ProjectsPage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route element={<RequireAdmin />}>
                <Route path="admin" element={<AdminLayout />}>
                  <Route index element={<UsersPage />} />
                  <Route path="features" element={<FeaturesPage />} />
                  <Route path="version" element={<VersionPage />} />
                </Route>
              </Route>
              <Route path="*" element={<NotFound />} />
            </Route>
          </Route>
        </Route>
      </Route>
    </Routes>
  );
}
