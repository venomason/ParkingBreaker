"""Offline rendering of the production frontend staging manifest."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVICE = "parkingbreaker-frontend"
SERVING = SERVICE + "-before"
STAGED = SERVICE + "-candidate"
ORIGIN = "https://pb-gateway.example.test:8443"
ARTIFACTS = "us-west1-docker.pkg.dev/neuraldraft-parkingbreaker/parkingbreaker"
ROUTES = (
    "health",
    "auth/:path*",
    "workspaces/:path*",
    "cases/:path*",
    "outcomes/:path*",
    "webhooks/:path*",
)


def files(tmp_path: Path, defect: str = "") -> list[Path]:
    rewrites = [{"source": f"/api/{route}", "destination": f"{ORIGIN}/{route}"} for route in ROUTES]
    if defect == "foreign-rewrite":
        rewrites[-1]["destination"] = "https://another.example.test:8443/webhooks/:path*"
    if defect == "worker-rewrite":
        rewrites.append(
            {"source": "/api/internal/:path*", "destination": f"{ORIGIN}/internal/:path*"}
        )
    routes = json.dumps(
        {"rewrites": {"beforeFiles": [], "afterFiles": rewrites, "fallback": []}}
    ).encode()
    current = {
        "metadata": {
            "name": SERVICE,
            **(
                {}
                if defect == "missing-version"
                else {"resourceVersion": "current-resource-version"}
            ),
            "generation": 17,
            "labels": {"cloud.googleapis.com/location": "us-west1"},
            "annotations": {
                "run.googleapis.com/ingress": "internal-and-cloud-load-balancing",
                "run.googleapis.com/invoker-iam-disabled": "true",
                "run.googleapis.com/maxScale": "2",
                "run.googleapis.com/operation-id": "output-only",
            },
        },
        "status": {
            "observedGeneration": 16 if defect == "update-pending" else 17,
            "latestCreatedRevisionName": SERVING,
            "latestReadyRevisionName": SERVING,
            "conditions": [{"type": "Ready", "status": "True"}],
            "traffic": [
                {
                    "revisionName": SERVICE + "-changed"
                    if defect == "changed-traffic"
                    else SERVING,
                    "latestRevision": True,
                    "percent": 100,
                },
            ],
        },
    }
    plan = {
        "serving_revision": SERVING,
        "staged_revision": STAGED,
        "qualification_tag": "qual-pb",
        "network": "production-private",
        "subnetwork": "frontend-us-west1",
        "private_api_origin": ORIGIN,
        "compiled_routes_sha256": hashlib.sha256(routes).hexdigest()
        if defect != "routes-digest"
        else "c" * 64,
        "images": {
            "web": f"{ARTIFACTS}/web@sha256:{'a' * 64}"
            if defect != "tagged-image"
            else f"{ARTIFACTS}/web:latest",
            "ingress": f"{ARTIFACTS}/caddy@sha256:{'b' * 64}",
        },
    }
    names = [tmp_path / name for name in ("current.json", "plan.json", "routes.json", "stage.json")]
    for path, data in zip(
        names[:3], (json.dumps(current).encode(), json.dumps(plan).encode(), routes), strict=True
    ):
        path.write_bytes(data)
    return names


def run(paths: list[Path]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "deploy/render-private-frontend.py"),
            *(str(path) for path in paths),
        ],
        check=False,
        text=True,
        capture_output=True,
        timeout=10,
    )


def test_stage_pins_existing_traffic_and_attaches_private_vpc(tmp_path: Path) -> None:
    paths = files(tmp_path)
    result = run(paths)
    assert result.returncode == 0, result.stderr
    plan = json.loads(paths[1].read_bytes())
    output = paths[-1].read_bytes()
    stage = json.loads(output)
    assert stage["metadata"]["resourceVersion"] == "current-resource-version"
    assert "output-only" not in output.decode()
    assert "REPLACE_" not in output.decode()
    assert stage["metadata"]["annotations"]["run.googleapis.com/invoker-iam-disabled"] == "true"
    assert (
        stage["metadata"]["annotations"]["run.googleapis.com/ingress"]
        == "internal-and-cloud-load-balancing"
    )
    assert stage["spec"]["traffic"] == [
        {"revisionName": SERVING, "latestRevision": False, "percent": 100},
        {"revisionName": STAGED, "latestRevision": False, "percent": 0, "tag": "qual-pb"},
    ]
    template = stage["spec"]["template"]
    assert template["metadata"]["name"] == STAGED
    annotations = template["metadata"]["annotations"]
    assert annotations["run.googleapis.com/vpc-access-egress"] == "private-ranges-only"
    assert json.loads(annotations["run.googleapis.com/network-interfaces"]) == [
        {"network": "production-private", "subnetwork": "frontend-us-west1", "tags": [SERVICE]},
    ]
    spec = template["spec"]
    assert (
        spec["serviceAccountName"]
        == "parkingbreaker-web@neuraldraft-parkingbreaker.iam.gserviceaccount.com"
    )
    assert {c["name"]: c["image"] for c in spec["containers"]} == plan["images"]
    assert ORIGIN.encode() not in output
    assert run(paths).returncode != 0
    assert paths[-1].read_bytes() == output


@pytest.mark.parametrize(
    "defect",
    [
        "missing-version",
        "update-pending",
        "changed-traffic",
        "tagged-image",
        "routes-digest",
        "foreign-rewrite",
        "worker-rewrite",
    ],
)
def test_refuses_unverified_staging_inputs(tmp_path: Path, defect: str) -> None:
    paths = files(tmp_path, defect)
    result = run(paths)
    assert result.returncode != 0
    assert not paths[-1].exists()
