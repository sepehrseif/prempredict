from django.core import signing
from django.utils import timezone

from .models import EmailAddress

# Keep email verification tokens separate from other signed data.
EMAIL_VERIFICATION_SALT = "accounts.email-verification"

# Verification links will be valid for 24 hours.
EMAIL_VERIFICATION_MAX_AGE = 24 * 60 * 60


def make_email_verification_token(address):
    return signing.dumps(
        {
            "address_id": address.pk,
            "email": address.email,
        },
        salt=EMAIL_VERIFICATION_SALT,
    )


def get_email_address_from_token(token):
    # Check the signature and reject expired tokens.
    data = signing.loads(
        token,
        salt=EMAIL_VERIFICATION_SALT,
        max_age=EMAIL_VERIFICATION_MAX_AGE,
    )

    # Only accept a matching email that is still unverified.
    return EmailAddress.objects.get(
        pk=data["address_id"],
        email=data["email"],
        verified_at__isnull=True,
    )


def verify_email_token(token):
    address = get_email_address_from_token(token)

    # Only one request can change an unverified email to verified.
    updated = EmailAddress.objects.filter(
        pk=address.pk,
        email=address.email,
        verified_at__isnull=True,
    ).update(verified_at=timezone.now())

    if updated != 1:
        raise EmailAddress.DoesNotExist(
            "This email verification link is no longer valid."
        )

    address.refresh_from_db()
    return address
