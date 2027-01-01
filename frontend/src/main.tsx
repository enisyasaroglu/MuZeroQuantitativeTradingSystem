import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { applyTheme } from "./prefs";
import "./styles.css";

applyTheme();  // before the first paint, so a chosen theme does not flash

// Data refreshes every minute and when the window regains focus; the
// service only changes once a day, so this is plenty.
const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchInterval: 60_000, staleTime: 15_000, retry: 1 } },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ErrorBoundary><App /></ErrorBoundary>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
