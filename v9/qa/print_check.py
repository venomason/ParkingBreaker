"""Independent offline Poppler check of the synthetic matrix. Never submits a print job."""

import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

from PIL import Image

from qa.matrix import KEYS
from qa.release import ROOT, candidate_id

EVIDENCE = ROOT / "output/evidence"
DPI = 144


def check_page(path: Path, num: int, text: str) -> int:
    body = " ".join(text.split())
    if "TEST COPY / DO NOT MAIL" not in body or not body.endswith(f"Page {num}"):
        raise ValueError("Missing sample flag or incorrect page label")
    if num == 1 and "Please send the decision to" not in body:
        raise ValueError("Missing request page")
    if num == 2 and "Supporting document 1 / 1 of 1" not in body:
        raise ValueError("Missing attachment page")
    bitmap = subprocess.check_output(
        ["pdftoppm", "-f", str(num), "-l", str(num), "-singlefile", "-r", str(DPI), "-png", str(path)]
    )
    with Image.open(io.BytesIO(bitmap)) as raster:
        width, height = raster.size
        if (width, height) != (1224, 1584):
            raise ValueError("Expected US Letter in portrait orientation")
        ink = raster.convert("L").point(lambda x: 255 if x < 240 else 0)
        box = ink.getbbox()
        if not box or not ink.crop((0, 180, width, height - 150)).getbbox():
            raise ValueError("Empty page body")
        x0, y0, x1, y1 = box
        margin = min(x0, y0, width - x1, height - y1)
        if margin < DPI // 4:
            raise ValueError("Content within a quarter inch of page edge")
        return margin


def main():
    matrix = json.loads((EVIDENCE / "matrix.json").read_bytes())
    candidate = candidate_id()
    rows = matrix["observations"]
    if matrix["candidate"] != candidate or not matrix["report"]["ok"]:
        raise ValueError("Run ops/verify on this candidate first")
    if sorted(row["case"] for row in rows) != sorted(KEYS):
        raise ValueError("Incomplete or duplicated print cases")
    margins = []
    for row in rows:
        digest = row["packet_sha256"]
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("Invalid packet digest")
        path = EVIDENCE / "packets" / (digest + ".pdf")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Packet digest changed")
        pages = (
            subprocess.check_output(["pdftotext", "-layout", str(path), "-"])
            .decode()
            .strip()
            .split("\f")
        )
        if len(pages) != 2 or row["pages"] != 2:
            raise ValueError("Expected one request and one attachment page")
        margins.extend(check_page(path, i, page) for i, page in enumerate(pages, 1))
    summary = {
        "candidate": candidate,
        "matrix_run": matrix["run_id"],
        "result": "pass",
        "scope": "Synthetic packet rasterization with Poppler. No carrier cover sheet or physical printing.",
        "checks": [
            "digest",
            "portrait US Letter",
            "test flag",
            "request before evidence",
            "page numbers",
            "body ink",
            "quarter-inch edge clearance",
        ],
        "packets": len(rows),
        "pages": len(margins),
        "dpi": DPI,
        "minimum_edge_clearance_pixels": min(margins),
    }
    (EVIDENCE / "print.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Checked {len(margins)} synthetic pages from {len(rows)} packets at {DPI} dpi")


if __name__ == "__main__":
    main()
