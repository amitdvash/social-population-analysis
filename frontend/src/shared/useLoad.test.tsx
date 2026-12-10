import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { TestQueryProvider } from "./TestQueryProvider";
import { useLoad } from "./useLoad";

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
  await waitFor(() => expect(result.current.load).toEqual({ state: "error" }));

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

test("retry after a change loads the new data while still showing the current data", async () => {
  let members = ["Omri"];
  const { result } = renderHook(() => useLoad(["members", 1], async () => members), {
    wrapper,
  });
  await waitFor(() => expect(result.current.load).toEqual({ state: "done", data: ["Omri"] }));

  members = ["Omri", "Amit"];
  act(() => result.current.retry());

  expect(result.current.load).toEqual({ state: "done", data: ["Omri"] });
  await waitFor(() =>
    expect(result.current.load).toEqual({ state: "done", data: ["Omri", "Amit"] }),
  );
});
