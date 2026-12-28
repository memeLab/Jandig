from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

DEFAULT_VALID_PASSWORD = "Aa#12C34d6561"


class TestUpdateProfile(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="testuser",
            email="test@example.com",
            password=DEFAULT_VALID_PASSWORD,
        )

    def test_update_profile_get_not_authenticated(self):
        """Update profile page should not be reachable by get"""
        response = self.client.get(reverse("edit-profile"))
        assert response.status_code == 302  # Redirect to login
        assert response.url == reverse("login") + "?next=" + reverse("edit-profile")

    def test_update_profile_get_authenticated(self):
        """Update profile page should be reachable by get"""
        self.client.login(username="testuser", password=DEFAULT_VALID_PASSWORD)
        response = self.client.get(reverse("edit-profile"))
        assert response.status_code == 200

    def test_update_profile_success_post(self):
        """Update profile with valid data should succeed"""
        self.client.login(username="testuser", password=DEFAULT_VALID_PASSWORD)
        response = self.client.post(
            reverse("edit-profile"),
            {
                "username": "new_username",
                "email": "new_email@example.com",
                "bio": "This is my new bio.",
                "country": "AZ",
                "personal_site": "https://example.com",
            },
        )
        assert response.status_code == 302
        self.user.refresh_from_db()
        assert self.user.username == "new_username"
        assert self.user.email == "new_email@example.com"
        assert self.user.profile.bio == "This is my new bio."
        assert self.user.profile.country == "AZ"
        assert self.user.profile.personal_site == "https://example.com"

    def test_update_profile_repeated_username_post(self):
        """Update profile with repeated username should fail"""
        get_user_model().objects.create_user(
            username="existinguser",
            email="existing@example.com",
            password=DEFAULT_VALID_PASSWORD,
        )
        self.client.login(username="testuser", password=DEFAULT_VALID_PASSWORD)
        response = self.client.post(
            reverse("edit-profile"),
            {
                "username": "existinguser",
                "email": "new_email@example.com",
                "bio": "This is my new bio.",
                "country": "AZ",
                "personal_site": "https://example.com",
            },
        )
        assert response.status_code == 200
        assert "Username already in use" in response.content.decode()

    def test_update_profile_repeated_email_post(self):
        """Update profile with repeated email should fail"""
        get_user_model().objects.create_user(
            username="existinguser",
            email="existing@example.com",
            password=DEFAULT_VALID_PASSWORD,
        )
        self.client.login(username="testuser", password=DEFAULT_VALID_PASSWORD)
        response = self.client.post(
            reverse("edit-profile"),
            {
                "username": "new_username",
                "email": "existing@example.com",
                "bio": "This is my new bio.",
                "country": "AZ",
                "personal_site": "https://example.com",
            },
        )
        assert response.status_code == 200
        assert "E-mail taken" in response.content.decode()

    def _post_profile(self, **overrides):
        data = {
            "username": "testuser",
            "email": "test@example.com",
            "personal_site": "https://example.com",
        }
        data.update(overrides)
        return self.client.post(reverse("edit-profile"), data)

    def test_update_profile_rejects_case_variant_duplicates(self):
        get_user_model().objects.create_user(
            username="existinguser",
            email="existing@example.com",
            password=DEFAULT_VALID_PASSWORD,
        )
        self.client.login(username="testuser", password=DEFAULT_VALID_PASSWORD)
        response = self._post_profile(
            username="EXISTINGUSER", email="EXISTING@EXAMPLE.COM"
        )
        assert response.status_code == 200
        errors = response.context["form_profile"].errors
        assert errors["username"] == ["Username already in use"]
        assert errors["email"] == ["E-mail taken"]

    def test_update_profile_allows_changing_case_of_own_values(self):
        self.client.login(username="testuser", password=DEFAULT_VALID_PASSWORD)
        response = self._post_profile(username="TestUser", email="Test@Example.com")
        assert response.status_code == 302
        self.user.refresh_from_db()
        assert self.user.username == "TestUser"

    def test_update_profile_applies_signup_username_rules(self):
        self.client.login(username="testuser", password=DEFAULT_VALID_PASSWORD)
        for username, error in [
            ("bad name!", "Enter a valid username."),
            ("me@example.com", "Username cannot contain @"),
            ("a" * 21, "Ensure this value has at most 20 characters (it has 21)."),
        ]:
            response = self._post_profile(username=username)
            assert response.status_code == 200
            assert error in response.context["form_profile"].errors["username"][0]

        response = self._post_profile(username="a" * 20)
        assert response.status_code == 302
