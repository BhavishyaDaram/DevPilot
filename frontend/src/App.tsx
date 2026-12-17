import { lazy } from "react";
import { Link, Route, Routes } from "react-router-dom";
import { Compass } from "lucide-react";
import { RequireAuth } from "./auth";
import { EmptyState, ButtonLink } from "./components/ui";
import Layout from "./components/shell/Layout";

// Pages are code-split; the shell, auth and design system load up-front.
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Evaluation = lazy(() => import("./pages/Evaluation"));
const Indexing = lazy(() => import("./pages/Indexing"));
const Login = lazy(() => import("./pages/Login"));
const NewTask = lazy(() => import("./pages/NewTask"));
const PullRequests = lazy(() => import("./pages/PullRequests"));
const Repositories = lazy(() => import("./pages/Repositories"));
const Runs = lazy(() => import("./pages/Runs"));
const Search = lazy(() => import("./pages/Search"));
const Settings = lazy(() => import("./pages/Settings"));
const RunLayout = lazy(() => import("./pages/run/RunLayout"));
const RunMonitor = lazy(() => import("./pages/run/RunMonitor"));
const RunTimeline = lazy(() => import("./pages/run/RunTimeline"));
const RunDiff = lazy(() => import("./pages/run/RunDiff"));
const RunTests = lazy(() => import("./pages/run/RunTests"));
const RunReview = lazy(() => import("./pages/run/RunReview"));

function NotFound() {
  return <EmptyState icon={<Compass className="h-5 w-5" />} title="Page not found" hint={<>That address doesn't exist. Head back to the <Link className="text-accent underline" to="/">dashboard</Link>.</>} action={<ButtonLink to="/" variant="secondary">Go to dashboard</ButtonLink>} />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<Dashboard />} />
        <Route path="repositories" element={<Repositories />} />
        <Route path="indexing" element={<Indexing />} />
        <Route path="search" element={<Search />} />
        <Route path="new" element={<NewTask />} />
        <Route path="runs" element={<Runs />} />
        <Route path="runs/:runId" element={<RunLayout />}>
          <Route index element={<RunMonitor />} />
          <Route path="timeline" element={<RunTimeline />} />
          <Route path="diff" element={<RunDiff />} />
          <Route path="tests" element={<RunTests />} />
          <Route path="review" element={<RunReview />} />
        </Route>
        <Route path="pull-requests" element={<PullRequests />} />
        <Route path="evaluation" element={<Evaluation />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
