import { expect } from "@playwright/test";
import { filingTest as test } from "./support/filingPage";
import { readFileSync } from "node:fs";
import path from "node:path";

interface StopObservation {
  message: string;
  reason: string;
  url: string | null;
  paymentState?: "CAPTURED" | "REFUNDED";
  no_charge?: boolean;
  hard_stop?: string | null;
  quote?: string | null;
}

const stops: Record<string, StopObservation> = JSON.parse(
  readFileSync(path.resolve(__dirname, "../../docs/verification/ticket-scenarios/browser-fixtures.json"), "utf8"),
);

for (const [scenario, observed] of Object.entries(stops)) {
  test(`saved filing stop renders and survives reload: ${scenario}`, async ({ filingPage: page, baseURL }) => {
    const origin = new URL(baseURL!).origin;
    let editing = false;
    let childWorkspaces = 0;
    const mutations: string[] = [];
    const unexpected: string[] = [];
    await page.route("**/*", async route => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) {
        unexpected.push(url.origin);
        return route.abort();
      }
      if (!url.pathname.startsWith("/api/")) return route.continue();
      const editWrite = editing && (
        (url.pathname === "/api/workspaces" && request.method() === "POST") ||
        (url.pathname === "/api/workspaces/ws_edit/intake-form" && request.method() === "PUT")
      );
      if (request.method() !== "GET" && url.pathname !== "/api/auth/pricing" && !editWrite)
        mutations.push(request.method() + " " + url.pathname);
      const stop = { kind: "stop", case_id: "case_fixture", message: observed.message,
        official_url: observed.url, official_quote: observed.quote ?? null, reason_key: observed.reason,
        hard_stop: observed.paymentState ? observed.hard_stop : observed.reason === "filing_evidence_unverified" ? "S2" : "S3",
        no_charge: observed.no_charge ?? true, work_preserved: true };
      switch (url.pathname) {
        case "/api/workspaces":
          if (!editing || request.method() !== "POST") { unexpected.push(url.pathname); return route.abort(); }
          childWorkspaces++;
          return route.fulfill({ json: { workspace_id: "ws_edit", notes: "", ticket_reading_required: true, intake_form: { values: {}, step: 1 } } });
        case "/api/workspaces/ws_edit":
        case "/api/workspaces/ws_edit/intake-form":
          if (!editing) { unexpected.push(url.pathname); return route.abort(); }
          return route.fulfill({ json: { workspace_id: "ws_edit", notes: "", ticket_reading_required: true, intake_form: { values: {}, step: 1 } } });
        case "/api/workspaces/ws_edit/ticket-reading":
          return route.fulfill({ json: { enabled: true, required: true, synthetic: true, extraction: null, review: null, confirmation: null } });
        case "/api/auth/session":
          if (editing) return route.fulfill({ json: { authenticated: true } });
          return route.fulfill({ status: 401, json: { detail: "no_session" } });
        case "/api/auth/pricing":
          return route.fulfill({ json: { experiment_id: "certified-price-v1", arm: "P2500", amount_cents: 2500, service_phase: "paid" } });
        case "/api/auth/appeal":
          return route.fulfill({ json: { workspace_id: "ws_fixture", case_id: "case_fixture", notes: "", intake: { ticket: { citation_number: "SYN-1", license_plate: "SIM123", license_plate_state: "MA", issue_date: "2026-12-02", issuer_hint: "Fixture", violation_description: "Meter" }, customer_position: { statement: "Synthetic test statement." } }, intake_form: { values: {}, step: 2 } } });
        case "/api/cases/case_fixture/status":
          return route.fulfill({ json: { case_id: "case_fixture", state: "STOPPED_NO_CHARGE", payment_state: observed.paymentState ?? null, stop } });
        case "/api/cases/case_fixture/pre-hold":
          return route.fulfill({ json: stop });
        case "/api/cases/case_fixture/beta-offer":
          return route.fulfill({ status: 409, json: { detail: "beta_entitlement_required" } });
        default:
          unexpected.push(url.pathname);
          return route.abort();
      }
    });
    await page.goto(origin + "/");
    for (const reload of [false, true]) {
      if (reload) await page.reload();
      await expect(page.locator("#liveStopMessage")).toHaveText(observed.message);
      if (observed.url)
        await expect(page.getByRole("link", { name: "Open the issuer's official site" })).toHaveAttribute("href", observed.url);
      if (observed.paymentState) {
        await expect(page.locator("#h-s8")).toHaveText("Your mailing and payment update");
        await expect(page.locator("#s8")).not.toContainText(/nothing was charged|not charged|no charge/i);
      } else {
        await expect(page.locator("#h-s8")).toContainText("Nothing was charged");
      }
      const mayRestart = observed.paymentState !== "CAPTURED";
      await expect(page.getByRole("button", { name: /Update my details/ })).toHaveCount(mayRestart ? 1 : 0);
      await expect(page.getByRole("button", { name: "Start a new appeal" })).toHaveCount(mayRestart ? 1 : 0);
      await expect(page.locator("#cardField")).toHaveCount(0);
    }
    if (observed.paymentState === "CAPTURED") {
      expect(childWorkspaces).toBe(0);
      expect(mutations).toEqual([]);
      expect(unexpected).toEqual([]);
      return;
    }
    editing = true;
    await page.getByRole("button", { name: /Update my details/ }).click();
    await expect(page.locator("#h-s1")).toBeVisible();
    expect(childWorkspaces).toBe(1);
    expect(mutations).toEqual([]);
    expect(unexpected).toEqual([]);
  });
}
