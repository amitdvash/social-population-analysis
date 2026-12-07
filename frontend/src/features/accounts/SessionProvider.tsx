import { useEffect, useState } from "react";

import { ApiError, onLoggedOut, onPasswordChangeRequired } from "../../api/client";
import * as accountsApi from "./api";
import { SessionContext, type Session } from "./session";

/** Loads the current user once, and keeps the session in step with the API's answers. */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let isStale = false;
    accountsApi.getCurrentUser().then(
      (user) => !isStale && setSession({ status: "loggedIn", user }),
      (error: unknown) =>
        !isStale &&
        setSession(
          error instanceof ApiError && error.status === 401
            ? { status: "loggedOut", byUser: false }
            : { status: "error" },
        ),
    );
    return () => {
      isStale = true;
    };
  }, [attempt]);

  useEffect(() => {
    const stopLoggedOut = onLoggedOut(() =>
      // A 401 while nobody is logged in is the login form's wrong password, or the first
      // check of the session; neither ends a session.
      setSession((current) =>
        current.status === "loggedIn" ? { status: "loggedOut", byUser: false } : current,
      ),
    );
    const stopPasswordChange = onPasswordChangeRequired(() =>
      setSession((current) =>
        current.status === "loggedIn"
          ? { status: "loggedIn", user: { ...current.user, must_change_password: true } }
          : current,
      ),
    );
    return () => {
      stopLoggedOut();
      stopPasswordChange();
    };
  }, []);

  async function logIn(email: string, password: string) {
    setSession({ status: "loggedIn", user: await accountsApi.logIn(email, password) });
  }

  async function logOut() {
    try {
      await accountsApi.logOut();
    } finally {
      setSession({ status: "loggedOut", byUser: true });
    }
  }

  async function changePassword(currentPassword: string, newPassword: string) {
    await accountsApi.changePassword(currentPassword, newPassword);
    // The API answers 204 and changes nothing else in the profile, so there is nothing to
    // load again.
    setSession((current) =>
      current.status === "loggedIn"
        ? { status: "loggedIn", user: { ...current.user, must_change_password: false } }
        : current,
    );
  }

  function retry() {
    setSession({ status: "loading" });
    setAttempt((previous) => previous + 1);
  }

  return (
    <SessionContext value={{ session, logIn, logOut, changePassword, retry }}>
      {children}
    </SessionContext>
  );
}
