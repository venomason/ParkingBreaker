from django.apps import AppConfig


class OrdersConfig(AppConfig):
    name = "orders"

    def ready(self):
        # Guard workers, WSGI and commands even if URL checks are skipped.
        from .policy import live_guard

        live_guard()
