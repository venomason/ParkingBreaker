import uuid

from django.conf import settings
from django.db import models


def current_mode():
    return settings.MODE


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
    role = models.CharField(max_length=16)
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
    created = models.DateTimeField(auto_now_add=True)
    method = models.CharField(max_length=20)

    class Meta:
        unique_together = (("order", "revision"),)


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
