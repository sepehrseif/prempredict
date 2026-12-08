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