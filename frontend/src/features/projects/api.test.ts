import { expect, test } from "vitest";

import { fakeApi } from "../../api/fakeApi";
import type { components } from "../../api/schema";
import { listProjects } from "./api";

type Project = components["schemas"]["ProjectOut"];

const aProject = (id: number): Project => ({
  id,
  name: `Project ${id}`,
  created_at: "2026-10-12T09:00:00Z",
  my_role: null,
});

test("listProjects asks for the next page until it has every project", async () => {
  const all = Array.from({ length: 101 }, (_, index) => aProject(index + 1));
  const requests = fakeApi({
    "GET /api/projects": (request) => {
      const page = Number(new URL(request.url).searchParams.get("page"));
      return {
        status: 200,
        body: { items: all.slice((page - 1) * 100, page * 100), total: 101, page, page_size: 100 },
      };
    },
  });

  const projects = await listProjects();

  expect(projects).toHaveLength(101);
  expect(projects.at(-1)?.name).toBe("Project 101");
  expect(requests.map((request) => new URL(request.url).searchParams.get("page"))).toEqual([
    "1",
    "2",
  ]);
});
