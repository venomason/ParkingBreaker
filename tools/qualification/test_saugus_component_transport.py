"""Loss and resume controls for the private archived extraction, without external calls."""

import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
import saugus_component_transport as transfer


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    archive = tmp_path / "archive"
    archive.mkdir()
    operations = tmp_path / "state"
    operations.mkdir()
    volume = tmp_path / "volume"
    wire = b'{"model":"synthetic","messages":[]}'
    for name, value in (
        ("RUNS", tmp_path / "runs"),
        ("ARCHIVE", archive),
        ("OPERATIONS", operations),
        ("REQUEST_SHA", transfer.sha(wire)),
    ):
        monkeypatch.setattr(transfer, name, value)
    (archive / "component-request.private.json").write_bytes(wire)
    prior = tmp_path / "first.reserved"
    prior.write_bytes(b"independent first reservation")
    monkeypatch.setattr(transfer, "PRIOR", prior)
    monkeypatch.setattr(transfer, "PRIOR_SHA", transfer.sha(prior.read_bytes()))
    consent = archive.parent / "owner-approval.json"
    consent.write_text(json.dumps(transfer.expected_approval()))
    consent.chmod(0o600)
    raw = '{"object":"chat.completion","choices":[{"message":{"content":"fictional"}}]}'
    client = Mock()
    client.return_value.model_dump_json.return_value = raw
    return volume, wire, client, raw.encode()


@pytest.mark.parametrize(
    "loss", ["before_remote_start", "after_completion", "import_interrupted"]
)
def test_recovery_of_only_the_reserved_request(fixture, monkeypatch, loss):
    volume, wire, client, body = fixture
    actions = []

    def interrupted(action, data=None):
        actions.append(action)
        if action == "stage":
            transfer.stage(volume, data)
        elif action == "work":
            if loss != "before_remote_start":
                transfer.work(volume, client)
            raise ConnectionError("connection lost")
        else:
            assert action == "fetch"
            return json.dumps(transfer.fetch(volume)).encode()

    monkeypatch.setattr(transfer, "ssh", interrupted)
    with pytest.raises(ConnectionError):
        transfer.local("run")
    with pytest.raises(RuntimeError, match="allocated"):
        transfer.local("run")
    assert actions == ["stage", "work"]
    if loss == "before_remote_start":
        with pytest.raises(RuntimeError, match="No saved guest reply"):
            transfer.local("recover")
        client.assert_not_called()
        assert not (transfer.ARCHIVE / "component-reply.private.json").exists()
        return
    if loss == "import_interrupted":
        (transfer.ARCHIVE / "component-reply.private.json").write_bytes(body)
    transfer.local("recover")
    transfer.local("recover")
    assert actions == ["stage", "work", "fetch", "fetch"]
    client.assert_called_once_with(json.loads(wire))
    assert (transfer.ARCHIVE / "component-reply.private.json").read_bytes() == body
    assert json.loads((transfer.ARCHIVE / "component-durable-call.json").read_bytes())[
        "reply_sha256"
    ] == transfer.sha(body)
    assert (volume / "result.json").stat().st_mode & 0o077 == 0


def test_unknown_provider_outcome_refuses_second_attempt(fixture):
    volume, wire, client, _ = fixture
    transfer.stage(volume, wire)
    client.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        transfer.work(volume, client)
    assert transfer.fetch(volume)["state"] == "original_provider_error"
    assert transfer.fetch(volume)["http_status"] is None
    with pytest.raises(FileExistsError):
        transfer.work(volume, client)
    client.assert_called_once()


def test_concurrent_workers_send_only_once(fixture):
    volume, wire, client, _ = fixture
    transfer.stage(volume, wire)

    def start():
        try:
            transfer.work(volume, client)
            return True
        except FileExistsError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(f.result() for f in [pool.submit(start), pool.submit(start)]) == [
            False,
            True,
        ]
    client.assert_called_once()


@pytest.mark.parametrize(
    "field", ["allocation", "request_sha256", "reply_sha256", "body"]
)
def test_wrong_checkpoint_cannot_replace_evidence(fixture, field):
    volume, wire, client, _ = fixture
    transfer.stage(volume, wire)
    transfer.work(volume, client)
    value = transfer.fetch(volume)
    value[field] = "wrong"
    with pytest.raises(ValueError):
        transfer.import_checkpoint(value)
    assert not (transfer.ARCHIVE / "component-reply.private.json").exists()


def test_unrecognized_request_stops_before_contact(fixture, monkeypatch):
    (transfer.ARCHIVE / "component-request.private.json").write_bytes(b"changed")
    remote = Mock()
    monkeypatch.setattr(transfer, "ssh", remote)
    with pytest.raises(ValueError, match="Wrong archived request"):
        transfer.local("run")
    remote.assert_not_called()


@pytest.mark.parametrize(
    "issue", ["missing", "wrong_project_allocation", "original_changed"]
)
def test_first_attempt_cannot_authorize_a_replacement(fixture, monkeypatch, issue):
    approval = transfer.ARCHIVE.parent / "owner-approval.json"
    if issue == "missing":
        approval.unlink()
    elif issue == "original_changed":
        transfer.PRIOR.write_bytes(b"changed")
    else:
        approval.write_text(
            json.dumps({**transfer.expected_approval(), "allocation": "first"})
        )
    remote = Mock()
    monkeypatch.setattr(transfer, "ssh", remote)
    with pytest.raises(RuntimeError, match="approval"):
        transfer.local("run")
    remote.assert_not_called()
    assert not (transfer.ARCHIVE / transfer.RESERVATION).exists()


def test_unscorable_completion_is_saved_before_validation(fixture):
    volume, wire, client, _ = fixture
    transfer.stage(volume, wire)
    raw = '{"object":"chat.completion","choices":[]}'
    client.return_value.model_dump_json.return_value = raw
    transfer.work(volume, client)
    with pytest.raises(ValueError, match="incomplete"):
        transfer.import_checkpoint(transfer.fetch(volume))
    assert (transfer.ARCHIVE / "component-reply.private.json").read_text() == raw
    assert not (transfer.ARCHIVE / "component-durable-call.json").exists()
    with pytest.raises(FileExistsError):
        transfer.work(volume, client)
    client.assert_called_once()
