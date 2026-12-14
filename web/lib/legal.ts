// Legal page copy. OWNER REVIEW REQUIRED before these pages are deployed.
// Each constant is intentionally in one file so the owner/lawyer can edit copy
// without touching layout code. Entity name, contact and effective date are the
// three values still awaiting the owner's decision (LEGAL-PAGES-DRAFT.md, L2-L5).
//
// The hold/refund rules also appear in the in-app terms sheet. The customer-choice rule itself is rendered
// from components/CustomerChoiceRules.tsx so its policy version stays single-source.

export const LEGAL_ENTITY = "ParkingBreaker";
export const LEGAL_CONTACT_EMAIL = "support@parkingbreaker.com";
export const LEGAL_EFFECTIVE_DATE = "2026-11-25";
export const PRIVACY_REVISION_DATE = "2026-11-27";

export const PAID_CAPTURE_TERMS = "We usually charge the agreed fee after the first USPS scan showing your letter is in the mail. If the card hold is close to expiring and we have no such scan, we charge the same fee only if a fresh check with our mailing provider shows that the PDF for your exact approved letter was prepared, its scheduled processing time has passed, and the letter shows no failure, deletion or cancellation. The provider’s scheduled time does not confirm printing or handoff to USPS.";
/** Standard ($15) Ordinary First-Class: deliberate no-guarantee tier. Not Certified. */
export const STANDARD_MAIL_TERMS =
  "If you choose Standard Mail (Ordinary First-Class) at the lower price, that choice is not Certified Mail. Standard has no customer tracking number, no proof of delivery, no delivery guarantee, and no automated resend. We prepare and submit your approved appeal promptly; whether it arrives is not confirmed by ParkingBreaker tracking. You may learn that only from later agency mail, such as a second notice. Charging your card for the agreed fee follows the same hold and capture rules as other paid appeals and does not create a Standard delivery guarantee.";
export const NONMAILING_REFUND = "If we later confirm that the charged letter was never mailed, we automatically refund the full original charge.";

export const HOLD_REFUND_RULES: readonly string[] = [
  PAID_CAPTURE_TERMS,
  STANDARD_MAIL_TERMS,
  NONMAILING_REFUND,
  "If we confirm mailing stopped before a charge, we release any remaining hold.",
  "A duplicate charge is refunded.",
  "If a destination we verified proves wrong, you receive a full refund. For other mailing errors of ours: a free re-mail where feasible, otherwise a full refund. Agency-side returns do not receive a refund. When the cause is unknown, a re-mail or refund minus mailing cost may apply.",
  "After mailing, a change of mind or the agency's decision is not a refund reason.",
];

export type LegalSection = { title: string; paragraphs: readonly string[] };

export const TERMS_SECTIONS: readonly LegalSection[] = [
  {
    title: "What we do",
    paragraphs: [
      "ParkingBreaker prepares an appeal packet from the ticket information and photos you provide, and mails it to the official office and address we can verify for your ticket.",
      "We are not a law firm, do not represent you, and do not provide legal advice. We do not evaluate the merits of your case and we do not promise any outcome. You are responsible for the facts, reasons and declarations in your submission.",
    ],
  },
  {
    title: "What you pay for",
    paragraphs: [
      "For paid appeals, a one-time fee covers preparation and mailing for one packet at the class you select. The price is shown before you authorize payment. There is no subscription and no recurring charge.",
      "Certified Mail is the tracked path with available USPS updates and automated resend where that path provides them.",
      STANDARD_MAIL_TERMS,
      "A selected free beta includes one mailing attempt for $0 and requires no card hold or payment. Your offer states the mailing class before you accept.",
    ],
  },
  {
    title: "Card holds and charges",
    paragraphs: [
      "For paid appeals, we place a card hold when you authorize payment. If we confirm mailing stopped before a charge, we release any remaining hold.",
      PAID_CAPTURE_TERMS,
      "Those capture rules say when we charge the agreed fee. They do not turn Standard Mail into Certified Mail or create a delivery guarantee for Ordinary First-Class.",
      NONMAILING_REFUND,
      "A duplicate charge is refunded.",
    ],
  },
  {
    title: "Mailing and refunds",
    paragraphs: [
      "We mail to the destination we verified for your ticket, or to a destination you explicitly supply when we offer a customer-directed option. If a destination we verified proves wrong, you receive a full refund. For other mailing errors of ours on the Certified path: a free re-mail where feasible, otherwise a full refund. Standard Mail has no automated resend; choosing Standard means you accept that limit. Agency-side returns do not receive a refund. When the cause is unknown, a re-mail or refund minus mailing cost may apply where that remedy fits the mailing class you chose.",
      "After mailing, a change of mind or the agency's decision is not a refund reason.",
    ],
  },
  {
    title: "Standard Mail limitations",
    paragraphs: [STANDARD_MAIL_TERMS],
  },
  {
    title: "Customer-chosen details",
    paragraphs: [
      "Where we offer a customer-directed option, you may supply or choose an entry point or detail yourself and confirm it explicitly. Your choice does not become verified because you confirm it.",
      "The correct-office guarantee does not cover a failure caused by your choice. It does cover a destination we verified that proves wrong and other failures of our service. Nothing here limits rights or refunds required by applicable law.",
    ],
  },
  {
    title: "Acceptable use",
    paragraphs: [
      "Provide accurate information and only material you may share. Do not use the service for unlawful purposes.",
    ],
  },
];

export const PRIVACY_SECTIONS: readonly LegalSection[] = [
  {
    title: "What we collect",
    paragraphs: [
      "Ticket photos you upload; the citation number, plate, dates, location, issuer and similar facts read from them or entered by you; the contact details you give us to prepare and mail the appeal; correspondence about your appeal; and payment status from our payment processor.",
      "We do not receive or store your full card number. Card data goes directly to our payment processor.",
    ],
  },
  {
    title: "How we use it",
    paragraphs: [
      "To prepare and mail your appeal, to show you the exact packet you approve, to take payment, to support you, and to meet legal and accounting obligations. When you choose to share beta feedback, we record your answers about routing, agency response and the outcome.",
      "If you choose Standard Mail (Ordinary First-Class), we still use your information to prepare and submit the packet, but that class has no customer tracking and no automated resend. We do not use privacy practices to imply delivery confirmation for Standard Mail.",
      "We do not sell your data and we do not use it for advertising.",
    ],
  },
  {
    title: "Who processes it",
    paragraphs: [
      "AI providers read ticket photos, check the extracted details and help turn the facts and notes you provide into a draft for you to review. We use search and AI providers to research the issuing agency’s public filing instructions. Lob prints and mails approved packets. Resend delivers email.",
      "When you open the card form, Stripe processes card details directly and can collect device and activity information to prevent payment fraud.",
    ],
  },
  {
    title: "Retention",
    paragraphs: [
      "Business and financial records: up to 7 years. Ticket photos and extracted facts: 2 years. Diagnostic logs: 90 days.",
      "Emailed sign-in links expire 15 minutes after you request them.",
      "If we charge near the end of a card hold without a USPS scan, we keep the mailing provider’s response in restricted records to document the charge. We remove the raw response from active records after 90 days unless a preservation hold applies. We retain the decision record for payment review.",
      "Exact periods are fixed in our retention policy and may be adjusted where a legal obligation or preservation hold applies.",
    ],
  },
  {
    title: "Your choices",
    paragraphs: [
      "You may ask for access, correction or deletion, subject to records we must keep. Deleting a case may stop an appeal in progress.",
    ],
  },
  {
    title: "Cookies and browser storage",
    paragraphs: [
      "When you open a private appeal, two cookies keep you signed in and protect your account against forged requests. They expire within 30 days. Closing private access clears both cookies from this browser.",
      "When the intake checks its pricing, it sets a separate cookie called __Host-pb-price. We use it to compare prices and keep the assigned price consistent when this browser returns. Each time we set it, it can last up to 400 days.",
      "The ticket-review screen stores an identifier in your browser tab and sends us counts of review actions and time spent on that screen. These measurements exclude what you typed. The browser can also remember display preferences and whether you paused a letter. You can clear site data in your browser settings.",
    ],
  },
  {
    title: "Children",
    paragraphs: ["We do not knowingly collect data from children under 18."],
  },
  {
    title: "Contact",
    paragraphs: [
      "Questions about this policy or your data: see the contact address below.",
    ],
  },
];
