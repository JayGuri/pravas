import { lazy, Suspense, useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import { AppLayout, ConsoleLayout, PublicLayout, RequireAuth } from "./components/layouts";
import { Spinner } from "./components/ui";
import Landing from "./pages/public/Landing";
import NotFound from "./pages/public/NotFound";

const Universities = lazy(() => import("./pages/public/Universities"));
const UniversityDetail = lazy(() => import("./pages/public/UniversityDetail"));
const Scholarships = lazy(() => import("./pages/public/Scholarships"));
const Costs = lazy(() => import("./pages/public/Costs"));
const Login = lazy(() => import("./pages/public/Login"));
const Signup = lazy(() => import("./pages/public/Signup"));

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

const TITLES: [RegExp, string][] = [
  [/^\/$/, "Study in the UK, Ireland and Dubai"],
  [/^\/universities\/./, "University"],
  [/^\/universities/, "Universities"],
  [/^\/scholarships/, "Scholarships"],
  [/^\/costs/, "Cost calculator"],
  [/^\/login/, "Sign in"],
  [/^\/signup/, "Create an account"],
  [/^\/app\/chat/, "Talk to Priya"],
  [/^\/app\/profile/, "Profile"],
  [/^\/app\/sessions/, "Sessions"],
  [/^\/app\/conversations/, "History"],
  [/^\/app/, "My plan"],
  [/^\/console\/leads\/./, "Lead"],
  [/^\/console\/leads/, "Leads"],
  [/^\/console\/live/, "Live"],
  [/^\/console\/conversations/, "Conversations"],
  [/^\/console\/knowledge/, "Knowledge"],
  [/^\/console\/appointments/, "Appointments"],
  [/^\/console\/analytics/, "Analytics"],
  [/^\/console\/messages/, "Messages"],
  [/^\/console\/team/, "Team"],
  [/^\/console/, "Console"],
];

function useDocumentTitle() {
  const { pathname } = useLocation();
  useEffect(() => {
    const t = TITLES.find(([re]) => re.test(pathname))?.[1] ?? "Page not found";
    document.title = `${t} · Fateh AI`;
    window.scrollTo(0, 0);
  }, [pathname]);
}

const fallback = (
  <div className="grid min-h-[40vh] place-items-center">
    <Spinner />
  </div>
);

export default function App() {
  useDocumentTitle();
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
          <Route path="*" element={<NotFound inline />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
