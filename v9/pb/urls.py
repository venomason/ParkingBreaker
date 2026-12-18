from django.contrib.auth.views import LogoutView
from django.db import connection
from django.http import JsonResponse
from django.urls import path
from django.views.generic import TemplateView

from orders import ops, views


def health(request):
    with connection.cursor() as c:
        c.execute("SELECT 1")
    return JsonResponse({"ok": True})


urlpatterns = [
    path("", views.home, name="home"),
    path("health/", health),
    path("start/", views.start, name="start"),
    path("terms/", TemplateView.as_view(template_name="terms.html"), name="terms"),
    path("privacy/", TemplateView.as_view(template_name="privacy.html"), name="privacy"),
    path("refunds/", TemplateView.as_view(template_name="refunds.html"), name="refunds"),
    path("recover/", views.recover, name="recover"),
    path("orders/", views.create, name="create"),
    path("orders/<uuid:pk>/", views.detail, name="order"),
    path("orders/<uuid:pk>/file/<str:role>/<int:page>/", views.document, name="page"),
    path("orders/<uuid:pk>/file/<str:role>/", views.document, name="document"),
    path("orders/<uuid:pk>/<slug:op>/", views.change, name="change"),
    path("events/<slug:provider>/", ops.callback),
    path("ops/login/", ops.StaffLogin.as_view(), name="login"),
    path("ops/logout/", LogoutView.as_view(), name="logout"),
    path("ops/", ops.queue, name="queue"),
    path("ops/messages/<slug:key>/", ops.resolve_message, name="resolve-message"),
    path("ops/<uuid:pk>/", ops.resolve, name="resolve"),
]
