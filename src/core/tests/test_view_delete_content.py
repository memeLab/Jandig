import re

from django.test import Client, TestCase
from django.urls import reverse

from core.models import Sound
from core.tests.factory import SoundFactory
from users.models import Profile, User


class TestDeleteContent(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="owner", password="testpass")
        self.sound = SoundFactory(owner=Profile.objects.get(user=self.user))
        self.data = {"content_type": "sound", "id": self.sound.pk}

    def test_get_does_not_delete(self):
        """A link, prefetch or crawler hitting the URL must not delete anything."""
        self.client.force_login(self.user)
        response = self.client.get(reverse("delete-content"), self.data)
        assert response.status_code == 405
        assert Sound.objects.filter(pk=self.sound.pk).exists()

    def test_profile_delete_form_deletes(self):
        """Submitting the form on the profile page deletes, CSRF checks included."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        html = client.get(reverse("profile")).content.decode()

        form = re.search(
            r'<form class="action-menu-delete-form".*?</form>', html, re.DOTALL
        )
        assert form
        action = re.search(r'action="([^"]+)"', form.group()).group(1)
        fields = dict(re.findall(r'name="([^"]+)" value="([^"]*)"', form.group()))
        assert fields.keys() == {"csrfmiddlewaretoken", "content_type", "id"}

        response = client.post(action, fields)
        self.assertRedirects(response, reverse("profile"))
        assert not Sound.objects.filter(pk=self.sound.pk).exists()
