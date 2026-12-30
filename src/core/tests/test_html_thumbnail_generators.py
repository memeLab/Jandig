from django.db.models import Count
from django.template import engines
from django.test import TestCase
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import override

from core.models import (
    Exhibit,
    ExhibitTypes,
    Marker,
    Object,
    ObjectExtensions,
    Sound,
)
from core.tests.factory import (
    ArtworkFactory,
    ExhibitFactory,
    MarkerFactory,
    ObjectFactory,
    SoundFactory,
)
from core.tests.utils import get_example_object


def render_template(template_name, context):
    """Render a Jinja2 template with the given context."""
    jinja_engine = engines["jinja2"]
    template = jinja_engine.get_template(template_name)
    return template.render(context)


def assert_delete_form(html, content_type, pk):
    """Delete must be a POST form, never a link that deletes on GET."""
    assert 'method="post"' in html
    assert f'action="{reverse("delete-content")}"' in html
    assert f'name="content_type" value="{content_type}"' in html
    assert f'name="id" value="{pk}"' in html
    assert reverse("delete-content") + "?" not in html


class TestUsedInHtml(TestCase):
    def test_used_content_links_and_translations(self):
        sound = SoundFactory()
        artwork = ArtworkFactory(sound=sound, augmented__sound=sound)
        for index in range(2):
            exhibit = Exhibit.objects.create(
                owner=artwork.author,
                name=f"Usage exhibit {index}",
                slug=f"usage-exhibit-{index}",
            )
            exhibit.artworks.add(artwork)
        exhibit.sounds.add(sound)
        contents = (
            Marker.objects.annotate(
                exhibits_count=Count("artworks__exhibits", distinct=True)
            ).get(pk=artwork.marker_id),
            Object.objects.annotate(
                exhibits_count=Count("artworks__exhibits", distinct=True)
            ).get(pk=artwork.augmented_id),
            Sound.objects.get(pk=sound.pk),
            artwork,
        )
        for language in ("en", "pt-br", "es"):
            with override(language):
                media_text = (
                    f"{_('Used in')} 1 {_('artworks')} {_('and in ')} 2 {_('exhibits')}"
                )
                sound_text = f"{_('Used in')} 1 {_('artworks')} 1 {_('objects')} 1 {_('exhibits')}"
                artwork_text = f"{_('Used in')} 2 {_('Exhibits')}"
                for content, text in zip(
                    contents,
                    (media_text, media_text, sound_text, artwork_text),
                    strict=True,
                ):
                    with self.subTest(
                        language=language, content=content.content_type()
                    ):
                        href = reverse(
                            "related-content",
                            kwargs={
                                "pk": content.pk,
                                "element_type": content.content_type(),
                            },
                        )
                        html = content.used_in_html_string()
                        self.assertHTMLEqual(html, f'<a href="{href}">{text}</a>')

    def test_unused_content_is_plain_text(self):
        marker = MarkerFactory()
        obj = ObjectFactory()
        contents = (
            Marker.objects.annotate(
                exhibits_count=Count("artworks__exhibits", distinct=True)
            ).get(pk=marker.pk),
            Object.objects.annotate(
                exhibits_count=Count("artworks__exhibits", distinct=True)
            ).get(pk=obj.pk),
            SoundFactory(),
            ArtworkFactory(),
        )
        with override("en"):
            for content, text in zip(
                contents,
                (
                    "Used in 0 artworks and in 0 exhibits",
                    "Used in 0 artworks and in 0 exhibits",
                    "Used in 0 artworks 0 objects 0 exhibits",
                    "Used in 0 Exhibits",
                ),
                strict=True,
            ):
                with self.subTest(content=content.content_type()):
                    html = content.used_in_html_string()
                    self.assertHTMLEqual(html, text)
                    self.assertNotIn("<a", html)


class TestMarkerThumbnailTemplates(TestCase):
    def setUp(self):
        self.marker = MarkerFactory(title="Test Marker", author="Test Author")

    def test_marker_as_html(self):
        html = self.marker.as_html(height=100, width=200)
        assert 'height="100"' in html
        assert 'width="200"' in html
        assert f'id="{self.marker.id}"' in html
        assert f'title="{self.marker.title}"' in html
        assert self.marker.print_img.url in html
        assert "<img" in html

    def test_marker_as_html_thumbnail_keeps_cache_version(self):
        html = self.marker.as_html(height=64, width=96, thumbnail=True)
        version = int(self.marker.modified.timestamp())
        assert f'src="{self.marker.thumb_img.url}?v={version}"' in html
        assert self.marker.print_img.url not in html
        assert 'height="64"' in html
        assert 'width="96"' in html

    def test_marker_thumbnail_not_editable(self):
        html = render_template(
            "core/templates/marker_thumbnail.jinja2",
            {"marker": self.marker, "editable": False},
        )
        assert self.marker.thumb_img.url in html
        assert "action-menu-container" not in html

    def test_marker_thumbnail_editable(self):
        html = render_template(
            "core/templates/marker_thumbnail.jinja2",
            {"marker": self.marker, "editable": True},
        )
        assert "action-menu-container" in html
        edit_url = reverse("edit-marker", kwargs={"pk": self.marker.id})
        preview_url = reverse("marker-preview", kwargs={"pk": self.marker.id})
        assert edit_url in html
        assert_delete_form(html, "marker", self.marker.id)
        assert preview_url in html

    def test_marker_in_use_shows_disabled_actions(self):
        ArtworkFactory(marker=self.marker)
        self.marker.refresh_from_db()
        html = render_template(
            "core/templates/marker_thumbnail.jinja2",
            {"marker": self.marker, "editable": True},
        )
        # Menu should still be present
        assert "action-menu-container" in html
        # Delete should be disabled (data-disabled attribute present)
        assert 'data-disabled="true"' in html


class TestObjectThumbnailTemplates(TestCase):
    def setUp(self):
        self.image_object = ObjectFactory(
            title="Test Image",
            source=get_example_object("peixe.gif"),
        )
        self.video_object = ObjectFactory(
            title="Test Video",
            source=get_example_object("belotur.mp4"),
        )

    def test_gif_object_as_html_is_image(self):
        html = self.image_object.as_html(height=100, width=200)
        assert 'height="100"' in html
        assert 'width="200"' in html
        assert f'id="{self.image_object.id}"' in html
        assert f'title="{self.image_object.title}"' in html
        assert self.image_object.source.url in html
        assert "<img" in html

    def test_video_object_as_html_is_video(self):
        html = self.video_object.as_html(height=100, width=200)
        assert 'height="100"' in html
        assert 'width="200"' in html
        assert f'id="{self.video_object.id}"' in html
        assert "autoplay" in html
        assert "loop" in html
        assert "muted" in html
        assert "<video" in html

    def test_object_as_html_fits_known_dimensions_and_preserves_defaults(self):
        for source_width, source_height, width, height, expected in (
            (800, 400, None, None, (320, 160)),
            (400, 800, 200, 100, (50, 100)),
            (None, None, 200, 100, (200, 100)),
        ):
            with self.subTest(dimensions=(source_width, source_height)):
                self.image_object.width = source_width
                self.image_object.height = source_height
                html = self.image_object.as_html(width=width, height=height)
                assert f'width="{expected[0]}"' in html
                assert f'height="{expected[1]}"' in html

    def test_glb_as_html_uses_thumbnail_or_placeholder(self):
        obj = Object(
            id=123,
            source="objects/123/source.glb",
            file_extension=ObjectExtensions.GLB,
            title="3D object",
        )
        obj.thumbnail = "objects/123/thumbnail.png"
        html = obj.as_html()
        assert f'src="{obj.thumbnail.url}"' in html
        assert obj.source.url not in html
        obj.thumbnail = None
        html = obj.as_html()
        assert 'src="data:image/svg+xml;utf8,' in html
        assert obj.source.url not in html
        assert "<img" in html
        assert "<video" not in html

    def test_object_thumbnail_editable(self):
        html = render_template(
            "core/templates/object_thumbnail.jinja2",
            {"object": self.image_object, "editable": True},
        )
        assert "action-menu-container" in html
        edit_url = reverse("edit-object", kwargs={"pk": self.image_object.id})
        assert edit_url in html
        assert_delete_form(html, "object", self.image_object.id)

    def test_object_in_use_by_others_shows_disabled(self):
        ArtworkFactory(augmented=self.image_object)
        self.image_object.refresh_from_db()
        html = render_template(
            "core/templates/object_thumbnail.jinja2",
            {"object": self.image_object, "editable": True},
        )
        assert "action-menu-container" in html
        assert 'data-disabled="true"' in html

    def test_object_in_an_exhibit_hides_delete(self):
        ExhibitFactory(artworks=[], augmenteds=[self.image_object])
        html = render_template(
            "core/templates/object_thumbnail.jinja2",
            {"object": self.image_object, "editable": True},
        )
        assert 'data-disabled="true"' in html

    def test_object_in_use_by_self_can_be_edited(self):
        ArtworkFactory(augmented=self.image_object, author=self.image_object.owner)
        html = render_template(
            "core/templates/object_thumbnail.jinja2",
            {"object": self.image_object, "editable": True},
        )
        edit_url = reverse("edit-object", kwargs={"pk": self.image_object.id})
        # In use only by self, so edit should be a real link (no data-disabled)
        assert f'href="{edit_url}"' in html


class TestSoundHtml(TestCase):
    def test_audio_controls_and_title_escaping(self):
        sound = SoundFactory(title='Wind & "rain" <3')
        self.assertHTMLEqual(
            sound.as_html(),
            f'<audio id="{sound.pk}" title="Wind &amp; &quot;rain&quot; &lt;3" '
            f'src="{sound.file.url}" controls></audio>',
        )


class TestArtworkThumbnailTemplates(TestCase):
    def setUp(self):
        self.marker = MarkerFactory(title="Test Marker", author="Test Author")
        self.object = ObjectFactory(
            title="Test Object",
            source=get_example_object("peixe.gif"),
            author="Test Author",
        )
        self.artwork = ArtworkFactory(
            title="Test Artwork", marker=self.marker, augmented=self.object
        )

    def test_artwork_thumbnail_not_editable(self):
        html = render_template(
            "core/templates/artwork_thumbnail.jinja2",
            {"artwork": self.artwork, "editable": False},
        )
        assert self.marker.thumb_img.url in html
        assert self.object.source.url in html
        assert "action-menu-container" not in html

    def test_artwork_thumbnail_editable(self):
        html = render_template(
            "core/templates/artwork_thumbnail.jinja2",
            {"artwork": self.artwork, "editable": True},
        )
        assert self.marker.thumb_img.url in html
        assert self.object.source.url in html
        assert "action-menu-container" in html
        edit_url = reverse("edit-artwork", kwargs={"pk": self.artwork.id})
        preview_url = reverse("artwork-preview", kwargs={"pk": self.artwork.id})
        assert edit_url in html
        assert_delete_form(html, "artwork", self.artwork.id)
        assert preview_url in html

    def test_artwork_in_use_hides_delete(self):
        exhibit = ExhibitFactory()
        exhibit.artworks.add(self.artwork)
        html = render_template(
            "core/templates/artwork_thumbnail.jinja2",
            {"artwork": self.artwork, "editable": True},
        )
        # Edit should still work
        edit_url = reverse("edit-artwork", kwargs={"pk": self.artwork.id})
        assert f'href="{edit_url}"' in html
        # Delete should be disabled
        assert 'data-disabled="true"' in html


class TestExhibitThumbnailTemplates(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.exhibit = ExhibitFactory(
            name="Test Exhibit", slug="test-exhibit", lightweight=True
        )

    def test_exhibit_thumbnail_not_editable(self):
        html = render_template(
            "core/templates/exhibit_thumbnail.jinja2",
            {"exhibit": self.exhibit, "editable": False},
        )
        assert self.exhibit.name in html
        assert self.exhibit.owner.user.username in html
        assert self.exhibit.date in html
        assert f'href="/{self.exhibit.slug}/"' in html
        assert "action-menu-container" not in html

    def test_ar_exhibit_thumbnail_editable(self):
        self.exhibit.exhibit_type = ExhibitTypes.AR
        html = render_template(
            "core/templates/exhibit_thumbnail.jinja2",
            {"exhibit": self.exhibit, "editable": True},
        )
        assert self.exhibit.name in html
        assert self.exhibit.owner.user.username in html
        assert "action-menu-container" in html
        edit_url = reverse("edit-ar-exhibit", kwargs={"pk": self.exhibit.id})
        assert edit_url in html
        assert_delete_form(html, "ar-exhibit", self.exhibit.id)

    def test_mr_exhibit_thumbnail_editable(self):
        self.exhibit.exhibit_type = ExhibitTypes.MR
        html = render_template(
            "core/templates/exhibit_thumbnail.jinja2",
            {"exhibit": self.exhibit, "editable": True},
        )
        assert self.exhibit.name in html
        assert "action-menu-container" in html
        edit_url = reverse("edit-mr-exhibit", kwargs={"pk": self.exhibit.id})
        assert edit_url in html
        assert_delete_form(html, "mr-exhibit", self.exhibit.id)
