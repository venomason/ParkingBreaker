"""Replay a sealed object backup with real CMS and simulated Cloud Storage."""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import encrypted_backup_object as object_backup
import pytest
from parkingbreaker import recovery
from parkingbreaker.blob_store import LocalBlobStore
from parkingbreaker.health_service import _last_off_host_replica
from parkingbreaker.transaction_store import SqliteTransactionStore
from parkingbreaker.workspace import Workspace
from test_blob_store import png
from test_submission_coordinator import prepared

PREFIX = "gs://synthetic-parkingbreaker-recovery/backup"
PROJECT = "offline-parkingbreaker"
PROJECT_NUMBER = "112233445566"
MAX_BYTES = 8 << 20
PHOTO = png()
OWNER = "synthetic-owner"


class ObjectStorage:
    def __init__(self, *, lose_upload_response: bool = False) -> None:
        self.lose_upload_response = lose_upload_response
        self.destination_project = PROJECT_NUMBER
        self.public_access = "enforced"
        self.generation = "1760000000000001"
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[str, ...]] = []
        self.created = 0

    def __call__(self, project: str, *args: str, output: Path | None = None) -> bytes:
        assert project == PROJECT
        self.calls.append(args)
        if args[:2] == ("buckets", "describe"):
            return json.dumps(
                {
                    "projectNumber": self.destination_project,
                    "iamConfiguration": {
                        "publicAccessPrevention": self.public_access,
                        "uniformBucketLevelAccess": {"enabled": True},
                    },
                }
            ).encode()
        if args[0] == "cp":
            assert args[-1] == "--if-generation-match=0"
            if args[2] in self.objects:
                raise subprocess.CalledProcessError(1, args)
            self.objects[args[2]] = Path(args[1]).read_bytes()
            self.created += 1
            if self.lose_upload_response:
                raise subprocess.TimeoutExpired(args, 120)
            return b""
        if args[:2] == ("objects", "describe"):
            return json.dumps(
                {"size": str(len(self.objects[args[2]])), "generation": self.generation}
            ).encode()
        assert args[0] == "cat"
        assert output is not None
        uri, generation = args[1].rsplit("#", 1)
        assert generation == self.generation
        assert args[2] == f"--range=0-{len(self.objects[uri]) - 1}"
        output.write_bytes(self.objects[uri])
        return b""


@pytest.fixture
def setup(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    cert, key = tmp_path / "recipient.pem", tmp_path / "recipient.key"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=Local synthetic recovery",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    authority = tmp_path / "authority"
    authority.mkdir()
    ref = LocalBlobStore(authority / "photos").put(OWNER, PHOTO)
    with SqliteTransactionStore(authority / recovery.DATABASE) as store:
        prepared(store)
        store.save_workspace(
            "synthetic-workspace",
            Workspace(position="Fictional driver statement", photo_refs=(ref,)),
            datetime.now(UTC),
        )
        bundle = tmp_path / "snapshot"
        recovery.backup(authority, bundle)
    return bundle, tmp_path / "staged", cert, key


@pytest.mark.parametrize(
    "lost", [False, True], ids=["confirmed", "accepted-response-lost"]
)
def test_same_generation_restores_an_exact_copy(
    setup: tuple[Path, Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lost: bool,
) -> None:
    bundle, stage, cert, key = setup
    storage = ObjectStorage(lose_upload_response=lost)
    monkeypatch.setattr(object_backup, "_gcloud", storage)
    seal = object_backup.seal_backup(
        bundle, stage, cert, PREFIX, PROJECT_NUMBER, MAX_BYTES
    )
    assert not storage.calls
    assert not (bundle / recovery.OFF_HOST_RECEIPT).exists()
    receipt = object_backup.publish_backup(stage, PROJECT)
    assert receipt == object_backup.publish_backup(stage, PROJECT)
    assert receipt["generation"] == storage.generation
    assert storage.created == 1
    assert sum(row[0] == "cp" for row in storage.calls) == 1
    assert json.loads((stage / object_backup.RECEIPT).read_bytes()) == receipt
    downloaded = tmp_path / "download.cms"
    downloaded.write_bytes(storage.objects[seal["object_uri"]])
    assert b"Fictional driver statement" not in downloaded.read_bytes()
    destination = tmp_path / "isolated-restore"
    report = object_backup.restore_copy(downloaded, receipt, cert, key, destination)
    assert report["records_match"]
    assert report["artifacts_match"]
    assert (destination / recovery.QUARANTINE).is_file()
    with SqliteTransactionStore(destination / recovery.DATABASE) as database:
        restored = database.get_workspace("synthetic-workspace")
        assert restored is not None
        assert restored.workspace.position == "Fictional driver statement"
        assert len(restored.workspace.photo_refs) == 1
        assert (
            LocalBlobStore(destination / "photos").get(
                OWNER, restored.workspace.photo_refs[0]
            )
            == PHOTO
        )
    pdfs = list((bundle / "pdfs").glob("*.pdf"))
    assert len(pdfs) == 1
    assert (destination / "pdfs" / pdfs[0].name).read_bytes() == pdfs[0].read_bytes()


@pytest.mark.parametrize(
    "defect", ["public", "other-project", "different-object", "corrupt-local"]
)
def test_unverified_objects_do_not_get_success_receipts(
    setup: tuple[Path, Path, Path, Path], monkeypatch: pytest.MonkeyPatch, defect: str
) -> None:
    bundle, stage, cert, _key = setup
    sealed = object_backup.seal_backup(
        bundle, stage, cert, PREFIX, PROJECT_NUMBER, MAX_BYTES
    )
    storage = ObjectStorage()
    monkeypatch.setattr(object_backup, "_gcloud", storage)
    if defect == "public":
        storage.public_access = "inherited"
    elif defect == "other-project":
        storage.destination_project = "999999999999"
    elif defect == "different-object":
        storage.objects[sealed["object_uri"]] = bytes(sealed["ciphertext_bytes"])
    else:
        (stage / object_backup.PAYLOAD).write_bytes(bytes(sealed["ciphertext_bytes"]))

    with pytest.raises(ValueError, match="project and private-access|sealed bytes"):
        object_backup.publish_backup(stage, PROJECT)
    assert storage.created == 0
    assert sum(row[0] == "cp" for row in storage.calls) == int(
        defect == "different-object"
    )
    assert not (stage / object_backup.RECEIPT).exists()
    assert not (bundle / recovery.OFF_HOST_RECEIPT).exists()


def test_unreadable_original_upload_can_retry_same_seal(
    setup: tuple[Path, Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle, stage, cert, _key = setup
    sealed = object_backup.seal_backup(
        bundle, stage, cert, PREFIX, PROJECT_NUMBER, MAX_BYTES
    )
    storage = ObjectStorage(lose_upload_response=True)

    def failed_readback(project: str, *args: str, output: Path | None = None) -> bytes:
        if args[0] == "cat":
            raise subprocess.TimeoutExpired(args, 120)
        return storage(project, *args, output=output)

    monkeypatch.setattr(object_backup, "_gcloud", failed_readback)
    with pytest.raises(subprocess.TimeoutExpired):
        object_backup.publish_backup(stage, PROJECT)
    assert not (stage / object_backup.RECEIPT).exists()
    assert storage.created == 1
    monkeypatch.setattr(object_backup, "_gcloud", storage)
    assert (
        object_backup.publish_backup(stage, PROJECT)["object_uri"]
        == sealed["object_uri"]
    )
    assert storage.created == 1


def test_small_bound_refuses_before_any_object_can_be_sealed(
    setup: tuple[Path, Path, Path, Path],
) -> None:
    bundle, stage, cert, _key = setup
    with pytest.raises(ValueError, match="approved size limit"):
        object_backup.seal_backup(bundle, stage, cert, PREFIX, PROJECT_NUMBER, 16)
    assert not stage.exists()


def test_scheduled_backup_credits_the_original_snapshot_only_after_readback(
    setup: tuple[Path, Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle, stage, cert, _key = setup
    stage.parent.chmod(0o700)
    storage = ObjectStorage(lose_upload_response=True)

    def failed_readback(project: str, *args: str, output: Path | None = None) -> bytes:
        if args[0] == "cat":
            raise subprocess.TimeoutExpired(args, 120)
        return storage(project, *args, output=output)

    monkeypatch.setattr(object_backup, "_gcloud", failed_readback)
    with pytest.raises(subprocess.TimeoutExpired):
        object_backup.replicate_backup(
            bundle, stage, cert, PREFIX, PROJECT_NUMBER, PROJECT, MAX_BYTES
        )
    assert storage.created == 1
    assert _last_off_host_replica(bundle.parent, datetime.now(UTC)) is None
    assert not (bundle / recovery.OFF_HOST_RECEIPT).exists()
    assert not (stage / object_backup.RECEIPT).exists()

    monkeypatch.setattr(object_backup, "_gcloud", storage)
    result = object_backup.replicate_backup(
        bundle, stage, cert, PREFIX, PROJECT_NUMBER, PROJECT, MAX_BYTES
    )
    assert result == object_backup.replicate_backup(
        bundle, stage, cert, PREFIX, PROJECT_NUMBER, PROJECT, MAX_BYTES
    )
    at = datetime.fromisoformat((bundle / recovery.SNAPSHOT_TIME).read_text())
    assert _last_off_host_replica(bundle.parent, datetime.now(UTC)) == at
    assert storage.created == 1
    receipt = (bundle / recovery.OFF_HOST_RECEIPT).stat()
    manifest = (bundle / "manifest.json").stat()
    assert (receipt.st_uid, receipt.st_gid, receipt.st_mode & 0o777) == (
        manifest.st_uid,
        manifest.st_gid,
        0o600,
    )


def test_changed_source_after_readback_never_refreshes_monitor(
    setup: tuple[Path, Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle, stage, cert, _key = setup
    stage.parent.chmod(0o700)
    storage = ObjectStorage()

    def changed_after_readback(
        project: str, *args: str, output: Path | None = None
    ) -> bytes:
        result = storage(project, *args, output=output)
        if args[0] == "cat":
            with (bundle / recovery.DATABASE).open("ab") as changed:
                changed.write(b"corrupt after sealing")
        return result

    monkeypatch.setattr(object_backup, "_gcloud", changed_after_readback)
    with pytest.raises(ValueError, match="database hash mismatch"):
        object_backup.replicate_backup(
            bundle, stage, cert, PREFIX, PROJECT_NUMBER, PROJECT, MAX_BYTES
        )
    assert (stage / object_backup.RECEIPT).is_file()
    assert _last_off_host_replica(bundle.parent, datetime.now(UTC)) is None
