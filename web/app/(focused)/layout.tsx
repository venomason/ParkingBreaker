import { notFound } from "next/navigation";
import type { Metadata } from "next";
import type { ReactNode } from "react";

// Nested layout for the focused route group. The root layout at web/app/layout.tsx
// stays the only root layout: it owns the fonts, the legacy stylesheets and
// InteractivePulse. This adds nothing global, so `/` is unaffected when the flag
// is off.
export const dynamic = "force-dynamic";
export const metadata: Metadata = {
  title: "ParkingBreaker · Appeal your parking ticket in your own words",
  robots: { index: false, follow: false },
};

export default function FocusedLayout({ children }: { children: ReactNode }) {
  // The focused shell is an internal target of the proxy rewrite. It must never
  // be reachable as a public URL, so the route refuses itself when the flag is
  // off. This is the same gate design-preview/layout.tsx uses, and it is the
  // second of two defences: web/proxy.ts also returns 404 for /start when the
  // flag is off, so a direct request cannot reach this layout either way.
  if (process.env.PB_FOCUSED_UI !== "1") notFound();
  return <>{children}</>;
}
