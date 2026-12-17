import { chromium, webkit, firefox } from "playwright";
import { strict as a } from "node:assert";
const base = process.env.PB_TARGET || "http://127.0.0.1:8919";
a.ok(["http://127.0.0.1:8919", "https://parkingbreaker.com"].includes(base));
const name = process.env.PB_BROWSER || "chromium";
const browser = await { chromium, webkit, firefox }[name].launch(
  name === "webkit"
    ? { executablePath: process.cwd() + "/.private/webkit" }
    : {},
);
const label = base.startsWith("https") ? "public" : "local";
const failures = [];
try {
  for (const width of [390, 1440, 320]) {
    const page = await browser.newPage({
      viewport: {
        width,
        height: width === 320 ? 568 : width === 390 ? 844 : 920,
      },
    });
    page.on("pageerror", (err) => failures.push(String(err)));
    page.on("request", (r) => {
      if (
        !r.url().startsWith("data:") &&
        (!r.url().startsWith(base + "/") || r.method() !== "GET")
      )
        failures.push("unexpected request");
    });
    page.on("response", (r) => {
      if (r.status() >= 400)
        failures.push(r.status() + " " + new URL(r.url()).pathname);
    });
    page.on("console", (m) => {
      if (m.type() === "error") failures.push(m.text().slice(0, 140));
    });
    page.setDefaultTimeout(7000);
    const shot = async (stage) => {
      await page.evaluate(() => document.fonts.ready);
      const scroll = await page.evaluate(() => [
        document.documentElement.scrollWidth - innerWidth,
        document.body.scrollHeight - innerHeight,
      ]);
      if (scroll[0] > 1) failures.push([stage, width, scroll]);
      if (name === "chromium")
        await page.screenshot({
          path: ".private/v9-release/" + label + stage + width + ".png",
        });
    };
    const first = await page.goto(base + "/");
    a.equal(first.status(), 200);
    a.equal(first.headers()["x-parkingbreaker-mode"], "v9-preview");
    a.equal(await page.locator("input[type=file]").count(), 0);
    await shot("home");
    await page.click("[data-example]");
    await page.click("[data-close]");
    await page.locator(".heroaction .primary").click();
    await page.click("[data-act=photo]");
    await page.check("#consent");
    await page.click("[data-act=read]");
    await page.waitForSelector("[data-page=check]");
    await shot("check");
    await page.click("[data-act=confirm]");
    await page.waitForSelector("textarea");
    await shot("request");
    const next = () => page.click("#c .action");
    await page.fill(
      "textarea",
      "I paid before the ticket was issued. Here is my parking receipt.",
    );
    await next();
    await next();
    a.equal(await page.locator("input:not([readonly])").count(), 0);
    await next();
    await next();
    await page.click('input[value="30"]');
    await next();
    await page.waitForSelector(".checks");
    await shot("summary");
    await page.click('[data-go="1"]');
    a.match(await page.locator("textarea").inputValue(), /parking receipt/);
    await next();
    await next();
    a.match(await page.locator(".fee").innerText(), /30/);
    await next();
    await page.getByText("Sample complete").waitFor();
    await page.goto(base + "/help/");
    await page.locator("summary").first().click();
    a.equal(await page.locator("details[open]").count(), 1);
    await page.goto(base + "/terms/");
    await page.getByRole("heading", { name: "Terms & privacy" }).waitFor();
    await page.close();
    console.log(name, label, width, "ok");
  }
  a.deepEqual(failures, []);
} finally {
  console.log("Browser errors", failures.slice(0, 3));
  await browser.close();
}
