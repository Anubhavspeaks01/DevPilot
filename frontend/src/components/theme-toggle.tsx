"use client";

import * as React from "react";
import { Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";

export type ColorSchemePreference = "dark" | "light" | "light dark";

function getSystemScheme(): "dark" | "light" {
  if (typeof window === "undefined") return "dark";
  return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

function readStoredScheme(): ColorSchemePreference {
  if (typeof window === "undefined") return "dark";
  try {
    const val = window.localStorage.getItem("color-scheme");
    if (val === "dark" || val === "light" || val === "light dark") {
      return val;
    }
  } catch {
    // Ignore storage errors in restricted contexts.
  }
  return "dark";
}

function applySchemeMeta(scheme: ColorSchemePreference) {
  const meta = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]');
  if (meta) {
    meta.content = scheme;
  }
}

export function ThemeToggle() {
  const [scheme, setScheme] = React.useState<ColorSchemePreference>("dark");
  const [systemScheme, setSystemScheme] = React.useState<"dark" | "light">("dark");

  React.useEffect(() => {
    setScheme(readStoredScheme());
    setSystemScheme(getSystemScheme());

    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const onMediaChange = () => setSystemScheme(mq.matches ? "light" : "dark");
    mq.addEventListener("change", onMediaChange);

    const onStorage = (event: StorageEvent) => {
      if (event.key === "color-scheme") {
        const next = readStoredScheme();
        setScheme(next);
        applySchemeMeta(next);
      }
    };
    window.addEventListener("storage", onStorage);

    return () => {
      mq.removeEventListener("change", onMediaChange);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const renderedScheme = scheme === "light dark" ? systemScheme : scheme;

  const handleToggle = () => {
    const next: ColorSchemePreference = renderedScheme === "dark" ? "light" : "dark";
    setScheme(next);
    applySchemeMeta(next);
    try {
      window.localStorage.setItem("color-scheme", next);
    } catch {
      // Theme still applies even when persistence is unavailable.
    }
  };

  const label = renderedScheme === "dark" ? "Switch to light theme" : "Switch to dark theme";

  return (
    <Button
      variant="ghost"
      size="icon"
      onClick={handleToggle}
      aria-label={label}
      title={label}
    >
      {renderedScheme === "dark" ? (
        <Sun className="h-4 w-4" aria-hidden="true" />
      ) : (
        <Moon className="h-4 w-4" aria-hidden="true" />
      )}
    </Button>
  );
}
