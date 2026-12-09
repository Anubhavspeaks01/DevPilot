import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DashboardPage from "@/app/dashboard/page";
import LandingPage from "@/app/page";

describe("LandingPage", () => {
  it("renders the hero headline and primary CTAs", () => {
    render(<LandingPage />);

    expect(
      screen.getByRole("heading", {
        name: /Your AI Teammate That Turns GitHub Issues Into Pull Requests\./i,
      }),
    ).toBeInTheDocument();

    expect(screen.getByRole("link", { name: /Connect GitHub/i })).toHaveAttribute(
      "href",
      "/repositories",
    );
    expect(screen.getByRole("link", { name: /Explore Demo/i })).toHaveAttribute(
      "href",
      "/dashboard",
    );
  });
});

describe("DashboardPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("displays live health and empty state from backend APIs", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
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
        if (url.endsWith("/api/health/ready")) {
          return new Response(
            JSON.stringify({
              status: "ready",
              database: { status: "ok" },
              redis: { status: "ok" },
              timestamp: "2026-12-09T00:00:00Z",
            }),
            { status: 200 },
          );
        }
        return new Response(
          JSON.stringify({
            total_repositories: 0,
            total_tasks: 0,
            completed_tasks: 0,
            failed_tasks: 0,
            running_tasks: 0,
            pending_tasks: 0,
            repositories: [],
            recent_tasks: [],
          }),
          { status: 200 },
        );
      }),
    );

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <DashboardPage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/API Online \(v0\.1\.0\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/No repositories connected yet/i)).toBeInTheDocument();
    expect(screen.getByText(/No tasks executed yet/i)).toBeInTheDocument();
  });
});
