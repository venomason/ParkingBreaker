import { expect, test } from "@playwright/test";

// The focused shell is only reachable when the proxy rewrites `/` to `/start`,
// which needs PB_FOCUSED_UI=1 at request time.
//
// Two groups of tests:
//   - the flag-off group always runs, and proves the focused shell is NOT
//     reachable and the legacy journey still is;
//   - the flag-on group needs PB_FOCUSED_UI=1 and a running server, and proves
//     the zero-scroll contract.
// Neither group may pass vacuously, so the flag-on group skips rather than
// silently asserting against the legacy journey.
const FOCUSED = process.env.PB_FOCUSED_UI === "1";

test.describe("focused shell is not reachable when the flag is off", () => {
  test("/start is refused", async ({ page }) => {
    test.skip(FOCUSED, "with the flag on, /start is the live focused route");
    const response = await page.goto("/start");
    expect(response?.status()).toBe(404);
    // The focused shell must not render even if the status were ever wrong.
    await expect(page.getByRole("heading", { level: 1 })).toHaveCount(0);
  });

  test("/ serves the legacy journey with no focused CSS", async ({ page }) => {
    test.skip(FOCUSED, "with the flag on, / serves the focused shell");
    await page.goto("/");
    await expect(page.locator("body")).not.toContainText("Add a photo of your ticket");
    // The focused shell's scoped class must never appear on the legacy route.
    const focusedClasses = await page.evaluate(() =>
      Array.from(document.querySelectorAll("[class]"))
        .flatMap((el) => Array.from(el.classList))
        .filter((name) => name.startsWith("focused_")),
    );
    expect(focusedClasses).toEqual([]);
  });
});

test.describe("focused shell", () => {
  test.skip(!FOCUSED, "needs PB_FOCUSED_UI=1 and a running server on the base URL");

  for (const [width, height] of [[320, 568], [375, 667], [375, 812], [768, 1024], [1280, 900], [1440, 900]] as const) {
    test(`document never scrolls and the action stays in view at ${width}x${height}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto("/");

      const metrics = await page.evaluate(() => {
        const de = document.documentElement;
        const cta = document.querySelector("button");
        const box = cta ? cta.getBoundingClientRect() : null;
        return {
          docH: de.scrollHeight,
          docW: de.scrollWidth,
          innerH: window.innerHeight,
          innerW: window.innerWidth,
          scrollY: window.scrollY,
          cta: box && { w: box.width, h: box.height, top: box.top, bottom: box.bottom, right: box.right },
        };
      });

      // Zero document scroll, both axes.
      expect(metrics.docH).toBeLessThanOrEqual(metrics.innerH + 1);
      expect(metrics.docW).toBeLessThanOrEqual(metrics.innerW + 1);
      expect(metrics.scrollY).toBe(0);

      // The pinned action is fully inside the viewport.
      expect(metrics.cta).not.toBeNull();
      expect(metrics.cta!.top).toBeGreaterThanOrEqual(0);
      expect(metrics.cta!.bottom).toBeLessThanOrEqual(metrics.innerH + 0.5);
      expect(metrics.cta!.right).toBeLessThanOrEqual(metrics.innerW + 0.5);

      // 44px minimum tap target, both dimensions.
      expect(metrics.cta!.h).toBeGreaterThanOrEqual(43.9);
      expect(metrics.cta!.w).toBeGreaterThanOrEqual(43.9);

      // One landmark, one heading.
      await expect(page.locator("main#main")).toHaveCount(1);
      await expect(page.locator("h1")).toHaveCount(1);
    });
  }

  test("no text is truncated and nothing is clipped", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.goto("/");

    const clipped = await page.evaluate(() => {
      const bad: string[] = [];
      for (const el of Array.from(document.querySelectorAll("*"))) {
        const cs = getComputedStyle(el);
        if (cs.textOverflow === "ellipsis") bad.push(`ellipsis: ${el.tagName}.${el.className}`);
        if (cs.overflow === "hidden" && cs.whiteSpace === "nowrap" && el.scrollWidth > el.clientWidth + 1) {
          bad.push(`nowrap-clip: ${el.tagName}.${el.className}`);
        }
      }
      return bad;
    });
    expect(clipped).toEqual([]);
  });

  test("the legacy journey is not mounted on the focused route", async ({ page }) => {
    await page.goto("/");
    for (const selector of ["#actSnap", "#jumper", ".app-shell", ".intake-introduction", "#s1"]) {
      await expect(page.locator(selector)).toHaveCount(0);
    }
  });
});
