import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { ArrowRight, Bug, Eye, EyeOff, GitPullRequest, Lock, Map as MapIcon, ShieldCheck, TestTube2, User } from "lucide-react";
import { api, apiError } from "../api";
import { useAuth } from "../auth";
import { Button, ErrorState, Field, Input, Logo } from "../components/ui";
import { ThemeMenu } from "../components/shell/Topbar";

const STEPS = [
  { icon: MapIcon, name: "Planner", text: "Reads the issue and retrieves relevant code to draft a plan." },
  { icon: GitPullRequest, name: "Coder", text: "Edits files on an isolated branch, guided by the plan." },
  { icon: TestTube2, name: "Tester", text: "Runs your tests inside a locked-down Docker sandbox." },
  { icon: Bug, name: "Debugger", text: "Diagnoses failures and retries with targeted fixes." },
  { icon: ShieldCheck, name: "Reviewer", text: "Independently reviews the diff before you approve." },
];

export default function Login() {
  const { user, login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "register") await api.register(username, password);
      await login(username, password);
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen bg-canvas lg:grid-cols-[1.1fr_1fr]">
      {/* Brand panel */}
      <aside className="relative hidden overflow-hidden border-r border-line bg-surface lg:block" aria-hidden={false}>
        <div className="bg-grid absolute inset-0" aria-hidden />
        <div className="absolute -left-24 top-10 h-80 w-80 animate-drift rounded-full bg-accent/25 blur-[90px]" aria-hidden />
        <div className="absolute -bottom-16 right-0 h-96 w-96 animate-drift rounded-full bg-[#5b4bff]/20 blur-[110px] [animation-delay:-6s]" aria-hidden />
        <div className="relative flex h-full flex-col justify-between p-12 xl:p-16">
          <Logo />
          <div className="max-w-lg">
            <p className="mb-4 inline-flex items-center gap-2 rounded-full bg-accent/10 px-3 py-1 text-xs font-medium text-accent ring-1 ring-inset ring-accent/25"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" />Autonomous AI coding agent</p>
            <h1 className="text-4xl font-semibold leading-[1.1] tracking-tight xl:text-5xl">From GitHub issue to <span className="text-gradient">reviewed pull request.</span></h1>
            <p className="mt-5 text-base text-muted">DevPilot turns issues into structured engineering workflows using specialised agents, and always waits for your approval before anything is pushed.</p>
            <ol className="mt-10 space-y-4">
              {STEPS.map((s, i) => (
                <li key={s.name} className="flex animate-fade-up items-start gap-3.5" style={{ animationDelay: `${120 + i * 70}ms` }}>
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-raised text-accent ring-1 ring-inset ring-line-strong"><s.icon className="h-4 w-4" /></span>
                  <div><p className="text-sm font-medium">{s.name}</p><p className="text-sm text-muted">{s.text}</p></div>
                </li>
              ))}
            </ol>
          </div>
          <p className="text-xs text-subtle">Human-in-the-loop by design. Nothing is merged without you.</p>
        </div>
      </aside>

      {/* Form panel */}
      <main className="relative flex flex-col px-5 py-6 sm:px-10">
        <div className="flex items-center justify-between"><div className="lg:invisible"><Logo /></div><ThemeMenu /></div>
        <div className="flex flex-1 items-center justify-center py-10">
          <form onSubmit={submit} className="w-full max-w-sm animate-fade-up space-y-5" noValidate={false}>
            <div>
              <h2 className="text-2xl font-semibold tracking-tight">{mode === "login" ? "Welcome back" : "Create your account"}</h2>
              <p className="mt-1.5 text-sm text-muted">{mode === "login" ? "Sign in to your DevPilot workspace." : "The first account you create becomes the admin."}</p>
            </div>
            {error && <ErrorState message={error} compact />}
            <Field label="Username">
              {(id) => <Input id={id} icon={<User className="h-4 w-4" />} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required minLength={3} autoFocus placeholder="your-username" inputSize="lg" />}
            </Field>
            <Field label="Password" hint={mode === "register" ? "At least 8 characters." : undefined}>
              {(id) => (
                <Input id={id} type={show ? "text" : "password"} icon={<Lock className="h-4 w-4" />} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={8} placeholder="••••••••" inputSize="lg"
                  trailing={<button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"} aria-pressed={show} className="rounded-md p-2 text-subtle transition-colors hover:text-fg">{show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</button>} />
              )}
            </Field>
            <Button type="submit" size="lg" className="w-full" loading={busy}>{busy ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}{!busy && <ArrowRight className="h-4 w-4" />}</Button>
            <p className="text-center text-sm text-muted">
              {mode === "login" ? "First time here? " : "Already have an account? "}
              <button type="button" className="font-medium text-accent hover:underline" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(null); }}>{mode === "login" ? "Create an account" : "Back to sign in"}</button>
            </p>
          </form>
        </div>
      </main>
    </div>
  );
}
