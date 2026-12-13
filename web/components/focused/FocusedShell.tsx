"use client";

import React, { useEffect, useRef } from "react";
import styles from "./focused.module.css";

interface FocusedShellProps {
  /** Current milestone label, e.g. "Your ticket". */
  milestone: string;
  /** The one thing the customer must do now. */
  title: string;
  /** Short instruction for that one thing. */
  lead: string;
  /** Label for the pinned primary action. */
  actionLabel: string;
  /** Disables the action while a request is in flight. */
  busy?: boolean;
  onAction: () => void;
}

/**
 * Zero-scroll shell: header, one task card, one pinned action.
 *
 * The document never scrolls. Only the task region scrolls internally, and only
 * when a task genuinely cannot fit. The action zone is a fixed-height flex item,
 * so the button cannot be pushed below the viewport.
 */
export function FocusedShell({
  milestone,
  title,
  lead,
  actionLabel,
  busy = false,
  onAction,
}: FocusedShellProps) {
  const heading = useRef<HTMLHeadingElement>(null);

  // Same contract as the legacy journey: move focus to the heading on every task
  // change so screen readers announce it. preventScroll keeps scrollY at 0,
  // which beta-phase-gate.spec.ts asserts for the legacy route.
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, [title]);

  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <span className={styles.brand}>ParkingBreaker</span>
        <p className={styles.milestone}>{milestone}</p>
      </header>

      <main id="main" className={styles.task}>
        <div className={styles.taskCard}>
          <h1 ref={heading} tabIndex={-1} className={styles.taskTitle}>
            {title}
          </h1>
          <p className={styles.taskLead}>{lead}</p>
        </div>
      </main>

      <div className={styles.action}>
        <div className={styles.actionIn}>
          <p className={styles.hint} role="status">
            {busy ? "Working…" : "Nothing is mailed without your exact approval"}
          </p>
          <button type="button" className={styles.cta} disabled={busy} onClick={onAction}>
            {actionLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
