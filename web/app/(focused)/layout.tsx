import type { ReactNode } from "react";

// Nested layout for the focused route group. The root layout at web/app/layout.tsx
// stays the only root layout: it owns the fonts, the legacy stylesheets and
// InteractivePulse. This adds nothing global, so `/` is unaffected when the flag
// is off.
export default function FocusedLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
