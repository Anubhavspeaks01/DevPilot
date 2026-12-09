"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { authService } from "@/services/github";

export default function GitHubCallbackPage() {
  const router = useRouter();
  const [status, setStatus] = React.useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = React.useState("Completing GitHub authentication…");
  const startedRef = React.useRef(false);

  React.useEffect(() => {
    if (startedRef.current) return;
    startedRef.current = true;

    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    const oauthError = params.get("error_description") || params.get("error");

    if (oauthError) {
      setStatus("error");
      setMessage(`GitHub authorization declined: ${oauthError}`);
      return;
    }

    if (!code || !state) {
      setStatus("error");
      setMessage("Missing OAuth authorization code or state parameter.");
      return;
    }

    authService
      .completeOAuthCallback(code, state)
      .then((session) => {
        setStatus("success");
        setMessage(`Signed in as @${session.user.github_login}. Redirecting…`);
        router.replace("/repositories");
      })
      .catch((err: unknown) => {
        setStatus("error");
        setMessage(err instanceof Error ? err.message : "Failed to complete GitHub OAuth sign-in.");
      });
  }, [router]);

  return (
    <main className="mx-auto max-w-lg px-4 py-16 sm:px-6">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            {status === "loading" && (
              <Loader2 className="h-5 w-5 animate-spin text-[var(--color-accent)]" aria-hidden="true" />
            )}
            {status === "success" && (
              <CheckCircle2 className="h-5 w-5 text-[var(--color-success)]" aria-hidden="true" />
            )}
            {status === "error" && (
              <AlertCircle className="h-5 w-5 text-[var(--color-danger)]" aria-hidden="true" />
            )}
            <CardTitle>GitHub Authentication</CardTitle>
          </div>
          <CardDescription>{message}</CardDescription>
        </CardHeader>
        <CardContent>
          {status === "error" && (
            <Link
              href="/repositories"
              className="inline-flex min-h-9 items-center rounded-lg bg-[var(--color-accent)] px-4 text-sm font-medium text-white hover:opacity-90"
            >
              Return to Repositories
            </Link>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
