import { Component, type ErrorInfo, type ReactNode } from "react";

const RELOAD_KEY = "pravas:chunk-reload";

/** A lazily loaded page whose file vanished because a new version was deployed. */
function isStaleChunk(error: Error): boolean {
  return /dynamically imported module|Importing a module script failed|Failed to fetch dynamically|ChunkLoadError/i.test(error.message);
}

/**
 * Last line of defence for render errors. After a deploy, an open tab may request page chunks that no
 * longer exist; reload once to pick up the new version instead of showing an error.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    const last = Number(sessionStorage.getItem(RELOAD_KEY) ?? 0);
    if (isStaleChunk(error) && Date.now() - last > 30_000) {
      sessionStorage.setItem(RELOAD_KEY, String(Date.now())); // at most one automatic reload per 30 s
      window.location.reload();
      return;
    }
    console.error("Unhandled UI error", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    const stale = isStaleChunk(this.state.error);
    return (
      <main className="grid min-h-dvh place-items-center bg-paper px-5">
        <div className="max-w-md text-center">
          <p className="num font-display text-6xl font-semibold text-brass/70">{stale ? "New version" : "Oops"}</p>
          <h1 className="mt-3 text-3xl">{stale ? "Pravas was just updated" : "Something went wrong"}</h1>
          <p className="mt-2 text-muted">
            {stale
              ? "Reload the page to get the latest version."
              : "This page hit an unexpected error. Reloading usually fixes it. Your saved profile and conversations are safe."}
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <button type="button" onClick={() => window.location.reload()} className="h-10 rounded-[var(--radius-control)] bg-ink px-4 text-sm font-medium text-paper hover:bg-ink-2">
              Reload page
            </button>
            <a href="/" className="inline-flex h-10 items-center rounded-[var(--radius-control)] border border-line-strong px-4 text-sm font-medium text-ink hover:bg-white">
              Go home
            </a>
          </div>
        </div>
      </main>
    );
  }
}
