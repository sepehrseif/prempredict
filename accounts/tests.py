from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import EmailAddress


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