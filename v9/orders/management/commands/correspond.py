from django.conf import settings
from django.core.management.base import BaseCommand

from orders.correspondence import run_one
from orders.models import Correspondence


class Command(BaseCommand):
    help = (
        "Process a bounded batch of support and tracking tasks. Disabled without hosted email approval."
    )

    def handle(self, **options):
        count = 0
        while count < 25 and run_one():
            count += 1
        pending = Correspondence.objects.filter(environment=settings.MODE, status="review").count()
        self.stdout.write(f"Processed {count}. Awaiting review {pending}.")
