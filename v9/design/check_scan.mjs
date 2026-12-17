import { chromium, webkit, firefox } from "playwright";
import { strict as assert } from "node:assert";
const engine = process.env.PB_BROWSER || "chromium";
const b = await { chromium, webkit, firefox }[engine].launch(
  engine === "webkit"
    ? { executablePath: process.cwd() + "/.private/webkit" }
    : {},
);
const errors = [];
try {
  const p = await b.newPage({ viewport: { width: 390, height: 844 } });
  p.setDefaultTimeout(3700);
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("request", (r) => {
    if (
      !r.url().startsWith("http://127.0.0.1:8808/scan/") &&
      !r.url().startsWith("data:")
    )
      errors.push("unexpected request");
  });
  await p.goto("http://127.0.0.1:8808/scan/");
  await p.evaluate(() => document.fonts.ready);
  const click = (a) => p.click("[data-act=" + a + "]");
  const check = async (s) => {
    let result = [];
    for (let [width, height] of [
      [390, 844],
      [320, 568],
      [360, 640],
      [768, 720],
      [1366, 768],
      [1024, 650],
      [1440, 900],
      [844, 390],
    ]) {
      await p.setViewportSize({ width, height });
      const stats = await p.evaluate(() => {
        const m = document.querySelector("main");
        return [
          m.scrollHeight - m.clientHeight,
          document.documentElement.scrollWidth - innerWidth,
          Math.floor(
            innerHeight -
              document
                .querySelector("#actions .primary")
                .getBoundingClientRect().bottom,
          ),
        ];
      });
      if (stats[0] > 1 || stats[1] > 1 || stats[2] < 0)
        result.push({ width, stats });
      if ([390, 320, 1366].includes(width) && engine === "chromium")
        await p.screenshot({ path: ".private/scan-" + s + width + ".png" });
    }
    console.log(engine, s, JSON.stringify(result));
    assert.deepEqual(result, []);
    await p.setViewportSize({ width: 390, height: 844 });
  };
  await check("add");
  await click("photo");
  await check("preview");
  await click("read");
  assert.ok(await p.isVisible("#consentError"));
  await click("backside");
  await click("notice");
  await click("full");
  await click("close");
  await p.check("#consent");
  await click("read");
  await p.waitForSelector("[data-page=check]");
  await check("match");
  await click("confirm");
  await p.waitForSelector("[data-page=done]");
  for (const name of [
    "typo",
    "glare",
    "vendor",
    "outside",
    "dual",
    "sheriff",
    "outage",
  ]) {
    await p.selectOption("#scenario", name);
    await click("file");
    await p.check("#consent");
    await click("read");
    if (name === "typo") {
      await p.waitForSelector("[data-page=check]");
      await p.click("[data-field=number]");
      await p.click("dialog .primary");
      assert.ok(await p.isVisible("dialog .warning"));
      await p.fill("dialog input", "00123456");
      await p.click("dialog .primary");
      await click("confirm");
      await p.waitForSelector("[data-page=done]");
    } else {
      await p.waitForSelector("[data-page=stop]");
      if (name === "outage" || name === "glare") await check(name);
      if (name === "glare") {
        await click("clear");
        await p.waitForSelector("[data-page=preview]");
      }
      if (name === "outage") {
        await p.check("#consent");
        await click("read");
        await p.waitForSelector("[data-page=check]");
      }
    }
  }
  assert.deepEqual(errors, []);
  console.log(engine, "PASS, 8 cases, no outside requests");
} finally {
  await b.close();
}
