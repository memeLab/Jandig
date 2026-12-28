"""Test common bot attacks on core pages"""

from django.test import TestCase


class TestInvalidIndex(TestCase):
    def test_invalid_resource_paths_return_404(self):
        for url in (
            "/artwork/",
            "/artwork/invalid/",
            "/artwork/999/",
            "/marker/invalid/",
            "/marker/999/",
            "/exhibit/",
            "/exhibit/%27/",
            "/exhibit/invalid/",
            "/exhibit/'999'/",
            "/exhibit/999/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_invalid_exhibit_slug(self):
        # Test invalid exhibit
        response = self.client.get("/invalid")
        # Auto append slash will redirect to /invalid/
        self.assertEqual(response.status_code, 301)
        response = self.client.get("/invalid/")
        self.assertEqual(response.status_code, 404)
