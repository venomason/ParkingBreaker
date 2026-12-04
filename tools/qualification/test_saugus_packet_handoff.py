"""Replay the Saugus API packet against the sealed browser packet inspection."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, date, datetime, time, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

import pytest
from httpx2 import ASGITransport, AsyncClient
from parkingbreaker.api.app import create_app
from parkingbreaker.mail_request import envelope_sha256
from parkingbreaker.transaction_store import SqliteTransactionStore
from test_case_service import ALICE, WORKER
from test_saugus_and_prehold_checkout import _build_saugus_checkout, _saugus_intake

OPERATOR = "620c9a57e0603e78c83b4cd2231478e2fbe4f83d"
MANIFEST = "af9bd170c0803c70be26380cb0d0d4bb14ab583705e39e00a2aad789e6e1ee1f"
STORY = "The meter display showed time remaining when I parked."


@pytest.fixture
def inspection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[ModuleType, Path]:
    location = os.environ.get("PB_SAUGUS_PACKET_RUNNER")
    if not location:
        pytest.skip(
            "Set PB_SAUGUS_PACKET_RUNNER to the sealed Saugus comparison runner."
        )
    sealed = Path(location)
    manifest = (sealed / "preflight-evidence.sha256").read_bytes()
    assert hashlib.sha256(manifest).hexdigest() == MANIFEST
    digests = {
        path: digest
        for digest, path in (line.split() for line in manifest.decode().splitlines())
    }
    for name in ("packet-inspect.py", "source-proof.json"):
        original = sealed / name
        assert hashlib.sha256(original.read_bytes()).hexdigest() == digests[name]
        shutil.copyfile(original, tmp_path / name)
    fixture = tmp_path / "owner-fixture"
    fixture.mkdir()
    for name in ("manifest.json", "front.png", "back.png"):
        shutil.copyfile(sealed / "owner-fixture" / name, fixture / name)

    code = subprocess.check_output(
        ["git", "show", f"{OPERATOR}:tools/qualification/saugus_post_login.py"],
        cwd=Path(__file__).resolve().parents[2],
        timeout=8,
    )
    source = tmp_path / "sealed_saugus_operator.py"
    source.write_bytes(code)
    spec = spec_from_file_location(source.stem, source)
    assert spec is not None and spec.loader is not None
    operator = module_from_spec(spec)
    spec.loader.exec_module(operator)
    monkeypatch.setattr(operator, "RUNNER", tmp_path)
    monkeypatch.setattr(operator, "STATE", tmp_path)
    execute = operator.execute
    monkeypatch.setattr(
        operator,
        "execute",
        lambda *args, **kwargs: execute(*args, cwd=tmp_path, **kwargs),
    )
    monkeypatch.setattr(
        operator,
        "script",
        lambda name: subprocess.run(
            [sys.executable, str(tmp_path / name)], check=True, timeout=30
        ),
    )
    return operator, fixture


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_api_packet_has_both_exact_ticket_sides_and_binds_approval(
    tmp_path: Path, inspection: tuple[ModuleType, Path]
) -> None:
    operator, fixture = inspection
    ticket = json.loads((fixture / "manifest.json").read_bytes())
    assert ticket["fictional"] is True
    now = datetime.combine(
        date.fromisoformat(ticket["issue_date"]), time(18), UTC
    ) + timedelta(days=1)
    service, payments, mail = _build_saugus_checkout(
        tmp_path,
        clock_ref=[now],
        directory_only=True,
        issuer_from_form=True,
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(service)),
            base_url="http://saugus.test",
        ) as api:
            workspace = (
                await api.post(
                    "/workspaces", headers=ALICE, json={"notes": "Synthetic rehearsal"}
                )
            ).json()["workspace_id"]
            photos = []
            for side in ("front", "back"):
                source = (fixture / f"{side}.png").read_bytes()
                assert (
                    hashlib.sha256(source).hexdigest() == ticket["photo_sha256"][side]
                )
                upload = await api.post(
                    f"/workspaces/{workspace}/photos",
                    headers=ALICE,
                    json={
                        "content_type": "image/png",
                        "data_base64": base64.b64encode(source).decode(),
                    },
                )
                assert upload.status_code == 201
                photos.append(upload.json()["photo_ref"])
            intake = _saugus_intake(
                photos[0], citation_number=ticket["ticket"], stage="Initial appeal"
            )
            facts = intake["ticket"]
            assert isinstance(facts, dict)
            facts["issue_date"] = ticket["issue_date"]
            intake["citation_back_photo_ref"] = photos[1]
            intake["customer_position"] = {"statement": STORY}
            result = await api.post(
                f"/workspaces/{workspace}/intake", headers=ALICE, json=intake
            )
            assert result.status_code == 200, result.text
            result = result.json()
            assert result["state"] == "NEEDS_CUSTOMER"
            case = result["case_id"]
            path = f"/cases/{case}"
            owner = await api.post(
                path + "/answers",
                headers=ALICE,
                json={
                    "question_id": "VEHICLE_RELATIONSHIP",
                    "answer": "REGISTERED_OWNER",
                },
            )
            assert owner.json()["question"]["question_id"] == "PRIOR_APPEAL_SUBMITTED", owner.text
            prior = await api.post(
                path + "/answers", headers=ALICE,
                json={"question_id": "PRIOR_APPEAL_SUBMITTED", "answer": False},
            )
            assert prior.json()["state"] == "INTAKE", prior.text
            assert (
                await api.put(path + "/tier", headers=ALICE, json={"tier": "CERTIFIED"})
            ).status_code == 200
            terms = json.loads((tmp_path / "source-proof.json").read_bytes())[
                "paid_terms_version"
            ]
            held = await api.post(
                path + "/authorization",
                headers=ALICE,
                json={
                    "terms_accepted": True,
                    "terms_version": terms,
                    "payment_method_id": "pm_synthetic_packet",
                },
            )
            assert held.status_code == 200, held.text
            for step in ("research", "draft"):
                response = await api.post(
                    "/internal" + path + "/step", headers=WORKER, json={"step_id": step}
                )
                assert response.status_code == 200, response.text
            draft = (await api.get(path + "/draft", headers=ALICE)).json()
            assert STORY in draft["text"]
            adopted = await api.post(
                path + "/adoption",
                headers=ALICE,
                json={"text": draft["text"], "text_sha256": draft["text_sha256"]},
            )
            assert adopted.status_code == 200, adopted.text
            preview = await api.post(
                path + "/packet-preview",
                headers=ALICE,
                json={"adopted_sha256": draft["text_sha256"]},
            )
            assert preview.status_code == 200, preview.text
            preview = preview.json()
            assert preview["page_count"] == 3 and not preview["declarations"]
            pdf = base64.b64decode(preview["pdf_base64"], validate=True)
            assert hashlib.sha256(pdf).hexdigest() == preview["packet_sha256"]
            evidence = tmp_path / "browser.json.evidence"
            evidence.mkdir()
            (evidence / "packet.pdf").write_bytes(pdf)
            binding = {
                name: preview[name] for name in ("packet_sha256", "envelope_sha256")
            }
            (tmp_path / "browser.json").write_text(
                json.dumps(
                    {
                        "events": [
                            {
                                "event": "frozen-preview",
                                "case_id_sha256": hashlib.sha256(
                                    case.encode()
                                ).hexdigest(),
                                **binding,
                            }
                        ]
                    }
                )
            )
            operator.inspect_render()
            inspected = json.loads((tmp_path / "inspected-packet.json").read_bytes())
            assert all(inspected[key] == value for key, value in binding.items())
            request = {
                "adopted_sha256": draft["text_sha256"],
                "affirmations": [],
                **binding,
            }
            intake_record = service._store.get_intake(case)
            assert intake_record is not None and intake_record.case_token is not None
            case_token = intake_record.case_token
            for changed in binding:
                wrong = await api.post(
                    path + "/approval",
                    headers=ALICE,
                    json={**request, changed: "f" * 64},
                )
                assert (
                    wrong.status_code == 409
                    and wrong.json()["detail"] == "packet_preview_mismatch"
                )
                assert (await api.get(path + "/status", headers=ALICE)).json()[
                    "state"
                ] == "AWAITING_ADOPTION"
                assert service._store.get_approval_manifest(case_token, 1) is None
            approved = await api.post(path + "/approval", headers=ALICE, json=request)
            assert approved.status_code == 200 and approved.json()["state"] == "FROZEN"
            assert len(payments.authorizations) == 1 and payments.captures == 0
            assert not mail.calls
    finally:
        service._store.close()
    with SqliteTransactionStore(
        tmp_path / "data" / "parkingbreaker.sqlite"
    ) as reopened:
        manifest = reopened.get_approval_manifest(case_token, 1)
        prepared = reopened.get(case_token, 1)
        assert manifest is not None and prepared is not None
        assert manifest.packet_pdf_sha256 == binding["packet_sha256"]
        assert manifest.envelope_sha256 == binding["envelope_sha256"]
        assert manifest.provider_letter_id is None
        assert prepared.request.pdf == pdf
        assert envelope_sha256(prepared.request) == manifest.envelope_sha256
