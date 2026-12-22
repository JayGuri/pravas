import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3, BookOpenText, CalendarDays, Gauge, History, LayoutDashboard, LogOut, Menu, MessageSquareText,
  MessagesSquare, Radio, Send, UserRound, Users, X,
} from "lucide-react";
import { Brand } from "./Brand";
import { Spinner } from "./ui";
import { useAuth, useAuthOptions, homeFor } from "@/lib/auth";
import type { Role } from "@/lib/types";
import { cn } from "@/lib/cn";
import { initials } from "@/lib/format";

/* ---------- Guards ---------- */

export function RequireAuth({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) {
    return (
      <div className="grid min-h-dvh place-items-center">
        <SlowSpinner />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />;
  if (roles && !roles.includes(user.role)) return <Navigate to={homeFor(user)} replace />;
  return <>{children}</>;
}

/** The free API host can need a moment to wake; say so instead of leaving a bare spinner. */
function SlowSpinner() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(t);
  }, []);
  return <Spinner label={slow ? "Waking up the server, this can take up to a minute" : "Checking your session"} />;
}

/** Close a menu when the route changes, without an effect (render-time state sync). */
function useCloseOnNavigate(setOpen: (v: boolean) => void) {
  const loc = useLocation();
  const [lastPath, setLastPath] = useState(loc.pathname);
  if (lastPath !== loc.pathname) {
    setLastPath(loc.pathname);
    setOpen(false);
  }
}

const skipLink =
  "sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded focus:bg-ink focus:px-3 focus:py-2 focus:text-paper";

/* ---------- Public ---------- */

const publicNav = [
  { to: "/universities", label: "Universities" },
  { to: "/scholarships", label: "Scholarships" },
  { to: "/costs", label: "Cost calculator" },
];

export function PublicLayout() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const home = loc.pathname === "/";
  useCloseOnNavigate(setOpen);

  const primary = user
    ? { to: homeFor(user), label: user.role === "student" ? "My plan" : "Open console" }
    : { to: "/signup", label: "Create account" };

  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className={skipLink}>Skip to content</a>
      <header className={cn("sticky top-0 z-40 border-b backdrop-blur", home ? "border-transparent bg-marigold" : "border-line bg-paper/92")}>
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-5">
          <Brand />
          <nav aria-label="Main" className="hidden flex-1 items-center gap-1 md:flex">
            {publicNav.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                className={({ isActive }) =>
                  cn(
                    "rounded-md px-3 py-1.5 text-sm transition-colors",
                    home ? "text-ink hover:bg-ink/8" : "text-muted hover:text-ink",
                    isActive && "bg-stock text-ink",
                  )
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto hidden items-center gap-2 md:flex">
            {!user && (
              <Link to="/login" className={cn("rounded-md px-3 py-2 text-sm", home ? "text-ink hover:bg-ink/8" : "text-muted hover:text-ink")}>
                Sign in
              </Link>
            )}
            <Link to={primary.to} className={cn("rounded-md px-4 py-2 text-sm font-medium transition-colors", "bg-ink text-paper hover:bg-ink-2")}>
              {primary.label}
            </Link>
          </div>
          <button type="button" className="ml-auto rounded p-2 md:hidden" aria-expanded={open} aria-controls="mobile-nav" aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen(!open)}>
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
        {open && (
          <nav id="mobile-nav" aria-label="Mobile" className={cn("border-t px-5 pt-2 pb-4 md:hidden", home ? "border-ink/15" : "border-line")}>
            <ul className="flex flex-col">
              {publicNav.map((n) => (
                <li key={n.to}>
                  <NavLink to={n.to} className="block py-2.5 text-[15px]">{n.label}</NavLink>
                </li>
              ))}
            </ul>
            <div className="mt-3 flex gap-2">
              <Link to={primary.to} className="rounded-md bg-ink px-4 py-2 text-sm font-medium text-paper">{primary.label}</Link>
              {!user && <Link to="/login" className="rounded-md px-3 py-2 text-sm">Sign in</Link>}
            </div>
          </nav>
        )}
      </header>
      <main id="main" className="flex-1">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}

function Footer() {
  return (
    <footer className="border-t border-line bg-stock/60">
      <div className="mx-auto grid max-w-6xl gap-8 px-5 py-10 text-sm text-muted sm:grid-cols-[1.4fr_1fr_1fr]">
        <div>
          <Brand />
          <p className="mt-3 max-w-sm">
            AI-assisted counselling for students planning a degree in the UK, Ireland or Dubai, with a human counsellor for every decision that matters.
          </p>
        </div>
        <nav aria-label="Explore">
          <p className="mb-2 font-medium text-ink">Explore</p>
          <ul className="space-y-1.5">
            {publicNav.map((n) => (
              <li key={n.to}><Link className="hover:text-ink" to={n.to}>{n.label}</Link></li>
            ))}
          </ul>
        </nav>
        <nav aria-label="Account">
          <p className="mb-2 font-medium text-ink">Account</p>
          <ul className="space-y-1.5">
            <li><Link className="hover:text-ink" to="/signup">Create an account</Link></li>
            <li><Link className="hover:text-ink" to="/login">Sign in</Link></li>
            <li><Link className="hover:text-ink" to="/privacy">Privacy</Link></li>
            <li><Link className="hover:text-ink" to="/terms">Terms</Link></li>
          </ul>
        </nav>
      </div>
      <div className="border-t border-line">
        <p className="mx-auto max-w-6xl px-5 py-4 text-[12.5px] text-faint">
          Fees, visa rules and exchange rates change, so confirm figures with a counsellor before you pay anything.
        </p>
      </div>
    </footer>
  );
}

/* ---------- Shell for /app and /console ---------- */

interface NavItem { to: string; label: string; icon: ReactNode; end?: boolean; roles?: Role[] }

const studentNav: NavItem[] = [
  { to: "/app", label: "My plan", icon: <LayoutDashboard className="size-4" />, end: true },
  { to: "/app/chat", label: "Talk to Priya", icon: <MessageSquareText className="size-4" /> },
  { to: "/app/profile", label: "Profile", icon: <UserRound className="size-4" /> },
  { to: "/app/sessions", label: "Sessions", icon: <CalendarDays className="size-4" /> },
  { to: "/app/conversations", label: "History", icon: <History className="size-4" /> },
];

const consoleNav: NavItem[] = [
  { to: "/console", label: "Overview", icon: <Gauge className="size-4" />, end: true },
  { to: "/console/leads", label: "Leads", icon: <Users className="size-4" /> },
  { to: "/console/live", label: "Live", icon: <Radio className="size-4" /> },
  { to: "/console/conversations", label: "Conversations", icon: <MessagesSquare className="size-4" /> },
  { to: "/console/knowledge", label: "Knowledge", icon: <BookOpenText className="size-4" /> },
  { to: "/console/appointments", label: "Appointments", icon: <CalendarDays className="size-4" /> },
  { to: "/console/analytics", label: "Analytics", icon: <BarChart3 className="size-4" /> },
  { to: "/console/messages", label: "Messages", icon: <Send className="size-4" /> },
  { to: "/console/team", label: "Team", icon: <UserRound className="size-4" />, roles: ["admin"] },
];

function Shell({ nav, area }: { nav: NavItem[]; area: string }) {
  const { user, logout } = useAuth();
  const { demo } = useAuthOptions();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const accountPath = user?.role === "student" ? "/app/profile" : "/console/account";
  useCloseOnNavigate(setOpen);
  useEffect(() => {
    document.body.style.overflow = open ? "hidden" : "";
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const items = nav.filter((n) => !n.roles || (user && n.roles.includes(user.role)));
  const onLogout = async () => {
    navigate("/", { replace: true }); // leave signed-in pages first so their queries don't refetch into 401s
    await logout();
  };

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center px-5">
        <Brand tone="paper" to={area} />
      </div>
      <nav aria-label="Sections" className="flex-1 overflow-y-auto px-3 py-2">
        <ul className="space-y-0.5">
          {items.map((n) => (
            <li key={n.to}>
              <NavLink
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-md px-3 py-2 text-[14px] transition-colors",
                    isActive ? "bg-white/10 text-paper shadow-[inset_2px_0_0_var(--color-brass)]" : "text-paper/65 hover:bg-white/5 hover:text-paper",
                  )
                }
              >
                {n.icon}
                {n.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="border-t border-white/10 p-3">
        <div className="flex items-center gap-1 rounded-md">
          <Link to={accountPath} className="flex min-w-0 flex-1 items-center gap-3 rounded-md px-2 py-2 hover:bg-white/5" title="Your account">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-marigold text-[12px] font-semibold text-ink" aria-hidden>
              {initials(user?.name)}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm text-paper">{user?.name}</span>
              <span className="block truncate text-[12px] capitalize text-paper/50">{user?.role} · account</span>
            </span>
          </Link>
          <button type="button" onClick={onLogout} className="rounded p-1.5 text-paper/60 hover:bg-white/10 hover:text-paper" aria-label="Sign out" title="Sign out">
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15.5rem_minmax(0,1fr)]">
      <a href="#main" className={skipLink}>Skip to content</a>
      <aside className="sticky top-0 hidden h-dvh bg-ink lg:block">{sidebar}</aside>
      <div className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-white/10 bg-ink px-4 lg:hidden">
        <Brand tone="paper" to={area} />
        <button type="button" className="rounded p-2 text-paper" aria-label="Open navigation" aria-expanded={open} onClick={() => setOpen(true)}>
          <Menu className="size-5" />
        </button>
      </div>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button type="button" className="absolute inset-0 bg-ink/50" aria-label="Close navigation" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 animate-rise bg-ink">
            <button type="button" className="absolute top-4 right-3 rounded p-1.5 text-paper/70 hover:text-paper" aria-label="Close navigation" onClick={() => setOpen(false)}>
              <X className="size-5" />
            </button>
            {sidebar}
          </div>
        </div>
      )}
      <main id="main" className="min-w-0 px-4 py-6 sm:px-6 lg:px-10 lg:py-9">
        {demo && (
          <p className="mx-auto mb-5 max-w-6xl rounded-md border border-brass/30 bg-amber-soft/60 px-3 py-2 text-[13px] text-ink">
            Public demo: shared accounts and sample data. Other visitors can see what you enter here.
          </p>
        )}
        <div className="mx-auto max-w-6xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

export const AppLayout = () => <Shell nav={studentNav} area="/app" />;
export const ConsoleLayout = () => <Shell nav={consoleNav} area="/console" />;
