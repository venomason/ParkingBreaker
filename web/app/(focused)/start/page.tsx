"use client";

import React, { useState } from "react";
import { FocusedShell } from "../../../components/focused/FocusedShell";

// Sprint 0 scaffold. This route proves the three shell guarantees before any
// milestone logic is ported: the document never scrolls, the primary action is
// always inside the viewport, and this route is only reached when
// PB_FOCUSED_UI=1. The real milestone steps land in Sprint 1.
export default function FocusedStartPage() {
  const [started, setStarted] = useState(false);

  return (
    <FocusedShell
      milestone="Step 1 of 6 · Your ticket"
      title="Add a photo of your ticket"
      lead="Photograph the front, and the back if it has one. We read it, and you check every detail."
      actionLabel={started ? "Photo added" : "Add ticket photo"}
      onAction={() => setStarted(true)}
    />
  );
}
