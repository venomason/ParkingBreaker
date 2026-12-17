"""Fingerprint only inputs to this app and its built assets. Never walk parent projects."""

from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT.parent / "docs/v9/build-kit/issuers.la-metro.json"


def inputs():
    tracked = []
    for folder, extensions in {
        "orders": {".py"},
        "pb": {".py"},
        "qa": {".py", ".mjs"},
        "ops": {".mjs", ".py"},
        "templates": {".html"},
        "assets": {".css", ".ts"},
        "static/art": {".svg"},
        "static/build": {".woff2", ".txt", ".css", ".js"},
    }.items():
        for x in (ROOT / folder).rglob("*"):
            if x.suffix in extensions and not any(
                p.startswith(".") or p == "__pycache__" for p in x.relative_to(ROOT).parts
            ):
                tracked.append(x)
    tracked.extend(
        ROOT / x
        for x in [
            ".python-version",
            "manage.py",
            "pyproject.toml",
            "uv.lock",
            "package.json",
            "package-lock.json",
            "tsconfig.json",
            "ops/bootstrap",
            "ops/postgres",
            "ops/demo",
            "ops/check-hosted",
            "ops/verify",
        ]
    )
    tracked.extend([PROFILE, PROFILE.parents[1] / "PRICING-MANIFEST.json"])
    for x in sorted(tracked):
        if x.resolve() != x or not x.is_file():
            raise RuntimeError(f"Unexpected source path {x}")
        yield x


def candidate_id():
    sha = sha256()
    for x in inputs():
        sha.update(str(x.relative_to(ROOT.parent)).encode() + b"\0" + sha256(x.read_bytes()).digest())
    return sha.hexdigest()


if __name__ == "__main__":
    print(candidate_id())
