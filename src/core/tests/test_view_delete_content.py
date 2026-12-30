import re

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse

from core.models import Marker, Object, Sound
from core.tests.factory import (
    ArtworkFactory,
    ExhibitFactory,
    MarkerFactory,
    ObjectFactory,
    SoundFactory,
)
from users.models import Profile, User
from users.tests.factory import ProfileFactory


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


class TestDeleteContentInUse(TestCase):
    """Content other content still references must never be deleted.

    The profile page hides the delete button for it, but a crafted POST or a
    stale page must not be able to delete it either: the database row would
    survive (or the delete would crash) after its files were already removed.
    """

    def setUp(self):
        self.user = User.objects.create_user(username="owner", password="testpass")
        self.profile = self.user.profile
        self.other = ProfileFactory()
        self.client.force_login(self.user)

    def delete(self, content_type, pk):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("delete-content"), {"content_type": content_type, "id": pk}
            )
        self.assertRedirects(
            response, reverse("profile"), fetch_redirect_response=False
        )

    def test_marker_used_by_another_users_artwork_is_kept(self):
        marker = MarkerFactory(owner=self.profile, generate_variants=False)
        ArtworkFactory(author=self.other, marker=marker)

        self.delete("marker", marker.pk)

        assert Marker.objects.filter(pk=marker.pk).exists()
        assert default_storage.exists(marker.source.name)

    def test_object_used_by_an_artwork_is_kept(self):
        obj = ObjectFactory(owner=self.profile)
        ArtworkFactory(author=self.other, augmented=obj)

        self.delete("object", obj.pk)

        assert Object.objects.filter(pk=obj.pk).exists()
        assert default_storage.exists(obj.source.name)

    def test_object_used_only_by_a_mixed_reality_exhibit_is_kept(self):
        obj = ObjectFactory(owner=self.profile)
        exhibit = ExhibitFactory(
            owner=self.other, exhibit_type="MR", artworks=[], augmenteds=[obj]
        )

        self.delete("object", obj.pk)

        assert exhibit.augmenteds.filter(pk=obj.pk).exists()
        assert default_storage.exists(obj.source.name)

    def test_sound_used_by_an_object_is_kept(self):
        sound = SoundFactory(owner=self.profile)
        ObjectFactory(owner=self.other, sound=sound)

        self.delete("sound", sound.pk)

        assert Sound.objects.filter(pk=sound.pk).exists()
        assert default_storage.exists(sound.file.name)

    def test_sound_used_only_by_an_exhibit_is_kept(self):
        sound = SoundFactory(owner=self.profile)
        exhibit = ExhibitFactory(owner=self.other, lightweight=True)
        exhibit.sounds.add(sound)

        self.delete("sound", sound.pk)

        assert exhibit.sounds.filter(pk=sound.pk).exists()

    def test_artwork_in_an_exhibit_is_kept(self):
        artwork = ArtworkFactory(author=self.profile)
        exhibit = ExhibitFactory(owner=self.other, artworks=[artwork], augmenteds=[])

        self.delete("artwork", artwork.pk)

        assert exhibit.artworks.filter(pk=artwork.pk).exists()

    def test_unused_marker_is_deleted_with_its_files(self):
        marker = MarkerFactory(owner=self.profile, generate_variants=False)

        self.delete("marker", marker.pk)

        assert not Marker.objects.filter(pk=marker.pk).exists()
        assert not default_storage.exists(marker.source.name)

    def test_model_delete_of_referenced_marker_is_protected(self):
        """Deletes that skip the view (admin, shell) are refused before any file goes."""
        marker = MarkerFactory(owner=self.profile, generate_variants=False)
        ArtworkFactory(author=self.other, marker=marker)

        with (
            self.captureOnCommitCallbacks(execute=True),
            self.assertRaises(ProtectedError),
        ):
            marker.delete()

        assert default_storage.exists(marker.source.name)

    def test_files_survive_a_rolled_back_delete(self):
        marker = MarkerFactory(owner=self.profile, generate_variants=False)
        pk = marker.pk

        with (
            self.captureOnCommitCallbacks(execute=True),
            self.assertRaises(RuntimeError),
            transaction.atomic(),
        ):
            marker.delete()
            raise RuntimeError

        assert Marker.objects.filter(pk=pk).exists()
        assert default_storage.exists(marker.source.name)
