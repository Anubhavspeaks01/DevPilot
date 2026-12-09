import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import RepositoriesPage from "@/app/repositories/page";
import { setStoredToken } from "@/services/api-client";

describe("RepositoriesPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("supports entering demo mode, connecting demo repo, filtering issues, and creating a task", async () => {
    const demoUser = {
      id: "user-1",
      email: "demo@devpilot.local",
      github_id: 0,
      github_login: "devpilot-demo",
      avatar_url: null,
      auth_mode: "demo",
      created_at: "2026-12-09T00:00:00Z",
    };

    const demoRepo = {
      id: "repo-1",
      github_repo_id: 900001,
      name: "sample-auth-api",
      full_name: "devpilot-demo/sample-auth-api",
      repository_url: "https://github.com/devpilot-demo/sample-auth-api",
      default_branch: "main",
      is_demo: true,
      created_at: "2026-12-09T00:00:00Z",
    };

    let connectedRepos: (typeof demoRepo)[] = [];

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/health")) {
          return new Response(
            JSON.stringify({
              status: "ok",
              service: "devpilot-backend",
              version: "0.1.0",
              environment: "test",
              github_configured: false,
              llm_configured: false,
              timestamp: "2026-12-09T00:00:00Z",
            }),
            { status: 200 },
          );
        }
        if (url.endsWith("/api/auth/github")) {
          return new Response(
            JSON.stringify({
              mode: "demo",
              github_configured: false,
              access_token: "demo-token",
              user: demoUser,
            }),
            { status: 200 },
          );
        }
        if (url.endsWith("/api/auth/me")) {
          return new Response(JSON.stringify(demoUser), { status: 200 });
        }
        if (url.endsWith("/api/repositories/connect")) {
          connectedRepos = [demoRepo];
          return new Response(JSON.stringify(demoRepo), { status: 201 });
        }
        if (url.endsWith("/api/repositories")) {
          return new Response(JSON.stringify(connectedRepos), { status: 200 });
        }
        if (url.includes("/api/repositories/repo-1/issues")) {
          return new Response(
            JSON.stringify({
              repository_id: "repo-1",
              full_name: "devpilot-demo/sample-auth-api",
              source: "demo",
              total: 1,
              issues: [
                {
                  number: 1,
                  title: "Fix missing email validation in login API",
                  body: "Return HTTP 400 for missing email.",
                  state: "open",
                  labels: ["bug", "auth"],
                  html_url: "https://github.com/devpilot-demo/sample-auth-api/issues/1",
                  author_login: "devpilot-demo",
                  created_at: "2026-12-01T10:00:00Z",
                  updated_at: "2026-12-08T14:30:00Z",
                  is_demo: true,
                },
              ],
            }),
            { status: 200 },
          );
        }
        if (url.endsWith("/api/tasks") && init?.method === "POST") {
          return new Response(
            JSON.stringify({
              id: "task-1",
              repository_id: "repo-1",
              repository_name: "devpilot-demo/sample-auth-api",
              issue_number: 1,
              issue_title: "Fix missing email validation in login API",
              issue_description: "Return HTTP 400 for missing email.",
              status: "pending",
              created_at: "2026-12-09T00:00:00Z",
              updated_at: "2026-12-09T00:00:00Z",
            }),
            { status: 201 },
          );
        }
        return new Response("{}", { status: 404 });
      }),
    );

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <RepositoriesPage />
      </QueryClientProvider>,
    );

    const demoButton = await screen.findByRole("button", { name: /Enter Local Demo Mode/i });
    fireEvent.click(demoButton);

    const connectDemoRepoBtn = await screen.findByRole("button", { name: /Connect Demo Repo/i });
    fireEvent.click(connectDemoRepoBtn);

    await waitFor(() => {
      expect(screen.getByText(/Fix missing email validation in login API/i)).toBeInTheDocument();
    });

    const createTaskBtn = screen.getByRole("button", { name: /Create Task/i });
    fireEvent.click(createTaskBtn);

    await waitFor(() => {
      expect(
        screen.getByText(/Queued task for #1: Fix missing email validation in login API/i),
      ).toBeInTheDocument();
    });
  });
});
