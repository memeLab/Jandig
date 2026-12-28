from django.test import TestCase

from core.models import Artwork, Exhibit, ExhibitTypes, Marker, Object, Sound
from users.models import User


class TestContentApiV2(TestCase):
    def test_api_root_links_to_available_v2_endpoints(self):
        for secure in (False, True):
            with self.subTest(secure=secure):
                response = self.client.get("/api/v2/", secure=secure)
                self.assertEqual(response.status_code, 200)
                scheme = "https" if secure else "http"
                self.assertEqual(
                    response.json(),
                    {
                        "markers": f"{scheme}://testserver/api/v2/markers/",
                        "objects": f"{scheme}://testserver/api/v2/objects/",
                        "artworks": f"{scheme}://testserver/api/v2/artworks/",
                        "profiles": f"{scheme}://testserver/api/v2/profiles/",
                        "sounds": f"{scheme}://testserver/api/v2/sounds/",
                        "exhibits": f"{scheme}://testserver/api/v2/exhibits/",
                    },
                )
                for url in response.json().values():
                    self.assertEqual(self.client.get(url).status_code, 200)

    def setUp(self):
        self.profile = User.objects.create_user(username="owner").profile
        self.marker = Marker.objects.create(
            owner=self.profile,
            source="markers/source.png",
            marker_img="markers/marker.png",
            print_img="markers/print.png",
            title="Marker",
            author="Author",
        )
        self.sound = Sound.objects.create(
            owner=self.profile, file="sounds/sound.mp3", title="Sound", author="Author"
        )
        self.obj = Object.objects.create(
            owner=self.profile,
            source="objects/source.png",
            sound=self.sound,
            title="Object",
            author="Author",
            file_extension="png",
        )
        self.artworks = [
            Artwork.objects.create(
                author=self.profile, marker=self.marker, augmented=self.obj, title=title
            )
            for title in ("First", "Second")
        ]
        self.exhibit = Exhibit.objects.create(
            owner=self.profile, name="Exhibit", slug="exhibit"
        )
        self.exhibit.artworks.set(self.artworks)

    def test_exhibit_relationships_are_links_and_other_fields_match_v1(self):
        self.exhibit.augmenteds.add(self.obj)
        self.exhibit.sounds.add(self.sound)
        for secure, exhibit_type in ((False, ExhibitTypes.AR), (True, ExhibitTypes.MR)):
            with self.subTest(secure=secure, exhibit_type=exhibit_type):
                self.exhibit.exhibit_type = exhibit_type
                self.exhibit.save()
                response = self.client.get(
                    f"/api/v2/exhibits/{self.exhibit.pk}/", secure=secure
                )
                self.assertEqual(response.status_code, 200)
                expected = self.client.get(
                    f"/api/v1/exhibits/{self.exhibit.pk}/"
                ).json()
                scheme = "https" if secure else "http"
                expected["owner"] = (
                    f"{scheme}://testserver/api/v2/profiles/{self.profile.pk}/"
                )
                expected["exhibit_type"] = exhibit_type
                for field, endpoint in (
                    ("artworks", "artworks"),
                    ("augmenteds", "objects"),
                    ("sounds", "sounds"),
                ):
                    expected[field] = [
                        f"{scheme}://testserver/api/v2/{endpoint}/{item['id']}/"
                        for item in expected[field]
                    ]
                    for link in expected[field]:
                        self.assertEqual(self.client.get(link).status_code, 200)
                self.assertEqual(response.json(), expected)

    def test_exhibit_relationships_only_include_direct_members(self):
        response = self.client.get(f"/api/v2/exhibits/{self.exhibit.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["artworks"]), 2)
        self.assertEqual(response.json()["augmenteds"], [])
        self.assertEqual(response.json()["sounds"], [])
        self.exhibit.artworks.clear()
        response = self.client.get(f"/api/v2/exhibits/{self.exhibit.pk}/")
        self.assertEqual(response.json()["artworks"], [])
        self.assertEqual(response.json()["augmenteds"], [])
        self.assertEqual(response.json()["sounds"], [])

    def test_exhibit_filters_and_ordering(self):
        other = User.objects.create_user(username="other").profile
        matching = Exhibit.objects.create(
            owner=other, name="EXHIBIT Other", slug="other"
        )
        newest = Exhibit.objects.create(
            owner=self.profile, name="Unrelated", slug="exhibit-hidden"
        )
        response = self.client.get("/api/v2/exhibits/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in response.json()["results"]],
            [newest.pk, matching.pk, self.exhibit.pk],
        )
        response = self.client.get(
            "/api/v2/exhibits/", {"owner": self.profile.pk, "search": "exhibit"}
        )
        self.assertEqual(
            [item["id"] for item in response.json()["results"]], [self.exhibit.pk]
        )
        response = self.client.get(
            "/api/v2/exhibits/", {"search": "EXHIBIT", "limit": 1}
        )
        self.assertEqual(response.json()["count"], 2)
        self.assertEqual(response.json()["results"][0]["id"], matching.pk)
        next_page = self.client.get(response.json()["next"])
        self.assertEqual(next_page.json()["count"], 2)
        self.assertEqual(next_page.json()["results"][0]["id"], self.exhibit.pk)
        for owner in ("invalid", ""):
            with self.subTest(owner=owner):
                self.assertEqual(
                    self.client.get("/api/v2/exhibits/", {"owner": owner}).status_code,
                    422,
                )
        response = self.client.get("/api/v2/exhibits/", {"owner": 99999})
        self.assertEqual(response.json()["results"], [])

    def test_exhibit_list_prefetches_relationships(self):
        for index in range(3):
            exhibit = Exhibit.objects.create(
                owner=self.profile, name=f"Extra {index}", slug=f"extra-{index}"
            )
            exhibit.artworks.set(self.artworks)
            exhibit.augmenteds.add(self.obj)
            exhibit.sounds.add(self.sound)
        with self.assertNumQueries(5):
            response = self.client.get("/api/v2/exhibits/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 4)

    def test_artwork_relationships_are_flat_and_other_fields_match_v1(self):
        artwork = self.artworks[0]
        artwork.description = "Artwork description"
        artwork.scale_x = 1.5
        artwork.scale_y = 2.5
        artwork.position_x = -0.5
        artwork.position_y = 0.75
        for sound in (self.sound, None):
            with self.subTest(sound=sound):
                artwork.sound = sound
                artwork.save()
                v1 = self.client.get(f"/api/v1/artworks/{artwork.pk}/").json()
                response = self.client.get(f"/api/v2/artworks/{artwork.pk}/")
                self.assertEqual(response.status_code, 200)
                for field, endpoint in (
                    ("author", "profiles"),
                    ("marker", "markers"),
                    ("augmented", "objects"),
                    ("sound", "sounds"),
                ):
                    if v1[field] is not None:
                        self.assertIsInstance(v1[field], dict)
                        v1[field] = (
                            f"http://testserver/api/v2/{endpoint}/{v1[field]['id']}/"
                        )
                self.assertEqual(response.json(), v1)
                self.assertEqual(response.json()["exhibits_count"], 1)

    def test_empty_artworks_list(self):
        Artwork.objects.all().delete()
        response = self.client.get("/api/v2/artworks/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"count": 0, "next": None, "previous": None, "results": []},
        )

    def test_flat_relationships_and_other_fields_match_v1(self):
        for endpoint, instance in (("markers", self.marker), ("objects", self.obj)):
            with self.subTest(endpoint=endpoint):
                v1 = self.client.get(f"/api/v1/{endpoint}/{instance.pk}/").json()
                response = self.client.get(f"/api/v2/{endpoint}/{instance.pk}/")
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertIsInstance(v1["owner"], dict)
                v1["owner"] = f"http://testserver/api/v2/profiles/{self.profile.pk}/"
                if endpoint == "objects":
                    self.assertIsInstance(v1["sound"], dict)
                    v1["sound"] = f"http://testserver/api/v2/sounds/{self.sound.pk}/"
                self.assertEqual(data, v1)
                self.assertEqual(data["artworks_count"], 2)
                self.assertEqual(data["exhibits_count"], 1)

    def test_relationship_links_are_absolute_and_resolvable(self):
        artwork = self.artworks[0]
        artwork.sound = self.sound
        artwork.save()
        for secure in (False, True):
            for endpoint, instance, relationships in (
                ("markers", self.marker, ("owner",)),
                ("objects", self.obj, ("owner", "sound")),
                ("artworks", artwork, ("author", "marker", "augmented", "sound")),
                ("sounds", self.sound, ("owner",)),
            ):
                with self.subTest(secure=secure, endpoint=endpoint):
                    response = self.client.get(
                        f"/api/v2/{endpoint}/{instance.pk}/", secure=secure
                    )
                    self.assertEqual(response.status_code, 200)
                    scheme = "https" if secure else "http"
                    for field in relationships:
                        link = response.json()[field]
                        self.assertTrue(
                            link.startswith(f"{scheme}://testserver/api/v2/")
                        )
                        self.assertEqual(self.client.get(link).status_code, 200)

    def test_profile_matches_v1_and_can_be_filtered_by_user(self):
        other = User.objects.create_user(username="another").profile
        response = self.client.get(f"/api/v2/profiles/{self.profile.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            self.client.get(f"/api/v1/profiles/{self.profile.pk}/").json(),
        )
        response = self.client.get("/api/v2/profiles/", {"user": other.user_id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [profile["id"] for profile in response.json()["results"]], [other.pk]
        )
        self.assertEqual(
            self.client.get("/api/v2/profiles/", {"user": "invalid"}).status_code, 422
        )

    def test_sound_fields_and_relationship_counts(self):
        for artwork in self.artworks:
            artwork.sound = self.sound
            artwork.save()
        exhibit = Exhibit.objects.get()
        exhibit.sounds.add(self.sound)
        response = self.client.get(f"/api/v2/sounds/{self.sound.pk}/")
        self.assertEqual(response.status_code, 200)
        expected = self.client.get(f"/api/v1/sounds/{self.sound.pk}/").json()
        expected["owner"] = f"http://testserver/api/v2/profiles/{self.profile.pk}/"
        expected["objects_count"] = 1
        self.assertEqual(response.json(), expected)
        self.assertEqual(response.json()["artworks_count"], 2)
        self.assertEqual(response.json()["exhibits_count"], 1)

    def test_optional_relationships_and_files_are_null(self):
        self.obj.sound = None
        self.obj.save()
        data = self.client.get(f"/api/v2/objects/{self.obj.pk}/").json()
        self.assertIsNone(data["sound"])
        self.assertIsNone(data["audio_description"])
        data = self.client.get(f"/api/v2/markers/{self.marker.pk}/").json()
        self.assertIsNone(data["thumb_img"])

    def test_audio_description_url_matches_v1(self):
        self.obj.audio_description = "objects/description.mp3"
        self.obj.save()
        v1 = self.client.get(f"/api/v1/objects/{self.obj.pk}/").json()
        v2 = self.client.get(f"/api/v2/objects/{self.obj.pk}/").json()
        self.assertEqual(v2["audio_description"], v1["audio_description"])

    def test_lists_paginate_like_v1(self):
        Marker.objects.create(owner=self.profile, source="markers/second.png")
        Object.objects.create(owner=self.profile, source="objects/second.png")
        User.objects.create_user(username="second")
        Sound.objects.create(owner=self.profile, file="sounds/second.mp3")
        Exhibit.objects.create(owner=self.profile, name="Second", slug="second")
        for endpoint in (
            "markers",
            "objects",
            "artworks",
            "profiles",
            "sounds",
            "exhibits",
        ):
            with self.subTest(endpoint=endpoint):
                url = f"/api/v2/{endpoint}/"
                response = self.client.get(url, {"limit": 1})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["count"], 2)
                self.assertEqual(len(response.json()["results"]), 1)
                self.assertEqual(
                    response.json()["next"],
                    f"http://testserver{url}?limit=1&offset=1",
                )
                first = response.json()["results"][0]
                self.assertEqual(first, self.client.get(f"{url}{first['id']}/").json())
                if endpoint == "artworks":
                    self.assertEqual(first["id"], self.artworks[0].pk)

                response = self.client.get(url, {"limit": 1, "offset": 2})
                self.assertEqual(response.json()["results"], [])
                self.assertEqual(
                    response.json()["previous"],
                    f"http://testserver{url}?limit=1&offset=1",
                )

        self.assertEqual(
            self.client.get("/api/v2/markers/", {"limit": "invalid"}).json()["count"],
            2,
        )

    def test_default_page_size_matches_v1(self):
        for index in range(20):
            Marker.objects.create(owner=self.profile, source=f"markers/{index}.png")
        response = self.client.get("/api/v2/markers/").json()
        self.assertEqual(response["count"], 21)
        self.assertEqual(len(response["results"]), 20)
        self.assertEqual(
            response["next"], "http://testserver/api/v2/markers/?limit=20&offset=20"
        )

    def test_missing_items_and_writes(self):
        for endpoint in (
            "markers",
            "objects",
            "artworks",
            "profiles",
            "sounds",
            "exhibits",
        ):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(
                    self.client.get(f"/api/v2/{endpoint}/99999/").status_code, 404
                )
                self.assertEqual(
                    self.client.post(f"/api/v2/{endpoint}/", {}).status_code, 405
                )
        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                for endpoint, pk in (
                    ("artworks", self.artworks[0].pk),
                    ("exhibits", self.exhibit.pk),
                ):
                    response = getattr(self.client, method)(f"/api/v2/{endpoint}/{pk}/")
                    self.assertEqual(response.status_code, 405)

    def test_modal_details_and_openapi(self):
        for endpoint, instance in (
            ("markers", self.marker),
            ("objects", self.obj),
            ("artworks", self.artworks[0]),
            ("sounds", self.sound),
        ):
            with self.subTest(endpoint=endpoint):
                response = self.client.get(
                    f"/api/v2/{endpoint}/{instance.pk}/",
                    {"format": "modal", "go_back_url": "/previous/"},
                )
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, instance.title)
                if endpoint == "artworks":
                    self.assertContains(response, "<svg")
                    self.assertContains(response, self.marker.title)
                    self.assertContains(response, self.obj.title)
                else:
                    self.assertContains(response, "/previous/")
                self.assertEqual(
                    self.client.get(
                        f"/api/v2/{endpoint}/", {"format": "modal"}
                    ).status_code,
                    404,
                )
        schema = self.client.get("/api/v2/openapi.json")
        self.assertEqual(schema.status_code, 200)
        self.assertIn("/api/v2/markers/", schema.json()["paths"])
        self.assertIn("/api/v2/artworks/", schema.json()["paths"])
        self.assertIn("/api/v2/artworks/{artwork_id}/", schema.json()["paths"])
        self.assertIn("/api/v2/profiles/", schema.json()["paths"])
        self.assertIn("/api/v2/profiles/{profile_id}/", schema.json()["paths"])
        self.assertIn("/api/v2/sounds/", schema.json()["paths"])
        self.assertIn("/api/v2/sounds/{sound_id}/", schema.json()["paths"])
        self.assertIn("/api/v2/exhibits/", schema.json()["paths"])
        self.assertIn("/api/v2/exhibits/{exhibit_id}/", schema.json()["paths"])
