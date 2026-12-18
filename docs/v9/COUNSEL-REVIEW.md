# Parking Breaker LA | California pilot scope and operational boundaries

**Private operational specification • December 18, 2026 • Terms 2026-12-16.1**

This document defines the strict mechanical, formatting, and mailing scope for the supervised Santa Monica pilot. Parking Breaker LA operates solely as a customer-directed print, formatting, and mail-dispatch service; it stays outside legal services by never offering legal advice, selecting arguments, interpreting case merits, or acting on an applicant's behalf before an agency.

## Transaction boundary

An adult user uploads a parking citation and expressly consents to automated optical transcription (`deepseek-flash`). The driver confirms the printed issuing authority, citation number, date, and amount, writes any statement in their own words, attaches supporting pages, and verifies an email address. The software validates objective profile eligibility, formats the pages, displays the official source and quoted mailing destination, and requires explicit customer approval of the exact rendered packet, destination office, total price, and terms. Agency responses go directly to the driver. The platform never chooses arguments, contacts agencies on the merits, or appears at hearings, and clearly shows the driver's free direct submission option alongside the service fee.

The proposed fee is $23 for First-Class or $30 for Certified where qualified, contingent on verified fulfillment costs and acceptance timing. Checkout places a temporary card authorization hold and captures only after qualifying mailing evidence (a queued job or rendered proof alone is insufficient). Operations target four business hours to submit an accepted job to the printer and commit to submission by the close of the next business day. Terms govern provider delays, returns, and defined refund remedies, with no promise of delivery by a deadline, dismissal, or agency action.

## Operational and statutory guardrails

1. **Mechanical service boundary.** Paid scope is strictly limited to automated transcription with user confirmation, objective rule matching against published agency instructions, deterministic PDF packet assembly, envelope addressing, and postal dispatch via Lob. Staff and software never draft legal arguments, recommend defenses, or represent customers.
2. **Santa Monica eligibility scope.** Pilot submissions cover only written initial review requests matching the published [Santa Monica written instructions](https://prdwmq.etimspayments.com/santamonica/dev/review.htm) and [form](https://prdwmq.etimspayments.com/santamonica/docs/initial_review.pdf), using verified identifiers and excluding unsupported issuers, rental/fleet disputes, and dual-authority citations.
3. **Deadline cutoff.** In addition to published rules under [California Vehicle Code §40215](https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=VEH&sectionNum=40215.), live intake enforces an internal 12 complete California business-day cutoff (excluding the intake date) and refuses conflicting dates or standalone 14-calendar-day windows conservatively.
4. **Failure and destination recovery.** Official review sources are rechecked against pinned digests before submission; any destination change invalidates prior approval and requires fresh customer confirmation. Late handoffs, lost or returned mail, unsupported tracking, and expired authorization holds trigger defined hold-release or refund remedies.
5. **Data, consent, and processors.** Automated reading uses DeepSeek (`deepseek-flash`) under an 8,000-token input cap only after express customer consent. Operating entity details, support owner, payout destination, age screening, and processor retention/deletion settings for hosting, Stripe, Lob, Resend, and DeepSeek are verified before enabling live intake.
6. **Record retention and sweep.** `manage.py sweep` purges inactive unpaid drafts after 24 hours and closed case content after 30 days while skipping pending work, unresolved alerts, and open correspondence, and retaining immutable audit rows (`AiCall`, `ArticulationRecord`, `Approval`) and financial/provider ledgers separately.
7. **Customer disclosures.** Screens, rendered packets, and terms state the free direct-mail alternative, distinguish provider job acceptance from carrier mailing evidence, avoid any implication of government affiliation or legal representation, and define operator escalation for urgent deadlines and complaints.

## Review archive contents

The private review archive contains the application-rendered terms, three fictional screen examples, two synthetic Santa Monica packet examples, and a checksum manifest. Screens and documents generated in separate test runs use fictional identifiers and dates solely to demonstrate formatting and approval disclosures; they stay out of every real mailing.
