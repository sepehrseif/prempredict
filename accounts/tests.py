from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import EmailAddress
from .tokens import (
    EMAIL_VERIFICATION_MAX_AGE,
    get_email_address_from_token,
    make_email_verification_token,
    verify_email_token,
)
from django.core import signing
#expiring the token  test
from unittest.mock import patch

from django.urls import reverse




class EmailAddressTests(TestCase):
    # A new email stays unverified until its owner confirms it.
    def test_new_email_starts_unverified(self):
        user = get_user_model().objects.create_user(
            username="fan",
            password="Matchday-pass-956!",
        )

        address = EmailAddress.objects.create(
            user=user,
            email="fan@example.com",
        )

        address.refresh_from_db()

        self.assertIsNone(address.verified_at)
        self.assertEqual(address.user, user)

    # The database rejects duplicate emails regardless of capitalization.
    def test_duplicate_email_is_rejected(self):
        User = get_user_model()
        first_user = User.objects.create_user(username="first")
        second_user = User.objects.create_user(username="second")

        EmailAddress.objects.create(
            user=first_user,
            email="person@example.com",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EmailAddress.objects.create(
                    user=second_user,
                    email="PERSON@EXAMPLE.COM",
                )

        self.assertEqual(EmailAddress.objects.count(), 1)


class EmailVerificationTokenTests(TestCase):
    # A valid token identifies the correct unverified email.
    def test_valid_token_returns_email_address(self):
        user = get_user_model().objects.create_user(
            username="token-user",
        )
        address = EmailAddress.objects.create(
            user=user,
            email="person@example.com",
        )

        token = make_email_verification_token(address)
        result = get_email_address_from_token(token)

        self.assertEqual(result.pk, address.pk)

        address.refresh_from_db()
        self.assertIsNone(address.verified_at)

        # Changing the signed data makes the token invalid.
    def test_tampered_token_is_rejected(self):
        user = get_user_model().objects.create_user(
            username="tampered-token-user",
        )
        address = EmailAddress.objects.create(
            user=user,
            email="person@example.com",
        )

        token = make_email_verification_token(address)
        tampered_token = "changed" + token

        with self.assertRaises(signing.BadSignature):
            get_email_address_from_token(tampered_token)

        address.refresh_from_db()
        self.assertIsNone(address.verified_at)



        # Tokens older than 24 hours must be rejected.
    def test_expired_token_is_rejected(self):
        user = get_user_model().objects.create_user(
            username="expired-token-user",
        )
        address = EmailAddress.objects.create(
            user=user,
            email="person@example.com",
        )

        issued_at = 1_800_000_000

        with patch("django.core.signing.time.time", return_value=issued_at):
            token = make_email_verification_token(address)

        expired_at = issued_at + EMAIL_VERIFICATION_MAX_AGE + 1

        with patch("django.core.signing.time.time", return_value=expired_at):
            with self.assertRaises(signing.SignatureExpired):
                get_email_address_from_token(token)

        address.refresh_from_db()
        self.assertIsNone(address.verified_at)


        # Verification succeeds once, and the same token cannot be reused.
    def test_verification_token_cannot_be_reused(self):
        user = get_user_model().objects.create_user(
            username="single-use-user",
        )
        address = EmailAddress.objects.create(
            user=user,
            email="person@example.com",
        )
        token = make_email_verification_token(address)

        verified_address = verify_email_token(token)

        self.assertEqual(verified_address.pk, address.pk)
        self.assertIsNotNone(verified_address.verified_at)

        verified_at = verified_address.verified_at

        with self.assertRaises(EmailAddress.DoesNotExist):
            verify_email_token(token)

        address.refresh_from_db()
        self.assertEqual(address.verified_at, verified_at)





class EmailVerificationViewTests(TestCase):
    # Opening the link shows confirmation without verifying the email.
    def test_opening_link_does_not_verify_email(self):
        # Create an account with an unverified email.
        user = get_user_model().objects.create_user(
            username="verification-page-user",
        )
        address = EmailAddress.objects.create(
            user=user,
            email="person@example.com",
        )

        # Build the verification URL using a valid token.
        token = make_email_verification_token(address)
        url = reverse("verify_email", kwargs={"token": token})

        # Open the page as a visitor would in their browser.
        response = self.client.get(url)

        # Check that the confirmation page appears.
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "registration/verify_email.html",
        )
        self.assertEqual(response.context["status"], "confirm")
        self.assertContains(response, "Verify email")

        # Opening the page must leave the email unverified.
        address.refresh_from_db()
        self.assertIsNone(address.verified_at)



        # Submitting the confirmation form verifies the email once.
    def test_submitting_form_verifies_email(self):
        # Create an account with an unverified email.
        user = get_user_model().objects.create_user(
            username="confirm-email-user",
        )
        address = EmailAddress.objects.create(
            user=user,
            email="person@example.com",
        )

        # Build a valid verification link.
        token = make_email_verification_token(address)
        url = reverse("verify_email", kwargs={"token": token})

        # Submit the form as if the user clicked Verify email.
        response = self.client.post(url)

        # Show success and save the verification time.
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status"], "success")
        self.assertContains(response, "Email verified")

        address.refresh_from_db()
        self.assertIsNotNone(address.verified_at)
        original_verified_at = address.verified_at

        # Submitting the same link again must be rejected.
        repeated_response = self.client.post(url)

        self.assertEqual(repeated_response.context["status"], "invalid")
        self.assertContains(
            repeated_response,
            "This verification link is invalid or has already been used.",
        )

        # Reusing the link must not change the original verification time.
        address.refresh_from_db()
        self.assertEqual(address.verified_at, original_verified_at)

    
        # Invalid links show an error when opened or submitted.
    def test_invalid_link_shows_error(self):
        # Build a verification URL with an invalid token.
        url = reverse(
            "verify_email",
            kwargs={"token": "invalid-token"},
        )

        # Check both opening the page and submitting the form.
        responses = [
            self.client.get(url),
            self.client.post(url),
        ]

        for response in responses:
            # Show the invalid-link message.
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["status"], "invalid")
            self.assertContains(response, "Invalid link")

            # Invalid links must not display a confirmation form.
            self.assertNotContains(response, '<form method="post">')


        # Expired links show an error and leave the email unverified.
    def test_expired_link_shows_error(self):
        # Create an account with an unverified email.
        user = get_user_model().objects.create_user(
            username="expired-link-user",
        )
        address = EmailAddress.objects.create(
            user=user,
            email="person@example.com",
        )

        # Create the token at a fixed time.
        issued_at = 1_800_000_000
        with patch("django.core.signing.time.time", return_value=issued_at):
            token = make_email_verification_token(address)

        url = reverse("verify_email", kwargs={"token": token})

        # Open and submit the link after its 24-hour lifetime.
        expired_at = issued_at + EMAIL_VERIFICATION_MAX_AGE + 1
        with patch("django.core.signing.time.time", return_value=expired_at):
            responses = [
                self.client.get(url),
                self.client.post(url),
            ]

        for response in responses:
            # Show the expiry message without a confirmation form.
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["status"], "expired")
            self.assertContains(response, "Link expired")
            self.assertNotContains(response, '<form method="post">')

        # An expired link must never verify the email.
        address.refresh_from_db()
        self.assertIsNone(address.verified_at)