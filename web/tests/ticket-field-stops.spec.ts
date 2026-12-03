import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

interface StopObservation {
  message: string;
  reason: string;
  url: string;
  quote?: string | null;
}

const stops: Record<string, StopObservation> = JSON.parse(
  readFileSync(path.resolve(__dirname, "../../docs/verification/ticket-scenarios/browser-fixtures.json"), "utf8"),
);

for (const [scenario, observed] of Object.entries(stops)) {
  test(`saved filing stop renders and survives reload: ${scenario}`, async ({ page, baseURL }) => {
    const origin = new URL(baseURL!).origin;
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
      if (request.method() !== "GET" && url.pathname !== "/api/auth/pricing") mutations.push(request.method() + " " + url.pathname);
      const stop = { kind: "stop", case_id: "case_fixture", message: observed.message,
        official_url: observed.url, official_quote: observed.quote ?? null, reason_key: observed.reason,
        hard_stop: observed.reason === "filing_evidence_unverified" ? "S2" : "S3",
        no_charge: true, work_preserved: true };
      switch (url.pathname) {
        case "/api/auth/session":
          return route.fulfill({ status: 401, json: { detail: "no_session" } });
        case "/api/auth/pricing":
          return route.fulfill({ json: { experiment_id: "certified-price-v1", arm: "P2499", amount_cents: 2499, service_phase: "paid" } });
        case "/api/auth/appeal":
          return route.fulfill({ json: { workspace_id: "ws_fixture", case_id: "case_fixture", notes: "", intake: { ticket: { citation_number: "SYN-1", license_plate: "SIM123", license_plate_state: "MA", issue_date: "2026-12-02", issuer_hint: "Fixture", violation_description: "Meter" }, customer_position: { statement: "Synthetic test statement." } }, intake_form: { values: {}, step: 2 } } });
        case "/api/cases/case_fixture/status":
          return route.fulfill({ json: { case_id: "case_fixture", state: "STOPPED_NO_CHARGE", payment_state: null, stop } });
        case "/api/cases/case_fixture/pre-hold":
          return route.fulfill({ json: stop });
        case "/api/cases/case_fixture/beta-offer":
          return route.fulfill({ status: 409, json: { detail: "beta_entitlement_required" } });
        default:
          unexpected.push(url.pathname);
          return route.abort();
      }
    });
    await page.goto("/");
    for (const reload of [false, true]) {
      if (reload) await page.reload();
      await expect(page.locator("#liveStopMessage")).toHaveText(observed.message);
      await expect(page.getByRole("link", { name: "Open the issuer's official site" })).toHaveAttribute("href", observed.url);
      await expect(page.getByRole("button", { name: /Update my details/ })).toBeVisible();
      await expect(page.locator("#cardField")).toHaveCount(0);
    }
    expect(mutations).toEqual([]);
    expect(unexpected).toEqual([]);
  });
}
