import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CodeChangesPage from "@/app/tasks/[id]/changes/page";
import TaskExecutionPage from "@/app/tasks/[id]/page";
import PullRequestDetailsPage from "@/app/tasks/[id]/pull-request/page";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "task-123" }),
  usePathname: () => "/tasks/task-123",
  useRouter: () => ({ replace: vi.fn() }),
}));

describe("Task Execution, Code Changes, and Pull Request Pages", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders task timeline, unified diff viewer, and PR human review gate", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/tasks/task-123")) {
          return new Response(
            JSON.stringify({
              id: "task-123",
              repository_id: "repo-1",
              repository_name: "devpilot-demo/sample-auth-api",
              issue_number: 1,
              issue_title: "Fix missing email validation in login API",
              issue_description: "Validate email",
              status: "completed",
              created_at: "2026-12-09T10:00:00Z",
              updated_at: "2026-12-09T10:01:00Z",
              agent_runs: [
                {
                  id: "run-1",
                  node_name: "planner",
                  status: "completed",
                  started_at: "2026-12-09T10:00:05Z",
                  completed_at: "2026-12-09T10:00:10Z",
                },
              ],
            }),
            { status: 200 },
          );
        }
        if (url.endsWith("/api/tasks/task-123/tests")) {
          return new Response(
            JSON.stringify([
              {
                id: "test-1",
                attempt: 1,
                total_tests: 3,
                passed: 3,
                failed: 0,
                execution_logs: "3 passed in 0.12s",
                created_at: "2026-12-09T10:00:30Z",
              },
            ]),
            { status: 200 },
          );
        }
        if (url.endsWith("/api/tasks/task-123/changes")) {
          return new Response(
            JSON.stringify([
              {
                id: "chg-1",
                file_path: "app/api/auth.py",
                change_type: "modified",
                diff: "+    if not email: raise HTTPException(status_code=400)",
                summary: "Validate email field before authentication",
                created_at: "2026-12-09T10:00:25Z",
              },
            ]),
            { status: 200 },
          );
        }
        if (url.endsWith("/api/tasks/task-123/pull-request")) {
          return new Response(
            JSON.stringify({
              id: "pr-1",
              pr_number: 1,
              pr_url: "https://github.com/devpilot-demo/sample-auth-api/pull/1",
              branch_name: "devpilot/issue-1-task123",
              title: "fix: Fix missing email validation in login API (#1)",
              status: "draft",
              review_approved: true,
              review_summary: "Ready for human review.",
              human_review_required: true,
              created_at: "2026-12-09T10:00:55Z",
            }),
            { status: 200 },
          );
        }
        return new Response("{}", { status: 404 });
      }),
    );

    const makeClient = () =>
      new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={makeClient()}>
        <TaskExecutionPage />
      </QueryClientProvider>,
    );
    await waitFor(() => {
      expect(screen.getByText(/#1 Fix missing email validation in login API/i)).toBeInTheDocument();
      expect(screen.getByText(/3\/3 passed/i)).toBeInTheDocument();
    });

    render(
      <QueryClientProvider client={makeClient()}>
        <CodeChangesPage />
      </QueryClientProvider>,
    );
    await waitFor(() => {
      expect(screen.getByText("app/api/auth.py")).toBeInTheDocument();
      expect(screen.getByText(/1 modified/i)).toBeInTheDocument();
    });

    render(
      <QueryClientProvider client={makeClient()}>
        <PullRequestDetailsPage />
      </QueryClientProvider>,
    );
    await waitFor(() => {
      expect(screen.getByText(/Human Review Required Before Merge/i)).toBeInTheDocument();
      expect(screen.getByText(/devpilot\/issue-1-task123/i)).toBeInTheDocument();
    });
  });
});
