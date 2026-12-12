import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import { fetchAllPages } from "../../shared/fetchAllPages";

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

/** For a request that got no answer from the API at all. */
export const CONNECTION_FAILURE_MESSAGE =
  "Couldn't reach the server. Check your connection and try again.";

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

/** What the login page may offer, e.g. whether password reset by email is set up. */
export type AuthOptions = components["schemas"]["AuthOptionsOut"];

export function getAuthOptions(): Promise<AuthOptions> {
  return unwrap(api.GET("/api/auth/options"));
}

/** Emails a reset link if an active account has this email; the answer is the same either way. */
export async function requestPasswordReset(email: string): Promise<void> {
  await unwrap(api.POST("/api/auth/forgot-password", { body: { email } }));
}

/**
 * Sets a new password from a reset link and ends every session of the user. A link that is
 * unknown, expired, used or superseded is a 400 `invalid_reset_link`; a password that breaks
 * the rules is a 400 `invalid_password`.
 */
export function resetPasswordWithLink(token: string, newPassword: string): Promise<void> {
  return unwrap(
    api.POST("/api/auth/reset-password", { body: { token, new_password: newPassword } }),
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

/** A user as the admin's Users page shows them. */
export type UserAccount = components["schemas"]["UserOut"];

export type Role = components["schemas"]["Role"];

/** The fields the admin can change; a field left out stays as it is. */
export type UserChanges = components["schemas"]["UpdateUserIn"];

/** Every user, active ones only unless `includeInactive`; ordered by id. */
export function listUsers(includeInactive: boolean): Promise<UserAccount[]> {
  return fetchAllPages((page, pageSize) =>
    unwrap(
      api.GET("/api/admin/users", {
        params: { query: { page, page_size: pageSize, include_inactive: includeInactive } },
      }),
    ),
  );
}

/**
 * The user must change `temporaryPassword` at the first login. An email that is taken is a
 * 409 `email_taken`; a bad email, name or password is a 400 `invalid_field` or `invalid_password`.
 */
export function createUser(
  email: string,
  fullName: string,
  role: Role,
  temporaryPassword: string,
): Promise<UserAccount> {
  return unwrap(
    api.POST("/api/admin/users", {
      body: { email, full_name: fullName, role, temporary_password: temporaryPassword },
    }),
  );
}

/**
 * An email that is taken is a 409 `email_taken`. Deactivating or demoting the last active
 * admin is a 400 `last_active_admin`.
 */
export function updateUser(userId: number, changes: UserChanges): Promise<UserAccount> {
  return unwrap(
    api.PATCH("/api/admin/users/{user_id}", {
      params: { path: { user_id: userId } },
      body: changes,
    }),
  );
}

/** Ends the user's sessions; they change `temporaryPassword` at the next login. */
export function resetPassword(userId: number, temporaryPassword: string): Promise<void> {
  return unwrap(
    api.POST("/api/admin/users/{user_id}/reset-password", {
      params: { path: { user_id: userId } },
      body: { temporary_password: temporaryPassword },
    }),
  );
}

const PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
const TEMPORARY_PASSWORD_LENGTH = 16;

/** A random password for the admin to pass on; letters and digits that are hard to confuse. */
export function generateTemporaryPassword(): string {
  const limit = 256 - (256 % PASSWORD_ALPHABET.length);
  let password = "";
  while (password.length < TEMPORARY_PASSWORD_LENGTH) {
    // Bytes above `limit` are skipped so that every character is equally likely.
    for (const byte of crypto.getRandomValues(new Uint8Array(TEMPORARY_PASSWORD_LENGTH))) {
      if (byte < limit && password.length < TEMPORARY_PASSWORD_LENGTH) {
        password += PASSWORD_ALPHABET[byte % PASSWORD_ALPHABET.length];
      }
    }
  }
  return password;
}
