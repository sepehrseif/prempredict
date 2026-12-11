from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class EmailAddress(models.Model):
    # Connect each email address to its user.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_addresses",
    )

    email = models.EmailField()

    # An empty date means the address has not been verified.
    verified_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Enforce uniqueness even during simultaneous registrations.
            models.UniqueConstraint(
                Lower("email"),
                name="accounts_email_unique_case_insensitive",
            ),
        ]


class BettingReminderOptOut(models.Model):
    """A fan who accepted the betting notice and asked to skip future reminders."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
