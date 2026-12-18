"""Assemble a sample-only release. No database, accounts, server forms or network clients."""

import json
import os
import re
import sys
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
if os.environ.get("PB_MODE", "demo") != "demo" or os.getenv("PB_HOSTED"):
    raise SystemExit("Only build from local demo")
os.environ["DJANGO_SETTINGS_MODULE"] = "pb.settings"
import django

django.setup()
from django.template.loader import render_to_string

from orders.policy import BRANCHES, PRICES
from qa.release import candidate_id

docs = ROOT.parent / "docs/v9"
out = Path(sys.argv[1]).resolve()
assert out.parent == ROOT / ".private/v9-release" and not out.exists()
out.mkdir()


def write(name, data):
    p = out / name
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(data)


def rep(content, before, after):
    assert before in content, before
    return content.replace(before, after)


def parts(s, a, b, sub):
    i = s.index(a)
    return s[:i] + sub + s[s.index(b, i + len(a)) :]


assert PRICES == {"P2300": 2300, "P3000": 3000}
home = render_to_string(
    "home.html",
    {
        "mode": "demo",
        "demo": True,
        "branches": BRANCHES,
        "standard_price": 23,
        "certified_price": 30,
        "lob_selected": False,
    },
)
home = (
    home.replace("Find my order", "Get help")
    .replace("Order help", "Preview help")
    .replace("/recover/", "/help/")
    .replace("Check my ticket", "Try a sample ticket")
    .replace("Try a ticket", "Try a sample")
)
home = home.replace(" Los Angeles area</div>", " Los Angeles · Preview</div>")
home = rep(
    home,
    "Tell us what happened. We’ll turn your words and photos into a letter, print it, and mail it to the right office.",
    "See how your words and photos become a letter for the issuing agency. Try the whole process with a sample ticket.",
)
home = rep(
    home, "Try a sample. No real charges or mail.", "Preview only. No real tickets, charges or mail."
)
home = home.replace("Free preview &nbsp;·&nbsp;", "Planned pricing &nbsp;·&nbsp;").replace(
    "How it works</h2>", "How it will work</h2>"
)
home = rep(
    home,
    "Choose the name below to see what to look for.",
    "Explore the five agencies we’re preparing to support.",
)
home = re.sub(r'<a href="/start/\?issuer=[a-z_]+">Try this sample ↗</a>', "", home)
home = home.replace("This route is available as a sample only.", "Real orders are closed.").replace(
    "Both LADOT samples include Certified Mail.", "LADOT mailing is still under review."
)
home = home.replace("Choose how it travels.", "Planned mailing options")
home = parts(
    home,
    '<section class="wrap section questions">',
    "</section>",
    """<section class="wrap section questions"><h2>Before you start</h2><div class="issuer-list">
<details><summary>Can I submit a ticket today?</summary><p>This is a free demonstration. For a real ticket, use the instructions printed on it. Trying the demo does not change your deadline.</p></details>
<details><summary>What would I be paying for?</summary><p>The fee would cover preparing, printing and mailing your letter. The agency’s initial review is free. You can contact the agency yourself. Your fine is separate.</p></details>
<details><summary>What happens to my photo?</summary><p>The preview uses a fictional ticket. It has no access to your camera or files. Leave all real personal information out of the example.</p></details>
<details><summary>Can you guarantee dismissal?</summary><p>No. Only the issuing agency can decide your request. We’re independent of all government agencies.</p></details>
<details><summary>Where can I get help?</summary><p>Use our <a href="/help/">self-service guide</a> for answers and direct links to the five agencies.</p></details></div>""",
)
home = home.replace(
    "Preview environment · No real charges or mail",
    "Parking Breaker LA · v9 preview · No real charges or mail",
)
home = home.replace(
    "You can request an initial review directly for free.",
    "You can request an initial review directly for free.",
)
home = home.replace("build/site.js", "build/help.js").replace(
    "Contest your parking ticket by mail", "Try a sample parking ticket by mail"
)
write("index.html", home)


def page(name, title, content):
    html = parts(
        home,
        '<main id="main">',
        "</main>",
        '<main id="main"><article class="narrow section-start"><a href="/" class="back">← Home</a><div class="eyebrow">Parking Breaker LA · Preview</div><h1>'
        + title
        + "</h1>"
        + content
        + "</article>",
    )
    write(name, re.sub(r"<title>.*?</title>", "<title>" + title + " · Parking Breaker LA</title>", html))


page("help.html", "How can we help?", Path("launch/help.html").read_text())
page(
    "terms.html",
    "Terms &amp; privacy",
    """<p>This free preview demonstrates Parking Breaker LA, a private document preparation and mailing service for parking citations. We are not a government agency, law firm or insurer. We do not provide legal advice or pay fines.</p>
<p><b>Have a real ticket?</b> Follow the agency’s instructions promptly. This demo does not file, mail or change deadlines. <a href="/help/#official">Find the agency</a>.</p>
<p>Use fictional information only. No real ticket images, payment methods or mail are collected here. Hosting logs may record technical request metadata.</p>
<p><b>Privacy.</b> On a live deployment, we process uploads, contact details and payment references to perform the service. See the full Terms of Service and Privacy Policy on the private app before paying.</p>
<p><b>No outcome guarantee.</b> We do not guarantee dismissal, delivery or timely agency receipt. Fulfillment and refund terms apply only on authorized paid orders under the published agreement.</p><a href="/help/">Preview help</a>""",
)
page(
    "missing.html",
    "This page is unavailable",
    """<p>The site is in preview. We can’t look up other orders here. If you already started a request, keep your original confirmation and check directly with the issuer before any deadline. Avoid duplicate submissions.</p><a href="/help/">Get help</a>""",
)
page(
    "maintenance.html",
    "We’re updating the preview",
    """<p>We aren’t accepting real tickets. Use the instructions on your ticket and contact the issuing agency if time is short.</p>""",
)
for name in (
    "art/mark.svg",
    "art/coast.svg",
    "build/site.css",
    *[str(p.relative_to("static")) for p in Path("static/build").glob("*.woff2")],
    *[str(p.relative_to("static")) for p in Path("static/build").glob("*.txt")],
):
    dest = out / "static" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    assert not Path("static", name).is_symlink()
    copyfile(Path("static", name), dest)
write("static/build/help.js", Path("launch/help.js").read_text())
scan = (docs / "TICKET-SCAN.html").read_text()
scan = rep(scan, 'else render("done");', 'else location.assign("/request/");')
scan = rep(
    scan,
    '<button id="restart">Restart</button>',
    '<a href="/" style="color:white;font-size:14px">Home</a>',
)
scan = rep(scan, 'q("#restart").onclick=start;', "")
scan = rep(
    scan,
    "I’m 18 or older and agree to have DeepSeek read my selected documents.",
    "I understand this is a sample. The real service would ask permission before using DeepSeek.",
)
scan = scan.replace(
    "I agree to one more reading of this photo by DeepSeek.",
    "Try the simulated reader once more with this sample.",
)
scan = (
    scan.replace("Take a photo", "Try the camera demo")
    .replace("Choose an existing file", "Try a sample file")
    .replace("Use your camera", "Fictional ticket")
    .replace("Photo or PDF", "No upload needed")
)
scan = (
    scan.replace("Free ticket check", "Free sample")
    .replace("Try a sample ticket", "Preview the photo")
    .replace("Nothing charged · No mail", "Sample · No charge or mail")
)
scan = scan.replace("confirm permission", "check the box").replace("Confirm permission", "Check the box")
scan = scan.replace(
    "Your fine is separate from our fee. No payment now.", "Sample only. No payment or real mail."
)
write("scan.html", scan)
flow = (docs / "FRONTEND-COMPARISON.html").read_text()
flow = parts(
    flow,
    "<body data-size=",
    "<script>",
    """<body data-size="wide"><header class="demo-head"><a href="/">← Home</a><span>Fictional details only · No charge or mail</span><a href="/help/">Help</a></header>
<main><article id="c"><div class="frame"></div></article></main>""",
)
flow = rep(
    flow,
    "</style>",
    """body .demo-head{display:flex;flex-wrap:nowrap;justify-content:space-between;padding:11px 4%;font-size:14px;gap:12px;color:white;background:#152f55}
.demo-head a{color:white;font-weight:600;padding:4px 0}.demo-head span{text-align:center}
@media(max-width:500px){body .demo-head{font-size:12px;padding:6px 12px}}
body[data-size=wide] article{max-width:900px}
body[data-size=wide] .frame{max-height:none}
@media(max-width:510px){body[data-size=wide] article{width:100%}}
</style>""",
)
flow = rep(
    flow,
    "<title>Parking Breaker LA · Compare order flows</title>",
    "<title>Sample request · Parking Breaker LA</title>",
)
flow = parts(flow, "function layout(){", "</script>", 'views.c.step=1;draw("c");\n')
flow = rep(
    flow,
    "if(n===7){view.d=start();view.review=false;}go(next)",
    'if(n===7){location.assign("/start/");return}go(next)',
)
flow = (
    flow.replace("Try again", "New sample")
    .replace(
        "We’ll use your email for order access and updates.",
        "A real order would use a code sent to your email. This example skips that step.",
    )
    .replace("In this preview, email verification is skipped.", "The sample address stays on this page.")
)
flow = flow.replace(" type=\"'+type+'\" data-field=", " readonly type=\"'+type+'\" data-field=")
flow = flow.replace(
    "The agency sends its decision here.", "The sample uses a fictional address."
).replace("Your statement<textarea", "Sample statement<textarea")
flow = flow.replace("Your letter will use exactly what you write.", "Use fictional details only.")
flow = flow.replace('form class="surface"', 'form method="post" class="surface"')
write("flow.html", flow)
for p in list(out.glob("*.html")):
    html = p.read_text()
    html = html.replace("script-src 'unsafe-inline'", "script-src 'self'")
    html = html.replace("img-src data:", "img-src 'self' data:")
    # Externalize scripts so no inline script permission is needed at the public origin.
    for i, code in enumerate(re.findall(r"<script>(.*?)</script>", html, re.DOTALL)):
        path = "static/build/" + p.stem + str(i) + ".js"
        write(path, code)
        html = html.replace("<script>" + code + "</script>", '<script src="/' + path + '"></script>')
    assert all(
        k not in html
        for k in (
            'type="file"',
            "/orders/",
            "https://js.stripe.com",
            "<script>",
            "/recover/",
            "?issuer=",
        )
    )
    p.write_text(html)
write(
    "health.json",
    json.dumps({"version": "v9", "mode": "preview", "orders": False, "payments": False, "mail": False}),
)
print("v9 sample release", candidate_id(), sum(1 for p in out.rglob("*") if p.is_file()), "assets")
