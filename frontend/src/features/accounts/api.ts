import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";

/** The logged-in user, as login and GET /api/auth/me return it. */
export type Profile = components["schemas"]["ProfileOut"];

/** Sets the session cookie. A wrong email or password is a 401 `invalid_credentials`. */
export function logIn(email: string, password: string): Promise<Profile> {
  return unwrap(api.POST("/api/auth/login", { body: { email, password } }));
}

export function logOut(): Promise<void> {
  return unwrap(api.POST("/api/auth/logout"));
}

export function getCurrentUser(): Promise<Profile> {
  return unwrap(api.GET("/api/auth/me"));
}

// Same limits as the backend (accounts/constants.py).
export const PASSWORD_MIN_LENGTH = 10;
export const PASSWORD_MAX_LENGTH = 128;
export const NOT_PRINTABLE_ASCII = /[^\x20-\x7E]/;
export const PASSWORD_ASCII_ONLY_MESSAGE =
  "Use English letters, numbers and symbols only. Check that your keyboard is set to English.";

/** A wrong current password or a new one that breaks the rules is a 400 with the reason. */
export function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  return unwrap(
    api.POST("/api/auth/change-password", {
      body: { current_password: currentPassword, new_password: newPassword },
    }),
  );
}

/** The user's own OpenRouter key, as Settings shows it; the key itself never comes back. */
export type LlmAccount = {
  provider: "openrouter";
  /** e.g. "sk-or-v1-…3f9a", or null when no key is saved. */
  masked_key: string | null;
  /** e.g. "last used today for run #14". */
  last_used: string | null;
};

let mockLlmAccount: LlmAccount = {
  provider: "openrouter",
  masked_key: "sk-or-v1-••••••••••••••••••••3f9a",
  last_used: "last used today for run #14",
};

// Mocks of the LLM account endpoints, which come with the LLM client (#69).
export async function getLlmAccount(): Promise<LlmAccount> {
  return mockLlmAccount;
}

export async function saveLlmKey(apiKey: string): Promise<LlmAccount> {
  mockLlmAccount = {
    provider: "openrouter",
    masked_key: `${apiKey.slice(0, 9)}••••••••••••••••••••${apiKey.slice(-4)}`,
    last_used: null,
  };
  return mockLlmAccount;
}

export async function removeLlmKey(): Promise<void> {
  mockLlmAccount = { provider: "openrouter", masked_key: null, last_used: null };
}

/** A user account, as the admin's Users page shows it. */
export type UserAccount = {
  id: number;
  full_name: string;
  email: string;
  role: Profile["role"];
  is_active: boolean;
  /** ISO 8601 date and time, with a timezone; null before the first login. */
  last_login_at: string | null;
};

/** A new account and the password it logs in with once. */
export type CreatedUser = { user: UserAccount; temporary_password: string };

const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3600_000).toISOString();

let mockUsers: UserAccount[] = [
  {
    id: 1,
    full_name: "Noa Tal",
    email: "noa.tal@example.com",
    role: "user",
    is_active: true,
    last_login_at: hoursAgo(1),
  },
  {
    id: 2,
    full_name: "Omri Hershkovich",
    email: "omri.h@example.com",
    role: "admin",
    is_active: true,
    last_login_at: hoursAgo(0),
  },
  {
    id: 3,
    full_name: "Amit Dvash",
    email: "amit.d@example.com",
    role: "admin",
    is_active: true,
    last_login_at: hoursAgo(26),
  },
  {
    id: 4,
    full_name: "Dana Levi",
    email: "dana.levi@example.com",
    role: "user",
    is_active: true,
    last_login_at: "2026-12-02T10:00:00Z",
  },
  {
    id: 5,
    full_name: "Yoav Cohen",
    email: "yoav.c@example.com",
    role: "user",
    is_active: false,
    last_login_at: "2026-09-03T10:00:00Z",
  },
];

function temporaryPassword(): string {
  const alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  return Array.from(
    crypto.getRandomValues(new Uint32Array(14)),
    (value) => alphabet[value % alphabet.length],
  ).join("");
}

// Mocks of the admin user endpoints (#36).
export async function listUsers(): Promise<UserAccount[]> {
  return mockUsers;
}

export async function createUser(
  fullName: string,
  email: string,
  role: Profile["role"],
): Promise<CreatedUser> {
  if (mockUsers.some((user) => user.email === email.trim().toLowerCase())) throw new Error("409");
  const user: UserAccount = {
    id: Math.max(...mockUsers.map((candidate) => candidate.id)) + 1,
    full_name: fullName.trim(),
    email: email.trim().toLowerCase(),
    role,
    is_active: true,
    last_login_at: null,
  };
  mockUsers = [...mockUsers, user];
  return { user, temporary_password: temporaryPassword() };
}

/** Returns the new temporary password; the user changes it at the next login. */
export async function resetPassword(userId: number): Promise<string> {
  if (!mockUsers.some((user) => user.id === userId)) throw new Error("404");
  return temporaryPassword();
}

export async function setUserActive(userId: number, isActive: boolean): Promise<void> {
  mockUsers = mockUsers.map((user) =>
    user.id === userId ? { ...user, is_active: isActive } : user,
  );
}
