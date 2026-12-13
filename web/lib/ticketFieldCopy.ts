/**
 * Plain-language labels for ticket fact entry. Wording here is customer-facing only;
 * API field names stay `stage`, `issue_date`, etc.
 */

export const TICKET_FACT_GROUPS = [
  "1 · Ticket & plate",
  "2 · Who issued it",
  "3 · Dates & appeal step",
] as const;

/** Adopted-fact form labels (Step 1C). */
export const TICKET_FACT_LABELS = {
  citation_number: "Citation or notice number",
  license_plate: "License plate number",
  license_plate_state: "Plate state (two letters)",
  violation_code: "Violation code",
  violation_description: "What the ticket says you did wrong",
  issuer_hint: "Issuer name (as printed on the ticket)",
  issued_city: "City where the ticket was issued",
  issued_state: "State (two letters)",
  issue_date: "Ticket issue date",
  notice_date: "Notice or mailing date (if printed)",
  printed_deadline: "Appeal deadline (if printed)",
  appeal_step: "Appeal step wording (copy from your ticket)",
} as const;

export const TICKET_FACT_HINTS = {
  issue_date: "The date the officer or camera wrote the ticket — not today’s date.",
  notice_date: "Only if a second notice or envelope shows a different date. Otherwise check “no notice date printed.”",
  printed_deadline: "The last day to mail or file an appeal, if the ticket or notice prints one.",
  appeal_step:
    'Look for phrases like “Initial review,” “Level 1,” or “Hearing request.” Type the exact words shown — not a date.',
} as const;

/** Short labels when we show OCR literal suggestions. */
export const TICKET_LITERAL_LABELS_PLAIN: Record<string, string> = {
  citation_number: "Citation number",
  license_plate: "License plate",
  license_plate_state: "Plate state",
  issuer_name: "Issuer name",
  issue_date: "Issue date on the ticket",
  notice_date: "Notice date on the ticket",
  printed_deadline: "Appeal deadline on the ticket",
  violation_text: "Violation text",
  issued_city: "City on the ticket",
  issued_state: "State on the ticket",
  stage_text: "Appeal step wording",
};

/** Humanize backend research `stage` for display (not the wizard step number). */
export function formatAppealStepForDisplay(stage: string | null | undefined): string | null {
  const trimmed = stage?.trim();
  if (!trimmed) return null;
  const lower = trimmed.toLowerCase();
  if (lower === "first-level review" || lower === "first level review") {
    return "First review level (initial appeal by mail)";
  }
  return trimmed;
}