import { expect, test as baseTest } from "@playwright/test";

// Run the ordinary browser test on a connected phone through a local synthetic HTTPS relay.
export const test = baseTest.extend({
  page: async ({ page, playwright }, runTest) => {
    if (process.env.PB_ANDROID_PRINTED !== "1") return runTest(page);
    const origin = new URL(process.env.SECURE_BASE!);
    const transport = new URL(process.env.SECURE_TRANSPORT_BASE!);
    const cdp = new URL(process.env.PB_ANDROID_CDP!);
    if (process.env.SYNTHETIC_REHEARSAL !== "1" || process.env.PB_PROVIDER_MODE !== "fake"
        || !/^printed-[0-9a-f]+\.example\.test$/.test(origin.hostname) || origin.protocol !== "https:"
        || transport.hostname !== "127.0.0.1" || transport.protocol !== "https:"
        || cdp.hostname !== "127.0.0.1" || cdp.protocol !== "http:") {
      throw new Error("Expected the USB forward and a local synthetic rehearsal.");
    }
    const device = await playwright.chromium.connectOverCDP(cdp.href);
    const context = device.contexts()[0];
    if ((await context.cookies(origin.origin)).length) throw new Error("Synthetic origin already in use");
    const phone = await context.newPage();
    const relay = await playwright.request.newContext({ignoreHTTPSErrors: true});
    try {
      expect(await phone.evaluate(() => navigator.userAgent)).toContain("Android");
      expect(await phone.evaluate(() => navigator.maxTouchPoints)).toBeGreaterThan(0);
      await phone.route("**/*", async route => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.origin !== origin.origin) return route.abort();
        const headers = await request.allHeaders();
        if (headers.origin === origin.origin) headers.origin = "https://portal.example.test";
        headers.host = "portal.example.test";
        const response = await relay.fetch(new URL(url.pathname + url.search, transport).href, {
          method: request.method(), data: request.postDataBuffer() ?? undefined, headers,
          maxRedirects: 0, maxRetries: 0,
        });
        await route.fulfill({response});
      });
      await runTest(phone);
    } finally {
      await phone.close();
      await relay.dispose();
      await context.clearCookies({domain: origin.hostname});
    }
  },
});
