"""Validate the owner’s R07 packet and apply its staged one-order release on the named host.

The private runner never provisions a public target. On a qualified target, use the
existing deploy/lifecycle.sh with a protected deployment descriptor and pre-staged
environment. No shell fragments or executable paths come from the owner packet.
"""

import hashlib
import json
import re
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from saugus_disclosures import valid_hashes, verify_public

GATES = {
    "standing_target",
    "order_rollback_and_restore",
    "live_callbacks_closed_intake",
    "certified_physical_piece",
    "iphone_safari",
    "android",
    "delivered_email",
    "human_alert",
    "price_disclosures_retention",
    "funding_and_refund_reserve",
    "coverage_and_stop",
}
GATE_ENVIRONMENTS = {
    "standing_target": "standing-host",
    "order_rollback_and_restore": "standing-host",
    "live_callbacks_closed_intake": "live-provider",
    "certified_physical_piece": "physical-mail",
    "iphone_safari": "physical-iphone",
    "android": "physical-android",
    "delivered_email": "delivered-email",
    "human_alert": "human-acknowledgment",
    "price_disclosures_retention": "owner-decision",
    "funding_and_refund_reserve": "funded-account",
    "coverage_and_stop": "owner-decision",
}
SIGNER = "FCED50096316EB2DFC03B4E2432F5C1590D959EC"
PROJECT = "neuraldraft-parkingbreaker"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decision(packet, candidate, state, now):
    require(
        packet["action"] == "activate-one-live-saugus-order"
        and packet["candidate"] == candidate,
        "R07 does not authorize this candidate and one live Saugus intake.",
    )
    require(
        packet["project"] == PROJECT
        and packet["public_origin"] == "https://parkingbreaker.com",
        "Unexpected public destination.",
    )
    require(
        packet["zone"] == "us-west1-a"
        and re.fullmatch(r"[a-z][a-z0-9-]{0,61}[a-z0-9]", packet["host"])
        and packet["host"] != "pb-qual-backend-01",
        "A qualified production host is required.",
    )
    start, end = (datetime.fromisoformat(packet[k]) for k in ("starts_at", "ends_at"))
    require(
        start.tzinfo and end.tzinfo and start <= now < end,
        "Outside the funded activation window.",
    )
    require(
        packet["cap"] == 1
        and type(packet["cap"]) is int
        and packet["price_cents"] in (1999, 2499, 2999)
        and type(packet["funded_postage_cents"]) is int
        and packet["funded_postage_cents"] > 0
        and type(packet["cash_refund_reserve_cents"]) is int
        and packet["cash_refund_reserve_cents"] >= packet["price_cents"]
        and packet["stop_owner"].strip(),
        "Missing one-order funding, price or stop coverage.",
    )
    for key in (
        "intake_sha256",
        "offer_sha256",
        "host_descriptor_sha256",
        "environment_sha256",
    ):
        require(re.fullmatch("[0-9a-f]{64}", packet[key]), f"Invalid {key}.")
    require(set(packet["gates"]) == GATES, "R07 gate evidence is incomplete.")
    documents = None
    for gate, expected in packet["gates"].items():
        path = state / "release-evidence" / (gate + ".json")
        require(
            not path.is_symlink() and sha(path) == expected,
            f"Staged evidence changed for {gate}.",
        )
        evidence = json.loads(path.read_bytes())
        require(
            evidence.get("candidate") == candidate and evidence.get("passed") is True,
            f"{gate} did not pass for the release.",
        )
        require(
            evidence.get("environment") == GATE_ENVIRONMENTS[gate]
            and isinstance(evidence.get("observation"), str)
            and evidence["observation"].strip(),
            f"Missing specific observation or wrong evidence layer for {gate}.",
        )
        if gate == "price_disclosures_retention":
            documents = evidence.get("public_documents")
            require(
                valid_hashes(documents),
                "Owner-approved public policy fingerprints are required.",
            )
        attachments = evidence.get("artifacts")
        require(
            isinstance(attachments, dict) and bool(attachments),
            f"Missing original evidence for {gate}.",
        )
        artifact_root = (state / "release-evidence/artifacts").resolve()
        for relative, digest in attachments.items():
            part = Path(relative)
            require(
                not part.is_absolute()
                and ".." not in part.parts
                and isinstance(digest, str)
                and re.fullmatch("[0-9a-f]{64}", digest),
                f"Invalid evidence pointer for {gate}.",
            )
            attachment = artifact_root / part
            require(
                attachment.resolve().is_relative_to(artifact_root)
                and not attachment.is_symlink()
                and attachment.is_file()
                and attachment.stat().st_size > 0
                and sha(attachment) == digest,
                f"Original evidence missing or changed for {gate}.",
            )
    require(
        packet["private_qualification_sha256"] == sha(state / "private-pass.json"),
        "Private qualification changed.",
    )
    return documents


def public_health(candidate, *, live=False):
    from urllib.error import HTTPError
    from urllib.request import urlopen

    origin = "https://parkingbreaker.com"
    url = origin + "/api/health"
    with urlopen(url, timeout=12) as response:
        require(response.geturl() == url, "Unexpected public redirect.")
        health = json.load(response)
    require(
        health.get("status") == "ok"
        and health.get("build_commit") == candidate
        and health.get("mode") in ({"live"} if live else {"live", "preview"}),
        "The public route has not verified the approved release and provider mode.",
    )
    # An unauthenticated GET can prove the route advertises POST without sending
    # an unsigned event or touching an original provider object.
    for provider in ("stripe", "lob"):
        callback = f"{origin}/api/webhooks/{provider}"
        ready = False
        try:
            with urlopen(callback, timeout=12):
                pass
        except HTTPError as response:
            with response:
                methods = response.headers.get("Allow", "").split(",")
                ready = (
                    response.geturl() == callback
                    and response.code == 405
                    and any(method.strip() == "POST" for method in methods)
                )
        require(ready, f"The public {provider} callback does not advertise POST.")


def front_route(route, *, apply=False):
    """Promote only the Ready revision with the approved images and private network."""
    service = "parkingbreaker-frontend"
    flags = ["--project=" + PROJECT, "--region=us-west1", "--quiet"]
    old, new = (route[k] for k in ("from_revision", "to_revision"))
    require(
        old != new
        and all(re.fullmatch(service + r"-[a-z0-9-]{1,40}", rev) for rev in (old, new)),
        "Unexpected frontend revisions.",
    )
    images = route["images"]
    require(
        set(images) == {"web", "ingress"}
        and all(
            re.fullmatch(
                "us-west1-docker[.]pkg[.]dev/"
                + PROJECT
                + r"/[A-Za-z0-9._/-]+@sha256:[0-9a-f]{64}",
                image,
            )
            for image in images.values()
        ),
        "Both approved frontend image digests are required.",
    )
    network = route.get("private_network")
    require(
        isinstance(network, dict)
        and set(network) == {"network", "subnetwork"}
        and all(
            isinstance(name, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,62}", name)
            for name in network.values()
        ),
        "The approved frontend network and subnetwork are required.",
    )

    def describe(kind, name):
        return json.loads(
            subprocess.check_output(
                ["gcloud", "run", kind, "describe", name, *flags, "--format=json"],
                timeout=35,
            )
        )

    revision = describe("revisions", new)
    require(
        revision["metadata"]["name"] == new
        and revision["metadata"]["labels"]["serving.knative.dev/service"] == service
        and any(
            c["type"] == "Ready" and c["status"] == "True"
            for c in revision["status"]["conditions"]
        )
        and {c["name"]: c["image"] for c in revision["spec"]["containers"]} == images,
        "The staged frontend differs from its qualified images or is unready.",
    )
    annotations = revision["metadata"].get("annotations", {})
    try:
        interfaces = json.loads(
            annotations.get("run.googleapis.com/network-interfaces", "[]")
        )
    except (TypeError, ValueError) as exc:
        raise RuntimeError(
            "The staged frontend has invalid Direct VPC configuration."
        ) from exc
    require(
        annotations.get("run.googleapis.com/vpc-access-egress") == "private-ranges-only"
        and isinstance(interfaces, list)
        and len(interfaces) == 1
        and isinstance(interfaces[0], dict),
        "The staged frontend requires Direct VPC access for private ranges.",
    )
    interface = interfaces[0]
    require(
        interface.get("network")
        in (
            network["network"],
            f"projects/{PROJECT}/global/networks/{network['network']}",
        )
        and interface.get("subnetwork")
        in (
            network["subnetwork"],
            f"projects/{PROJECT}/regions/us-west1/subnetworks/{network['subnetwork']}",
        )
        and interface.get("tags")
        in (["parkingbreaker-frontend"], "parkingbreaker-frontend"),
        "The staged frontend differs from its approved VPC, subnet or firewall tag.",
    )

    def traffic():
        current = describe("services", service)
        require(
            current["metadata"].get("annotations", {}).get("run.googleapis.com/ingress")
            == "internal-and-cloud-load-balancing",
            "The public frontend must use its reviewed load-balancer ingress.",
        )
        return [
            (t.get("revisionName"), t["percent"])
            for t in current["status"]["traffic"]
            if t.get("percent", 0)
        ]

    require(
        traffic() == [(old, 100)], "The serving revision changed since R07 approval."
    )
    if apply:
        subprocess.run(
            [
                "gcloud",
                "run",
                "services",
                "update-traffic",
                service,
                "--to-revisions=" + new + "=100",
                *flags,
            ],
            check=True,
            timeout=160,
        )
        require(traffic() == [(new, 100)], "Frontend traffic needs reconciliation.")


def release(candidate, state, apply):
    packet_path = state / "r07.json"
    if not packet_path.is_file():
        print(
            "Private qualification recorded. Public cutover is closed. R07 and its standing, physical and funding evidence are pending."
        )
        if apply:
            raise RuntimeError("Missing owner activation packet.")
        return
    signature = subprocess.run(
        [
            "gpg",
            "--batch",
            "--status-fd",
            "1",
            "--verify",
            str(state / "r07.json.asc"),
            str(packet_path),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    require(
        signature.returncode == 0
        and any(
            line.startswith("[GNUPG:] VALIDSIG " + SIGNER + " ")
            for line in signature.stdout.splitlines()
        ),
        "R07 signature does not match the project owner.",
    )
    packet = json.loads(packet_path.read_bytes())
    documents = decision(packet, candidate, state, datetime.now(UTC))
    if not apply:
        print(
            "R07 and its release evidence passed locally. Use cutover mode for the authorized live transition."
        )
        return
    # Pass validated nonsecret values only. The existing secret environment stays root-owned on the target.
    from saugus_post_login import authenticate, record, stopped

    stopped()
    authenticate()
    require(
        not (state / "cutover-attempt.json").exists(),
        "Existing cutover attempt requires a readback.",
    )
    args = [
        packet["host"],
        candidate,
        packet["host_descriptor_sha256"],
        packet["environment_sha256"],
        packet["intake_sha256"],
        packet["offer_sha256"],
        str(packet["price_cents"]),
        packet["ends_at"],
    ]
    command = "sudo -n /usr/bin/python3 - " + shlex.join(args)
    remote = [
        "gcloud",
        "compute",
        "ssh",
        packet["host"],
        "--zone=" + packet["zone"],
        "--project=" + PROJECT,
        "--tunnel-through-iap",
        "--quiet",
        "--ssh-flag=-oBatchMode=yes",
        "--command=" + command,
    ]
    # Both passes independently validate every invariant on the host. A failed preflight commits no action.
    source = Path(__file__).with_name("saugus_cutover_target.py").read_bytes()
    subprocess.run(remote, input=b"apply = False\n" + source, check=True, timeout=90)
    route = packet.get("frontend_route")
    if route is not None:
        front_route(route)
    else:
        public_health(candidate)
        verify_public(documents)
    decision(packet, candidate, state, datetime.now(UTC))
    stopped()
    record(
        state / "cutover-attempt.json",
        {
            "candidate": candidate,
            "packet_sha256": sha(packet_path),
            "utc": datetime.now(UTC).isoformat(),
        },
    )
    if route is not None:
        front_route(route, apply=True)
        public_health(candidate)
        verify_public(documents)
    decision(packet, candidate, state, datetime.now(UTC))
    stopped()
    subprocess.run(remote, input=b"apply = True\n" + source, check=True, timeout=600)
    public_health(candidate, live=True)
    record(
        state / "cutover-observed.json",
        {"candidate": candidate, "mode": "live", "utc": datetime.now(UTC).isoformat()},
    )
