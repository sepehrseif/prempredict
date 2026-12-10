from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import path, include
from django.views.generic import RedirectView

from accounts.views import verify_email

from .views import PremPredictLoginView, dashboard, history, prediction, register


admin.site.site_header = "PremPredict administration"
admin.site.site_title = "PremPredict administration"
admin.site.index_title = "Admin dashboard"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="login")),
    path("login/", PremPredictLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("register/", register, name="register"),
    path("verify-email/<str:token>/", verify_email, name="verify_email"),
    path("dashboard/", dashboard, name="dashboard"),
    path("prediction/", prediction, name="prediction"),
    path("history/", history, name="history"),
    path("admin/login/", RedirectView.as_view(pattern_name="login")),
    path("admin/", admin.site.urls),
    path("api/", include("route.urls")),
]
