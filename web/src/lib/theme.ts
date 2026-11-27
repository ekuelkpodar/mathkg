import { useEffect, useState } from "react";

export type Theme = "light" | "dark";

const systemDark = () => window.matchMedia?.("(prefers-color-scheme: dark)").matches;

export function currentTheme(): Theme {
  const t = document.documentElement.dataset.theme as Theme | undefined;
  return t ?? (systemDark() ? "dark" : "light");
}

/** Theme toggle that also notifies canvas-based views (Sigma, deck.gl) which can't use CSS vars. */
export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(currentTheme);
  useEffect(() => {
    const on = () => setTheme(currentTheme());
    window.addEventListener("themechange", on);
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    mq?.addEventListener("change", on);
    return () => {
      window.removeEventListener("themechange", on);
      mq?.removeEventListener("change", on);
    };
  }, []);
  const toggle = () => {
    const next: Theme = currentTheme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch {
      /* private mode */
    }
    window.dispatchEvent(new Event("themechange"));
  };
  return [theme, toggle];
}

/** Resolved CSS custom property, for canvas renderers. */
export const cssVar = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export const prefersReducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
