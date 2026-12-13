"use client";

import { TicketFactCards } from "./TicketFactCards";
import React, { useCallback, useRef, useState } from "react";
import { useTicketReviewObservation } from "../lib/ticket-observability";
import { CustomerChoiceNotice } from "./CustomerChoiceRules";
import { Icon } from "./Icons";
import type {
  TicketDiscrepancyResolution,
  TicketReadingSnapshot,
  TicketReviewSnapshot,
} from "../lib/api";
import {
  ADOPTED_TO_LITERAL,
  TICKET_LITERAL_FIELD_ORDER,
  TICKET_LITERAL_LABELS,
  adoptedValueForLiteral,
  resolutionForComparison,
  validateFactDraft,
  type AdoptedFacts,
  type FactDraft,
} from "../lib/intake";
import { TICKET_FACT_HINTS, TICKET_FACT_LABELS } from "../lib/ticketFieldCopy";

export interface TicketFactReviewProps {
  workspaceId?: string | null;
  draft: FactDraft;
  onDraftChange: (next: FactDraft) => void;
  reading: TicketReadingSnapshot | null;
  review: TicketReviewSnapshot | null;
  resolutions: Record<string, TicketDiscrepancyResolution>;
  onResolutionsChange: (next: Record<string, TicketDiscrepancyResolution>) => void;
  busy: boolean;
  locked: boolean;
  dirty: boolean;
  confirmed: boolean;
  onSaveFacts: (facts: AdoptedFacts, customerSupplied?: boolean) => void;
  onConfirm: () => void;
  onOpenRules?: () => void;
}

const COMPARISON_LABELS: Record<string, string> = {
  match: "The visible text matches what the reading suggested",
  conflict: "The visible text differs from the reading suggestion",
  not_shown: "The photo does not show this field",
  unreadable: "This part of the photo cannot be read",
};

const RESOLUTION_LABELS: Record<TicketDiscrepancyResolution, string> = {
  CONFIRMED_VALUE_STANDS: "Keep the value I confirmed",
  ABSENCE_ACKNOWLEDGED: "I understand the ticket does not show this",
  UNREADABLE_ACKNOWLEDGED: "I understand this cannot be read",
};

function dateReadingHint(reading: TicketReadingSnapshot | null, field: "issue_date" | "notice_date" | "printed_deadline") {
  const entry = reading?.current && reading.status === "success"
    ? reading.fields.find(item => item.field === field)
    : undefined;
  if (entry?.state === "unreadable") return "We couldn’t read this date. Check the original ticket or upload a clearer photo.";
  if (entry?.state === "not_shown") return "No date found in these photos. Check the original ticket.";
  if (entry?.state === "shown" && entry.value) return `The photo reading suggests ${entry.value}.`;
  return "No current reading for this date.";
}

/** Suggestions, the closed 13-field customer facts, and the independent per-field comparison. */
export function TicketFactReview({
  workspaceId,
  draft,
  onDraftChange,
  reading,
  review,
  resolutions,
  onResolutionsChange,
  busy,
  locked,
  dirty,
  confirmed,
  onSaveFacts,
  onConfirm,
  onOpenRules,
}: TicketFactReviewProps) {
  const telemetry = useTicketReviewObservation({
    workspaceId,
    busy,
    readingStatus: reading?.status ?? "missing",
    reviewStatus: review?.status ?? "missing",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [acknowledgedFor, setAcknowledgedFor] = useState<string | null>(null);
  const reviewKey = JSON.stringify([review?.request_id, draft, resolutions]);
  const accuracyAcknowledged = acknowledgedFor === reviewKey;
  const formRef = useRef<HTMLFormElement>(null);

  const changeDraft = (next: FactDraft) => {
    telemetry.interact();
    setAcknowledgedFor(null);
    onDraftChange(next);
  };
  const set = (key: keyof FactDraft) => (value: FactDraft[typeof key]) => changeDraft({ ...draft, [key]: value });

  const literalEntries = TICKET_LITERAL_FIELD_ORDER.map((field) => {
    const found = reading?.fields.find((entry) => entry.field === field);
    return { field, entry: found, value: found?.state === "shown" ? found.value : null, state: found?.state ?? null };
  });
  const printed = (field: (typeof TICKET_LITERAL_FIELD_ORDER)[number]) => literalEntries.find((entry) => entry.field === field)?.value;

  const textField = (key: keyof FactDraft, label: string) => {
    const literalField = ADOPTED_TO_LITERAL[key as keyof AdoptedFacts];
    const suggestion = reading?.current && literalField ? printed(literalField) : null;
    return (
      <label>
        {label}
        <input
          id={`fact-${key}`}
          value={String(draft[key] ?? "")}
          maxLength={200}
          disabled={locked || busy}
          aria-invalid={Boolean(errors[`fact-${key}`])}
          aria-describedby={errors[`fact-${key}`] ? `fact-${key}-error` : undefined}
          onChange={(event) => set(key)(event.target.value as never)}
          autoComplete="off"
        />
        {errors[`fact-${key}`] && <span className="field-error" id={`fact-${key}-error`}>{errors[`fact-${key}`]}</span>}
        {suggestion && <span className="muted small mono-hint">Read from your photo: “{suggestion}”</span>}
      </label>
    );
  };

  const submit = useCallback((event: React.FormEvent) => {
    event.preventDefault();
    if (locked || busy) return;
    const result = validateFactDraft(draft);
    setErrors(result.errors);
    if (!result.facts) {
      telemetry.observe("validation_failed", "client_invalid", Object.keys(result.errors).length);
      requestAnimationFrame(() => {
        const invalid = formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]');
        const target = invalid instanceof HTMLFieldSetElement ? invalid.querySelector("input") : invalid;
        target?.scrollIntoView({ block: "nearest", inline: "center", behavior: "instant" });
        target?.focus({ preventScroll: true });
      });
      return;
    }
    const customerSupplied = (event.nativeEvent as SubmitEvent).submitter?.id === "visionCustomerReviewBtn";
    telemetry.observe("save_attempt", "submitted_to_server", 0, customerSupplied);
    onSaveFacts(result.facts, customerSupplied);
  }, [draft, locked, busy, onSaveFacts, telemetry]);

  const reviewFields = review?.status === "success" && review.current ? review.fields : [];
  const expectedResolutions = reviewFields.filter((field) => field.comparison !== "match").map((field) => field.field);
  const unresolved = dirty || expectedResolutions.some((field) => !resolutions[field]);
  const customerOnly = review?.basis === "customer-supplied facts; no model comparison";
  const hasReview = Boolean(review?.status === "success" && review.current && (customerOnly || reviewFields.length > 0));
  const hasReading = reading?.current && reading.status === "success" && reading.fields.some((field) => field.state === "shown");

  return (
    <div id="visionFactReview" className="stack" data-review-variant={telemetry.variant} onFocusCapture={telemetry.interact}>
      <section aria-labelledby="visionReadingsTitle" className="card reading-slip" id="visionReadings">
        <div className="section-head-row">
          <div>
            <p className="eyebrow">Step 1B · Unverified reading</p>
            <h3 id="visionReadingsTitle">{hasReading ? "Check what we read" : "Check your ticket details"}</h3>
          </div>
          <span className={`status-pill ${hasReading ? "is-saved" : "is-neutral"}`}>
            {hasReading ? "Suggestions ready" : "Manual check"}
          </span>
        </div>
        {reading?.escalation === "completed" && (
          <p className="status-banner is-attention" role="status">
            Gemini independently checked borderline text. Any remaining uncertain or conflicting fields need your input. Agreement between models is not proof of accuracy.
          </p>
        )}
        {reading?.escalation && ["unavailable", "budget_exhausted", "failed", "refused"].includes(reading.escalation) && (
          <p className="status-banner is-attention" role="status">
            The additional reading was unavailable or unusable. Enter the remaining facts yourself; no uncertain value has been filled in for you.
          </p>
        )}
        <p className="muted small">
          {hasReading
            ? "Photo suggestions appear next to the fields below. Compare each character against your paper ticket."
            : reading?.current && reading.status === "success"
              ? "We couldn’t read the ticket details. Enter them from your ticket below."
              : "Check or complete the fields below using your paper ticket."}
        </p>
        {reading && reading.status !== "missing" && (
          <details id="visionSuggestions" className="guide-notes">
            <summary>See all reading results</summary>
            <ul className="reading-results-list">
              {literalEntries.map(({ field, value, state }) => (
                <li key={field} data-vision-field={field}>
                  <b className="small">{TICKET_LITERAL_LABELS[field]}</b>{" "}
                  {state === null ? (
                    <span className="muted small">No reading yet.</span>
                  ) : state === "shown" ? (
                    <span className="small mono">“{value}”</span>
                  ) : (
                    <span className="small muted">{state === "not_shown" ? "Not shown" : "Unreadable"}</span>
                  )}
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <form ref={formRef} id="visionFactsForm" className="card is-next-task" onSubmit={submit} noValidate aria-busy={busy}>
        <div className="section-head-row">
          <div>
            <p className="eyebrow">Step 1C · Your ticket facts</p>
            <h3>Your ticket details</h3>
          </div>
          <span className={`status-pill ${confirmed ? "is-saved" : "is-attention"}`}>
            {confirmed ? "✓ Confirmed" : "Check all 3 groups"}
          </span>
        </div>
        <p className="muted small">Fill in anything missing. O and zero matter—check unclear characters against the paper ticket.</p>
        {telemetry.variant === "manual_guidance_v1" && (
          <p id="manualReviewGuidance" className="small">
            Compare one field at a time with your ticket. If a character is unclear, check a clearer photo before continuing. Your entries stay here if you need to correct a field.
          </p>
        )}
        <TicketFactCards>
          <div className="local-ids single">
            {textField("citation_number", TICKET_FACT_LABELS.citation_number)}
            {textField("license_plate", TICKET_FACT_LABELS.license_plate)}
            {textField("license_plate_state", TICKET_FACT_LABELS.license_plate_state)}
            {textField("violation_code", TICKET_FACT_LABELS.violation_code)}
            {textField("violation_description", TICKET_FACT_LABELS.violation_description)}
          </div>
          <div>
            <div className="local-ids single">
              {textField("issuer_hint", TICKET_FACT_LABELS.issuer_hint)}
              {textField("issued_city", TICKET_FACT_LABELS.issued_city)}
              {textField("issued_state", TICKET_FACT_LABELS.issued_state)}
            </div>
            <fieldset
              id="fact-issuer_kind"
              className="local-ids single choice-fieldset"
              aria-invalid={Boolean(errors["fact-issuer_kind"])}
              aria-describedby={errors["fact-issuer_kind"] ? "fact-issuer_kind-error" : undefined}
            >
              <legend className="small" style={{ fontWeight: 700 }}>Who issued it?</legend>
              {([["GOVERNMENT", "A city or public agency"], ["PRIVATE", "A private parking lot or company"]] as const).map(([value, label]) => (
                <label key={value} className={`tap-option ${draft.issuer_kind === value ? "is-selected" : ""}`}>
                  <input
                    type="radio"
                    name="fact-issuer_kind"
                    id={`fact-issuer_kind-${value.toLowerCase()}`}
                    value={value}
                    checked={draft.issuer_kind === value}
                    disabled={locked || busy}
                    onChange={() => set("issuer_kind")(value)}
                  />
                  <span>{label}</span>
                </label>
              ))}
              {errors["fact-issuer_kind"] && <span className="field-error" id="fact-issuer_kind-error">{errors["fact-issuer_kind"]}</span>}
            </fieldset>
          </div>
          <div>
            <div className="local-ids single">
              <label>
                {TICKET_FACT_LABELS.issue_date}
                <input
                  id="fact-issue_date"
                  type="date"
                  value={draft.issue_date}
                  disabled={locked || busy}
                  aria-invalid={Boolean(errors["fact-issue_date"])}
                  aria-describedby={errors["fact-issue_date"] ? "fact-issue_date-reading fact-issue_date-error" : "fact-issue_date-reading"}
                  onChange={(event) => set("issue_date")(event.target.value)}
                />
                <span id="fact-issue_date-reading" className="muted small mono-hint">{dateReadingHint(reading, "issue_date")}</span>
                <span className="muted small field-hint">{TICKET_FACT_HINTS.issue_date}</span>
                {errors["fact-issue_date"] && <span className="field-error" id="fact-issue_date-error">{errors["fact-issue_date"]}</span>}
              </label>
            </div>
            <p className="small muted" style={{ margin: "8px 0 4px" }}>
              Dates are calendar fields. The appeal step below is wording from your ticket — not another date.
            </p>
            <div className="local-ids single">
              <div>
                <label htmlFor="fact-notice_date">
                  {TICKET_FACT_LABELS.notice_date}
                  <input
                    id="fact-notice_date"
                    type="date"
                    value={draft.notice_date}
                    disabled={locked || busy || draft.notice_date_absent}
                    aria-invalid={Boolean(errors["fact-notice_date"])}
                    aria-describedby={errors["fact-notice_date"] ? "fact-notice_date-reading fact-notice_date-error" : "fact-notice_date-reading"}
                    onChange={(event) => set("notice_date")(event.target.value)}
                  />
                </label>
                <span id="fact-notice_date-reading" className="muted small mono-hint" style={{ display: "block", marginTop: "4px" }}>
                  {dateReadingHint(reading, "notice_date")}
                </span>
                <span className="muted small field-hint">{TICKET_FACT_HINTS.notice_date}</span>
                <label className={`tap-option compact ${draft.notice_date_absent ? "is-selected" : ""}`} htmlFor="fact-notice_date-absent">
                  <input
                    id="fact-notice_date-absent"
                    type="checkbox"
                    checked={draft.notice_date_absent}
                    disabled={locked || busy}
                    onChange={(event) => changeDraft({ ...draft, notice_date_absent: event.target.checked, notice_date: event.target.checked ? "" : draft.notice_date })}
                  />
                  <span>This ticket does not print a notice date</span>
                </label>
                {errors["fact-notice_date"] && <span className="field-error" id="fact-notice_date-error">{errors["fact-notice_date"]}</span>}
              </div>
              <div>
                <label htmlFor="fact-printed_deadline">
                  {TICKET_FACT_LABELS.printed_deadline}
                  <input
                    id="fact-printed_deadline"
                    type="date"
                    value={draft.printed_deadline}
                    disabled={locked || busy || draft.printed_deadline_absent}
                    aria-invalid={Boolean(errors["fact-printed_deadline"])}
                    aria-describedby={errors["fact-printed_deadline"] ? "fact-printed_deadline-reading fact-printed_deadline-error" : "fact-printed_deadline-reading"}
                    onChange={(event) => set("printed_deadline")(event.target.value)}
                  />
                </label>
                <span id="fact-printed_deadline-reading" className="muted small mono-hint" style={{ display: "block", marginTop: "4px" }}>
                  {dateReadingHint(reading, "printed_deadline")}
                </span>
                <span className="muted small field-hint">{TICKET_FACT_HINTS.printed_deadline}</span>
                <label className={`tap-option compact ${draft.printed_deadline_absent ? "is-selected" : ""}`} htmlFor="fact-printed_deadline-absent">
                  <input
                    id="fact-printed_deadline-absent"
                    type="checkbox"
                    checked={draft.printed_deadline_absent}
                    disabled={locked || busy}
                    onChange={(event) => changeDraft({ ...draft, printed_deadline_absent: event.target.checked, printed_deadline: event.target.checked ? "" : draft.printed_deadline })}
                  />
                  <span>This ticket does not print a deadline</span>
                </label>
                {errors["fact-printed_deadline"] && <span className="field-error" id="fact-printed_deadline-error">{errors["fact-printed_deadline"]}</span>}
              </div>
            </div>
            <div className="local-ids single">
              <label>
                {TICKET_FACT_LABELS.appeal_step}
                <input
                  id="fact-stage"
                  type="text"
                  value={draft.stage}
                  disabled={locked || busy}
                  aria-invalid={Boolean(errors["fact-stage"])}
                  aria-describedby={errors["fact-stage"] ? "fact-stage-hint fact-stage-error" : "fact-stage-hint"}
                  onChange={(event) => set("stage")(event.target.value)}
                  autoComplete="off"
                />
                <span id="fact-stage-hint" className="muted small field-hint">{TICKET_FACT_HINTS.appeal_step}</span>
                {errors["fact-stage"] && <span className="field-error" id="fact-stage-error">{errors["fact-stage"]}</span>}
              </label>
            </div>
          </div>
        </TicketFactCards>
        {Object.keys(errors).length > 0 && (
          <p className="err" role="alert">Check the marked facts above. Your entries are still here.</p>
        )}
        <div className="stack" style={{ marginTop: "12px" }}>
          <button className="btn btn-primary" type="submit" id="visionReviewBtn" disabled={locked || busy} style={{ width: "100%" }}>
            {busy ? <><span className="spinner" /> Saving…</> : hasReading ? "Save facts and compare →" : "Save my facts for confirmation →"}
          </button>
          {hasReading && (
            <button className="btn btn-ghost" type="submit" id="visionCustomerReviewBtn" disabled={locked || busy} style={{ width: "100%" }}>
              Use my supplied facts without an AI comparison
            </button>
          )}
        </div>
      </form>

      {review && (
        <section className={`card ${confirmed ? "is-saved-card" : "is-next-task"}`} id="visionReview" aria-labelledby="visionReviewTitle">
          <div className="section-head-row">
            <div>
              <p className="eyebrow">{customerOnly ? "Step 1D · Customer-supplied facts" : "Step 1D · Independent comparison"}</p>
              <h3 id="visionReviewTitle">{customerOnly ? "Check and confirm your supplied facts" : "What the comparison found"}</h3>
            </div>
            <span className={`status-pill ${confirmed ? "is-saved" : unresolved ? "is-attention" : "is-next"}`}>
              {confirmed ? "✓ Confirmed" : unresolved ? "Needs resolution" : "Ready to confirm"}
            </span>
          </div>
          <p className="muted small" style={{ marginBottom: "10px" }}>
            {customerOnly
              ? "No AI comparison was performed. Confirm that the facts you entered are accurate. If an essential fact is still unknown, correct it before continuing."
              : "This is a model comparison only, not external verification. A match does not prove a fact. For every difference, choose your own resolution before confirming."}
          </p>
          {review.status !== "success" || !review.current ? (
            <p className="status-banner is-attention" role="status" id="visionReviewState">
              {review.status === "refused"
                ? "The comparison returned no usable result. You can use your supplied facts without an AI comparison using the button above."
                : review.status === "pending" || review.status === "unknown"
                  ? "The comparison is not confirmed yet. Check the saved status; it will not be repeated automatically."
                  : review.status === "missing"
                    ? "No comparison has been requested yet."
                    : "These facts or photos changed, so the previous comparison no longer applies. Save your facts to compare again."}
            </p>
          ) : (
            <>
              <div className="stack" id="visionReviewList">
                {reviewFields.map((item) => {
                  const expected = item.comparison === "match" ? null : resolutionForComparison(item.comparison);
                  const adoptedField = Object.entries(ADOPTED_TO_LITERAL).find(([, literal]) => literal === item.field)?.[0];
                  const adopted = adoptedField && draft ? adoptedValueForLiteral(draft as unknown as AdoptedFacts, item.field) : null;
                  const resolvedNow = !expected || Boolean(resolutions[item.field]) || confirmed;
                  return (
                    <div
                      key={item.field}
                      className={`review-field-card ${expected ? (resolvedNow ? "is-resolved" : "is-attention") : "is-match"}`}
                      data-review-field={item.field}
                    >
                      <div className="section-head-row">
                        <b className="small">{TICKET_LITERAL_LABELS[item.field]}</b>
                        <span className={`bdg ${expected ? (resolvedNow ? "s-ok" : "t-imp") : "s-ok"}`}>
                          {expected ? (resolvedNow ? "Resolved" : "Needs choice") : "Match"}
                        </span>
                      </div>
                      <p className="small" style={{ margin: "4px 0" }}>{COMPARISON_LABELS[item.comparison] ?? item.comparison}.</p>
                      {item.visible_text && <p className="small mono">Visible on the ticket: “{item.visible_text}”</p>}
                      <p className="small muted">Your fact: <strong style={{ color: "var(--ink)" }}>{adopted || "—"}</strong></p>
                      {expected && !confirmed && (
                        <label className="small review-select-label">
                          Your resolution for this field
                          <select
                            id={`resolve-${item.field}`}
                            value={resolutions[item.field] ?? ""}
                            disabled={locked || busy}
                            onChange={(event) => {
                              setAcknowledgedFor(null);
                              onResolutionsChange({ ...resolutions, [item.field]: event.target.value as TicketDiscrepancyResolution });
                            }}
                          >
                            <option value="">Choose a resolution</option>
                            <option value={expected}>{RESOLUTION_LABELS[expected]}</option>
                          </select>
                        </label>
                      )}
                      {expected && confirmed && <p className="small muted">Your recorded resolution: {RESOLUTION_LABELS[expected]}.</p>}
                    </div>
                  );
                })}
              </div>
              {review.basis && <p className="muted small" style={{ marginTop: "8px" }}>{review.basis}</p>}
              {!confirmed && (
                <>
                  <p className="small status-banner is-attention" id="ticketAccuracyWarning" style={{ marginTop: "12px" }}>
                    <Icon id="shield" size={16} />
                    <span>
                      OCR can misread a character even when its confidence is high. Check every fact against your ticket and correct anything above before continuing. A model’s confidence estimate is not a guarantee of accuracy.
                    </span>
                  </p>
                  <CustomerChoiceNotice onOpenRules={onOpenRules} />
                  <label className={`packet-inspect ${accuracyAcknowledged ? "is-checked" : ""}`}>
                    <input
                      id="visionAccuracyAcknowledged"
                      type="checkbox"
                      checked={accuracyAcknowledged}
                      disabled={locked || busy || dirty}
                      onChange={event => setAcknowledgedFor(event.target.checked ? reviewKey : null)}
                    />
                    <span>
                      I have checked every ticket fact, corrected any mistakes, and confirm that the information I am submitting is accurate.
                    </span>
                  </label>
                  {unresolved && hasReview && (
                    <p className="status-banner is-attention" role="status">
                      Resolve every comparison above before confirming.
                    </p>
                  )}
                  <button
                    className="btn btn-primary"
                    type="button"
                    id="visionConfirmBtn"
                    style={{ width: "100%", marginTop: "10px" }}
                    disabled={locked || busy || dirty || unresolved || !hasReview || !accuracyAcknowledged}
                    onClick={() => {
                      if (accuracyAcknowledged && !dirty) {
                        telemetry.observe("confirm_attempt", "submitted_to_server");
                        onConfirm();
                      }
                    }}
                  >
                    {busy ? <><span className="spinner" /> Confirming…</> : "Confirm these ticket facts →"}
                  </button>
                </>
              )}
            </>
          )}
        </section>
      )}
    </div>
  );
}
