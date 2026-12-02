from django.contrib import admin
from django.urls import path
from django.views.generic import RedirectView, TemplateView

from .views import PremPredictLoginView, dashboard, dashboard_preview, prediction


admin.site.site_header = "PremPredict administration"
admin.site.site_title = "PremPredict administration"
admin.site.index_title = "Admin dashboard"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="login")),
    path("login/", PremPredictLoginView.as_view(), name="login"),
    path("register/", TemplateView.as_view(template_name="registration/register.html"), name="register"),
    path("dashboard/", dashboard, name="dashboard"),
    path("dashboard/preview/", dashboard_preview, name="dashboard_preview"),
    path("prediction/", prediction, name="prediction"),
    path("admin/login/", RedirectView.as_view(pattern_name="login")),
    path("admin/", admin.site.urls),
]
