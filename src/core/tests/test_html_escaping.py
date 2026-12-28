"""Guard escaping in the Jinja media fragments returned by as_html.

Modal templates and admin previews mark these fragments safe, so their
user-supplied attributes must be escaped by the media templates. See #888.
"""

from django.test import TestCase
from django.urls import reverse

from core.tests.factory import (
    ArtworkFactory,
    MarkerFactory,
    ObjectFactory,
    SoundFactory,
)
from users.models import User

BREAKOUT = '" onerror="alert(1)'


class TestMediaHtmlEscaping(TestCase):
    def test_a_marker_title_cannot_break_out_of_the_attribute(self):
        marker = MarkerFactory(title=BREAKOUT)

        html = marker.as_html()

        assert 'onerror="alert(1)"' not in html
        assert "&quot;" in html or "&#34;" in html, html

    def test_an_object_title_cannot_break_out_of_the_attribute(self):
        obj = ObjectFactory(title=BREAKOUT)

        html = obj.as_html()

        assert 'onerror="alert(1)"' not in html

    def test_a_sound_title_cannot_break_out_of_the_attribute(self):
        sound = SoundFactory(title=BREAKOUT)

        html = sound.as_html()

        assert 'onerror="alert(1)"' not in html

    def test_a_script_tag_in_a_title_is_neutralised(self):
        marker = MarkerFactory(title="<script>alert(1)</script>")

        html = marker.as_html()

        assert "<script>" not in html


class TestAdminPreviews(TestCase):
    def test_a_title_with_braces_is_shown_in_the_admin_lists(self):
        """The previews used to go through str.format, so a single title with
        a brace crashed the whole list page and "{0}" vanished from titles."""
        title = "Festa {nome} {0} {"
        marker = MarkerFactory(title=title)
        obj = ObjectFactory(title=title)
        ArtworkFactory(marker=marker, augmented=obj)
        SoundFactory(title=title)
        admin = User.objects.create_superuser("admin", "admin@example.com", "pw")
        self.client.force_login(admin)

        for model in ("marker", "object", "artwork", "sound"):
            with self.subTest(model=model):
                response = self.client.get(reverse(f"admin:core_{model}_changelist"))

                assert response.status_code == 200
                assert f'title="{title}"' in response.content.decode()
