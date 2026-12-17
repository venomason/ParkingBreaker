"""Retrieve only fixed public sources. Never runs OCR, charges a card or sends mail."""

from django.core.management.base import BaseCommand, CommandError

from orders.offices import check
from orders.policy import PROFILES, Stop


class Command(BaseCommand):
    help = "Check the signed-off review sources. Unresolved offices stay blocked."

    def add_arguments(self, parser):
        parser.add_argument("issuer", choices=sorted(PROFILES))

    def handle(self, issuer, **options):
        try:
            item = check(issuer, force=True)
        except Stop:
            raise CommandError(
                f"{issuer} office not verified. Intake must remain closed for this route."
            ) from None
        self.stdout.write(f"{item['issuer']} · {item['checked']} · {item['quote']}")
        for source in item["sources"]:
            self.stdout.write(f"{source['url']} · {source['document']}")
