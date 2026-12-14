import CssBaseline from "@mui/material/CssBaseline";
import { ThemeProvider } from "@mui/material/styles";
import { QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter } from "react-router";

import { ErrorState, ToastProvider } from "../design-system";
import { theme } from "../design-system/theme";
import { SessionProvider } from "../features/accounts/SessionProvider";
import { AppRoutes } from "./AppRoutes";
import { ErrorBoundary } from "./ErrorBoundary";
import { createQueryClient } from "./queryClient";

export function App() {
  const [queryClient] = useState(createQueryClient);

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <ErrorBoundary
        fallback={
          <ErrorState
            title="Something went wrong"
            description="The app hit an unexpected error. Try again to reload the page."
            onRetry={() => window.location.reload()}
          />
        }
      >
        <QueryClientProvider client={queryClient}>
          <ToastProvider>
            <SessionProvider>
              <BrowserRouter>
                <AppRoutes />
              </BrowserRouter>
            </SessionProvider>
          </ToastProvider>
        </QueryClientProvider>
      </ErrorBoundary>
    </ThemeProvider>
  );
}
