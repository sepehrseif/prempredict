from django.shortcuts import render

# Create your views here.
from django.core import signing
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from .models import EmailAddress
from .tokens import get_email_address_from_token, verify_email_token


@require_http_methods(["GET", "POST"])
def verify_email(request, token):
    try:
        if request.method == "POST":
            # Confirm the email only when the user submits the form.
            verify_email_token(token)
            status = "success"
        else:
            # Opening the page checks the link without consuming it.
            get_email_address_from_token(token)
            status = "confirm"

    except signing.SignatureExpired:
        status = "expired"

    except (signing.BadSignature, EmailAddress.DoesNotExist):
        status = "invalid"

    return render(
        request,
        "registration/verify_email.html",
        {"status": status},
    )