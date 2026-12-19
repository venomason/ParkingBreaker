"""Best-effort AI audit logging and immutable articulation approvals.

Neither helper stores prompts, model responses or other raw AI text. AiCall
rows are metadata only; ArticulationRecord rows hold the human-approved
statement plus its hashes and check summary.
"""

import hashlib
import logging

from django.db import transaction

from orders.models import AiCall, ArticulationRecord

logger = logging.getLogger(__name__)


def text_sha256(text):
    if not isinstance(text, str):
        raise ValueError("text must be a string")  # noqa: TRY004 - public helper contract
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def record_ai_call(
    *,
    order=None,
    provider,
    model,
    role,
    status,
    input_tokens=0,
    output_tokens=0,
    cached_tokens=None,
    cost_cents=None,
    duration_ms=None,
):
    """Append one AiCall row. Never raises in a request path; returns None on failure."""
    try:
        call = AiCall(
            order=order,
            provider=provider,
            model=model,
            role=role,
            status=status,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
            cost_cents=cost_cents,
            duration_ms=duration_ms,
        )
        with transaction.atomic():
            call.save()
        return call
    except Exception as exc:  # noqa: BLE001 - best-effort logging never breaks requests
        logger.warning("record_ai_call rejected: %s", type(exc).__name__)
        return None


def save_articulation_record(
    *,
    order,
    revision,
    original_text,
    formalized_text,
    approved_text,
    check_json=None,
    approved_sha256=None,
    original_sha256=None,
    formalized_sha256=None,
    language="en",
    mode="formalize",
):
    """Create one immutable ArticulationRecord, computing missing SHA-256 digests."""
    if check_json is None:
        check_json = {}
    if original_sha256 is None:
        original_sha256 = text_sha256(original_text)
    if formalized_sha256 is None:
        formalized_sha256 = text_sha256(formalized_text) if formalized_text.strip() else ""
    if approved_sha256 is None:
        approved_sha256 = text_sha256(approved_text) if approved_text.strip() else ""
    record = ArticulationRecord(
        order=order,
        revision=revision,
        original_text=original_text,
        formalized_text=formalized_text,
        approved_text=approved_text,
        check_json=check_json,
        approved_sha256=approved_sha256,
        original_sha256=original_sha256,
        formalized_sha256=formalized_sha256,
        language=language,
        mode=mode,
    )
    with transaction.atomic():
        record.save()
    return record


def get_articulation_record(order, revision=None):
    """Return the latest immutable articulation record for an order (or None)."""
    if order is None:
        return None
    queryset = ArticulationRecord.objects.filter(order=order)
    if revision is not None:
        queryset = queryset.filter(revision=revision)
    return queryset.order_by("-revision", "-created", "-id").first()
