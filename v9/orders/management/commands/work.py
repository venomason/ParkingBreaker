import time

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from orders.monitor import pulse
from orders.offices import check
from orders.policy import KIT, Stop
from orders.worker import run_one
from qa.release import candidate_id


class Command(BaseCommand):
    help = "Process the durable action queue for this environment."

    def add_arguments(self, parser):
        parser.add_argument("--drain", action="store_true")

    def handle(self, *args, **options):
        revision = candidate_id() if settings.MODE == "live" else ""
        next_check = 0
        next_email = 0
        while True:
            # Refresh only released routes. The shared cache expires at LA midnight.
            if settings.MODE == "live" and time.monotonic() >= next_check:
                if not options["drain"]:
                    call_command("sweep")
                for issuer in KIT["release"]["active_for_sale"]:
                    try:
                        check(issuer)
                    except Stop:
                        self.stderr.write(f"{issuer} office unavailable. New mail blocked.")
                if not options["drain"]:
                    pulse(revision)
                next_check = time.monotonic() + 60
            # Bound email work so a flood of support requests cannot starve fulfillment.
            if not options["drain"] and settings.MODE != "demo" and time.monotonic() >= next_email:
                from orders.correspondence import run_one as deliver_one

                next_email = time.monotonic() + (1 if deliver_one() else 5)
            if not run_one():
                if options["drain"]:
                    return
                time.sleep(0.45)
