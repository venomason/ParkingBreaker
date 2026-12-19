import { chromium, firefox, webkit } from "playwright";
import { createInterface } from "node:readline";
import { strict as assert } from "node:assert";
const [base, engine] = process.argv.slice(2);
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/);
const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
async function sync(key) {
  if (key) console.log(key);
  return JSON.parse((await lines.next()).value);
}
const { data, fields } = await sync();
const browser = await { chromium, firefox, webkit }[engine].launch(
  engine === "webkit" && process.env.PB_WEBKIT
    ? { executablePath: process.env.PB_WEBKIT }
    : {},
);
const context = await browser.newContext({
  viewport: { width: 390, height: 844 },
  hasTouch: true,
  reducedMotion: "reduce",
});
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.setDefaultTimeout(9500);
await context.route("**/*", async (route) => {
  const url = route.request().url();
  if (url.startsWith(base + "/")) return route.continue();
  if (url === "https://js.stripe.com/v3/")
    return route.fulfill({
      contentType: "application/javascript",
      body: 'window.Stripe=key=>{if(key!=="pk_test_dummy")throw Error("Wrong key");return {elements:({clientSecret})=>({create:()=>({mount:selector=>{if(clientSecret!=="dummy")throw Error("Wrong secret");document.querySelector(selector).textContent="Simulated hosted card field"}})}),confirmPayment:async()=>({})}}',
    });
  errors.push("unexpected external request");
  await route.abort();
});
const button = (name) => page.getByRole("button", { name }).tap();
const snap = async (name) => {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images].map((img) => img.decode()));
    window.scrollTo(0, 0);
  });
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
  );
  await page.screenshot({
    path: "output/playwright/" + engine + "/" + name + "-390.png",
    fullPage: true,
  });
};
try {
  await page.goto(base + "/start/");
  await button("Add my ticket");
  await page.setInputFiles("input[name=ticket]", {
    name: "sample.png",
    mimeType: "image/png",
    buffer: Buffer.from(data, "base64"),
  });
  await button("Preview ticket");
  await page.locator("[name=consent]").waitFor();
  await snap("consent");
  await page.locator("[name=consent]").check();
  await button("Read my ticket");
  await page.locator("[data-wait]").waitFor();
  await sync("retry");
  await page.reload();
  await page.locator("[name=consent]").check();
  await button("Retry with my saved ticket");
  await page.locator("[data-wait]").waitFor();
  await sync("facts");
  await page.reload();
  assert.equal(await page.locator("[name=number]").inputValue(), "0001987");
  await page.locator("[name=confirm]").check();
  await button("Continue");
  await page.locator("[name=statement]").waitFor();
  for (let step = 0; step < 3; step++) {
    for (const [key, value] of Object.entries(fields)) {
      if (key === "tier" || key === "telephone" || !value) continue;
      const field = page.locator("[name=" + key + "]");
      if (await field.isVisible()) await field.fill(value);
    }
    await page.locator("[data-next-section]").click();
  }
  assert.equal(await page.locator("[name=tier]").count(), 1);
  await page.locator("[name=attested]").check();
  await button("Continue to verification");
  await page.locator("[name=code]").waitFor();
  await page.locator("[name=code]").fill(await sync("verify"));
  await button("Preview request");
  await button("Continue to review packet");
  await page.locator("[name=destination]").check();
  await page.locator("[name=authorship_acknowledged]").check();
  await page.locator("[name=acknowledge_disclosure]").check();
  await page.locator("[name=agree]").check();
  await page.locator("[name=signature_name]").fill(fields.name);
  await page.locator(".pages img").evaluate((el) => el.decode());
  await button("Approve & mail for $23");
  await page.locator("[data-wait]").waitFor();
  await sync("approved");
  await page.reload();
  await page.getByText("Simulated hosted card field").waitFor();
  await snap("checkout");
  await page.reload();
  await button("Authorize $23");
  await page.getByText("Checking authorization…").waitFor();
  await sync("confirmed");
  await page.reload();
  await page.getByText("Your mailing was accepted").waitFor();
  await snap("accepted");
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
  process.stdin.destroy();
}
