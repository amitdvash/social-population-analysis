import { expect, test } from "vitest";

import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, generateTemporaryPassword } from "./api";

test("a generated temporary password is long enough, letters and digits only, and new each time", () => {
  const passwords = Array.from({ length: 20 }, generateTemporaryPassword);

  for (const password of passwords) {
    expect(password.length).toBeGreaterThanOrEqual(14);
    expect(password.length).toBeGreaterThanOrEqual(PASSWORD_MIN_LENGTH);
    expect(password.length).toBeLessThanOrEqual(PASSWORD_MAX_LENGTH);
    expect(password).toMatch(/^[A-Za-z0-9]+$/);
  }
  expect(new Set(passwords).size).toBe(passwords.length);
});
