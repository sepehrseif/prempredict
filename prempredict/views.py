import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.html import format_html
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from accounts.emails import emails_print_to_terminal, send_verification_email
from accounts.models import BettingReminderOptOut, EmailAddress
from history.models import Prediction

from .dashboard_demo import PREDICTIONS, VERSIONS
from .forms import MatchSelectionForm, RegistrationForm
from .predictions import PredictionError, from_saved, predict
from .teams import CURRENT_SEASON, load_teams

logger = logging.getLogger(__name__)


class PremPredictAuthenticationForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Invalid username or password",
        "inactive": "Invalid username or password",
    }

    def __init__(self, *args, **kwargs):
        # Match the register page labels, which have no trailing colon.
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)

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
            verification_url = send_verification_email(request, address)

            if emails_print_to_terminal():
                # Locally no email arrives, so link straight to the page from the browser.
                messages.success(request, format_html(
                    'Account created. <a href="{}">Verify your email</a> to log in. '
                    "The same link is printed in the server terminal.",
                    verification_url,
                ))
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
@require_http_methods(["GET", "POST"])
def prediction(request):
    if request.user.is_staff:
        # Admins look after the site and see every prediction on the dashboard; they do not predict.
        return redirect("dashboard")
    teams = load_teams(CURRENT_SEASON)
    by_name = {team.name: team for team in teams}
    matchup = prediction = None
    show_notice = acceptance_missing = False

    if request.method == "POST":
        form = MatchSelectionForm(request.POST, teams=teams)
        action = request.POST.get("action")
        if form.is_valid() and action != "cancel":
            accepted = action == "confirm" and request.POST.get("accept_terms") == "yes"
            if accepted and request.POST.get("skip_reminder") == "yes":
                BettingReminderOptOut.objects.get_or_create(user=request.user)
            show_notice = not accepted and not BettingReminderOptOut.objects.filter(user=request.user).exists()
            acceptance_missing = show_notice and action == "confirm"
            if not show_notice:
                matchup = (by_name[form.cleaned_data["home_team"]], by_name[form.cleaned_data["away_team"]])
                try:
                    saved = Prediction.record(request.user, predict(*matchup, season=CURRENT_SEASON), CURRENT_SEASON)
                except PredictionError:
                    # The page still shows the matchup, with a note that the prediction is unavailable.
                    logger.exception("Prediction failed for %s vs %s", *(team.name for team in matchup))
                else:
                    # Show the saved result on a new page, so reloading it does not save it again.
                    return redirect(f"{reverse('prediction')}?saved={saved.pk}#match-result")
    else:
        saved_id = request.GET.get("saved", "")
        saved = request.user.predictions.filter(pk=saved_id).first() if saved_id.isdigit() else None
        if saved and saved.home in by_name and saved.away in by_name:
            matchup = (by_name[saved.home], by_name[saved.away])
            prediction = from_saved(saved, *matchup)
        home, away = matchup or teams[:2]
        form = MatchSelectionForm(teams=teams, initial={"home_team": home.name, "away_team": away.name})

    sides = [
        {"key": key, "label": label, "field": form[f"{key}_team"],
         "team": by_name.get(form[f"{key}_team"].value(), fallback)}
        for key, label, fallback in [("home", "Home", teams[0]), ("away", "Away", teams[1])]
    ]
    return render(request, "prediction.html", {
        "form": form,
        "teams": teams,
        "sides": sides,
        "team_cards": [team.as_card() for team in teams],
        "season": CURRENT_SEASON.replace("-20", "–"),
        "show_notice": show_notice,
        "acceptance_missing": acceptance_missing,
        "matchup": matchup,
        "prediction": prediction,
    })


@never_cache
@login_required
def history(request):
    """The signed-in fan's own predictions, newest first."""
    if request.user.is_staff:
        return redirect("dashboard")
    page = Paginator(request.user.predictions.all(), 20).get_page(request.GET.get("page"))
    # Crests and short names for teams still in the league; others show their full name.
    teams = {team.name: team for team in load_teams(CURRENT_SEASON)}
    entries = [(entry, teams.get(entry.home), teams.get(entry.away)) for entry in page]
    return render(request, "history.html", {"page": page, "entries": entries})


@never_cache
@login_required
def dashboard(request):
    if not request.user.is_staff:
        return render(request, "dashboard_denied.html", status=403)
    return render(request, "dashboard.html", {
        "versions": VERSIONS,
        "predictions": PREDICTIONS,
    })
