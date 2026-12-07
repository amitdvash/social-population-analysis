import { createContext, useContext } from "react";
import type { Location } from "react-router";

import type { Profile } from "./api";

export type Session =
  | { status: "loading" }
  | { status: "error" }
  /** `byUser` after Logout; otherwise the session ended, or there never was one. */
  | { status: "loggedOut"; byUser: boolean }
  | { status: "loggedIn"; user: Profile };

export type SessionValue = {
  session: Session;
  logIn: (email: string, password: string) => Promise<void>;
  logOut: () => Promise<void>;
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
  /** Loads the current user again after the first load failed. */
  retry: () => void;
};

export const SessionContext = createContext<SessionValue | null>(null);

/** The login session: the current user and the actions that change it. */
export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession is used outside SessionProvider");
  return value;
}

/** The logged-in user, for pages behind the route guard. */
export function useCurrentUser(): Profile {
  const { session } = useSession();
  if (session.status !== "loggedIn") throw new Error("useCurrentUser is used before login");
  return session.user;
}

type ReturnState = { from: string } | null;

/** The navigation state that brings the user back to `location` after login. */
export function returnState(location: Location): ReturnState {
  return { from: location.pathname + location.search + location.hash };
}

/** Where the user was sent away from, or the projects list. */
export function returnPath(location: Location): string {
  return (location.state as ReturnState)?.from ?? "/";
}
