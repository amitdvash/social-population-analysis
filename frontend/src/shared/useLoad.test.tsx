import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { TestQueryProvider } from "../test/TestQueryProvider";
import { useLoad, useReloadAfterChange } from "./useLoad";

const wrapper = TestQueryProvider;

afterEach(() => vi.useRealTimers());

test("is loading until the data arrives, then done with the data", async () => {
  const { result } = renderHook(() => useLoad(["datasets"], async () => ["pandora_v1"]), {
    wrapper,
  });

  expect(result.current.load).toEqual({ state: "loading" });
  await waitFor(() => expect(result.current.load).toEqual({ state: "done", data: ["pandora_v1"] }));
});

test("after an error, retry shows loading again and then the data", async () => {
  let answer: (value: string) => void = () => undefined;
  const fetch = vi
    .fn<() => Promise<string>>()
    .mockRejectedValueOnce(new Error("offline"))
    .mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
  const { result } = renderHook(() => useLoad(["overview"], fetch), { wrapper });
  await waitFor(() =>
    expect(result.current.load).toEqual({ state: "error", error: new Error("offline") }),
  );

  act(() => result.current.retry());

  await waitFor(() => expect(result.current.load).toEqual({ state: "loading" }));
  act(() => answer("loaded"));
  await waitFor(() => expect(result.current.load).toEqual({ state: "done", data: "loaded" }));
});

test("a new key loads again and never shows the previous key's data", async () => {
  const fetch = vi.fn(async (projectId: number) => `project ${projectId}`);
  const { result, rerender } = renderHook(
    ({ projectId }) => useLoad(["project", projectId], () => fetch(projectId)),
    { wrapper, initialProps: { projectId: 1 } },
  );
  await waitFor(() => expect(result.current.load).toEqual({ state: "done", data: "project 1" }));

  rerender({ projectId: 2 });

  expect(result.current.load).toEqual({ state: "loading" });
  await waitFor(() => expect(result.current.load).toEqual({ state: "done", data: "project 2" }));
});

test("two users of the same key share one request", async () => {
  const fetch = vi.fn(async () => ["Omri"]);
  const { result } = renderHook(
    () => [useLoad(["members", 1], fetch), useLoad(["members", 1], fetch)],
    { wrapper },
  );

  await waitFor(() => expect(result.current[1].load.state).toBe("done"));
  expect(fetch).toHaveBeenCalledTimes(1);
});

test("after a change, every loaded key loads again, still showing its data until then", async () => {
  let members = ["Omri"];
  let activeRuns = 1;
  const { result } = renderHook(
    () => ({
      members: useLoad(["members", 1], async () => members),
      activeRuns: useLoad(["activeRunCount", 1], async () => activeRuns),
      reloadAfterChange: useReloadAfterChange(),
    }),
    { wrapper },
  );
  await waitFor(() => expect(result.current.activeRuns.load.state).toBe("done"));

  members = ["Omri", "Amit"];
  activeRuns = 0;
  act(() => void result.current.reloadAfterChange());

  expect(result.current.members.load).toEqual({ state: "done", data: ["Omri"] });
  await waitFor(() => expect(result.current.activeRuns.load).toEqual({ state: "done", data: 0 }));
  expect(result.current.members.load).toEqual({ state: "done", data: ["Omri", "Amit"] });
});

test("data that loaded stays on screen when a later refresh fails", async () => {
  const fetch = vi
    .fn<() => Promise<string[]>>()
    .mockResolvedValueOnce(["Omri"])
    .mockRejectedValueOnce(new Error("offline"));
  const { result } = renderHook(
    () => ({ members: useLoad(["members", 1], fetch), reloadAfterChange: useReloadAfterChange() }),
    { wrapper },
  );
  await waitFor(() => expect(result.current.members.load.state).toBe("done"));

  await act(() => result.current.reloadAfterChange());

  expect(fetch).toHaveBeenCalledTimes(2);
  expect(result.current.members.load).toEqual({ state: "done", data: ["Omri"] });
});

test("reloads by itself while refreshAfter gives a delay, and stops when it gives false", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let runStatus = "running";
  const fetch = vi.fn(async () => runStatus);
  const { result } = renderHook(
    () =>
      useLoad(["run", 1], fetch, {
        refreshAfter: (status) => (status === "running" ? 5000 : false),
      }),
    { wrapper },
  );
  await waitFor(() => expect(result.current.load).toEqual({ state: "done", data: "running" }));

  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(fetch).toHaveBeenCalledTimes(2);

  runStatus = "succeeded";
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(result.current.load).toEqual({ state: "done", data: "succeeded" });
  expect(fetch).toHaveBeenCalledTimes(3);

  await act(() => vi.advanceTimersByTimeAsync(60_000));
  expect(fetch).toHaveBeenCalledTimes(3);
});

test("without refreshAfter the data never reloads by itself", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetch = vi.fn(async () => "once");
  const { result } = renderHook(() => useLoad(["once"], fetch), { wrapper });
  await waitFor(() => expect(result.current.load.state).toBe("done"));

  await act(() => vi.advanceTimersByTimeAsync(60_000));

  expect(fetch).toHaveBeenCalledTimes(1);
});

test("while not enabled it stays loading without fetching, and loads once enabled", async () => {
  const fetch = vi.fn(async () => "counted");
  const { result, rerender } = renderHook(({ enabled }) => useLoad(["count"], fetch, { enabled }), {
    wrapper,
    initialProps: { enabled: false },
  });

  expect(result.current.load).toEqual({ state: "loading" });
  expect(fetch).not.toHaveBeenCalled();

  rerender({ enabled: true });

  await waitFor(() => expect(result.current.load).toEqual({ state: "done", data: "counted" }));
});
