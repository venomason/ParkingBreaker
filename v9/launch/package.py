"""Pack one verified, static Linux executable in a scratch container. No credentials or source."""

import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path

work = Path(__file__).resolve().parents[1] / ".private/v9-release"
app = work / "preview"
raw = app.read_bytes()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def add(tar, name, data, mode=0o644):
    info = tarfile.TarInfo(name)
    info.mode = mode
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


assert raw.startswith(b"\x7fELF")
layer = io.BytesIO()
with tarfile.open(fileobj=layer, mode="w") as t:
    add(t, "preview", raw, 0o555)
layer = layer.getvalue()
config = encode(
    {
        "architecture": "amd64",
        "os": "linux",
        "config": {"User": "65532:65532", "Entrypoint": ["/preview"], "ExposedPorts": {"3000/tcp": {}}},
        "rootfs": {"type": "layers", "diff_ids": ["sha256:" + sha(layer)]},
    }
)
tag = "v9-preview-" + sha(raw)[:14]
ref = "us-west1-docker.pkg.dev/neuraldraft-parkingbreaker/parkingbreaker/v9-preview:" + tag
cfg = sha(config) + ".json"
manifest = [{"Config": cfg, "RepoTags": [ref], "Layers": ["layer.tar"]}]
with tarfile.open(work / "image.tar", mode="w") as t:
    add(t, "layer.tar", layer)
    add(t, cfg, config)
    add(t, "manifest.json", encode(manifest))
(work / "tag").write_text(ref + "\n")
print("Binary SHA-256", sha(raw), "compressed bytes", len(gzip.compress(layer)))
