import Alert from "@mui/material/Alert";
import Snackbar from "@mui/material/Snackbar";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { ApiError, onLoggedOut, onPasswordChangeRequired } from "../../api/client";
import * as accountsApi from "./api";
import { SessionContext, type Session } from "./session";

/** Loads the current user once, and keeps the session in step with the API's answers. */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [hasLogOutFailed, setHasLogOutFailed] = useState(false);
  const queryClient = useQueryClient();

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

  // The cache holds what the last user was allowed to see; the next user on this tab must
  // not see it, even for a moment. Only when a session ends: on the first check nobody was
  // logged in, and clearing then would drop the public pages' requests still in flight,
  // leaving them loading forever.
  const previousStatus = useRef(session.status);
  useEffect(() => {
    if (previousStatus.current === "loggedIn" && session.status === "loggedOut") {
      queryClient.clear();
    }
    previousStatus.current = session.status;
  }, [session.status, queryClient]);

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
    setHasLogOutFailed(false);
    try {
      await accountsApi.logOut();
    } catch (error) {
      // A 401 means the session had already ended; anything else leaves the cookie valid,
      // so the user is still logged in.
      if (!(error instanceof ApiError && error.status === 401)) {
        setHasLogOutFailed(true);
        return;
      }
    }
    setSession({ status: "loggedOut", byUser: true });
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
      {/* Moves to the kit's useToast when #55 task 4 adds it. */}
      <Snackbar open={hasLogOutFailed}>
        <Alert severity="error" onClose={() => setHasLogOutFailed(false)}>
          Couldn't log out. Check your connection and try again.
        </Alert>
      </Snackbar>
    </SessionContext>
  );
}
