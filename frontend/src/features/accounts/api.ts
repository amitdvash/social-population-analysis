/** The logged-in user, as GET /api/auth/me returns it (backend accounts/schemas.py ProfileOut). */
export type Profile = {
  id: number;
  email: string;
  full_name: string;
  role: "admin" | "user";
  must_change_password: boolean;
};

const MOCK_PROFILE: Profile = {
  id: 2,
  email: "omri.h@example.com",
  full_name: "Omri Hershkovich",
  role: "admin",
  must_change_password: false,
};

// Mocks of POST /api/auth/login and GET /api/auth/me, until the frontend uses the real
// endpoints (#55). The real login sets a session cookie; a wrong email or password is 401.
export async function logIn(email: string, password: string): Promise<Profile> {
  if (!email.trim() || !password) throw new Error("401");
  return MOCK_PROFILE;
}

export async function getCurrentUser(): Promise<Profile> {
  return MOCK_PROFILE;
}
