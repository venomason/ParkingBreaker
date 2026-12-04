"""Render a candidate Cloud Run revision while retaining current public traffic."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

PROJECT = "neuraldraft-parkingbreaker"
REGION = "us-west1"
SERVICE = "parkingbreaker-frontend"
INGRESS = "internal-and-cloud-load-balancing"
NAME = re.compile(r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
REVISION = re.compile(SERVICE + r"-[a-z0-9](?:[a-z0-9-]{0,36}[a-z0-9])?")
IMAGE = re.compile(
    f"{REGION}-docker[.]pkg[.]dev/{PROJECT}/[a-zA-Z0-9._/-]+@sha256:[a-f0-9]{{64}}"
)
HOST_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
GATEWAY = re.compile(rf"https://(?:{HOST_LABEL}\.)+{HOST_LABEL}:8443")
ROUTES = (
    "health",
    "auth/:path*",
    "workspaces/:path*",
    "cases/:path*",
    "outcomes/:path*",
    "webhooks/:path*",
)
TEMPLATE = Path(__file__).with_name("cloudrun-frontend.service.yaml")
PRESERVE_ANNOTATIONS = (
    "run.googleapis.com/minScale",
    "run.googleapis.com/maxScale",
    "run.googleapis.com/default-url-disabled",
    "run.googleapis.com/invoker-iam-disabled",
)


def _check(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _verify_routes(routes: bytes, origin: str, digest: str) -> None:
    _check(
        GATEWAY.fullmatch(origin),
        "The approved API must be an HTTPS DNS origin on port 8443.",
    )
    _check(
        hashlib.sha256(routes).hexdigest() == digest,
        "The compiled rewrite evidence changed.",
    )
    rewrites = json.loads(routes)["rewrites"]
    if isinstance(rewrites, dict):
        _check(
            set(rewrites) == {"beforeFiles", "afterFiles", "fallback"},
            "Unexpected rewrite shape.",
        )
        rewrites = (
            rewrites["beforeFiles"] + rewrites["afterFiles"] + rewrites["fallback"]
        )
    expected = sorted((f"/api/{route}", f"{origin}/{route}") for route in ROUTES)
    _check(
        sorted((rule["source"], rule["destination"]) for rule in rewrites) == expected,
        "The built frontend does not route exactly the customer API paths to the approved origin.",
    )


def render(current_state: bytes, staging_plan: bytes, routes: bytes) -> bytes:
    current, plan = json.loads(current_state), json.loads(staging_plan)
    metadata, status = current["metadata"], current["status"]
    annotations = metadata.get("annotations", {})
    version = metadata.get("resourceVersion")
    _check(
        metadata["name"] == SERVICE
        and metadata["labels"]["cloud.googleapis.com/location"] == REGION
        and annotations.get("run.googleapis.com/ingress") == INGRESS
        and isinstance(version, str)
        and version.strip()
        and metadata.get("generation") is not None
        and str(metadata["generation"]) == str(status.get("observedGeneration"))
        and isinstance(status.get("latestReadyRevisionName"), str)
        and REVISION.fullmatch(status["latestReadyRevisionName"])
        and status.get("latestCreatedRevisionName")
        == status.get("latestReadyRevisionName")
        and any(
            c.get("type") == "Ready" and c.get("status") == "True"
            for c in status["conditions"]
        ),
        "Current frontend identity, ingress, Ready state or concurrency version is unverified.",
    )
    old, new = plan["serving_revision"], plan["staged_revision"]
    _check(
        old != new
        and REVISION.fullmatch(old)
        and REVISION.fullmatch(new)
        and new
        not in {
            status.get("latestCreatedRevisionName"),
            status.get("latestReadyRevisionName"),
        },
        "Select an existing serving revision and a distinct new revision.",
    )
    snapshot = status["traffic"]
    _check(
        len(snapshot) == 1
        and snapshot[0].get("revisionName") == old
        and snapshot[0].get("percent") == 100
        and not snapshot[0].get("tag"),
        "Public traffic differs from the reviewed single serving revision.",
    )
    images = plan["images"]
    _check(
        set(images) == {"ingress", "web"}
        and all(IMAGE.fullmatch(image) for image in images.values()),
        "Both reviewed regional image digests are required.",
    )
    network, subnet, tag = (
        plan["network"],
        plan["subnetwork"],
        plan["qualification_tag"],
    )
    _check(
        NAME.fullmatch(network)
        and NAME.fullmatch(subnet)
        and NAME.fullmatch(tag)
        and len(tag) + 3 + len(SERVICE) <= 63,
        "Use the approved VPC, subnet and qualification tag.",
    )
    _verify_routes(routes, plan["private_api_origin"], plan["compiled_routes_sha256"])

    manifest = json.loads(
        "\n".join(
            line
            for line in TEMPLATE.read_text().splitlines()
            if not line.startswith("#")
        )
    )
    service = manifest["metadata"]
    service["resourceVersion"] = version
    service["labels"] = dict(metadata["labels"])
    for key in PRESERVE_ANNOTATIONS:
        if key in annotations:
            service["annotations"][key] = annotations[key]
    template = manifest["spec"]["template"]
    template["metadata"]["name"] = new
    template["metadata"]["annotations"]["run.googleapis.com/network-interfaces"] = (
        json.dumps([{"network": network, "subnetwork": subnet, "tags": [SERVICE]}])
    )
    template["spec"]["serviceAccountName"] = (
        f"parkingbreaker-web@{PROJECT}.iam.gserviceaccount.com"
    )
    for container in template["spec"]["containers"]:
        container["image"] = images[container["name"]]
    manifest["spec"]["traffic"] = [
        {"revisionName": old, "latestRevision": False, "percent": 100},
        {"revisionName": new, "latestRevision": False, "percent": 0, "tag": tag},
    ]
    return (json.dumps(manifest, indent=2) + "\n").encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "current",
        type=Path,
        help="Fresh current Cloud Run service metadata and status.",
    )
    parser.add_argument(
        "plan",
        type=Path,
        help="Approved names, digests and compiled rewrite fingerprint.",
    )
    parser.add_argument(
        "routes",
        type=Path,
        help="routes-manifest.json from the digest-pinned web image.",
    )
    parser.add_argument("output", type=Path, help="A new local JSON manifest path.")
    args = parser.parse_args()
    try:
        manifest = render(
            args.current.read_bytes(), args.plan.read_bytes(), args.routes.read_bytes()
        )
        with args.output.open("xb") as destination:
            destination.write(manifest)
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.exit(1, f"Private frontend manifest refused. {error}\n")


if __name__ == "__main__":
    main()
