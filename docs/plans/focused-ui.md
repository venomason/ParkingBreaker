# Focused UI — a decluttered, zero-scroll front end

**Status:** Sprint 0 shipped on `focused-ui`. Sprint 1 (Milestone 1 — Your ticket) is next and is **not yet started**.
**Owner:** Amir. **Scope rule:** this work changes presentation only. Business, legal and copy content are reused from the existing journey, never re-authored.

---

## Why

The legacy journey asks the customer to read one screen that carries the whole product: an intro card, a hero, a five-field checklist, a photo picker, a trust panel, a receipt rail, a step jumper and a fixed action bar. The customer must scroll up and down to find the one button that advances.

The focused front end keeps the same milestones, the same API calls and the same legal text, but presents **one task at a time** in a fixed viewport:

- the document never scrolls,
- exactly one action is visible and it is always inside the viewport,
- everything else is behind progressive disclosure.

---

## Architecture

| Piece | File | Rule |
|---|---|---|
| Request-time gate | `web/proxy.ts` | Rewrites `/` and `/intake` to `/start` **only** when `PB_FOCUSED_UI=1`. Read at request time, so one build artefact serves both flag states. The matcher excludes `/api/*`. |
| Route group | `web/app/(focused)/` | Parallel Next.js route group. The legacy `/` page is untouched. |
| Second gate | `web/app/(focused)/layout.tsx` | `notFound()` when the flag is off, so a direct request can never render the focused shell. |
| Shell | `web/components/focused/FocusedShell.tsx` | Three zones: header, task card, pinned action. The task region is the only scrollable region. |
| Shell styles | `web/components/focused/focused.module.css` | CSS module scoped under `.shell`. No legacy class is referenced and no legacy stylesheet is edited. |

### Zero-scroll guarantees

1. The shell is `height: 100dvh` with `overflow: hidden`. `dvh`, not `vh`, so the mobile URL bar cannot push the action off screen.
2. The legacy body carries `padding-bottom: calc(var(--action-h) + 44px …)`. That padding is measured from the legacy `ActionBar`, which this route never mounts, and it adds ~156px — enough to make a 100dvh shell scroll. It is neutralised for this route only, using the same `:global(body):has(.shell)` pattern already proven in `components/brand/brand.module.css`.
3. The task region is `flex: 1 1 auto; min-height: 0; overflow-y: auto; overscroll-behavior: contain`. `min-height: 0` is what lets it shrink below its content height; `overscroll-behavior: contain` stops a finished scroll from chaining to the document.
4. The action zone is `flex: none` with a fixed height, so the primary button can never be pushed below the viewport.
5. The document is not given `overflow: hidden`, so the measured `scrollHeight` stays an honest signal for the tests.

### Why a proxy and not a route swap

`web/proxy.ts` rewrites the request; the browser keeps the original URL, so a returning customer opening `/?w=<workspace_id>` lands on the focused shell with the query intact. `new URL("/start", request.url)` would silently drop the query string, so the rewrite clones `request.nextUrl` and mutates only `pathname`.

---

## Sprint 0 — shipped (commit `20052c5`, hardened in `b309eff`)

- `web/proxy.ts` — the gate, with query-string preservation.
- `web/app/(focused)/layout.tsx` — the second gate.
- `web/app/(focused)/start/page.tsx` — the scaffold entry point.
- `web/components/focused/FocusedShell.tsx` + `focused.module.css` — the shell.
- `web/tests/focused-shell.spec.ts` — the contract tests.

Verified: no document scroll at 320×568, 375×667, 375×812, 768×1024, 1280×900 and 1440×900; the action stays inside the viewport and is at least 44px in both dimensions at every size; one `main#main` and one `h1`; no clipped or ellipsised text; axe `wcag2a/wcag2aa/wcag21a/wcag21aa` clean; the legacy journey is not mounted on the focused route.

### Sprint 0 hardening (Carbon's adversarial audit)

| Finding | Fix |
|---|---|
| Direct `GET /start` rendered the focused shell with the flag unset | `proxy.ts` returns 404 for `/start`; the focused layout calls `notFound()` |
| The rewrite dropped `?w=<workspace_id>` | `request.nextUrl.clone()` then mutate `pathname` only |
| CSS was unsafe under keyboard navigation and 200% zoom | Focus-visible outline on every interactive element; the task region scrolls instead of clipping; `prefers-reduced-motion` honoured |
| `plainError` could not be imported by the focused route | Declared un-prefixed and exported separately, so `destination-choice.spec.ts` can still evaluate the declaration in isolation |

---

## Sprint 1 — Milestone 1 end to end (next)

**Gate:** flag on, `/` serves the focused shell, Milestone 1 completes against a preview backend, zero document scroll at 375×667 and 1280×900, axe clean.

Milestone 1 is the ticket step: photo slots, the vision reading, fact confirmation. It must be driven through the **existing** `lib/api.ts` calls and `lib/intake.ts` validation, not a parallel implementation.

### Required behaviour

1. **Photo slots.** Front required, back optional. JPEG/PNG only, 10 MB cap, using the existing `api.uploadPhoto` and `PHOTO_UPLOAD_GUIDANCE`. A rejected upload must show the specific reason and must not advance.
2. **Reading.** `api.requestTicketReading` with a stable request id, so a lost response replays the same id and never starts a second paid reading. A changed photo starts a new id.
3. **Facts.** The closed 13 adopted facts, entered through `validateFactDraft` from `lib/intake.ts`. The literal reading stays distinct from the customer-adopted facts: no `O`/`0` guessing, no date conversion, no invented stage.
4. **Comparison and confirmation.** `api.requestTicketReview` then `api.confirmTicketReading`. Every difference needs an explicit customer resolution before confirmation, and the accuracy acknowledgement is required. Editing a fact or replacing a photo withdraws the previous comparison and confirmation.
5. **Durability.** Drafts save through `useWorkspaceAutosave` and the `ticketFormWithDraft` / `ticketValuesFromDraft` envelope, so the saved form stays within the 30-value limit and the confirmed binding replaces the individual draft entries.

### Invariants that must survive the port

- Mandatory OCR on current ticket photos; intake cannot bypass it.
- `literal` and customer-`adopted` stay distinct. A reading never becomes a fact on its own.
- Confirmations are invalidated by any fact edit or photo change.
- No legal content is re-authored. `plainError`'s message table, `CustomerChoiceNotice`, `CustomerChoiceRules`, `TICKET_FACT_LABELS` and `TICKET_FACT_HINTS` are reused as they are.
- Customer wording is never invented, never trimmed and never normalised.

### Reuse, not duplication

| Need | Existing source |
|---|---|
| Error copy | `plainError` (exported from `web/app/page.tsx`) |
| Fact labels and hints | `lib/ticketFieldCopy.ts` |
| Validation | `validateFactDraft`, `factDraftFromReading`, `literalFromSnapshot`, `resolutionForComparison` in `lib/intake.ts` |
| Photo picker | `components/CurbsidePhotos.tsx` (`PhotoPicker`) |
| Fact groups | `components/TicketFactCards.tsx` |
| Comparison and confirmation UI | `components/TicketFactReview.tsx` |
| Draft persistence | `lib/useWorkspaceAutosave.ts` |

The focused route should compose these rather than fork them. A focused-specific *layout* is in scope; a focused-specific copy of the fact table is not.

### Known constraint

The fact group deck (`components/TicketFactCards.tsx`) is a horizontal scroller. Inside the focused shell it must not become a second horizontal scroll surface on the document. Either it is reused as-is inside the task region, or the groups are presented as a vertical disclosure. This is a design decision to settle in Sprint 1, not a licence to fork the validation.

---

## Sprint 2 — Milestones 2 and 3

Statement entry, owner confirmation, return address details, mail tier selection, and the free-beta or paid terms overlay.

## Sprint 3 — Milestones 4 and 5

Research questions, required document copies, letter editing, adoption, signature, and the bounded packet inspection overlay.

## Sprint 4 — Milestone 6, stop states, cleanup

Tracking, stop states, authorisation recovery, and the dead-code sweep across both front ends.

---

## Verification rules for every sprint

- The focused route is opt-in. The legacy journey and its specs must stay green with `PB_FOCUSED_UI` unset.
- Browser evidence comes from `build-kit/scripts/synthetic_rehearsal.py`, not from a bare `npx playwright test` run: the rehearsal owns the fake backend, the production build and the proxy, and it fails the gate on skips.
- Run `make web-check` sequentially. Never concurrently with another Next.js build or browser rehearsal.
- Use a disk-backed `TMPDIR`; local `/tmp` is a small tmpfs.
- A focused spec must never pass vacuously: it skips when the flag is off rather than asserting against the legacy journey.

## Branches

`focused-ui` carries the focused front end. `main` carries the launch work. The focused route is inert on `main` until the flag is enabled, so the two can move independently.
