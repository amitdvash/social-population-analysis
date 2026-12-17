import Button from "@mui/material/Button";
import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, expect, test, vi } from "vitest";

import { ApiError } from "../../api/client";
import { ToastProvider } from "../../design-system";
import { theme } from "../../design-system/theme";
import { renderWithProviders } from "../../test/renderWithProviders";
import { TestQueryProvider } from "../../test/TestQueryProvider";
import { uploadDataset, type DatasetOut, type DatasetUpload } from "./api";
import { UploadStatus } from "./components/UploadStatus";
import { DatasetUploadsProvider } from "./DatasetUploadsProvider";
import { useStartUpload, type StartedUpload } from "./uploads";

vi.mock("./api");

const file = (name: string, bytes: number) => new File(["x".repeat(bytes)], name);
const upload: DatasetUpload = {
  name: "pandora_v1",
  authorsFile: file("authors.csv", 200),
  postsFile: file("posts.csv", 800),
  mapping: {
    authors: { author_id: "id", username: null, population: null, metadata_columns: [] },
    posts: {
      post_id: "id",
      author_id: "author",
      text: "text",
      created_at: "time",
      lang: null,
      metadata_columns: [],
    },
  },
};
const dataset = {
  id: 4,
  name: "pandora_v1",
  report: { posts_kept: 3104552 },
} as DatasetOut;

let answer: { resolve: (dataset: DatasetOut) => void; reject: (error: unknown) => void };
let reportProgress: (sentFraction: number) => void;
let started: StartedUpload;

function StartButton() {
  const start = useStartUpload();
  return <Button onClick={() => (started = start(1, upload))}>Start</Button>;
}

async function startUpload() {
  renderWithProviders(
    <>
      <UploadStatus />
      <StartButton />
    </>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Start" }));
}

beforeEach(() => {
  vi.mocked(uploadDataset).mockImplementation((_projectId, _upload, onProgress) => {
    reportProgress = onProgress ?? (() => undefined);
    return new Promise((resolve, reject) => (answer = { resolve, reject }));
  });
});

test("the top bar shows how much is sent, then that the server is converting, then nothing", async () => {
  await startUpload();
  const chip = () => screen.getByRole("status", { name: /pandora_v1/ });
  expect(chip().textContent).toBe("Uploading pandora_v1 · 0%");

  act(() => reportProgress(0.45));
  expect(chip().textContent).toBe("Uploading pandora_v1 · 45%");
  // Announced by phase only, so a screen reader doesn't read out every percent.
  expect(chip().getAttribute("aria-label")).toBe("Uploading pandora_v1");

  act(() => reportProgress(1));
  expect(chip().textContent).toBe("Converting pandora_v1…");
  expect(chip().getAttribute("aria-label")).toBe("Converting pandora_v1");

  await act(async () => answer.resolve(dataset));
  expect(screen.queryByRole("status", { name: /pandora_v1/ })).toBeNull();
});

test("after the page left, a toast says the upload finished", async () => {
  await startUpload();
  started.detach();

  await act(async () => answer.resolve(dataset));

  expect(screen.getByText("Dataset pandora_v1 uploaded. 3,104,552 posts kept.")).toBeTruthy();
});

test("while the page is still open, it shows the result itself and no toast", async () => {
  await startUpload();

  await act(async () => answer.resolve(dataset));

  expect(screen.queryByText(/uploaded\./)).toBeNull();
});

test("after the page left, a failed upload says why in a toast that stays", async () => {
  await startUpload();
  started.detach();

  await act(async () => {
    answer.reject(
      new ApiError(409, {
        code: "dataset_name_taken",
        message: "This project already has a dataset named pandora_v1.",
      }),
    );
    await started.result.catch(() => undefined);
  });

  expect(screen.getByRole("alert").textContent).toBe(
    "Upload of pandora_v1 failed. This project already has a dataset named pandora_v1. Nothing was saved.",
  );
});

test("closing the tab while files are sent asks first, and not once the server has them", async () => {
  await startUpload();
  const closing = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(closing);
  expect(closing.defaultPrevented).toBe(true);

  // Converting: the server saves the dataset even if the tab closes.
  act(() => reportProgress(1));

  const closingLater = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(closingLater);
  expect(closingLater.defaultPrevented).toBe(false);
});

test("after Log out removes the uploads, one still in flight says nothing to the next user", async () => {
  // Log out swaps the logged-in routes, the uploads with them, for the login page; the
  // toasts stay, as they do in the app.
  function App() {
    const [isLoggedIn, setIsLoggedIn] = useState(true);
    return (
      <ToastProvider>
        <Button onClick={() => setIsLoggedIn(false)}>Log out</Button>
        {isLoggedIn && (
          <DatasetUploadsProvider>
            <StartButton />
          </DatasetUploadsProvider>
        )}
      </ToastProvider>
    );
  }
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <App />
      </TestQueryProvider>
    </ThemeProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Start" }));
  started.detach();

  await userEvent.click(screen.getByRole("button", { name: "Log out" }));
  await act(async () => answer.resolve(dataset));

  expect(screen.queryByText(/uploaded\./)).toBeNull();
});
