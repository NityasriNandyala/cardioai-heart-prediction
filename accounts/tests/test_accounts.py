from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserActivityLog


class AccountTests(TestCase):
    def test_registration_creates_profile_and_authenticates_user(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "patient-one",
                "email": "patient@example.com",
                "first_name": "Pat",
                "last_name": "One",
                "password1": "Valid-Safe-Pass-489!",
                "password2": "Valid-Safe-Pass-489!",
            },
        )
        user = get_user_model().objects.get(username="patient-one")
        self.assertRedirects(response, reverse("dashboard:home"))
        self.assertTrue(user.check_password("Valid-Safe-Pass-489!"))
        self.assertTrue(user.profile)
        self.assertTrue(UserActivityLog.objects.filter(user=user, action="Registered").exists())

    def test_signup_alias_and_duplicate_email_rejection(self):
        get_user_model().objects.create_user(
            username="existing", email="dup@example.com", password="Valid-Safe-Pass-489!"
        )
        response = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "second-user",
                "email": "DUP@example.com",
                "password1": "Valid-Safe-Pass-489!",
                "password2": "Valid-Safe-Pass-489!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)

    def test_login_supports_username_and_email(self):
        user = get_user_model().objects.create_user(
            username="clinician1", email="clinician1@example.com", password="Valid-Safe-Pass-489!"
        )
        res_username = self.client.post(
            reverse("accounts:login"),
            {"username": "clinician1", "password": "Valid-Safe-Pass-489!"},
        )
        self.assertRedirects(res_username, reverse("dashboard:home"))
        self.client.post(reverse("accounts:logout"))

        res_email = self.client.post(
            reverse("accounts:login"),
            {"username": "CLINICIAN1@example.com", "password": "Valid-Safe-Pass-489!"},
        )
        self.assertRedirects(res_email, reverse("dashboard:home"))
        self.assertTrue(UserActivityLog.objects.filter(user=user, action="Signed In").exists())

    def test_profile_and_password_change(self):
        user = get_user_model().objects.create_user(
            username="profile-user", email="old@example.com", password="Safe-Password-2048!"
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse("accounts:profile"),
            {
                "first_name": "Avery",
                "last_name": "Lee",
                "email": "avery@example.com",
                "organization": "City Heart Clinic",
            },
        )
        user.refresh_from_db()
        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertEqual(user.first_name, "Avery")
        self.assertEqual(user.profile.organization, "City Heart Clinic")

        pw_resp = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": "Safe-Password-2048!",
                "new_password1": "New-Strong-Pass-991!",
                "new_password2": "New-Strong-Pass-991!",
            },
        )
        self.assertRedirects(pw_resp, "/account/profile/")
        user.refresh_from_db()
        self.assertTrue(user.check_password("New-Strong-Pass-991!"))
