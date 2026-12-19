import uuid

from django.conf import settings
from django.db import models


def current_mode():
    return settings.MODE


class ImmutableRecordError(RuntimeError):
    """Raised when code attempts to mutate or delete an append-only record."""


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableRecordError("Immutable records cannot be updated")

    def delete(self):
        raise ImmutableRecordError("Immutable records cannot be deleted")


def _check_non_negative_int(value, name, nullable=False):
    if value is None and nullable:
        return
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")  # noqa: TRY004 - validated on save
    if value < 0:
        raise ValueError(f"{name} must be non-negative")


def _check_text(value, name, max_length=None, non_empty=True):
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")  # noqa: TRY004 - validated on save
    if non_empty and not value.strip():
        raise ValueError(f"{name} must not be empty")
    if max_length is not None and len(value) > max_length:
        raise ValueError(f"{name} exceeds {max_length} characters")


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    environment = models.CharField(max_length=8, default=current_mode)
    revision = models.PositiveIntegerField(default=1)
    access = models.UUIDField(default=uuid.uuid4)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    closed = models.DateTimeField(null=True)
    step = models.CharField(max_length=32, default="upload", db_index=True)
    reason = models.CharField(max_length=64, blank=True)
    issuer = models.CharField(max_length=30, blank=True)
    data = models.BinaryField(default=bytes)
    verified = models.CharField(max_length=64, blank=True)
    profile = models.CharField(max_length=64, blank=True)
    proof = models.CharField(max_length=64, blank=True)
    tier = models.CharField(max_length=8, blank=True)
    cents = models.PositiveIntegerField(default=0)
    payment = models.CharField(max_length=30, default="none")
    expires = models.DateTimeField(null=True)
    mail = models.CharField(max_length=30, default="none")
    replacement = models.BooleanField(default=False)
    alert = models.CharField(max_length=60, blank=True, db_index=True)
    legal_hold = models.BooleanField(default=False)
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    due = models.DateTimeField(null=True)
    identity = models.CharField(max_length=64, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["environment", "identity"],
                condition=~models.Q(identity=""),
                name="one_active_citation",
            ),
        )


class Artifact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="files")
    role = models.CharField(max_length=32)
    content = models.BinaryField()
    mime = models.CharField(max_length=36)
    digest = models.CharField(max_length=64)
    created = models.DateTimeField(auto_now_add=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("position", "created", "id")


class Approval(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="approvals")
    revision = models.PositiveIntegerField()
    digest = models.CharField(max_length=64)
    terms = models.CharField(max_length=40)
    disclosure_acknowledged = models.BooleanField(default=False)
    disclosure_version = models.CharField(max_length=64, default="")
    authorship_acknowledged = models.BooleanField(default=False)
    authorship_version = models.CharField(max_length=64, default="")
    statement_mode = models.CharField(max_length=24, default="")
    original_sha256 = models.CharField(max_length=64, default="")
    suggested_sha256 = models.CharField(max_length=64, default="")
    final_approved_sha256 = models.CharField(max_length=64, default="")
    typed_signature_hash = models.CharField(max_length=64, default="")
    created = models.DateTimeField(auto_now_add=True)
    method = models.CharField(max_length=20)

    class Meta:
        unique_together = (("order", "revision"),)


class PurgeAudit(models.Model):
    """Non-PII tombstone for a completed single-order CCPA purge."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    order_id = models.UUIDField(db_index=True)
    reason = models.CharField(max_length=200)
    command = models.CharField(max_length=200)
    created = models.DateTimeField(auto_now_add=True)


class Action(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="actions")
    revision = models.PositiveIntegerField()
    kind = models.CharField(max_length=32)
    status = models.CharField(default="ready", max_length=15, db_index=True)
    next_check = models.DateTimeField(db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    lease = models.UUIDField(null=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (("order", "revision", "kind"),)


class Event(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    code = models.CharField(max_length=64)
    ref = models.CharField(max_length=128, unique=True, null=True)
    created = models.DateTimeField(auto_now_add=True)


class Challenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    purpose = models.CharField(max_length=12)
    target = models.CharField(max_length=64)
    code = models.CharField(max_length=64)
    expires = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
    consumed = models.BooleanField(default=False)


class Limit(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    expires = models.DateTimeField()
    hits = models.PositiveIntegerField(default=0)


class OfficeCheck(models.Model):
    """Shared public evidence. Never cache ticket or customer data here."""

    issuer = models.CharField(max_length=40, primary_key=True)
    checked = models.DateTimeField(null=True)
    evidence = models.JSONField(default=dict)
    retry_after = models.DateTimeField(null=True)


class Correspondence(models.Model):
    """No message content, email addresses or customer identifiers in external keys."""

    key = models.CharField(max_length=64, primary_key=True)
    environment = models.CharField(max_length=8, default=current_mode)
    order = models.ForeignKey(Order, null=True, on_delete=models.CASCADE)
    revision = models.PositiveIntegerField(default=0)
    kind = models.CharField(max_length=32)
    status = models.CharField(max_length=16, default="ready", db_index=True)
    payload = models.BinaryField(default=bytes)
    created = models.DateTimeField(auto_now_add=True)
    next_check = models.DateTimeField(db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    remote = models.CharField(max_length=64, blank=True, db_index=True)

    body_digest = models.CharField(max_length=64, blank=True)
    reviewed_at = models.DateTimeField(null=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    disposition = models.CharField(max_length=24, blank=True)


class WorkerPulse(models.Model):
    """A stale or mismatched worker cannot qualify the web process for new orders."""

    environment = models.CharField(max_length=8, primary_key=True)
    candidate = models.CharField(max_length=64)
    seen = models.DateTimeField()
    last_alert = models.DateTimeField(null=True)


class PilotReservation(models.Model):
    """Durable spending commitments. Keep uncertain submissions reserved."""

    order = models.ForeignKey(Order, on_delete=models.PROTECT)
    revision = models.PositiveIntegerField()
    proof = models.CharField(max_length=64)
    cents = models.PositiveIntegerField()
    day = models.DateField()
    replacement = models.BooleanField()
    economics = models.JSONField()

    class Meta:
        unique_together = (("order", "revision"),)


class AiCall(models.Model):
    """Append-only AI usage metadata. Never stores prompts, responses or raw text."""

    ROLE_INTAKE = "intake"
    ROLE_FORMALIZE = "formalize"
    ROLE_CHECK = "check"
    ROLE_OTHER = "other"
    ROLE_CHOICES = (
        (ROLE_INTAKE, "Intake"),
        (ROLE_FORMALIZE, "Formalize"),
        (ROLE_CHECK, "Check"),
        (ROLE_OTHER, "Other"),
    )
    ROLES = frozenset({ROLE_INTAKE, ROLE_FORMALIZE, ROLE_CHECK, ROLE_OTHER})

    order = models.ForeignKey(
        Order, null=True, blank=True, on_delete=models.SET_NULL, related_name="ai_calls"
    )
    provider = models.CharField(max_length=64)
    model = models.CharField(max_length=128)
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_OTHER)
    status = models.CharField(max_length=32)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cached_tokens = models.PositiveIntegerField(null=True, blank=True)
    cost_cents = models.PositiveIntegerField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        indexes = (
            models.Index(fields=("order", "created"), name="orders_aica_order_created_idx"),
            models.Index(fields=("provider", "created"), name="orders_aica_provider_idx"),
            models.Index(fields=("role", "created"), name="orders_aica_role_created_idx"),
        )

    def save(self, *args, **kwargs):
        if not self._state.adding or self.pk is not None:
            raise ImmutableRecordError("AiCall records are append-only")
        _check_text(self.provider, "provider", max_length=64)
        _check_text(self.model, "model", max_length=128)
        if self.role not in self.ROLES:
            raise ValueError("role must be intake, formalize, check or other")
        _check_text(self.status, "status", max_length=32)
        _check_non_negative_int(self.input_tokens, "input_tokens")
        _check_non_negative_int(self.output_tokens, "output_tokens")
        _check_non_negative_int(self.cached_tokens, "cached_tokens", nullable=True)
        _check_non_negative_int(self.cost_cents, "cost_cents", nullable=True)
        _check_non_negative_int(self.duration_ms, "duration_ms", nullable=True)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError("AiCall records are append-only")


class ArticulationRecord(models.Model):
    """Immutable approval record for the statement articulation pipeline."""

    MODE_FORMALIZE = "formalize"
    MODE_VERBATIM = "verbatim"
    MODE_CLEANED_ADOPTED = "cleaned_adopted"
    MODE_CLEANED_EDITED = "cleaned_edited"
    MODE_CHOICES = (
        (MODE_FORMALIZE, "Formalize (suggested only)"),
        (MODE_VERBATIM, "Verbatim"),
        (MODE_CLEANED_ADOPTED, "Cleaned wording adopted"),
        (MODE_CLEANED_EDITED, "Cleaned wording edited and adopted"),
    )
    MODES = frozenset({MODE_FORMALIZE, MODE_VERBATIM, MODE_CLEANED_ADOPTED, MODE_CLEANED_EDITED})

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="articulation_records")
    revision = models.PositiveIntegerField()
    original_text = models.TextField()
    formalized_text = models.TextField()
    approved_text = models.TextField()
    check_json = models.JSONField(default=dict)
    approved_sha256 = models.CharField(max_length=64)
    original_sha256 = models.CharField(max_length=64)
    formalized_sha256 = models.CharField(max_length=64)
    language = models.CharField(max_length=16, default="en")
    mode = models.CharField(max_length=16, choices=MODE_CHOICES, default=MODE_FORMALIZE)
    created = models.DateTimeField(auto_now_add=True)

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        ordering = ("-created", "-id")
        indexes = (models.Index(fields=("order", "created"), name="orders_artic_order_created_idx"),)

    def save(self, *args, **kwargs):
        if not self._state.adding or self.pk is not None:
            raise ImmutableRecordError("Articulation records are immutable")
        _check_non_negative_int(self.revision, "revision")
        for name in ("original_text", "formalized_text", "approved_text"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"{name} must be a string")  # noqa: TRY004 - validated on save
        if self.check_json is None:
            raise ValueError("check_json must not be None")
        # Suggested-only rows store original/formalized text with no adoption yet:
        # approved_text and approved_sha256 are both empty until customer adoption.
        if bool(self.approved_text.strip()) != bool(self.approved_sha256.strip()):
            raise ValueError("approved_text and approved_sha256 must both be set or both empty")
        if self.approved_sha256.strip():
            _check_text(self.approved_sha256, "approved_sha256", max_length=64)
        if bool(self.formalized_text.strip()) != bool(self.formalized_sha256.strip()):
            raise ValueError("formalized_text and formalized_sha256 must both be set or both empty")
        if self.formalized_sha256.strip():
            _check_text(self.formalized_sha256, "formalized_sha256", max_length=64)
        _check_text(self.original_sha256, "original_sha256", max_length=64)
        _check_text(self.language, "language", max_length=16)
        if self.mode not in self.MODES:
            raise ValueError("mode must be formalize or verbatim")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError("Articulation records are immutable")
