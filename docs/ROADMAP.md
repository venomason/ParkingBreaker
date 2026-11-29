# ParkingBreaker launch roadmap

November 29, 2026 · **Public preview only. Paid intake is closed.** [Release decision](BETA-READINESS.md)

At launch, a driver anywhere in the U.S. should be able to bring a first-stage municipal parking ticket. The driver confirms their facts and wording. ParkingBreaker offers Certified Mail only when official instructions establish where, how and by when that appeal can be filed. If the route cannot be verified, the driver gets an explanation before a card hold.

## Now — prove the filing decision on the Google-hosted preview

**Where the customer path stops.** Signed `c0ea140` read and compared both ticket photos for two private Saugus cases and reached the official FAQ and appeal form. Both browsers timed out at intake while the backend completed filing research. Neither saved result contained usable filing facts. Both orders stopped before a hold. [Hosted timings, decisions and money counts](verification/saugus-filing-output-2026-11-28.json)

**Next release gate.** Signed `5c62614` verified 9 of 14 Saugus facts in its unedited Gemini call. The non-owner stopped for missing permission. The owner could not finish research because the response mixed FAQ sections and included the unsupported item `TICKET#`. The local successor binds the saved route, destination and deadline quotes to one official section. The unedited reply now verifies 13 of 14 facts and still blocks the unsupported item. The prompt supplies the exact supported enclosure wording. An offline control using that list verifies 14 of 14, completes owner research and preserves the non-owner stop. Qualify the candidate and verify unaided enclosure selection with a separately approved provider call. The current $10.10 ceiling has zero conservative headroom with all four prior reservations held. [Filing qualification receipt](verification/saugus-filing-output-2026-11-28.json)

**First milestone.** Require the registered-owner order to reach the verified receiving office, enclosures and deadline, and the non-owner control to stop specifically for missing permission before any hold. Preserve the eligible browser session for the same-order sandbox checkout. Keep the timestamped raw evidence and SHA-256 manifest outside Git. [Rehearsal checks](operations/controlled-beta.md#deployed-two-photo-filing-rehearsal)

**Second issuer.** San Francisco tests whether the app reads the declaration on the linked form, assigns the 21-day clock to the right event, and keeps a later hearing deposit out of an initial protest. Score each finding separately. [San Francisco answer key](operations/controlled-beta.md#san-francisco-filing-requirements)

## Before the first paid customer

1. **Prove checkout and recovery on the standing deployment.** Carry an eligible sandbox order through approval of the exact PDF and envelope. Interrupt the worker after the mail provider accepts the letter. Restore the same order, reconcile the signed callbacks, and verify one test letter and one capture against the original provider records. Record whether capture relied on a carrier scan or the disclosed hold-expiry rule. The latter leaves printing and USPS possession unverified. Time recovery and demonstrate rollback with the founder’s workstation offline.
2. **Check what reaches people.** Verify a physical iPhone and Android can complete photo intake, an access email arrives and expires correctly, and a responder acknowledges an outage. Inspect an authorized physical Certified proof for readable photos and the correct destination. Exercise the refund or remail procedure. Before opening nationwide, verify an unfamiliar eligible issuer and a payment-only or later-stage refusal with zero holds.
3. **Open a funded cohort.** Engineering verifies billed postage and customer disclosures, and prepares the live callbacks. Amir verifies the settlement account, mail credit, separate refund reserve and support coverage. Amir approves the initial price, ticket retention period and Global Privacy Control behavior, then signs the one-order Saugus cap, dates and stop rules. Verify the live callbacks and configuration before admitting customers. The $450 project budget is a planning ceiling. [Release gates](BETA-READINESS.md#2-phase-1-release-gate-matrix) · [Operating packet](operations/controlled-beta.md)

## After opening — decide whether to grow

Start with one approved outreach channel. Track starts, eligible tickets, offers and sales. Reconcile revenue to billed postage, fees, refunds and bank payouts, including support, acquisition and the cost of tickets that stop. Review the first 20 original live captures, including refunded sales. Raise the cap only when reliable fulfillment, settled contribution and available cash support another cohort. The business target is **$100 per month above operating break-even**. [Cohort review](operations/controlled-beta.md#paid-cohort-payment-and-mailing-review)
