import os
import secrets

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import render
from django.utils.cache import patch_cache_control, patch_vary_headers

from orders.configuration import intake_open
from orders.policy import PRICES, VERSION


def context(request):
    return {
        "demo": settings.MODE == "demo",
        "mode": settings.MODE,
        "support": settings.SUPPORT,
        "intake": intake_open(),
        "standard_price": PRICES["P2300"] // 100,
        "certified_price": PRICES["P3000"] // 100,
        "lob_selected": settings.MODE != "demo" and os.getenv("PB_MAIL_PROVIDER", "lob") == "lob",
        "terms_version": VERSION,
    }


def bad_session(request, reason=""):
    return render(
        request,
        "error.html",
        {"problem": "This page expired. Return to your order before trying again."},
        status=403,
    )


class Privacy:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.HOSTED and request.path_info.startswith("/ops/"):
            # A private MFA gateway must strip inbound copies and set its own header.
            token = os.getenv("PB_STAFF_GATE", "")
            presented = request.headers.get("X-PB-Staff-Gate", "")
            if len(token) < 48 or not secrets.compare_digest(token.encode(), presented.encode()):
                return HttpResponse(status=404)
        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            return HttpResponse(status=400)
        if length < 0 or length > 30 * 1024 * 1024:
            return HttpResponse("Choose a smaller file. Maximum 30 MB per request.", status=413)
        res = self.get_response(request)
        patch_cache_control(res, no_store=True, private=True)
        # Global Privacy Control: this service sells no personal information and loads no
        # third-party trackers, so GPC is honored by default. Mark responses as varying on
        # the signal so shared caches never mix signaled and unsignaled requests.
        if request.headers.get("Sec-GPC") is not None:
            patch_vary_headers(res, ("Sec-GPC",))
        res["Permissions-Policy"] = "geolocation=(), microphone=(), camera=(self)"
        res["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; form-action 'self'; img-src 'self' blob: data: https://*.stripe.com; script-src 'self' https://js.stripe.com; frame-src 'self' https://js.stripe.com https://hooks.stripe.com; connect-src 'self' https://api.stripe.com; style-src 'self' 'unsafe-inline'"
        )
        return res
