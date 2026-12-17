import { BarChart3, DatabaseZap, FolderGit2, GitPullRequest, LayoutDashboard, PlayCircle, Search, Settings, Sparkles, type LucideIcon } from "lucide-react";

export interface NavItem { to: string; label: string; icon: LucideIcon; keywords: string; group: "Workspace" | "Agents" | "Insights" | "System" }

export const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, keywords: "home overview control center", group: "Workspace" },
  { to: "/repositories", label: "Repositories", icon: FolderGit2, keywords: "github repos connect", group: "Workspace" },
  { to: "/indexing", label: "Indexing", icon: DatabaseZap, keywords: "index embeddings pgvector chunks", group: "Workspace" },
  { to: "/search", label: "RAG Search", icon: Search, keywords: "code search semantic retrieval", group: "Workspace" },
  { to: "/new", label: "New Task", icon: Sparkles, keywords: "create start issue agent", group: "Agents" },
  { to: "/runs", label: "Agent Runs", icon: PlayCircle, keywords: "runs workflow executions monitor", group: "Agents" },
  { to: "/pull-requests", label: "Pull Requests", icon: GitPullRequest, keywords: "pr github approval", group: "Agents" },
  { to: "/evaluation", label: "Benchmark", icon: BarChart3, keywords: "evaluation reports metrics", group: "Insights" },
  { to: "/settings", label: "Settings", icon: Settings, keywords: "configuration models config", group: "System" },
];

const TAB_LABEL: Record<string, string> = { timeline: "Timeline", diff: "Code changes", tests: "Tests", review: "Review" };

export interface Crumb { label: string; to?: string }

/** Breadcrumb trail for a pathname, e.g. /runs/ab12/diff -> Agent Runs / Run ab12 / Code changes. */
export function breadcrumbs(pathname: string): Crumb[] {
  const seg = pathname.split("/").filter(Boolean);
  if (seg.length === 0) return [{ label: "Dashboard" }];
  const item = NAV.find((n) => n.to === `/${seg[0]}`);
  if (seg[0] === "runs" && seg[1]) {
    const crumbs: Crumb[] = [{ label: "Agent Runs", to: "/runs" }, { label: `Run ${seg[1].slice(0, 8)}`, to: seg[2] ? `/runs/${seg[1]}` : undefined }];
    crumbs.push({ label: seg[2] ? TAB_LABEL[seg[2]] ?? seg[2] : "Monitor" });
    return crumbs.map((c, i) => (i === crumbs.length - 1 ? { label: c.label } : c));
  }
  return [{ label: item?.label ?? "Not found" }];
}
