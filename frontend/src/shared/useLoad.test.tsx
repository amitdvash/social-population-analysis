import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { TestQueryProvider } from "../test/TestQueryProvider";
import { useLoad, useReloadAfterChange } from "./useLoad";

const wrapper = TestQueryProvider;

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
