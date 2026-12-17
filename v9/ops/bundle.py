"""Pack checked source, assets, locks and instructions. Excludes all runtime data."""

import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qa.release import ROOT, candidate_id, inputs


def main():
    candidate = candidate_id()
    evidence = ROOT / "output/evidence"
    if (evidence / "candidate.txt").read_text().strip() != candidate or "\nOK\n" not in (
        evidence / "tests.log"
    ).read_text():
        raise SystemExit("Run ops/verify on this exact candidate first")
    matrix = json.loads((evidence / "matrix.json").read_text())
    if matrix["candidate"] != candidate or not matrix["report"]["ok"]:
        raise SystemExit("Matrix failed or stale")
    receipt = json.loads((evidence / "verification.json").read_text())
    if receipt["candidate"] != candidate or receipt["matrix_run"] != matrix["run_id"]:
        raise SystemExit("Incomplete verification run")
    for name in (
        "tests.log",
        "matrix.json",
        "tls.json",
        "hosted.log",
        "candidate.txt",
        "print.json",
        "queue.json",
        "readiness.json",
    ):
        if hashlib.sha256((evidence / name).read_bytes()).hexdigest() != receipt["sha256"][name]:
            raise SystemExit("Verification evidence changed")
    for observation in matrix["observations"]:
        key = observation["packet_sha256"]
        if hashlib.sha256((evidence / "packets" / (key + ".pdf")).read_bytes()).hexdigest() != key:
            raise SystemExit("Matrix packet changed")
    docs = ROOT.parent / "docs/v9"
    files = list(inputs()) + [ROOT / ".gitignore", ROOT / "README.md"]
    files.extend(
        docs / p
        for p in [
            "ONE-MIND.md",
            "OWNER-RELEASE.json",
            "DECISION-GRILL.md",
            "DECISION-GRILL-IMPLEMENTATION.md",
            "DECISION-GRILL-PASS1-RECORD.md",
            "DECISION-GRILL-PASS2-RECORD.md",
            "DECISION-GRILL-PASS3-RECORD.md",
            "LAUNCH.md",
            "PILOT-ACCEPTANCE.md",
            "COUNSEL-REVIEW.md",
            "HANDOFF.md",
            "MARGINS.html",
            "IMPLEMENTATION-PLAN.md",
            "STATUS.md",
            "build-kit/README.md",
            "build-kit/AUDIT-RULE-REGISTER.md",
            "build-kit/V8-LINEAGE.md",
        ]
    )
    archive = ROOT / "output/parking-breaker-v9.zip"
    manifest = {}
    with ZipFile(archive, "w") as z:
        for path in sorted(files):
            if path.resolve() != path:
                raise ValueError("Refusing a symlink")
            name = path.relative_to(ROOT.parent).as_posix()
            raw = path.read_bytes()
            manifest[name] = hashlib.sha256(raw).hexdigest()
            entry = ZipInfo(name)
            entry.external_attr = (0o100755 if path.stat().st_mode & 0o111 else 0o100644) << 16
            z.writestr(entry, raw, compress_type=ZIP_DEFLATED)
        z.writestr(
            ZipInfo("manifest.json"), json.dumps({"candidate": candidate, "sha256": manifest}, indent=2)
        )
    with ZipFile(archive) as z:
        if z.testzip() or any(hashlib.sha256(z.read(k)).hexdigest() != v for k, v in manifest.items()):
            raise RuntimeError("Corrupt bundle")
    print(
        json.dumps(
            {
                "candidate": candidate,
                "archive": archive.name,
                "files": len(manifest),
                "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
