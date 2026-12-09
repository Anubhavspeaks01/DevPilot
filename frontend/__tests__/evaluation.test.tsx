import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import EvaluationPage from "@/app/evaluation/page";

describe("EvaluationPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders real-run metrics and sample benchmark dataset", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/eval/metrics")) {
          return new Response(
            JSON.stringify({
              total_runs: 2,
              resolved_tasks: 1,
              issue_resolution_rate: 50.0,
              total_test_runs: 2,
              passing_test_runs: 1,
              test_pass_rate: 50.0,
              pr_created_count: 1,
              pr_creation_success_rate: 50.0,
              average_execution_seconds: 12.4,
              repair_attempted_tasks: 1,
              repair_succeeded_tasks: 1,
              repair_success_rate: 100.0,
              total_prompt_tokens: 1000,
              total_completion_tokens: 500,
              total_tokens: 1500,
              estimated_cost_total_usd: 0.0075,
              estimated_cost_per_task_usd: 0.00375,
            }),
            { status: 200 },
          );
        }
        return new Response(
          JSON.stringify([
            {
              id: "bench-auth-01",
              repository_url: "https://github.com/devpilot-demo/sample-auth-api",
              issue_number: 1,
              title: "Fix missing email validation in login API",
              description: "Return HTTP 400 when email is missing.",
              category: "validation",
              expected_files: ["app/api/auth.py", "tests/test_auth.py"],
            },
          ]),
          { status: 200 },
        );
      }),
    );

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <EvaluationPage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("2 recorded runs")).toBeInTheDocument();
      expect(screen.getByText("bench-auth-01")).toBeInTheDocument();
      expect(screen.getByText(/Fix missing email validation in login API/i)).toBeInTheDocument();
    });
  });
});
