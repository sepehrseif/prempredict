from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

from .tokens import make_email_verification_token


CONSOLE_EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"


def emails_print_to_terminal():
    return settings.EMAIL_BACKEND == CONSOLE_EMAIL_BACKEND


def send_verification_email(request, address):
    # Create a signed token for this email record.
    token = make_email_verification_token(address)

    # Build the verification page path.
    path = reverse(
        "verify_email",
        kwargs={"token": token},
    )

    # Include the current site's host and port in the link.
    verification_url = request.build_absolute_uri(path)

    # Prepare the email text with the link and its expiry time.
    message = (
        "Welcome to PremPredict!\n\n"
        "Open the link below and click Verify email:\n"
        f"{verification_url}\n\n"
        "This link expires in 24 hours.\n"
        "If you did not request this, you can ignore this email."
    )

    # Deliver through the configured backend: the terminal for local testing.
    send_mail(
        subject="Verify your PremPredict email",
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[address.email],
        fail_silently=False,
    )

    # Print a plain verification link when using the local console backend.
    if emails_print_to_terminal():
        print("\nLocal email verification link:")
        print(verification_url)
        print()

    return verification_url
