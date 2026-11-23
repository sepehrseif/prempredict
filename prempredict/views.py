from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.shortcuts import render
from django.urls import reverse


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
        return reverse("admin:index" if self.request.user.is_staff else "prediction")


@login_required
def prediction(request):
    return render(request, "prediction.html")
