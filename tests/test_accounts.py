import io
import re
from contextlib import redirect_stdout

from django.contrib.auth import SESSION_KEY
from django.contrib.auth.hashers import identify_hasher
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.emails import CONSOLE_EMAIL_BACKEND
from accounts.models import EmailAddress


class AccountTests(TestCase):
    password = "Matchday-pass-956!"

    def register(self, username, **extra):
        return self.client.post(reverse("register"), {
            "username": username,
            "email": f"{username}@example.com",
            "password1": self.password,
            "password2": self.password,
            **extra,
        })

    def verify_email(self, user):
        # Login requires a verified email address.
        EmailAddress.objects.update_or_create(
            user=user, defaults={"email": user.email, "verified_at": timezone.now()},
        )

    def create_verified_user(self, username, **extra):
        user = User.objects.create_user(
            username, email=f"{username}@example.com", password=self.password, **extra,
        )
        self.verify_email(user)
        return user

    def login(self, username, password):
        return self.client.post(reverse("login"), {"username": username, "password": password})

    def test_registered_fan_can_log_in_and_reach_prediction(self):
        response = self.register("fan", is_staff="1", is_superuser="1")
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get()  # Registration created exactly one account.
        self.assertEqual(user.username, "fan")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(identify_hasher(user.password).algorithm)
        self.assertTrue(user.check_password(self.password))

        self.verify_email(user)
        self.assertRedirects(self.login("fan", self.password), reverse("prediction"))
        self.assertEqual(self.client.session[SESSION_KEY], str(user.pk))
        self.assertContains(self.client.get(reverse("prediction")), "Match prediction")

    def test_duplicate_preserves_original_password_and_staff_access(self):
        staff = self.create_verified_user("captain", is_staff=True)
        original_hash = staff.password
        response = self.register("captain", password1="Another-pass-789!", password2="Another-pass-789!")
        self.assertContains(response, "A user with that username already exists.")
        self.assertEqual(User.objects.count(), 1)
        staff.refresh_from_db()
        self.assertEqual(staff.password, original_hash)
        self.assertTrue(staff.is_staff)
        self.assertRedirects(self.login("captain", self.password), reverse("dashboard"))
        self.assertContains(self.client.get(reverse("dashboard")), "<h1>Admin dashboard</h1>", html=True)

    # Emails should be unique even when their capitalization differs.
    def test_duplicate_email_is_rejected_case_insensitively(self):
        User.objects.create_user(
            username="existing",
            email="person@example.com",
            password=self.password,
        )

        response = self.register(
            "another",
            email="PERSON@EXAMPLE.COM",
        )

        self.assertContains(
            response,
            "An account with this email address already exists.",
        )
        self.assertEqual(User.objects.count(), 1)


    # New email addresses are stored in lowercase.
    def test_registration_saves_email_in_lowercase(self):
        response = self.register(
            "mixedcase",
            email="Person@Example.com",
        )

        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="mixedcase")
        self.assertEqual(user.email, "person@example.com")

    
    def test_local_registration_links_to_verification_from_the_browser(self):
        # Locally the email only reaches the terminal, so the login page links to it too.
        with override_settings(EMAIL_BACKEND=CONSOLE_EMAIL_BACKEND), redirect_stdout(io.StringIO()) as terminal:
            response = self.client.post(reverse("register"), {
                "username": "fan",
                "email": "fan@example.com",
                "password1": self.password,
                "password2": self.password,
            }, follow=True)

        link = re.search(r'<p class="notice">.*?<a href="([^"]+)">Verify your email</a>', response.content.decode())
        self.assertIsNotNone(link)
        self.assertIn(link.group(1), terminal.getvalue())
        self.assertEqual(self.client.get(link.group(1)).context["status"], "confirm")

    def test_invalid_registration_creates_no_account(self):
        response = self.register("fan", password2="Different-pass-123!")
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.exists())

    def test_logout_ends_the_session_and_returns_to_login(self):
        self.create_verified_user("fan")
        self.assertRedirects(self.login("fan", self.password), reverse("prediction"))

        prediction_page = self.client.get(reverse("prediction"))
        self.assertContains(prediction_page, "<span>Signed in as <strong>fan</strong></span>", html=True)
        self.assertContains(prediction_page, "Log out")

        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertRedirects(
            self.client.get(reverse("prediction")),
            f"{reverse('login')}?next={reverse('prediction')}",
        )

    def test_protected_pages_require_login_again_after_logout(self):
        self.client.force_login(User.objects.create_user("captain", password=self.password, is_staff=True))
        self.client.post(reverse("logout"))
        for page in ["prediction", "dashboard"]:
            with self.subTest(page=page):
                url = reverse(page)
                self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_protected_pages_are_not_cached_by_the_browser(self):
        # Stops the back button from showing a signed-in page after logout.
        self.client.force_login(User.objects.create_user("captain", password=self.password, is_staff=True))
        for page in ["prediction", "dashboard"]:
            with self.subTest(page=page):
                self.assertIn("no-store", self.client.get(reverse(page))["Cache-Control"])

    def test_login_page_redirects_already_authenticated_users(self):
        self.client.force_login(User.objects.create_user("fan", password=self.password))
        self.assertRedirects(self.client.get(reverse("login")), reverse("prediction"))
        self.client.force_login(User.objects.create_user("captain", password=self.password, is_staff=True))
        self.assertRedirects(self.client.get(reverse("login")), reverse("dashboard"))

    def test_invalid_credentials_leave_visitor_signed_out(self):
        User.objects.create_user("fan", password=self.password)
        for username, password in [("unknown", self.password), ("fan", "incorrect")]:
            with self.subTest(username=username):
                response = self.login(username, password)
                self.assertContains(response, "Invalid username or password")
                self.assertFalse(response.wsgi_request.user.is_authenticated)
                self.assertFalse(Session.objects.exists())

    def test_dashboard_redirects_anonymous_visitors_and_rejects_fans(self):
        dashboard = reverse("dashboard")
        self.assertRedirects(self.client.get(dashboard), f"{reverse('login')}?next={dashboard}")
        self.client.force_login(User.objects.create_user("fan"))
        self.assertContains(self.client.get(dashboard), "Access denied", status_code=403)

    def test_login_and_registration_include_the_password_toggle_script(self):
        for page in ["login", "register"]:
            with self.subTest(page=page):
                self.assertContains(self.client.get(reverse(page)), "password-toggle.js")

    def test_preview_access_has_been_removed(self):
        self.assertNotContains(self.client.get(reverse("login")), "Preview as admin")
        self.assertEqual(self.client.post("/dashboard/preview/", {"role": "admin"}).status_code, 404)
