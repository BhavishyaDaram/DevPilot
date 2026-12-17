import type { ReactNode } from "react";
import { Box, Cpu, KeyRound, Lock, ShieldCheck, Workflow } from "lucide-react";
import { api } from "../api";
import { Async, Badge, Card, CardBody, CardHeader, KV, Notice, PageHeader, Skeleton } from "../components/ui";
import { useAsync } from "../hooks";

const Status = ({ ok, yes = "Configured", no = "Not configured" }: { ok: boolean | undefined; yes?: string; no?: string }) => <Badge status={ok ? "ready" : "failed"} tone={ok ? "green" : "red"}>{ok ? yes : no}</Badge>;
const Group = ({ icon, title, description, children }: { icon: ReactNode; title: string; description: string; children: ReactNode }) => (
  <Card><CardHeader icon={icon} title={title} description={description} /><CardBody className="py-1"><dl>{children}</dl></CardBody></Card>
);

export default function Settings() {
  const s = useAsync(() => api.settings());
  const d = s.data;
  return (
    <>
      <PageHeader title="Settings" description="A read-only view of the backend configuration. Secrets live in backend/.env and are never sent to the browser." />
      <Async state={s} skeleton={<div className="grid gap-5 lg:grid-cols-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-52" />)}</div>}>
        {d && (
          <div className="space-y-5">
            <Notice tone="info" icon={<Lock className="h-4 w-4 text-info" />}>Only whether a credential is <b>configured</b> is shown. API keys and tokens are never displayed here.</Notice>
            <div className="grid gap-5 lg:grid-cols-2">
              <Group icon={<Cpu className="h-4 w-4" />} title="Models" description="Language and embedding models in use">
                <KV k="LLM model" v={d.llm_model ?? "n/a"} mono /><KV k="Embedding model" v={d.embedding_model ?? "n/a"} mono /><KV k="Embedding dimensions" v={d.embedding_dimension ?? "n/a"} />
              </Group>
              <Group icon={<Workflow className="h-4 w-4" />} title="Workflow" description="How runs are orchestrated and traced">
                <KV k="Workflow engine" v={d.workflow_engine ?? "n/a"} mono /><KV k="Maximum debug retries" v={d.max_retries ?? "n/a"} /><KV k="LangSmith tracing" v={<Status ok={d.langsmith_tracing} yes="Enabled" no="Disabled" />} />
              </Group>
              <Group icon={<KeyRound className="h-4 w-4" />} title="Connections" description="External services DevPilot talks to">
                <KV k="Gemini API key" v={<Status ok={d.gemini_key_configured} />} /><KV k="GitHub token" v={<Status ok={d.github_token_configured} />} />
                <KV k="Docker sandbox" v={<Status ok={d.docker.available} yes="Available" no="Unavailable" />} />
                <KV k="Registration" v={<Badge status={d.registration_open ? "open" : "closed"} tone={d.registration_open ? "amber" : "green"}>{d.registration_open ? "Open" : "Closed"}</Badge>} />
              </Group>
              <Group icon={<ShieldCheck className="h-4 w-4" />} title="Safety guarantees" description="Built-in limits that cannot be changed from the UI">
                <KV k="Test execution" v="Docker: no network, non-root, CPU/memory/time limits" /><KV k="Pull requests" v="Only after your explicit approval" /><KV k="Default branch" v="Never pushed to or merged" />
              </Group>
            </div>
            {!d.docker.available && <Notice tone="bad" icon={<Box className="h-4 w-4 text-bad" />}><p className="font-medium">Docker is unavailable</p><p className="mt-0.5 break-words text-muted">{d.docker.detail || "Tests cannot run until Docker is reachable by the backend."}</p></Notice>}
          </div>
        )}
      </Async>
    </>
  );
}
