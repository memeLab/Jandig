import re
from unittest.mock import patch

from django.core.files.storage import default_storage
from django.test import TestCase
from django.urls import reverse
from inmemorystorage.storage import PathDoesNotExist
from rest_framework import status

from core.models import Object, ObjectExtensions
from src.core.tests.factory import ArtworkFactory, ObjectFactory
from src.core.tests.utils import get_example_object
from src.users.tests.factory import ProfileFactory, UserFactory
from users.models import Profile, User

EXAMPLE_OBJECT_PATH = "src/core/tests/test_files/example_object.gif"
EXAMPLE_OBJECT_SIZE = 70122  # Size in bytes of the example object gif
EXAMPLE_GLB_PATH = "collection/objects/werewolf.glb"
EXAMPLE_MP4_PATH = "collection/objects/belotur.mp4"


class TestObjectEdit(TestCase):
    def setUp(self):
        self.username = "testuser"
        self.password = "testpassword"
        self.user = User.objects.create_user(
            username=self.username,
            password=self.password,
            is_staff=False,
            is_superuser=False,
        )
        self.profile = Profile.objects.get(user=self.user)

    def get_example_object1(self):
        return get_example_object("antipodas.gif")

    def get_example_object2(self):
        return get_example_object("temaki.gif")

    def test_edit_object_unauthenticated(self):
        """Test that an unauthenticated user cannot access the edit object page."""
        url = reverse(
            "edit-object", kwargs={"pk": ObjectFactory(owner=self.profile).pk}
        )
        response = self.client.get(url)
        assert response.status_code == status.HTTP_302_FOUND  # Redirect to login page
        assert "/users/login" in response.url

    def test_edit_object_authenticated(self):
        """Test that an authenticated user can access the edit object page."""
        self.client.login(username=self.username, password=self.password)
        obj = ObjectFactory(
            title="Test Image",
            source=self.get_example_object1(),
            owner=self.profile,
        )
        url = reverse("edit-object", kwargs={"pk": obj.id})
        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK

    def test_edit_object_as_another_user(self):
        """Test that a user cannot edit an object they do not own."""
        obj = ObjectFactory(
            title="Test Image",
            source=self.get_example_object1(),
            owner=self.profile,
        )

        another_user = User.objects.create_user(
            username="anotheruser",
            password="anotherpassword",
            is_staff=False,
            is_superuser=False,
        )
        # Log in as another user should not allow access to edit the object
        self.client.login(username=another_user.username, password="anotherpassword")
        url = reverse("edit-object", kwargs={"pk": obj.id})
        response = self.client.get(url)
        assert response.status_code == status.HTTP_404_NOT_FOUND

        # Log in as the original user should allow access to edit the object
        self.client.logout()
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK

    def test_edit_object_title(self):
        """Test that the object title can be edited."""
        self.client.login(username=self.username, password=self.password)

        obj = ObjectFactory(
            title="Old Title",
            source=self.get_example_object1(),
            owner=self.profile,
            author="Old Author",
        )
        url = reverse("edit-object", kwargs={"pk": obj.id})
        response = self.client.post(
            url,
            {
                "title": "New Title",
                "source": obj.source,
                "author": obj.author,
            },
        )
        assert (
            response.status_code == status.HTTP_302_FOUND
        )  # Redirect after successful edit
        obj.refresh_from_db()
        assert obj.title == "New Title"
        # Compare two files by size and content
        assert obj.source.size == self.get_example_object1().size
        assert obj.source.read() == self.get_example_object1().read()
        assert obj.author == "Old Author"
        assert obj.owner == self.profile

    def test_edit_object_author(self):
        """Test that the object author can be edited."""
        self.client.login(username=self.username, password=self.password)

        obj = ObjectFactory(
            title="Old Title",
            source=self.get_example_object1(),
            owner=self.profile,
            author="Old Author",
        )
        url = reverse("edit-object", kwargs={"pk": obj.id})
        response = self.client.post(
            url,
            {
                "title": obj.title,
                "source": obj.source,
                "author": "New Author",
            },
        )
        assert (
            response.status_code == status.HTTP_302_FOUND
        )  # Redirect after successful edit
        obj.refresh_from_db()
        assert obj.author == "New Author"
        assert obj.title == "Old Title"
        # Compare two files by size and content
        assert obj.source.size == self.get_example_object1().size
        assert obj.source.read() == self.get_example_object1().read()

        assert obj.owner == self.profile

    def test_edit_object_source(self):
        """Test that the object source can be edited."""
        self.client.login(username=self.username, password=self.password)

        obj = ObjectFactory(
            title="Old Title",
            source=self.get_example_object1(),
            owner=self.profile,
            author="Old Author",
        )
        url = reverse("edit-object", kwargs={"pk": obj.id})
        new_source = self.get_example_object2()
        response = self.client.post(
            url,
            {
                "title": obj.title,
                "source": new_source,
                "author": obj.author,
            },
        )
        assert response.status_code == status.HTTP_302_FOUND

    def test_edit_object_if_used_by_self(self):
        """Test that an object can be edited if it is used by the user."""
        self.client.login(username=self.username, password=self.password)
        # Create a base object that the user owns
        obj = ObjectFactory(
            title="Test Image",
            source=self.get_example_object1(),
            owner=self.profile,
        )
        # Simulate the object being used by the user
        _ = ArtworkFactory(
            title="Test Artwork",
            author=self.profile,
            augmented=obj,
        )

        url = reverse("edit-object", kwargs={"pk": obj.id})
        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK

        # Update every field
        response = self.client.post(
            url,
            {
                "title": "new title",
                "source": self.get_example_object2(),
                "author": "new author",
            },
        )

        assert response.status_code == status.HTTP_302_FOUND
        obj.refresh_from_db()
        assert obj.title == "new title"
        assert obj.source.size == self.get_example_object2().size
        assert obj.source.read() == self.get_example_object2().read()
        assert obj.author == "new author"
        assert obj.owner == self.profile

    def test_cannot_edit_object_source_if_used_by_other(self):
        """Test that an object source file cannot be edited if it is used by another user."""
        obj = ObjectFactory(
            title="Test Image",
            source=self.get_example_object1(),
            owner=self.profile,
            author="Old Author",
        )

        # Simulate the object being used by another user
        another_user = UserFactory(username="anotheruser", password="anotherpassword")
        another_profile = ProfileFactory(user=another_user)
        another_user_artwork = ArtworkFactory(
            title="Test Artwork",
            author=another_profile,
            augmented=obj,
        )

        self.client.login(username=self.username, password=self.password)
        url = reverse("edit-object", kwargs={"pk": obj.id})
        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK
        response = self.client.post(
            url,
            {
                "title": obj.title,
                "source": self.get_example_object2(),
                "author": obj.author,
            },
        )
        assert response.status_code == status.HTTP_200_OK  # Cannot edit source if used
        obj.refresh_from_db()
        assert obj.source.size == self.get_example_object1().size
        assert obj.source.read() == self.get_example_object1().read()
        assert obj.title == "Test Image"
        assert obj.author == "Old Author"
        assert obj.owner == self.profile

        # After freeing the object, the user should be able to edit it
        another_user_artwork.delete()

        response = self.client.post(
            url,
            {
                "title": obj.title,
                "source": self.get_example_object2(),
                "author": obj.author,
            },
        )
        assert response.status_code == status.HTTP_302_FOUND
        obj.refresh_from_db()
        assert obj.source.size == self.get_example_object2().size
        assert obj.source.read() == self.get_example_object2().read()
        assert obj.title == "Test Image"
        assert obj.author == "Old Author"
        assert obj.owner == self.profile

    def test_can_edit_object_attributes_if_used_by_other(self):
        """Test that the object attributes can be edited if it is used by another user. Except the source file."""

        obj = ObjectFactory(
            title="Test Image",
            source=self.get_example_object1(),
            owner=self.profile,
        )

        # Simulate the object being used by another user
        another_user = UserFactory(username="anotheruser", password="anotherpassword")
        another_profile = ProfileFactory(user=another_user)
        _ = ArtworkFactory(
            title="Test Artwork",
            author=another_profile,
            augmented=obj,
        )

        self.client.login(username=self.username, password=self.password)
        url = reverse("edit-object", kwargs={"pk": obj.id})
        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK

        response = self.client.post(
            url,
            {
                "title": "new title",
                "source": obj.source,
                "author": "new author",
            },
        )
        assert response.status_code == status.HTTP_302_FOUND
        obj.refresh_from_db()
        assert obj.title == "new title"
        assert obj.source.size == self.get_example_object1().size
        assert obj.source.read() == self.get_example_object1().read()
        assert obj.author == "new author"
        assert obj.owner == self.profile


class TestObjectEditCrossType(TestCase):
    """Test that editing an object from one type to another cleans up type-specific files."""

    def setUp(self):
        self.username = "testuser"
        self.password = "testpassword"
        self.user = User.objects.create_user(
            username=self.username,
            password=self.password,
        )
        self.profile = Profile.objects.get(user=self.user)
        self.client.login(username=self.username, password=self.password)

    def _files_in_folder(self, pk):
        """List all files in the object's storage folder."""
        try:
            _, files = default_storage.listdir(f"objects/{pk}")
        except (FileNotFoundError, PathDoesNotExist):
            files = []
        return set(files)

    def test_missing_folder_is_empty_but_other_errors_propagate(self):
        assert self._files_in_folder("missing") == set()
        with (
            patch.object(default_storage, "listdir", side_effect=PermissionError),
            self.assertRaises(PermissionError),
        ):
            self._files_in_folder("missing")

    def _spritesheet_token(self):
        """Convert the example GIF through the HTMX endpoint, as the browser does."""
        with open(EXAMPLE_OBJECT_PATH, "rb") as f:
            response = self.client.post(reverse("convert-spritesheet"), {"source": f})
        return re.search(
            r'name="spritesheet_token"\s+value="([^"]+)"', response.content.decode()
        ).group(1)

    def _upload_gif_with_spritesheet(self):
        """Upload a GIF object with spritesheet via the upload view."""
        spritesheet_token = self._spritesheet_token()

        with open(EXAMPLE_OBJECT_PATH, "rb") as f:
            response = self.client.post(
                reverse("object-upload"),
                {
                    "source": f,
                    "author": "Author",
                    "title": "GIF Object",
                    "spritesheet_token": spritesheet_token,
                },
            )
        assert response.status_code == status.HTTP_302_FOUND
        obj = Object.objects.get(title="GIF Object")
        assert obj.file_extension == ObjectExtensions.GIF
        assert obj.spritesheet_file
        assert obj.spritesheet_metadata
        return obj

    def _upload_glb_with_thumbnail(self):
        """Upload a GLB object with thumbnail via the upload view."""
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        # Create a valid minimal PNG for thumbnail
        img = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        thumbnail = SimpleUploadedFile(
            "thumbnail.png", buf.getvalue(), content_type="image/png"
        )

        with open(EXAMPLE_GLB_PATH, "rb") as f:
            response = self.client.post(
                reverse("object-upload"),
                {
                    "source": f,
                    "author": "Author",
                    "title": "GLB Object",
                    "thumbnail": thumbnail,
                },
            )
        assert response.status_code == status.HTTP_302_FOUND
        obj = Object.objects.get(title="GLB Object")
        assert obj.file_extension == ObjectExtensions.GLB
        assert obj.thumbnail
        return obj

    def test_edit_gif_to_glb_cleans_spritesheet(self):
        """Editing a GIF object to GLB should remove spritesheet and metadata files."""
        obj = self._upload_gif_with_spritesheet()
        pk = obj.pk

        # Verify spritesheet files exist
        files_before = self._files_in_folder(pk)
        assert "spritesheet.png" in files_before
        assert "metadata.json" in files_before

        # Edit: change source to GLB (no spritesheet, no thumbnail)
        url = reverse("edit-object", kwargs={"pk": pk})
        with open(EXAMPLE_GLB_PATH, "rb") as f:
            response = self.client.post(
                url,
                {"source": f, "author": "Author", "title": "Now GLB"},
            )
        assert response.status_code == status.HTTP_302_FOUND
        obj.refresh_from_db()
        assert obj.file_extension == ObjectExtensions.GLB
        assert not obj.spritesheet_file
        assert not obj.spritesheet_metadata

        files_after = self._files_in_folder(pk)
        assert "spritesheet.png" not in files_after
        assert "metadata.json" not in files_after
        assert "source.glb" in files_after

    def test_edit_glb_to_gif_cleans_thumbnail(self):
        """Editing a GLB object to GIF should remove thumbnail file."""
        obj = self._upload_glb_with_thumbnail()
        pk = obj.pk

        # Verify thumbnail exists
        files_before = self._files_in_folder(pk)
        assert "thumbnail.png" in files_before

        # Edit: change source to GIF (no thumbnail)
        url = reverse("edit-object", kwargs={"pk": pk})
        with open(EXAMPLE_OBJECT_PATH, "rb") as f:
            response = self.client.post(
                url,
                {"source": f, "author": "Author", "title": "Now GIF"},
            )
        assert response.status_code == status.HTTP_302_FOUND
        obj.refresh_from_db()
        assert obj.file_extension == ObjectExtensions.GIF
        assert not obj.thumbnail

        files_after = self._files_in_folder(pk)
        assert "thumbnail.png" not in files_after
        assert "source.gif" in files_after

    def test_edit_gif_to_mp4_cleans_spritesheet(self):
        """Editing a GIF to MP4 should remove spritesheet files."""
        obj = self._upload_gif_with_spritesheet()
        pk = obj.pk

        url = reverse("edit-object", kwargs={"pk": pk})
        with open(EXAMPLE_MP4_PATH, "rb") as f:
            response = self.client.post(
                url,
                {"source": f, "author": "Author", "title": "Now MP4"},
            )
        assert response.status_code == status.HTTP_302_FOUND
        obj.refresh_from_db()
        assert obj.file_extension == ObjectExtensions.MP4
        assert not obj.spritesheet_file
        assert not obj.spritesheet_metadata

        files_after = self._files_in_folder(pk)
        assert "spritesheet.png" not in files_after
        assert "metadata.json" not in files_after
        assert "source.mp4" in files_after

    def test_edit_glb_to_gif_to_glb_cycle(self):
        """Full cycle: GLB(thumbnail) -> GIF(spritesheet) -> GLB(thumbnail)."""
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        # Start with GLB+thumbnail
        obj = self._upload_glb_with_thumbnail()
        pk = obj.pk
        assert "thumbnail.png" in self._files_in_folder(pk)

        # Edit to GIF with spritesheet
        spritesheet_token = self._spritesheet_token()

        url = reverse("edit-object", kwargs={"pk": pk})
        with open(EXAMPLE_OBJECT_PATH, "rb") as f:
            response = self.client.post(
                url,
                {
                    "source": f,
                    "author": "Author",
                    "title": "Now GIF",
                    "spritesheet_token": spritesheet_token,
                },
            )
        assert response.status_code == status.HTTP_302_FOUND
        obj.refresh_from_db()
        assert obj.file_extension == ObjectExtensions.GIF

        files_mid = self._files_in_folder(pk)
        assert "thumbnail.png" not in files_mid  # GLB thumbnail cleaned
        assert "spritesheet.png" in files_mid
        assert "metadata.json" in files_mid
        assert "source.gif" in files_mid

        # Edit back to GLB with thumbnail
        img = Image.new("RGBA", (4, 4), (0, 255, 0, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        thumbnail = SimpleUploadedFile(
            "thumb.png", buf.getvalue(), content_type="image/png"
        )
        with open(EXAMPLE_GLB_PATH, "rb") as f:
            response = self.client.post(
                url,
                {
                    "source": f,
                    "author": "Author",
                    "title": "Back to GLB",
                    "thumbnail": thumbnail,
                },
            )
        assert response.status_code == status.HTTP_302_FOUND
        obj.refresh_from_db()
        assert obj.file_extension == ObjectExtensions.GLB

        files_final = self._files_in_folder(pk)
        assert "spritesheet.png" not in files_final  # GIF spritesheet cleaned
        assert "metadata.json" not in files_final  # GIF metadata cleaned
        assert "thumbnail.png" in files_final
        assert "source.glb" in files_final


class TestSpritesheetPathsCannotBeForged(TestCase):
    """The spritesheet paths an object form sends back must not reach other files.

    `relocate_files` moves whatever the spritesheet fields point at into the
    object's folder and deletes the original, so a forged path would let one
    user take (and remove) another user's files.
    """

    def setUp(self):
        # A GIF source, so the factory gives the victim spritesheet files too.
        self.victim = ObjectFactory(source=get_example_object("peixe.gif"))
        self.victim_files = [
            self.victim.source.name,
            self.victim.spritesheet_file.name,
        ]
        self.attacker = User.objects.create_user(username="attacker", password="x")
        self.client.force_login(self.attacker)

    def assert_victim_files_untouched(self):
        for path in self.victim_files:
            assert default_storage.exists(path), path

    def test_raw_paths_are_ignored_on_upload(self):
        with open(EXAMPLE_OBJECT_PATH, "rb") as f:
            response = self.client.post(
                reverse("object-upload"),
                {
                    "source": f,
                    "author": "Author",
                    "title": "Stolen",
                    "spritesheet_path": self.victim.source.name,
                    "spritesheet_metadata_path": self.victim.spritesheet_file.name,
                },
            )

        assert response.status_code == status.HTTP_302_FOUND
        self.assert_victim_files_untouched()
        stolen = Object.objects.get(title="Stolen")
        assert not stolen.spritesheet_file

    def test_token_issued_to_another_user_is_ignored_on_edit(self):
        other_user = User.objects.create_user(username="other", password="x")
        self.client.force_login(other_user)
        with open(EXAMPLE_OBJECT_PATH, "rb") as f:
            response = self.client.post(reverse("convert-spritesheet"), {"source": f})
        token = re.search(
            r'name="spritesheet_token"\s+value="([^"]+)"', response.content.decode()
        ).group(1)
        other_users_spritesheet = default_storage.listdir("objects/spritesheets")[1]

        self.client.force_login(self.attacker)
        obj = ObjectFactory(owner=self.attacker.profile)
        with open(EXAMPLE_OBJECT_PATH, "rb") as f:
            response = self.client.post(
                reverse("edit-object", kwargs={"pk": obj.pk}),
                {
                    "source": f,
                    "author": "Author",
                    "title": "Stolen",
                    "spritesheet_token": token,
                },
            )

        assert response.status_code == status.HTTP_302_FOUND
        assert (
            default_storage.listdir("objects/spritesheets")[1]
            == other_users_spritesheet
        )
        obj.refresh_from_db()
        assert not obj.spritesheet_file
