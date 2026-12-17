import axios, { AxiosError } from "axios";
import type { GitHubIssue, PullRequest, Repo, ReportFull, ReportSummary, RunEvent, RunSummary, RunView, SearchHit, SettingsView, User } from "./types";

const TOKEN_KEY = "devpilot.token";
export const BASE_URL: string = (import.meta.env.VITE_API_URL as string | undefined) ?? "";
export const getToken = (): string | null => sessionStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null): void => (t ? sessionStorage.setItem(TOKEN_KEY, t) : sessionStorage.removeItem(TOKEN_KEY));

const http = axios.create({ baseURL: `${BASE_URL}/api`, timeout: 30_000 });
http.interceptors.request.use((cfg) => {
  const t = getToken();
  if (t) cfg.headers.set("Authorization", `Bearer ${t}`);
  return cfg;
});

/** Turn any failure into a short message that is safe to show to the user. */
export function apiError(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const err = e as AxiosError<{ detail?: unknown }>;
    if (err.response) {
      const d = err.response.data?.detail;
      if (typeof d === "string") return d;
      if (Array.isArray(d)) return d.map((x: { msg?: string }) => x.msg ?? "invalid input").join("; ");
      return `Request failed (${err.response.status})`;
    }
    return "Cannot reach the DevPilot backend. Is it running on port 8000?";
  }
  return e instanceof Error ? e.message : "Unexpected error";
}
export const isUnauthorized = (e: unknown): boolean => axios.isAxiosError(e) && e.response?.status === 401;

export const api = {
  register: (username: string, password: string) => http.post<{ username: string; role: string }>("/auth/register", { username, password }).then((r) => r.data),
  login: (username: string, password: string) => http.post<{ access_token: string; username: string; role: User["role"] }>("/auth/login", { username, password }).then((r) => r.data),
  me: () => http.get<User>("/auth/me").then((r) => r.data),
  repos: () => http.get<Repo[]>("/repositories").then((r) => r.data),
  issues: (id: number, state = "open") => http.get<GitHubIssue[]>(`/repositories/${id}/issues`, { params: { state } }).then((r) => r.data),
  addRepo: (owner: string, name: string) => http.post<Repo>("/repositories", { owner, name }).then((r) => r.data),
  deleteRepo: (id: number) => http.delete(`/repositories/${id}`).then(() => undefined),
  indexRepo: (id: number, reset = false) => http.post<Repo>(`/repositories/${id}/index`, null, { params: { reset } }).then((r) => r.data),
  search: (id: number, q: string, opts: { language?: string; chunk_type?: string; path_prefix?: string; top_k?: number }) =>
    http.get<SearchHit[]>(`/repositories/${id}/search`, { params: { q, ...opts } }).then((r) => r.data),
  startRun: (repository_id: number, issue_number: number) => http.post<RunView>("/runs", { repository_id, issue_number }).then((r) => r.data),
  resumeRun: (id: string) => http.post<RunView>(`/runs/${id}/resume`).then((r) => r.data),
  runs: () => http.get<RunSummary[]>("/runs").then((r) => r.data),
  run: (id: string) => http.get<RunView>(`/runs/${id}`).then((r) => r.data),
  events: (id: string, after = 0) => http.get<RunEvent[]>(`/runs/${id}/events`, { params: { after } }).then((r) => r.data),
  approve: (id: string) => http.post<RunView>(`/runs/${id}/approve`).then((r) => r.data),
  reject: (id: string, reason: string) => http.post<RunView>(`/runs/${id}/reject`, { reason }).then((r) => r.data),
  pullRequests: () => http.get<PullRequest[]>("/pull-requests").then((r) => r.data),
  reports: () => http.get<ReportSummary[]>("/evaluation/reports").then((r) => r.data),
  report: (name: string) => http.get<ReportFull>(`/evaluation/reports/${encodeURIComponent(name)}`).then((r) => r.data),
  settings: () => http.get<SettingsView>("/settings").then((r) => r.data),
};

/** Streams run events over Server-Sent Events using fetch (so the token travels in a header, not the URL). */
export async function streamRunEvents(
  runId: string, after: number, onEvents: (events: RunEvent[]) => void, signal: AbortSignal, parse: (b: string) => { events: RunEvent[]; ended: boolean; rest: string },
): Promise<"ended" | "closed"> {
  const res = await fetch(`${BASE_URL}/api/runs/${runId}/stream?after=${after}`, { headers: { Authorization: `Bearer ${getToken() ?? ""}` }, signal });
  if (!res.ok || !res.body) throw new Error(`stream failed (${res.status})`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return "closed";
    buf += decoder.decode(value, { stream: true });
    const { events, ended, rest } = parse(buf);
    buf = rest;
    if (events.length) onEvents(events);
    if (ended) return "ended";
  }
}

/** True when the request never reached the backend (connection refused, DNS, offline). */
export const isNetworkError = (e: unknown): boolean => axios.isAxiosError(e) && !e.response;
