import json

from django.core.management.base import BaseCommand

from orders.billing.refill import run_refill_cycle, status_snapshot


class Command(BaseCommand):
    help = "Fail-visible provider balance refill (dry-run by default)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Attempt live funding transfers (still refuses silent Stripe charges until wired).",
        )
        parser.add_argument(
            "--status",
            action="store_true",
            help="Print circuit/backoff/queue state without running a cycle.",
        )

    def handle(self, *args, **options):
        if options["status"]:
            self.stdout.write(json.dumps(status_snapshot(), sort_keys=True, default=str))
            return
        dry_run = not options["execute"]
        decisions = run_refill_cycle(dry_run=dry_run)
        payload = {
            "dry_run": dry_run,
            "decisions": [d.to_json() for d in decisions],
            "status": status_snapshot(),
        }
        self.stdout.write(json.dumps(payload, sort_keys=True, default=str, indent=2))
        if any(d.action in ("security_event", "circuit_open") for d in decisions):
            raise SystemExit(2)
        if any(d.action == "queued" for d in decisions):
            raise SystemExit(1)
