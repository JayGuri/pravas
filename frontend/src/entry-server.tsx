/** Build-time rendering of the public pages (see scripts/prerender.mjs). Not part of the browser bundle. */
import { prerenderToNodeStream } from "react-dom/static";
import { StaticRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider, dehydrate } from "@tanstack/react-query";
import { AuthProvider } from "./lib/auth";
import { ToastProvider } from "./components/Toast";
import App from "./App";
import { ErrorBoundary } from "./components/ErrorBoundary";
import type { CityCost, Scholarship, University } from "./lib/types";

export { metaFor } from "./lib/meta";

export interface Catalog {
  universities: University[];
  university: Record<string, University>;
  scholarships: Scholarship[];
  cities: CityCost[];
}

export async function render(path: string, catalog: Catalog) {
  const qc = new QueryClient();
  const uni = path.match(/^\/universities\/([\w-]+)$/)?.[1];
  if (uni) qc.setQueryData(["university", uni], catalog.university[uni]);
  if (["/", "/universities", "/costs"].includes(path)) qc.setQueryData(["universities"], catalog.universities);
  if (path === "/scholarships") qc.setQueryData(["scholarships"], catalog.scholarships);
  if (path === "/costs") qc.setQueryData(["cities"], catalog.cities);
  const state = dehydrate(qc);

  const { prelude } = await prerenderToNodeStream(
    <ErrorBoundary>
      <QueryClientProvider client={qc}>
        <StaticRouter location={path}>
          <AuthProvider>
            <ToastProvider>
              <App />
            </ToastProvider>
          </AuthProvider>
        </StaticRouter>
      </QueryClientProvider>
    </ErrorBoundary>,
  );
  let html = "";
  for await (const chunk of prelude) html += chunk;
  return { html, state };
}
