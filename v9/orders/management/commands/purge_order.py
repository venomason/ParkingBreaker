"""Operator-only, audited single-order CCPA purge. Dry-run unless --execute is explicit."""

import json
import uuid

from django.core.management.base import BaseCommand, CommandError

from orders.models import Order
from orders.purge import PurgeRefused, blockers, clean_reason, purge_order, summary
from orders.vault import read


class Command(BaseCommand):
    help = "Audit and purge private customer data for one order without deleting ledger rows."

    def add_arguments(self, parser):
        parser.add_argument("order_id", help="Order UUID")
        parser.add_argument("--reason", required=True, help="Short non-PII operator reason")
        parser.add_argument("--dry-run", action="store_true", help="Inspect guard and purge plan only")
        parser.add_argument("--execute", action="store_true", help="Explicitly perform the purge")

    def handle(self, *args, **options):
        if options["dry_run"] == options["execute"]:
            raise CommandError("Specify exactly one of --dry-run or --execute.")
        try:
            reason = clean_reason(options["reason"])
        except ValueError as exc:
            raise CommandError(str(exc)) from None
        try:
            order = Order.objects.get(pk=uuid.UUID(str(options["order_id"])))
        except (ValueError, Order.DoesNotExist):
            raise CommandError("Order not found.") from None
        if options["dry_run"]:
            data = read(order) if order.data else {}
            reasons = blockers(order, data)
            if reasons:
                raise CommandError("Purge refused: " + ", ".join(reasons))
            report = {"dry_run": True, "reason": reason, **summary(order)}
            self.stdout.write(json.dumps(report, indent=2))
            return
        command = f"manage.py purge_order {order.pk} --execute"
        try:
            report = purge_order(order, reason=reason, command=command)
        except PurgeRefused as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(json.dumps({"purged": True, "reason": reason, **report}, indent=2))
