// Render the production return view from redacted status fields recorded by pytest.
// node tools/qualification/returned-mail-screen.cjs /path/to/the/six-case/junit.xml
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const web = path.resolve(__dirname, "../../web");
const webRequire = require("node:module").createRequire(path.join(web, "package.json"));
const ts = webRequire("typescript");
const React = webRequire("react");
const { renderToStaticMarkup } = webRequire("react-dom/server");
const { chromium } = webRequire("playwright");

for (const ext of [".tsx", ".ts"]) {
  require.extensions[ext] = (module, filename) => {
    const source = fs.readFileSync(filename, "utf8");
    module._compile(ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText, filename);
  };
}

const { LiveFulfillment } = require(path.join(web, "components/LiveFulfillment.tsx"));
const xml = path.resolve(process.argv[2]);
const rows = JSON.parse(execFileSync("python3", ["-c", [
  "import json,sys,xml.etree.ElementTree as ET",
  "rows=[]",
  "for t in ET.parse(sys.argv[1]).iter('testcase'):",
  " assert not any(t.find(k) is not None for k in ('error','failure','skipped'))",
  " rows.append([t.get('name'),json.loads(t.find(\"properties/property[@name='customer_screen']\").get('value'))])",
  "print(json.dumps(rows))",
].join("\n"), xml], {encoding:"utf8"}));
assert.equal(rows.length, 6);

(async () => {
  const browser = await chromium.launch({channel:"chrome"});
  const checks = [];
  try {
    for (const width of [390, 1280]) {
      const context = await browser.newContext({viewport:{width,height:850},offline:true});
      const page = await context.newPage();
      for (const [test, status] of rows) {
        const html = renderToStaticMarkup(React.createElement(LiveFulfillment, {
          status: {...status, case_id:"synthetic-return"}, tracking:null, busy:false, error:null,
        }));
        await page.setContent(html);
        const card = page.locator("#liveReturnRemedy");
        assert(await card.isVisible());
        const rendered = await card.innerText();
        assert(rendered.includes(status.return_remedy.message));
        const refunded = status.payment_state === "REFUNDED";
        assert.equal(rendered.includes("Refund completed"), refunded);
        if (refunded) assert(rendered.includes("$" + (status.amount_cents/100).toFixed(2)));
        assert.equal(await card.locator("button").count(), 0);
        checks.push({test,width,reason:status.return_remedy.reason_code,refunded});
      }
      await context.close();
    }
  } finally { await browser.close(); }
  console.log(JSON.stringify({environment:"offline Chrome, production component and local API status fixtures",checks},null,2));
})().catch(error => { console.error(error);process.exitCode=1; });
