from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST
from django.urls import reverse


from .dashboard_demo import PREDICTIONS, VERSIONS


class PremPredictAuthenticationForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Invalid username or password",
        "inactive": "Invalid username or password",
    }


class PremPredictLoginView(LoginView):
    authentication_form = PremPredictAuthenticationForm
    redirect_authenticated_user = True
    template_name = "registration/login.html"

    def get_success_url(self):
        return reverse("dashboard" if self.request.user.is_staff else "prediction")


@require_http_methods(["GET", "POST"])
def register(request):
    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            # Another signup may have claimed this username after validation.
            if not User.objects.filter(username=form.instance.username).exists():
                raise
            form.add_error("username", "A user with that username already exists.")
        else:
            return redirect("login")
    return render(request, "registration/register.html", {"form": form})


@login_required
def prediction(request):
    return render(request, "prediction.html")


PREVIEW_COOKIE = "prempredict_dashboard_preview"
DASHBOARD_PATH = "/dashboard/"


@require_POST
def dashboard_preview(request):
    role = request.POST.get("role")
    if role == "exit":
        response = redirect("login")
        response.delete_cookie(PREVIEW_COOKIE, path=DASHBOARD_PATH)
        return response
    if role not in {"admin", "fan"}:
        return HttpResponseBadRequest("Unknown preview role.")
    response = redirect("dashboard")
    response.set_signed_cookie(
        PREVIEW_COOKIE, role, path=DASHBOARD_PATH, httponly=True,
        secure=request.is_secure(), samesite="Lax",
    )
    return response


@never_cache
def dashboard(request):
    if request.user.is_authenticated:
        allowed = request.user.is_staff
        preview = False
    else:
        role = request.get_signed_cookie(PREVIEW_COOKIE, default=None)
        if role not in {"admin", "fan"}:
            return redirect("login")
        allowed = role == "admin"
        preview = True
    if not allowed:
        return render(request, "dashboard_denied.html", {"preview": preview}, status=403)
    return render(request, "dashboard.html", {
        "preview": preview,
        "versions": VERSIONS,
        "predictions": PREDICTIONS,
    })
