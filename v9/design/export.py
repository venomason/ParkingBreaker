from pathlib import Path
from base64 import b64encode

src = Path("design/compare.html").read_text()
uri = lambda path, mime: "data:" + mime + ";base64," + b64encode(Path(path).read_bytes()).decode()
fonts = ""
for family, name in [
    ("Manrope", "manrope-latin-wght-normal"),
    ("DM", "dm-sans-latin-wght-normal"),
    ("Mono", "ibm-plex-mono-latin-500-normal"),
]:
    fonts += (
        "@font-face{font-family:"
        + family
        + ";font-weight:100 900;src:url("
        + uri("static/build/" + name + ".woff2", "font/woff2")
        + ")}"
    )
src = (
    src.replace("/* LOCAL_FONTS */", fonts)
    .replace("MARK_DATA", uri("static/art/mark.svg", "image/svg+xml"))
    .replace("COAST_DATA", uri("static/art/coast.svg", "image/svg+xml"))
)
assert "://" not in src
p = Path("../docs/v9/FRONTEND-COMPARISON.html")
p.write_text(src)
print(p.name, p.stat().st_size)
