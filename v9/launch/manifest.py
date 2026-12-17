"""Build the preview manifest from a verified existing service. Never include provider settings."""

import json
import sys
from pathlib import Path

work = Path(__file__).resolve().parents[1] / ".private/v9-release"
app = json.load(sys.stdin)
meta = app["metadata"]
service = "parkingbreaker-frontend"
tag = (work / "tag").read_text().strip()
digest = (work / "remote-digest").read_text().strip()
image = tag.split(":")[0] + "@" + digest
assert image.startswith(
    "us-west1-docker.pkg.dev/neuraldraft-parkingbreaker/parkingbreaker/v9-preview@sha256:"
)
assert digest == (work / "digest").read_text().strip()
assert meta["name"] == service and meta["labels"]["cloud.googleapis.com/location"] == "us-west1"
assert app["status"]["traffic"] == json.loads((work / "origin.json").read_text())["status"]["traffic"]
previous = app["spec"]["template"]["spec"]
annotations = {
    k: v
    for k, v in meta["annotations"].items()
    if k
    in [
        "run.googleapis.com/ingress",
        "run.googleapis.com/invoker-iam-disabled",
        "run.googleapis.com/maxScale",
    ]
}
assert annotations["run.googleapis.com/ingress"] == "internal-and-cloud-load-balancing"
assert annotations["run.googleapis.com/maxScale"] == "1"
labels = {"deployment-purpose": "v9-public-preview", "build-id": tag.split(":")[-1]}
newmeta = {k: meta[k] for k in ("name", "namespace", "resourceVersion")}
newmeta.update(annotations=annotations, labels=labels)
revision = service + "-v9-" + tag[-14:]
template = {
    "metadata": {
        "name": revision,
        "labels": labels,
        "annotations": {
            "run.googleapis.com/execution-environment": "gen2",
            "autoscaling.knative.dev/maxScale": "1",
        },
    },
    "spec": {
        "containerConcurrency": previous["containerConcurrency"],
        "timeoutSeconds": 15,
        "serviceAccountName": previous["serviceAccountName"],
        "containers": [
            {
                "name": "preview",
                "image": image,
                "ports": [{"containerPort": 3000, "name": "http1"}],
                "resources": {"limits": {"cpu": "1000m", "memory": "512Mi"}},
                "startupProbe": {
                    "httpGet": {"path": "/health/", "port": 3000},
                    "periodSeconds": 3,
                    "timeoutSeconds": 2,
                    "failureThreshold": 10,
                },
            }
        ],
    },
}
result = {
    "apiVersion": "serving.knative.dev/v1",
    "kind": "Service",
    "metadata": newmeta,
    "spec": {"template": template, "traffic": [{"latestRevision": True, "percent": 100}]},
}
(work / "revision").write_text(revision + "\n")
(work / "service.yaml").write_text(json.dumps(result, indent=2) + "\n")
print(revision, "one container, no service keys or volumes")
