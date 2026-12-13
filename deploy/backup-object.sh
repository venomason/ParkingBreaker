#!/usr/bin/env bash
# Off-host encrypted backup for the private-VM topology.
#
# The sanctioned deploy/backup.sh drives `docker compose exec api`, so it needs a
# compose-managed API. This host runs the API as a plain container, so this script
# performs the same three steps with the same reviewed code:
#
#   1. snapshot  - parkingbreaker.recovery_cli backup, inside the running API
#                  container, writing the verified bundle to /data/recovery/<name>
#   2. seal      - tools/qualification/encrypted_backup_object.py seal, encrypting
#                  the bundle to the recipient certificate (AES-256-GCM CMS)
#   3. publish   - the same tool publishes the ciphertext to the private bucket
#                  and writes the generation-pinned receipt
#
# The private key never reaches this host: only the public recipient certificate
# is installed here, and the host cannot read the staged ciphertext or the bundle.
#
# No implicit deletion or retention: every bundle and every staged ciphertext stays
# until an operator removes it. A failed run appends one line to the alert file and
# never removes an earlier one.
set -uo pipefail

: "${PB_RELEASE:?release directory required}"
: "${PB_ENV_FILE:?api env file required}"
: "${PB_DATA_PATH:?regional disk mount required}"
: "${PB_OBJECT_BACKUP_PYTHON:?absolute interpreter with locked backend dependencies required}"
: "${PB_OBJECT_BACKUP_STAGE:?absolute root-owned 0700 staging directory required}"
: "${PB_OBJECT_BACKUP_CERT:?absolute recipient certificate path required}"
: "${PB_OBJECT_BACKUP_PREFIX:?exact private gs://bucket/prefix required}"
: "${PB_OBJECT_BACKUP_BUCKET_PROJECT:?numeric project number of the receiver required}"
: "${PB_OBJECT_BACKUP_PROJECT:?explicit project for the host Cloud SDK identity required}"
: "${PB_OBJECT_BACKUP_MAX_BYTES:?approved per-snapshot byte ceiling required}"

PB_API_CONTAINER=${PB_API_CONTAINER:-pb-api}
PB_BACKUP_IMAGE=${PB_BACKUP_IMAGE:?pinned backend image required}
PB_GCLOUD_SDK=${PB_GCLOUD_SDK:?absolute Cloud SDK mount path required}
PB_GCLOUD_STATE=${PB_GCLOUD_STATE:?absolute Cloud SDK state path required}

log() { printf '{"event":"%s"}\n' "$1" >&2; }

# shellcheck disable=SC2329  # invoked indirectly through the EXIT trap below
failed() {
  result=$?
  if (( result != 0 )); then
    printf '{"event":"backup_job_failed"}\n' >&2
    owner=()
    if (( EUID == 0 )); then owner=(-o 10001 -g 10001); fi
    install -d -m 0700 "${owner[@]}" "$PB_DATA_PATH/recovery"
    printf '{"event":"backup_job_failed"}\n' >> "$PB_DATA_PATH/recovery/recovery-alerts.jsonl"
    if (( EUID == 0 )); then chown 10001:10001 "$PB_DATA_PATH/recovery/recovery-alerts.jsonl"; fi
  fi
  exit "$result"
}
trap failed EXIT

# The bundle and the staged ciphertext are both under the data path, so the staged
# copy is on the same qualified disk as the source it protects.
name="scheduled-$(date -u +%Y%m%dT%H%M%SZ)-$$"
bundle="$PB_DATA_PATH/recovery/$name"
stage="$PB_OBJECT_BACKUP_STAGE/$name"

install -d -m 0700 -o root -g root "$PB_OBJECT_BACKUP_STAGE"

# 1. Verified snapshot, taken by the running application itself.
docker exec "$PB_API_CONTAINER" \
  python -m parkingbreaker.recovery_cli backup --data /data --output "/data/recovery/$name" \
  > /dev/null || { log "backup_snapshot_failed"; exit 1; }
log "backup_snapshot_taken"

# 2+3. Seal and publish. The Cloud SDK and its state come from the host, so the
#      container authenticates as the host's service account.
docker run --rm --network host --user 0:0 \
  -v "$PB_GCLOUD_SDK:$PB_GCLOUD_SDK:ro" \
  -v "$PB_GCLOUD_STATE:$PB_GCLOUD_STATE:ro" \
  -v "$PB_RELEASE/tools:/tools:ro" \
  -v "$PB_DATA_PATH:$PB_DATA_PATH" \
  -v "$PB_OBJECT_BACKUP_STAGE:$PB_OBJECT_BACKUP_STAGE" \
  -v "$PB_OBJECT_BACKUP_CERT:$PB_OBJECT_BACKUP_CERT:ro" \
  -w /app/backend \
  -e PATH="$(dirname "$PB_OBJECT_BACKUP_PYTHON"):$PB_GCLOUD_SDK/current/bin:/usr/local/bin:/usr/bin:/bin" \
  -e PYTHONPATH=/app/backend/src \
  -e HOME=/tmp/pb-cloud-sdk-home \
  "$PB_BACKUP_IMAGE" \
  sh -ec "
    mkdir -p \"\$HOME\"
    python /tools/qualification/encrypted_backup_object.py seal \
      '$bundle' '$stage' '$PB_OBJECT_BACKUP_CERT' \
      '$PB_OBJECT_BACKUP_PREFIX' '$PB_OBJECT_BACKUP_BUCKET_PROJECT' \
      '$PB_OBJECT_BACKUP_MAX_BYTES'
    python /tools/qualification/encrypted_backup_object.py publish \
      '$stage' '$PB_OBJECT_BACKUP_PROJECT'
  " || { log "backup_publish_failed"; exit 1; }

log "backup_published"
exit 0
