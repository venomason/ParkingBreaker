import { chromium, firefox, webkit } from "playwright";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { strict as a } from "node:assert";
const engine = process.env.PB_BROWSER || "chromium";
const browser = await { chromium, firefox, webkit }[engine].launch(
  engine === "webkit" && process.env.PB_WEBKIT
    ? { executablePath: process.env.PB_WEBKIT }
    : {},
);
try {
  const page = await browser.newPage({
    viewport: { width: 1400, height: 880 },
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (e) => {
    if (e.type() === "error") console.log(e.text().slice(0, 100));
  });
  await page.goto(
    pathToFileURL(resolve("../docs/v9/FRONTEND-COMPARISON.html")).href,
  );
  await page.evaluate(() => document.fonts.ready);
  const shot = async (name) =>
    page.screenshot({ path: ".private/" + engine + "-" + name + ".png" });
  await shot("compare");
  const check = async (label) => {
    const data = await page.evaluate(() => {
      const stats = [
        document.body.scrollHeight - innerHeight,
        document.documentElement.scrollWidth - innerWidth,
      ];
      for (const d of document.querySelectorAll("article:not([hidden])")) {
        const part = d.querySelector(".content"),
          cta = d.querySelector(".action");
        stats.push([
          part.scrollHeight - part.clientHeight,
          part.scrollWidth - part.clientWidth,
          Math.floor(innerHeight - cta.getBoundingClientRect().bottom),
        ]);
      }
      return stats;
    });
    console.log(label, data);
    a.ok(data.length >= 3);
    if (label !== "step 6") a.ok(data.slice(2).every((x) => x[0] <= 1));
    a.ok(
      data[0] <= 1 &&
        data[1] <= 1 &&
        data.slice(2).every((x) => x[1] <= 1 && x[2] >= 0),
    );
  };
  await check("tall");
  await page.selectOption("#size", "small");
  await check("short");
  await page.click("#a .action");
  await page.click('#b [data-go="1"]');
  await page.fill("#a textarea", "I paid for parking and kept the receipt.");
  await page.click("#keyboard");
  await check("keyboard");
  await shot("keys");
  await page.click("#keyboard");
  await page.click("#a .back");
  await page.click("#a .action");
  a.match(await page.locator("#a textarea").inputValue(), /kept the receipt/);
  await page.click("#b .action");
  for (let i = 2; i <= 7; i++) {
    await page.click("#a .action");
    await check("step " + i);
    if (i === 3) {
      await page.click("#keyboard");
      await page.focus("#a input[name=zip]");
      await page.waitForFunction(() => {
        const field = document.querySelector("#a input[name=zip]");
        return (
          field.getBoundingClientRect().bottom <=
          document.querySelector("#a .bottom").getBoundingClientRect().top + 1
        );
      });
      await page.click("#keyboard");
    }
    if (i === 5) await page.click('#a input[value="30"]');
    if (i === 6) a.match(await page.locator("#a .fee").innerText(), /30/);
  }
  await page.click('#b [data-go="5"]');
  await page.click('#b input[value="30"]');
  await page.click("#b .action");
  await page.click("#b .action");
  a.match(await page.locator("#b .fee").innerText(), /30/);
  await page.click("#reset");
  await page.click("#combined");
  await page.locator("#c .action").waitFor();
  await check("hybrid");
  for (let i = 0; i < 5; i++) await page.click("#c .action");
  await page.click('#c input[value="30"]');
  await page.click("#c .action");
  await page.locator("#c .checks").waitFor();
  await check("checklist");
  await page.click('#c [data-go="1"]');
  await page.fill("#c textarea", "I paid for parking and kept the receipt.");
  await page.click("#c .action");
  await page.click("#c .action");
  a.match(await page.locator("#c .fee").innerText(), /30/);
  a.match(await page.locator("#c .paper").innerText(), /kept the receipt/);
  await page.click("#c .action");
  await page.click("#c .action");
  await page.click("#combined");
  await page.selectOption("#size", "wide");
  await check("desktop");
  await page.click("[data-open=b]");
  await check("wide-list");
  await page.selectOption("#size", "phone");
  for (const [width, height] of [
    [390, 844],
    [320, 568],
    [768, 700],
    [1024, 700],
  ]) {
    await page.setViewportSize({ width, height });
    await page.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    await check(width);
    if (width === 320) await shot("short");
  }
  for (const [width, height] of [
    [320, 568],
    [360, 640],
    [375, 667],
    [390, 844],
    [412, 915],
    [844, 390],
    [768, 700],
    [1024, 700],
    [1280, 720],
    [1440, 900],
  ]) {
    await page.setViewportSize({ width, height });
    await page.goto(
      pathToFileURL(resolve("../docs/v9/FRONTEND-COMPARISON.html")).href +
        "?size=" +
        width +
        "#together",
    );
    if (width >= 980) await page.selectOption("#size", "wide");
    await page.evaluate(() => document.fonts.ready);
    for (let i = 0; i < 7; i++) {
      await check("combined " + width + "x" + height + " " + i);
      await page.click("#c .action");
    }
    await check("step 6");
  }
  a.deepEqual(errors, []);
} finally {
  await browser.close();
}
