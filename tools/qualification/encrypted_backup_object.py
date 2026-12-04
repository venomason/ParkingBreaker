"""Publish a sealed recovery bundle to an approved private Cloud Storage prefix."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from stat import S_IMODE
from typing import TypedDict, cast

from parkingbreaker import recovery

PAYLOAD = "backup.cms"
SEAL = "seal.json"
RECEIPT = "object-receipt.json"
PREFIX = re.compile(
    r"gs://([a-z0-9][a-z0-9.-]{1,61}[a-z0-9])/([A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*)"
)
GENERATION = re.compile(r"[1-9][0-9]{0,19}")


class Seal(TypedDict):
    object_uri: str
    bucket_project: str
    manifest_sha256: str
    snapshot_at: str
    certificate_sha256: str
    ciphertext_sha256: str
    ciphertext_bytes: int
    max_bytes: int


class Receipt(Seal):
    generation: str


class ReplicaReceipt(TypedDict):
    snapshot_at: str
    manifest_sha256: str


def _digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _record(
    path: Path,
    data: Seal | Receipt | ReplicaReceipt,
    *,
    owner: tuple[int, int] | None = None,
) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        staged = Path(output.name)
        try:
            output.write(json.dumps(data, sort_keys=True).encode())
            output.flush()
            if owner is not None:
                metadata = os.fstat(output.fileno())
                if owner != (metadata.st_uid, metadata.st_gid):
                    os.fchown(output.fileno(), *owner)
            os.fsync(output.fileno())
            try:
                os.link(staged, path)
            except FileExistsError:
                if (
                    path.is_symlink()
                    or not path.is_file()
                    or json.loads(path.read_bytes()) != data
                ):
                    raise ValueError("conflicting backup record") from None
            recovery._sync_dir(path.parent)
        finally:
            staged.unlink(missing_ok=True)


def _snapshot_files(bundle: Path, manifest: recovery.Manifest) -> list[Path]:
    names = [
        recovery.DATABASE,
        "COMPLETE",
        "manifest.json",
        recovery.SNAPSHOT_TIME,
        *manifest["artifacts"],
    ]
    files = [bundle / name for name in names]
    if any(not path.is_file() or path.resolve() != path for path in files):
        raise ValueError("the sealed recovery bundle must contain regular files")
    return files


def seal_backup(
    bundle: Path,
    stage: Path,
    cert: Path,
    prefix: str,
    bucket_project: str,
    max_bytes: int,
) -> Seal:
    if (
        PREFIX.fullmatch(prefix) is None
        or not bucket_project.isascii()
        or not bucket_project.isdecimal()
    ):
        raise ValueError(
            "use an exact private bucket prefix and its owning project number"
        )
    if max_bytes <= 0:
        raise ValueError("a positive approved size limit is required")
    if bundle.is_symlink() or cert.is_symlink() or not cert.is_file():
        raise ValueError(
            "use a regular recipient certificate and verified backup directory"
        )
    bundle = bundle.resolve()
    stage = stage.absolute()
    if stage.resolve().is_relative_to(bundle) or stage.exists():
        raise ValueError("use a new staging directory outside the backup bundle")
    manifest = recovery.verify(bundle)
    files = _snapshot_files(bundle, manifest)
    snapshot_at = (bundle / recovery.SNAPSHOT_TIME).read_text()
    timestamp = datetime.fromisoformat(snapshot_at)
    if timestamp.utcoffset() != UTC.utcoffset(None) or timestamp > datetime.now(UTC):
        raise ValueError("invalid snapshot timestamp")
    needed = sum(path.stat().st_size for path in files)
    if needed > max_bytes:
        raise ValueError("snapshot exceeds the approved size limit")
    if (
        shutil.disk_usage(stage.parent).free
        < 3 * max_bytes + recovery.DEFAULT_RESERVE_BYTES
    ):
        raise ValueError(
            "insufficient staging space for encrypted backup and verification"
        )
    manifest_digest = _digest(bundle / "manifest.json")
    cert_digest = _digest(cert)
    stage.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=stage) as temporary:
        archive = Path(temporary) / "backup.tar.gz"
        with tarfile.open(archive, "w:gz") as packed:
            for path in files:
                packed.add(
                    path, arcname=path.relative_to(bundle).as_posix(), recursive=False
                )
        cipher = stage / PAYLOAD
        subprocess.run(
            [
                "openssl",
                "cms",
                "-encrypt",
                "-binary",
                "-outform",
                "DER",
                "-aes-256-gcm",
                "-recip",
                str(cert),
                "-in",
                str(archive),
                "-out",
                str(cipher),
            ],
            check=True,
            timeout=120,
        )
    cipher_size = cipher.stat().st_size
    if not 0 < cipher_size <= max_bytes:
        raise ValueError("encrypted snapshot exceeds the approved size limit")
    with cipher.open("rb") as source:
        os.fsync(source.fileno())
    digest = _digest(cipher)
    sealed: Seal = {
        "object_uri": f"{prefix}/{timestamp.strftime('%Y%m%dT%H%M%S')}-{manifest_digest}.cms",
        "bucket_project": bucket_project,
        "manifest_sha256": manifest_digest,
        "snapshot_at": snapshot_at,
        "certificate_sha256": cert_digest,
        "ciphertext_sha256": digest,
        "ciphertext_bytes": cipher_size,
        "max_bytes": max_bytes,
    }
    _record(stage / SEAL, sealed)
    return sealed


def _gcloud(project: str, *args: str, output: Path | None = None) -> bytes:
    command = ["gcloud", "storage", *args, "--project=" + project, "--quiet"]
    if output is not None:
        with output.open("xb") as target:
            subprocess.run(
                command,
                stdout=target,
                stderr=subprocess.DEVNULL,
                check=True,
                timeout=120,
            )
        return b""
    return subprocess.run(command, capture_output=True, check=True, timeout=120).stdout


def _check_ciphertext(cipher: Path, sealed: Seal) -> None:
    if (
        cipher.is_symlink()
        or not cipher.is_file()
        or not 0
        < cipher.stat().st_size
        == sealed["ciphertext_bytes"]
        <= sealed["max_bytes"]
        or _digest(cipher) != sealed["ciphertext_sha256"]
    ):
        raise ValueError("encrypted backup does not match the sealed bytes")


def publish_backup(stage: Path, project: str) -> Receipt:
    sealed = cast(Seal, json.loads((stage / SEAL).read_bytes()))
    uri = sealed["object_uri"]
    prefix = PREFIX.fullmatch(uri.rsplit("/", 1)[0])
    if (
        prefix is None
        or re.fullmatch(r"[A-Za-z0-9-]+\.cms", uri.rsplit("/", 1)[1]) is None
    ):
        raise ValueError("invalid sealed destination")
    cipher = stage / PAYLOAD
    _check_ciphertext(cipher, sealed)
    bucket = json.loads(
        _gcloud(
            project,
            "buckets",
            "describe",
            f"gs://{prefix[1]}",
            "--raw",
            "--format=json",
        )
    )
    access = bucket.get("iamConfiguration", {})
    if (
        str(bucket.get("projectNumber")) != sealed["bucket_project"]
        or access.get("publicAccessPrevention") != "enforced"
        or access.get("uniformBucketLevelAccess", {}).get("enabled") is not True
    ):
        raise ValueError(
            "backup destination failed the project and private-access checks"
        )

    receipt_path = stage / RECEIPT
    if receipt_path.exists():
        saved = cast(dict[str, object], json.loads(receipt_path.read_bytes()))
        generation = saved.pop("generation", None)
        if saved != sealed or not isinstance(generation, str):
            raise ValueError("existing upload receipt differs from the sealed backup")
    else:
        try:
            _gcloud(project, "cp", str(cipher), uri, "--if-generation-match=0")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            # The response may have been lost after the provider committed the object.
            # Only a matching readback can settle this attempt.
            pass
        obj = json.loads(
            _gcloud(project, "objects", "describe", uri, "--raw", "--format=json")
        )
        generation = str(obj.get("generation"))
        if int(obj["size"]) != sealed["ciphertext_bytes"]:
            raise ValueError("remote generation has a different size")
    if GENERATION.fullmatch(generation) is None:
        raise ValueError("remote backup lacks a usable object generation")
    with tempfile.TemporaryDirectory(dir=stage) as temporary:
        downloaded = Path(temporary) / PAYLOAD
        _gcloud(
            project,
            "cat",
            f"{uri}#{generation}",
            f"--range=0-{sealed['ciphertext_bytes'] - 1}",
            output=downloaded,
        )
        _check_ciphertext(downloaded, sealed)
    receipt: Receipt = {**sealed, "generation": generation}
    _record(receipt_path, receipt)
    return receipt


def replicate_backup(
    bundle: Path,
    stage: Path,
    cert: Path,
    prefix: str,
    bucket_project: str,
    project: str,
    max_bytes: int,
) -> Receipt:
    """Publish one exact scheduled snapshot and expose its age to the existing monitor."""
    parent = stage.parent
    metadata = parent.stat()
    if (
        parent.resolve() != parent.absolute()
        or metadata.st_uid != os.geteuid()
        or S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ValueError("backup staging requires a private operator-owned directory")
    if bundle.is_symlink() or cert.is_symlink() or not cert.is_file():
        raise ValueError(
            "use a regular recipient certificate and verified backup directory"
        )
    if stage.is_symlink() or stage.resolve().is_relative_to(bundle.resolve()):
        raise ValueError(
            "backup staging must be outside the snapshot and use a regular directory"
        )
    if stage.exists():
        recovery.verify(bundle)
        sealed = cast(Seal, json.loads((stage / SEAL).read_bytes()))
        if (
            sealed["manifest_sha256"] != _digest(bundle / "manifest.json")
            or sealed["snapshot_at"] != (bundle / recovery.SNAPSHOT_TIME).read_text()
            or sealed["certificate_sha256"] != _digest(cert)
            or sealed["object_uri"].rsplit("/", 1)[0] != prefix
            or sealed["bucket_project"] != bucket_project
            or sealed["max_bytes"] != max_bytes
        ):
            raise ValueError(
                "existing stage belongs to a different backup or destination"
            )
    else:
        seal_backup(bundle, stage, cert, prefix, bucket_project, max_bytes)
    receipt = publish_backup(stage, project)
    if (
        bundle.is_symlink()
        or receipt["manifest_sha256"] != _digest(bundle / "manifest.json")
        or receipt["snapshot_at"] != (bundle / recovery.SNAPSHOT_TIME).read_text()
    ):
        raise ValueError("source snapshot changed during publication")
    recovery.verify(bundle)
    source = (bundle / "manifest.json").stat()
    _record(
        bundle / recovery.OFF_HOST_RECEIPT,
        {
            "snapshot_at": receipt["snapshot_at"],
            "manifest_sha256": receipt["manifest_sha256"],
        },
        owner=(source.st_uid, source.st_gid),
    )
    return receipt


def restore_copy(
    ciphertext: Path, receipt: Receipt, cert: Path, key: Path, output: Path
) -> recovery.RestoreReport:
    _check_ciphertext(ciphertext, receipt)
    if _digest(cert) != receipt["certificate_sha256"]:
        raise ValueError("restore certificate differs from the sealed recipient")
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        root = Path(temporary)
        archive = root / "backup.tar.gz"
        subprocess.run(
            [
                "openssl",
                "cms",
                "-decrypt",
                "-binary",
                "-inform",
                "DER",
                "-recip",
                str(cert),
                "-inkey",
                str(key),
                "-in",
                str(ciphertext),
                "-out",
                str(archive),
            ],
            check=True,
            timeout=120,
        )
        with tarfile.open(archive, "r:gz") as packed:
            names: set[str] = set()
            expanded = 0
            for entry in packed:
                relative = PurePosixPath(entry.name)
                expanded += entry.size
                if (
                    not entry.isfile()
                    or relative.is_absolute()
                    or ".." in relative.parts
                    or entry.name in names
                    or expanded > receipt["max_bytes"]
                ):
                    raise ValueError("invalid member in the encrypted recovery archive")
                names.add(entry.name)
                packed.extract(entry, root / "bundle", filter="data")
        bundle = root / "bundle"
        if (
            _digest(bundle / "manifest.json") != receipt["manifest_sha256"]
            or (bundle / recovery.SNAPSHOT_TIME).read_text() != receipt["snapshot_at"]
        ):
            raise ValueError("decrypted backup differs from the verified snapshot")
        return recovery.restore(bundle, output)


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    seal = actions.add_parser("seal")
    seal.add_argument("bundle", type=Path)
    seal.add_argument("stage", type=Path)
    seal.add_argument("certificate", type=Path)
    seal.add_argument("prefix")
    seal.add_argument("bucket_project")
    seal.add_argument("max_bytes", type=int)
    publish = actions.add_parser("publish")
    publish.add_argument("stage", type=Path)
    publish.add_argument("project")
    replicate = actions.add_parser("replicate")
    replicate.add_argument("bundle", type=Path)
    replicate.add_argument("stage", type=Path)
    replicate.add_argument("certificate", type=Path)
    replicate.add_argument("prefix")
    replicate.add_argument("bucket_project")
    replicate.add_argument("project")
    replicate.add_argument("max_bytes", type=int)
    restore = actions.add_parser("restore")
    restore.add_argument("ciphertext", type=Path)
    restore.add_argument("receipt", type=Path)
    restore.add_argument("certificate", type=Path)
    restore.add_argument("private_key", type=Path)
    restore.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "seal":
        seal_backup(
            args.bundle,
            args.stage,
            args.certificate,
            args.prefix,
            args.bucket_project,
            args.max_bytes,
        )
    elif args.action == "publish":
        publish_backup(args.stage, args.project)
    elif args.action == "replicate":
        replicate_backup(
            args.bundle,
            args.stage,
            args.certificate,
            args.prefix,
            args.bucket_project,
            args.project,
            args.max_bytes,
        )
    else:
        receipt = cast(Receipt, json.loads(args.receipt.read_bytes()))
        restore_copy(
            args.ciphertext, receipt, args.certificate, args.private_key, args.output
        )


if __name__ == "__main__":
    main()
