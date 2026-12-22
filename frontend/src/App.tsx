import { lazy, Suspense, useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { AppLayout, ConsoleLayout, PublicLayout, RequireAuth } from "./components/layouts";
import { Spinner } from "./components/ui";
import Landing from "./pages/public/Landing";
import NotFound from "./pages/public/NotFound";
import { metaFor } from "./lib/meta";
import type { University } from "./lib/types";

const Universities = lazy(() => import("./pages/public/Universities"));
const UniversityDetail = lazy(() => import("./pages/public/UniversityDetail"));
const Scholarships = lazy(() => import("./pages/public/Scholarships"));
const Costs = lazy(() => import("./pages/public/Costs"));
const Login = lazy(() => import("./pages/public/Login"));
const Signup = lazy(() => import("./pages/public/Signup"));
const ForgotPassword = lazy(() => import("./pages/public/ForgotPassword"));
const ResetPassword = lazy(() => import("./pages/public/ResetPassword"));
const Privacy = lazy(() => import("./pages/public/Privacy"));
const Terms = lazy(() => import("./pages/public/Terms"));

const Dashboard = lazy(() => import("./pages/app/Dashboard"));
const Chat = lazy(() => import("./pages/app/Chat"));
const Profile = lazy(() => import("./pages/app/Profile"));
const Sessions = lazy(() => import("./pages/app/Sessions"));
const MyConversations = lazy(() => import("./pages/app/Conversations"));

const Overview = lazy(() => import("./pages/console/Overview"));
const Leads = lazy(() => import("./pages/console/Leads"));
const LeadDetail = lazy(() => import("./pages/console/LeadDetail"));
const Live = lazy(() => import("./pages/console/Live"));
const ConsoleConversations = lazy(() => import("./pages/console/Conversations"));
const Knowledge = lazy(() => import("./pages/console/Knowledge"));
const Appointments = lazy(() => import("./pages/console/Appointments"));
const Analytics = lazy(() => import("./pages/console/Analytics"));
const Messages = lazy(() => import("./pages/console/Messages"));
const Team = lazy(() => import("./pages/console/Team"));
const Account = lazy(() => import("./pages/console/Account"));

function setMeta(selector: string, attr: "content" | "href", value: string, create: () => HTMLElement) {
  let el = document.head.querySelector<HTMLElement>(selector);
  if (!el) document.head.appendChild((el = create()));
  el.setAttribute(attr, value);
}

function useDocumentMeta() {
  const { pathname } = useLocation();
  const qc = useQueryClient();
  useEffect(() => {
    const { title, description, indexable } = metaFor(pathname, qc.getQueryData<University>(["university", pathname.split("/")[2]]));
    document.title = title;
    setMeta('meta[name="description"]', "content", description, () => Object.assign(document.createElement("meta"), { name: "description" }));
    setMeta('meta[property="og:title"]', "content", title, () => { const m = document.createElement("meta"); m.setAttribute("property", "og:title"); return m; });
    setMeta('meta[property="og:description"]', "content", description, () => { const m = document.createElement("meta"); m.setAttribute("property", "og:description"); return m; });
    setMeta('meta[name="robots"]', "content", indexable ? "index, follow" : "noindex, follow", () => Object.assign(document.createElement("meta"), { name: "robots" }));
    setMeta('link[rel="canonical"]', "href", `${window.location.origin}${pathname === "/" ? "/" : pathname.replace(/\/$/, "")}`, () => Object.assign(document.createElement("link"), { rel: "canonical" }));
    window.scrollTo(0, 0);
  }, [pathname, qc]);
}

const fallback = (
  <div className="grid min-h-[40vh] place-items-center">
    <Spinner />
  </div>
);

export default function App() {
  useDocumentMeta();
  return (
    <Suspense fallback={fallback}>
      <Routes>
        <Route element={<PublicLayout />}>
          <Route index element={<Landing />} />
          <Route path="universities" element={<Universities />} />
          <Route path="universities/:id" element={<UniversityDetail />} />
          <Route path="scholarships" element={<Scholarships />} />
          <Route path="costs" element={<Costs />} />
          <Route path="login" element={<Login />} />
          <Route path="signup" element={<Signup />} />
          <Route path="forgot-password" element={<ForgotPassword />} />
          <Route path="reset-password" element={<ResetPassword />} />
          <Route path="privacy" element={<Privacy />} />
          <Route path="terms" element={<Terms />} />
          <Route path="*" element={<NotFound />} />
        </Route>

        <Route path="app" element={<RequireAuth roles={["student"]}><AppLayout /></RequireAuth>}>
          <Route index element={<Dashboard />} />
          <Route path="chat" element={<Chat />} />
          <Route path="profile" element={<Profile />} />
          <Route path="sessions" element={<Sessions />} />
          <Route path="conversations" element={<MyConversations />} />
          <Route path="conversations/:id" element={<MyConversations />} />
          <Route path="*" element={<NotFound inline />} />
        </Route>

        <Route path="console" element={<RequireAuth roles={["counsellor", "admin"]}><ConsoleLayout /></RequireAuth>}>
          <Route index element={<Overview />} />
          <Route path="leads" element={<Leads />} />
          <Route path="leads/:id" element={<LeadDetail />} />
          <Route path="live" element={<Live />} />
          <Route path="conversations" element={<ConsoleConversations />} />
          <Route path="conversations/:id" element={<ConsoleConversations />} />
          <Route path="knowledge" element={<Knowledge />} />
          <Route path="appointments" element={<Appointments />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="messages" element={<Messages />} />
          <Route path="team" element={<RequireAuth roles={["admin"]}><Team /></RequireAuth>} />
          <Route path="account" element={<Account />} />
          <Route path="*" element={<NotFound inline />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
