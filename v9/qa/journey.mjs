// Run on a private local demonstration only, with a local worker.
import { chromium, firefox, webkit } from "playwright";
import { execFileSync } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { strict as assert } from "node:assert";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const candidateId = () =>
  execFileSync(".venv/bin/python", ["qa/release.py"], {
    encoding: "utf8",
  }).trim();
const candidate = candidateId();
const started = new Date().toISOString();
const engine = process.env.PB_BROWSER || "chromium";
const launch =
  engine === "webkit" && process.env.PB_WEBKIT
    ? { executablePath: process.env.PB_WEBKIT }
    : {};
const browser = await { chromium, webkit, firefox }[engine].launch(launch);
const out = "output/playwright/" + engine;
await mkdir(out, { recursive: true });
const port = process.env.PB_DEMO_PORT || "8799";
assert.match(port, /^[1-9][0-9]{3,4}$/);
const base = "http://127.0.0.1:" + port;
const errors = [];
const reports = [];
const results = [];
async function check(page, key, fullPage = true) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all(Array.from(document.images, (img) => img.decode()));
  });
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
    key + " overflow",
  );
  await page.screenshot({ path: out + "/" + key + ".png", fullPage });
  const violations = await page.evaluate(async () =>
    (
      await window.axe.run(document, {
        runOnly: {
          type: "tag",
          values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"],
        },
      })
    ).violations.map((x) => [x.id, x.nodes.map((n) => n.target)]),
  );
  if (violations.length) reports.push({ key, violations });
}
async function go(width, issuer, notice, tier) {
  const context = await browser.newContext({
    viewport: { width, height: width < 600 ? 844 : 960 },
    hasTouch: width < 600,
    reducedMotion: "reduce",
    acceptDownloads: true,
  });
  await context.addInitScript({ path: require.resolve("axe-core/axe.min.js") });
  const page = await context.newPage();
  page.setDefaultTimeout(8500);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400)
      errors.push([r.status(), r.url().replace(/orders\/.+$/, "order")]);
  });
  const button = (label) => page.getByRole("button", { name: label }).click();
  const mark = (key) => check(page, key + "-" + width);
  const watch = width === 390 || width === 1440;
  try {
    await page.goto(base);
    await check(page, "landing-" + width, false);
    if (width === 390) {
      await page.setViewportSize({ width: 844, height: 390 });
      await check(page, "landscape", false);
      await page.setViewportSize({ width, height: 844 });
    }
    if (width === 390) {
      await button("See a sample letter");
      await page.locator("#sample-letter[open]").waitFor();
      await button("Close sample");
      await page.locator("[data-example]").waitFor();
    }
    if (width === 320) {
      await page.setViewportSize({ width, height: 568 });
      await page
        .locator('#coverage a[href$="issuer=pasadena"]')
        .evaluate((a) => (a.closest("details").open = true));
      await page.locator('#coverage a[href$="issuer=pasadena"]').click();
      await page.locator("[name=sample]").waitFor();
      assert.equal(await page.inputValue("[name=sample]"), issuer);
      await page.evaluate(() => document.fonts.ready);
      assert.ok(
        await page
          .locator(".entrycopy .primary")
          .evaluate((b) => b.getBoundingClientRect().bottom <= innerHeight),
        "Sample button outside the initial viewport",
      );
      await page.setViewportSize({ width, height: 844 });
    } else {
      await page.getByRole("link", { name: "Check my ticket" }).first().click();
    }
    await page.locator("[name=sample]").selectOption(issuer);
    await page.locator("[name=window]").selectOption(notice);
    if (watch) await mark("start");
    await button("Open sample ticket");
    if (issuer === "torrance") {
      await page.getByText("$0.00 charged").waitFor();
      await mark("refusal");
      return;
    }
    await page.locator("[name=confirm]").waitFor();
    if (watch) await mark("facts");
    await page.locator("[name=confirm]").check();
    await button("Continue");
    await page.locator("[name=statement]").waitFor();
    if (watch) await mark("details");
    if (issuer === "beverly_hills" || issuer === "pasadena") {
      // Mock file visibly marked TEST, never a signature on a real request.
      const image = await page.evaluate(async () => {
        const canvas = document.createElement("canvas");
        canvas.width = 420;
        canvas.height = 120;
        const g = canvas.getContext("2d");
        g.font = "30px sans-serif";
        g.fillText("TEST ONLY", 15, 60);
        return canvas.toDataURL().split(",")[1];
      });
      const sample = {
        name: "sample.png",
        mimeType: "image/png",
        buffer: Buffer.from(image, "base64"),
      };
      if (issuer === "beverly_hills") {
        await page.setInputFiles("[name=signature]", sample);
      } else {
        await page.setInputFiles("[name=evidence]", [
          sample,
          { ...sample, name: "second.png" },
        ]);
        await button("Up · second.png");
        assert.equal(
          await page.locator("[data-evidence] li span").first().innerText(),
          "second.png",
        );
        await button("Remove · sample.png");
        await mark("attachments");
      }
    }
    const advance = async (inspect) => {
      for (const step of ["address", "contact", "mailing"]) {
        await page.locator("[data-next-section]").click();
        if (inspect) await mark(step);
      }
      await page.locator("[name=attested]").waitFor();
    };
    if (issuer === "pasadena") {
      await page.locator("[data-next-section]").click();
      await page.locator("[data-previous-section]").click();
      assert.equal(await page.locator("[data-evidence] li").count(), 1);
    }
    await advance(watch);
    await page.locator("[name=tier][value=" + tier + "]").check();
    assert.equal(
      await page.locator("[data-fee]").textContent(),
      tier === "P2300" ? "$23" : "$30",
    );
    if (issuer === "pasadena")
      assert.equal(await page.locator("[data-file-count]").textContent(), "1");
    await page.locator("[name=attested]").check();
    await button("Continue to verification");
    const code = await page.locator("[data-code]").innerText();
    await page.locator("input[name=code]").fill(code);
    await button("Preview request");
    await button("Continue to review packet");
    await page.locator("[name=agree]").waitFor();
    if (issuer === "pasadena")
      assert.equal(await page.locator(".pages img").count(), 2);
    if (issuer === "pasadena") {
      await page.locator(".pages a").first().click();
      await button("Zoom in");
      await button("Fit page");
      await page.keyboard.press("ArrowRight");
      assert.equal(
        await page.locator("[data-caption]").textContent(),
        "Page 2 of 2",
      );
      await page.keyboard.press("Escape");
      await page.locator("dialog.viewer").waitFor({ state: "hidden" });
    }
    if (watch) await mark("proof");
    if (width === 390) {
      await button("Edit details");
      await page
        .locator("[name=statement]")
        .fill("I parked at the meter and paid before the ticket was issued.");
      await advance(false);
      await button("Review packet");
      await button("Continue to review packet");
    }
    await page.locator("[name=destination]").check();
    await page.locator("[name=authorship_acknowledged]").check();
    await page.locator("[name=signature_name]").fill("Alex Rivera");
    await page.locator("[name=acknowledge_disclosure]").check();
    await page.locator("[name=agree]").check();
    if (width === 1440) {
      const slider = page.locator(".slide");
      await slider.scrollIntoViewIfNeeded();
      const box = await slider.boundingBox();
      await page.mouse.move(box.x + 25, box.y + 24);
      await page.mouse.down();
      await page.mouse.move(box.x + box.width - 21, box.y + 24, { steps: 16 });
      await page.mouse.up();
    } else {
      await page.getByRole("button", { name: "Approve sample" }).focus();
      await page.keyboard.press("Enter");
    }
    await page.getByText("Sample complete").waitFor({ timeout: 18000 });
    await page.getByText("Simulated order history").click();
    await page.getByText("You approved the packet").waitFor();
    await page.getByText("Service fee charged").waitFor();
    if (watch) await mark("receipt");
    const order = await page.locator(".agency .ref").innerText();
    const recovery = await page.locator(".agency strong").innerText();
    const [file] = await Promise.all([
      page.waitForEvent("download"),
      page.getByText("Download approved packet").click(),
    ]);
    assert.equal(await file.failure(), null);
    const record = page.getByText("Download simulated posting record");
    if (tier === "P3000") {
      const [statusFile] = await Promise.all([
        page.waitForEvent("download"),
        record.click(),
      ]);
      assert.equal(await statusFile.failure(), null);
      assert.equal(statusFile.suggestedFilename(), "mailing-record.pdf");
    } else assert.equal(await record.count(), 0);
    if (width !== 390) return;
    const other = await browser.newContext();
    const tab = await other.newPage();
    assert.equal(
      (await tab.goto(base + "/orders/" + order + "/")).status(),
      404,
    );
    await tab.goto(base + "/recover/");
    await tab.fill("input[name=reference]", order);
    await tab.fill("input[name=demo_code]", recovery);
    await tab.getByRole("button", { name: "Open order" }).click();
    await tab.getByText("Sample complete").waitFor({ timeout: 5000 });
    assert.equal(
      (await context.request.get(base + "/orders/" + order + "/")).status(),
      404,
    );
    await other.close();
  } catch (e) {
    console.error(
      "Stopped at",
      width,
      await page.title(),
      (
        await page
          .locator("main")
          .innerText({ timeout: 1200 })
          .catch(() => "")
      ).slice(0, 320),
      errors,
    );
    await page.screenshot({ path: out + "/failure.png", fullPage: true });
    throw e;
  } finally {
    await context.close();
  }
}
try {
  for (const test of [
    [390, "santa_monica", "21", "P2300"],
    [1440, "ladot", "14", "P3000"],
    [320, "pasadena", "21", "P3000"],
    [768, "beverly_hills", "14", "P2300"],
    [1024, "lasd", "21", "P2300"],
    [360, "torrance", "21", "P2300"],
  ]) {
    await go(...test);
    results.push(test);
    console.log("Completed", ...test);
  }
  console.log(JSON.stringify({ errors, reports }));
  assert.equal(candidate, candidateId());
  await writeFile(
    out + "/journey.json",
    JSON.stringify(
      {
        engine,
        version: browser.version(),
        candidate,
        started,
        results,
        errors,
        reports,
      },
      null,
      2,
    ),
  );
  assert.deepEqual(errors, []);
  assert.deepEqual(reports, []);
} finally {
  await browser.close();
}
