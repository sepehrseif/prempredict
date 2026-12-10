from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


class RegistrationForm(UserCreationForm):
    # Require an email address and validate its format.
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "password1", "password2")

    def clean_email(self):
        # Store email addresses consistently.
        email = self.cleaned_data["email"].strip().lower()

        # Reject an address already used by another account.
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email address already exists."
            )

        return email


class MatchSelectionForm(forms.Form):
    home_team = forms.ChoiceField(label="Home team")
    away_team = forms.ChoiceField(label="Away team")

    def __init__(self, *args, teams, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [(team.name, team.name) for team in teams]
        self.fields["home_team"].choices = choices
        self.fields["away_team"].choices = choices

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("home_team") and cleaned.get("home_team") == cleaned.get("away_team"):
            raise forms.ValidationError("Pick two different teams.", code="same_team")
        return cleaned
