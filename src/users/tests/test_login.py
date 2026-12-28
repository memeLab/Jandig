from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

DEFAULT_VALID_PASSWORD = "Aa#12C34d6561"


class TestLogin(TestCase):
    def setUp(self):
        self.username = "testuser"
        self.email = "test@example.com"
        self.user = get_user_model().objects.create_user(
            username=self.username,
            email=self.email,
            password=DEFAULT_VALID_PASSWORD,
        )

    def test_login_with_valid_username(self):
        response = self.client.post(
            reverse("login"),
            {"username": self.username, "password": DEFAULT_VALID_PASSWORD},
        )
        # Should be redirected to the profile page after successful login
        assert response.status_code == 302

    def test_login_with_valid_email(self):
        response = self.client.post(
            reverse("login"),
            {"username": self.email, "password": DEFAULT_VALID_PASSWORD},
        )
        # Should be redirected to the profile page after successful login
        assert response.status_code == 302

    def test_login_with_case_sensitive_username(self):
        _ = get_user_model().objects.create_user(
            username="TestUser2",
            email="Test2@Example.com",
            password=DEFAULT_VALID_PASSWORD,
        )
        response = self.client.post(
            reverse("login"),
            {"username": "TestUser2", "password": DEFAULT_VALID_PASSWORD},
        )
        # Should be redirected to the profile page after successful login
        assert response.status_code == 302
        response = self.client.post(
            reverse("login"),
            {"username": "testuser2", "password": DEFAULT_VALID_PASSWORD},
        )
        # Should work with different case
        assert response.status_code == 302

        response = self.client.post(
            reverse("login"),
            {"username": "TESTUSER2", "password": DEFAULT_VALID_PASSWORD},
        )
        # Should be redirected to the profile page after successful login
        assert response.status_code == 302

    def test_login_with_case_sensitive_email(self):
        _ = get_user_model().objects.create_user(
            username="TestUser2",
            email="Test2@Example.com",
            password=DEFAULT_VALID_PASSWORD,
        )
        response = self.client.post(
            reverse("login"),
            {"username": "Test2@Example.com", "password": DEFAULT_VALID_PASSWORD},
        )
        # Should be redirected to the profile page after successful login
        assert response.status_code == 302
        response = self.client.post(
            reverse("login"),
            {"username": "test2@example.com", "password": DEFAULT_VALID_PASSWORD},
        )
        # Should be redirected to the profile page after successful login
        assert response.status_code == 302
        response = self.client.post(
            reverse("login"),
            {"username": "TEST2@EXAMPLE.COM", "password": DEFAULT_VALID_PASSWORD},
        )
        # Should be redirected to the profile page after successful login
        assert response.status_code == 302

    def test_login_errors_do_not_reveal_which_accounts_exist(self):
        for username, password in [
            ("invaliduser", DEFAULT_VALID_PASSWORD),
            ("invalid@example.com", DEFAULT_VALID_PASSWORD),
            (self.username, "WrongPassword123"),
            (self.email, "WrongPassword123"),
        ]:
            response = self.client.post(
                reverse("login"), {"username": username, "password": password}
            )
            assert response.status_code == 200
            assert response.context["form"].non_field_errors() == [
                "Incorrect username/email or password."
            ]

    def test_login_inactive_user_is_rejected(self):
        self.user.is_active = False
        self.user.save()
        response = self.client.post(
            reverse("login"),
            {"username": self.username, "password": DEFAULT_VALID_PASSWORD},
        )
        assert response.status_code == 200
        assert "_auth_user_id" not in self.client.session

    def test_login_with_legacy_case_variant_duplicates(self):
        """Duplicates created before uniqueness was case-insensitive must not 500."""
        other = get_user_model().objects.create_user(
            username="TESTUSER",
            email="TEST@EXAMPLE.COM",
            password="OtherPassword123!",
        )
        for username in [self.username, self.email]:
            self.client.logout()
            response = self.client.post(
                reverse("login"),
                {"username": username, "password": DEFAULT_VALID_PASSWORD},
            )
            assert response.status_code == 302
            assert self.client.session["_auth_user_id"] == str(self.user.pk)

        response = self.client.post(
            reverse("login"),
            {"username": "testuser", "password": "OtherPassword123!"},
        )
        assert response.status_code == 302
        assert self.client.session["_auth_user_id"] == str(other.pk)
