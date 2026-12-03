import { expect, test } from "@playwright/test";
import type { TicketReadingField } from "../lib/api";
import {
  TICKET_LITERAL_FIELD_ORDER, emptyFactDraft, factDraftFromAdopted,
  factDraftFromReading, factDraftFromValues, literalFromReading, ticketValuesFromDraft,
  draftAfterTicketPhotoChange, validateFactDraft,
} from "../lib/intake";

const base = {
  ...emptyFactDraft(), citation_number: "SYN-1", license_plate: "SIM1", license_plate_state: "MA",
  issuer_hint: "Fictional authority", issued_city: "Saugus", issued_state: "MA",
  issuer_kind: "GOVERNMENT" as const, violation_code: "P01", violation_description: "Meter",
  issue_date: "2026-12-02", stage: "Initial appeal", notice_date: "2026-12-04", printed_deadline: "2026-12-23",
};

for (const field of ["printed_deadline", "notice_date"] as const) {
  for (const state of ["unreadable", "not_shown"] as const) {
    for (const choice of ["undecided", "human-date", "confirmed-absent", "contradictory"] as const) {
      test(`PAPER-${field}-${state}-${choice}`, () => {
        const entries: TicketReadingField[] = TICKET_LITERAL_FIELD_ORDER.map(key => ({
          field: key, state: key === field ? state : "not_shown", value: null,
        }));
        expect(literalFromReading(entries)).not.toBeNull();
        const absence = field === "notice_date" ? "notice_date_absent" : "printed_deadline_absent";
        const initial = factDraftFromReading(entries, { ...base, [field]: "" });
        expect(initial[absence]).toBe(false);
        const draft = { ...initial, [field]: choice === "human-date" || choice === "contradictory" ? base[field] : "",
          [absence]: choice === "confirmed-absent" || choice === "contradictory" };
        const restored = factDraftFromValues(ticketValuesFromDraft(draft));
        expect(restored).toEqual(draft);
        const result = validateFactDraft(restored);
        if (choice === "undecided") {
          expect(result.facts).toBeNull();
          expect(result.errors["fact-" + field]).toContain("confirm it is not printed");
        } else if (choice === "contradictory") {
          expect(result.facts).toBeNull();
          expect(result.errors["fact-" + field]).toContain("both saved");
        } else {
          expect(result.facts?.[field]).toBe(choice === "human-date" ? base[field] : null);
          expect(factDraftFromAdopted({ ...result.facts! })[absence]).toBe(choice === "confirmed-absent");
        }
      });
    }
  }
}

for (const noticeAbsent of [false, true]) {
  for (const deadlineAbsent of [false, true]) {
    test(`PAPER-REPLACE-notice-${noticeAbsent}-deadline-${deadlineAbsent}`, () => {
      const before = { ...base, notice_date_absent: noticeAbsent, printed_deadline_absent: deadlineAbsent,
        notice_date: noticeAbsent ? "" : base.notice_date, printed_deadline: deadlineAbsent ? "" : base.printed_deadline };
      const saved = factDraftFromValues(ticketValuesFromDraft(draftAfterTicketPhotoChange(before)));
      expect(saved).toEqual({ ...before, notice_date_absent: false, printed_deadline_absent: false });
      const result = validateFactDraft(saved);
      expect(Boolean(result.errors["fact-notice_date"])).toBe(noticeAbsent);
      expect(Boolean(result.errors["fact-printed_deadline"])).toBe(deadlineAbsent);
      expect(result.facts === null).toBe(noticeAbsent || deadlineAbsent);
    });
  }
}
