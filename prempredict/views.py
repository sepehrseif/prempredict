from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods


# Use the email records and verification email sender.
from accounts.emails import send_verification_email
from accounts.models import EmailAddress

# Show feedback after registration.
from django.contrib import messages
from django.conf import settings


from django.core.exceptions import ValidationError



from .dashboard_demo import PREDICTIONS, VERSIONS
from .forms import RegistrationForm

class PremPredictAuthenticationForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Invalid username or password",
        "inactive": "Invalid username or password",
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)

        email_verified = EmailAddress.objects.filter(
            user=user,
            email__iexact=user.email,
            verified_at__isnull=False,
        ).exists()

        if not email_verified:
            raise ValidationError(
                "Please verify your email before logging in.",
                code="email_not_verified",
            )


class PremPredictLoginView(LoginView):
    authentication_form = PremPredictAuthenticationForm
    redirect_authenticated_user = True
    template_name = "registration/login.html"

    def get_success_url(self):
        return reverse("dashboard" if self.request.user.is_staff else "prediction")



@require_http_methods(["GET", "POST"])
def register(request):
    # Validate submitted registration details.
    form = RegistrationForm(
        request.POST if request.method == "POST" else None
    )

    if form.is_valid():
        try:
            # Save the user and email together, or roll back both.
            with transaction.atomic():
                user = form.save()
                address = EmailAddress.objects.create(
                    user=user,
                    email=user.email,
                )

        except IntegrityError:
            # Handle a username claimed during another registration.
            if User.objects.filter(
                username=form.cleaned_data["username"]
            ).exists():
                form.add_error(
                    "username",
                    "A user with that username already exists.",
                )

            # Handle an email claimed during another registration.
            elif EmailAddress.objects.filter(
                email__iexact=form.cleaned_data["email"]
            ).exists():
                form.add_error(
                    "email",
                    "An account with this email address already exists.",
                )

            # Keep unexpected database errors visible.
            else:
                raise

        else:
            # Send the verification email through the configured backend.
            send_verification_email(request, address)

            # Explain where the user can find their verification link.
            if settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":
                messages.success(
                    request,
                    "Account created. For local testing, open the verification "
                    "link printed in the server terminal/shell and confirm your email.",
                )
            else:
                messages.success(
                    request,
                    "Account created. A verification link has been sent to "
                    "your email address. Open it to confirm your email.",
                )

            return redirect("login")

    # Show the registration form and any validation errors.
    return render(
        request,
        "registration/register.html",
        {"form": form},
    )


@never_cache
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
