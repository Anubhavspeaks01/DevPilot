import Link from "next/link";
import {
  ArrowRight,
  Container,
  FileSearch,
  GitBranch,
  GitPullRequest,
  Lock,
  RefreshCw,
  ShieldCheck,
  Terminal,
  Workflow,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Repository Analyzer",
    description:
      "Clones the repository, builds the file tree, detects frameworks and test suites, and retrieves only issue-relevant files.",
    icon: FileSearch,
  },
  {
    step: "02",
    title: "Planner Agent",
    description:
      "Produces a structured JSON implementation plan with root-cause hypothesis, target files, test updates, and risk notes.",
    icon: Workflow,
  },
  {
    step: "03",
    title: "Coding Agent",
    description:
      "Edits files and writes unit tests using strictly scoped workspace tools—no arbitrary filesystem or host shell access.",
    icon: Terminal,
  },
  {
    step: "04",
    title: "Docker Sandbox & Repair",
    description:
      "Executes tests inside an ephemeral non-root container with network disabled and performs up to 3 bounded repair attempts.",
    icon: RefreshCw,
  },
  {
    step: "05",
    title: "AI Review & PR Creation",
    description:
      "Runs structured code review checks, pushes a feature branch, and opens a review-ready Pull Request for human approval.",
    icon: GitPullRequest,
  },
];

const SECURITY_CONTROLS = [
  {
    title: "Ephemeral Non-Root Containers",
    detail: "Tests run under UID 10001 with CPU, memory, and strict timeout bounds.",
  },
  {
    title: "Network Disabled by Default",
    detail: "Sandbox containers launch with --network=none and zero Docker socket access.",
  },
  {
    title: "Encrypted GitHub Tokens",
    detail: "Access tokens are encrypted at rest via Fernet and redacted from all structured logs.",
  },
  {
    title: "Untrusted Input Boundaries",
    detail: "Issue bodies, READMEs, and repo code are isolated from agent control instructions.",
  },
  {
    title: "Human-in-the-Loop Gate",
    detail: "DevPilot never auto-merges generated PRs; human review is always required.",
  },
  {
    title: "Production MicroVM Ready",
    detail: "Architecture documents drop-in gVisor (runsc) or Firecracker isolation for multi-tenancy.",
  },
];

export default function LandingPage() {
  return (
    <main className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:py-16">
      {/* Hero Section */}
      <section className="mx-auto max-w-4xl text-center">
        <Badge variant="accent" className="mb-5">
          Autonomous Engineering Platform • Phase 1 Foundation
        </Badge>
        <h1
          id="main-content"
          tabIndex={-1}
          className="text-4xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-5xl lg:text-6xl"
        >
          Your AI Teammate That Turns GitHub Issues Into Pull Requests.
        </h1>
        <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-[var(--text-secondary)] sm:text-lg">
          DevPilot understands your codebase, plans implementations, writes code, runs tests, and
          creates review-ready pull requests.
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link
            href="/repositories"
            className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[var(--color-accent)] px-6 text-sm font-medium text-white shadow-sm hover:opacity-90"
          >
            <GitBranch className="h-4 w-4" aria-hidden="true" />
            Connect GitHub
          </Link>
          <Link
            href="/dashboard"
            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--bg-elevated)]"
          >
            Explore Demo
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </section>

      {/* How It Works */}
      <section className="mt-20">
        <div className="mb-8 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">How DevPilot Works</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              A deterministic LangGraph state machine backed by isolated container execution.
            </p>
          </div>
          <Badge variant="neutral">Max 3 Self-Repair Attempts</Badge>
        </div>

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-5">
          {WORKFLOW_STEPS.map((item) => {
            const Icon = item.icon;
            return (
              <Card key={item.step} className="flex flex-col justify-between">
                <CardHeader>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="font-mono text-xs text-[var(--text-muted)]">{item.step}</span>
                    <Icon className="h-4 w-4 text-[var(--color-accent)]" aria-hidden="true" />
                  </div>
                  <CardTitle className="text-sm">{item.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                    {item.description}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      {/* Architecture Overview */}
      <section className="mt-20 grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Container className="h-4 w-4 text-[var(--color-accent)]" aria-hidden="true" />
              <CardTitle>Modular Monolith Architecture</CardTitle>
            </div>
            <CardDescription>
              Built for reliability, observability, and clean two-developer ownership without
              premature microservices.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm text-[var(--text-secondary)]">
            <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 font-mono text-xs leading-relaxed text-[var(--text-primary)]">
              <div>Next.js Dashboard (TypeScript + Tailwind + React Query)</div>
              <div className="text-[var(--text-muted)]">  ↓ REST + SSE Events</div>
              <div>FastAPI Backend (Auth, Repos, Tasks, Telemetry)</div>
              <div className="text-[var(--text-muted)]">  ↓ Redis Queue &amp; PostgreSQL</div>
              <div>LangGraph Worker → Analyzer → Planner → Coder → Sandbox → Reviewer → PR</div>
            </div>
            <p className="text-xs leading-relaxed">
              Supports OpenAI-compatible models and Gemini APIs with structured JSON outputs and
              real-time progress streaming.
            </p>
          </CardContent>
        </Card>

        {/* Security Section */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[var(--color-success)]" aria-hidden="true" />
              <CardTitle>Security by Design</CardTitle>
            </div>
            <CardDescription>
              Untrusted repository code and issue payloads never execute on the backend host.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-3 sm:grid-cols-2">
              {SECURITY_CONTROLS.map((control) => (
                <li
                  key={control.title}
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3"
                >
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
                    <Lock className="h-3.5 w-3.5 text-[var(--color-accent)]" aria-hidden="true" />
                    {control.title}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                    {control.detail}
                  </p>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </section>

      {/* Bottom CTA */}
      <section className="mt-20 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center">
        <h2 className="text-2xl font-semibold tracking-tight">
          Ready to automate your first issue-to-PR workflow?
        </h2>
        <p className="mx-auto mt-2 max-w-xl text-sm text-[var(--text-secondary)]">
          Inspect live platform health, database connectivity, and workspace readiness in the
          DevPilot Dashboard.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Link
            href="/dashboard"
            className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-[var(--color-accent)] px-5 text-sm font-medium text-white hover:opacity-90"
          >
            Go to Dashboard
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </section>
    </main>
  );
}
