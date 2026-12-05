import { expect, test } from "vitest";

import { readCsvHeader } from "./csvHeader";

const csv = (content: string) => new File([content], "posts.csv", { type: "text/csv" });

test("returns the column names in the first row only", async () => {
  expect(await readCsvHeader(csv("post_id,author_id,text\n1,7,hello\n"))).toEqual([
    "post_id",
    "author_id",
    "text",
  ]);
});

test("reads quoted names, with commas and escaped quotes inside them", async () => {
  expect(await readCsvHeader(csv('"id","body, raw","the ""score"""\r\n1,a,2'))).toEqual([
    "id",
    "body, raw",
    'the "score"',
  ]);
});

test("ignores a byte order mark and spaces around names", async () => {
  expect(await readCsvHeader(csv("﻿ author_id , username\n"))).toEqual(["author_id", "username"]);
});

test("returns no columns for an empty file", async () => {
  expect(await readCsvHeader(csv(""))).toEqual([]);
});
