from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .dashboard_demo import PREDICTIONS, VERSIONS
from .forms import RegistrationForm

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
    form = RegistrationForm(request.POST if request.method == "POST" else None)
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


@never_cache
@login_required
def dashboard(request):
    if not request.user.is_staff:
        return render(request, "dashboard_denied.html", status=403)
    return render(request, "dashboard.html", {
        "versions": VERSIONS,
        "predictions": PREDICTIONS,
    })
