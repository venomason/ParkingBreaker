import { expect, test as base, type Page } from "@playwright/test";

export const filingTest = base.extend<{ filingPage: Page }>({
  filingPage: async ({ page, playwright }, runTest) => {
    const endpoint = process.env.PB_ANDROID_CDP;
    if (!endpoint) return runTest(page);
    if (new URL(endpoint).hostname !== "127.0.0.1") throw new Error("Expected the local USB forward");
    const device = await playwright.chromium.connectOverCDP(endpoint);
    const current = await device.contexts()[0].newPage();
    try {
      expect(await current.evaluate(() => navigator.userAgent)).toContain("Android");
      expect(await current.evaluate(() => navigator.maxTouchPoints)).toBeGreaterThan(0);
      await runTest(current);
    } finally {
      // Close only the new test tab on the attached phone.
      await current.close();
    }
  },
});
