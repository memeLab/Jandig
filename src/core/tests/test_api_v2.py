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
                        "docs": f"{scheme}://testserver/api/v2/docs",
                    },
                )
                for url in response.json().values():
                    self.assertEqual(self.client.get(url).status_code, 200)

    @classmethod
    def setUpTestData(cls):
        cls.profile = User.objects.create_user(username="owner").profile
        cls.marker = Marker.objects.create(
            owner=cls.profile,
            source="markers/source.png",
            marker_img="markers/marker.png",
            print_img="markers/print.png",
            title="Marker",
            author="Author",
        )
        cls.sound = Sound.objects.create(
            owner=cls.profile, file="sounds/sound.mp3", title="Sound", author="Author"
        )
        cls.obj = Object.objects.create(
            owner=cls.profile,
            source="objects/source.png",
            sound=cls.sound,
            title="Object",
            author="Author",
            file_extension="png",
        )
        cls.artworks = [
            Artwork.objects.create(
                author=cls.profile, marker=cls.marker, augmented=cls.obj, title=title
            )
            for title in ("First", "Second")
        ]
        cls.exhibit = Exhibit.objects.create(
            owner=cls.profile, name="Exhibit", slug="exhibit"
        )
        cls.exhibit.artworks.set(cls.artworks)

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
                    member_ids = [item["id"] for item in expected[field]]
                    expected[f"{field}_count"] = len(member_ids)
                    expected[field] = (
                        f"{scheme}://testserver/api/v2/{endpoint}/"
                        f"?exhibit_id={self.exhibit.pk}"
                    )
                    collection = self.client.get(expected[field])
                    self.assertEqual(collection.status_code, 200)
                    self.assertEqual(
                        [item["id"] for item in collection.json()["results"]],
                        member_ids,
                    )
                self.assertEqual(response.json(), expected)

    def test_exhibit_counts_are_distinct_and_include_zeroes_without_extra_queries(self):
        self.exhibit.augmenteds.set(
            [self.obj]
            + [
                Object.objects.create(owner=self.profile, source=f"objects/{index}.png")
                for index in range(2)
            ]
        )
        self.exhibit.sounds.set(
            [self.sound]
            + [
                Sound.objects.create(owner=self.profile, file=f"sounds/{index}.mp3")
                for index in range(3)
            ]
        )
        empty = Exhibit.objects.create(owner=self.profile, name="Empty", slug="empty")
        with self.assertNumQueries(2):
            response = self.client.get("/api/v2/exhibits/")
        self.assertEqual(response.status_code, 200)
        exhibits = {item["id"]: item for item in response.json()["results"]}
        for exhibit, counts in (
            (
                self.exhibit,
                {"artworks_count": 2, "augmenteds_count": 3, "sounds_count": 4},
            ),
            (empty, {"artworks_count": 0, "augmenteds_count": 0, "sounds_count": 0}),
        ):
            with self.subTest(exhibit=exhibit.pk):
                with self.assertNumQueries(1):
                    response = self.client.get(f"/api/v2/exhibits/{exhibit.pk}/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), exhibits[exhibit.pk])
                for field, count in counts.items():
                    self.assertEqual(response.json()[field], count)

    def test_exhibit_relationships_only_include_direct_members(self):
        response = self.client.get(f"/api/v2/exhibits/{self.exhibit.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["artworks_count"], 2)
        self.assertEqual(
            self.client.get(response.json()["artworks"]).json()["count"], 2
        )
        for field in ("augmenteds", "sounds"):
            self.assertEqual(response.json()[f"{field}_count"], 0)
            collection = self.client.get(response.json()[field]).json()
            self.assertEqual(collection["count"], 0)
            self.assertEqual(collection["results"], [])
        self.exhibit.artworks.clear()
        response = self.client.get(f"/api/v2/exhibits/{self.exhibit.pk}/")
        for field in ("artworks", "augmenteds", "sounds"):
            self.assertEqual(response.json()[f"{field}_count"], 0)
            self.assertEqual(
                self.client.get(response.json()[field]).json(),
                {"count": 0, "next": None, "previous": None, "results": []},
            )

    def test_exhibit_collection_filters_preserve_pagination_and_member_fields(self):
        other = Exhibit.objects.create(owner=self.profile, name="Other", slug="other")
        objects = [
            self.obj,
            Object.objects.create(owner=self.profile, source="objects/second.png"),
        ]
        sounds = [
            self.sound,
            Sound.objects.create(owner=self.profile, file="sounds/second.mp3"),
        ]
        self.exhibit.augmenteds.set(objects)
        self.exhibit.sounds.set(sounds)
        outside_artwork = Artwork.objects.create(
            author=self.profile, marker=self.marker, augmented=self.obj, title="Outside"
        )
        outside_object = Object.objects.create(
            owner=self.profile, source="objects/outside.png"
        )
        outside_sound = Sound.objects.create(
            owner=self.profile, file="sounds/outside.mp3"
        )
        other.artworks.set([self.artworks[0], outside_artwork])
        other.augmenteds.set([self.obj, outside_object])
        other.sounds.set([self.sound, outside_sound])
        for endpoint, members in (
            ("artworks", self.artworks),
            ("objects", objects),
            ("sounds", sounds),
        ):
            with self.subTest(endpoint=endpoint):
                response = self.client.get(
                    f"/api/v2/{endpoint}/",
                    {"exhibit_id": self.exhibit.pk, "limit": 1},
                )
                self.assertEqual(response.status_code, 200)
                first = response.json()
                self.assertEqual(first["count"], 2)
                self.assertEqual(first["results"][0]["id"], members[0].pk)
                second = self.client.get(first["next"]).json()
                self.assertEqual(second["count"], 2)
                self.assertEqual(second["results"][0]["id"], members[1].pk)
                self.assertIsNone(second["next"])
                self.assertEqual(self.client.get(second["previous"]).json(), first)
                for page, member in ((first, members[0]), (second, members[1])):
                    detail = self.client.get(f"/api/v2/{endpoint}/{member.pk}/")
                    self.assertEqual(page["results"][0], detail.json())

    def test_exhibit_collection_filters_handle_missing_and_invalid_ids(self):
        for endpoint in ("artworks", "objects", "sounds"):
            with self.subTest(endpoint=endpoint):
                response = self.client.get(
                    f"/api/v2/{endpoint}/", {"exhibit_id": 99999}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.json(),
                    {"count": 0, "next": None, "previous": None, "results": []},
                )
                for exhibit_id in ("invalid", ""):
                    self.assertEqual(
                        self.client.get(
                            f"/api/v2/{endpoint}/", {"exhibit_id": exhibit_id}
                        ).status_code,
                        422,
                    )

    def test_exhibit_collection_links_return_ten_members_in_one_page(self):
        for index in range(8):
            self.exhibit.artworks.add(
                Artwork.objects.create(
                    author=self.profile,
                    marker=self.marker,
                    augmented=self.obj,
                    title=f"Extra {index}",
                )
            )
        self.exhibit.augmenteds.add(self.obj)
        self.exhibit.sounds.add(self.sound)
        for index in range(9):
            self.exhibit.augmenteds.add(
                Object.objects.create(owner=self.profile, source=f"objects/{index}.png")
            )
            self.exhibit.sounds.add(
                Sound.objects.create(owner=self.profile, file=f"sounds/{index}.mp3")
            )
        exhibit = self.client.get(f"/api/v2/exhibits/{self.exhibit.pk}/").json()
        for field in ("artworks", "augmenteds", "sounds"):
            with self.subTest(field=field):
                self.assertEqual(exhibit[f"{field}_count"], 10)
                response = self.client.get(exhibit[field])
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["count"], 10)
                self.assertEqual(len(response.json()["results"]), 10)
                self.assertIsNone(response.json()["next"])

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

    def test_exhibit_type_filters(self):
        mr_exhibit = Exhibit.objects.create(
            owner=self.profile,
            name="MR exhibit",
            slug="mr-exhibit",
            exhibit_type=ExhibitTypes.MR,
        )
        for exhibit_type, expected in (
            ("AR", self.exhibit),
            ("MR", mr_exhibit),
        ):
            with self.subTest(exhibit_type=exhibit_type):
                response = self.client.get(
                    "/api/v2/exhibits/", {"exhibit_type": exhibit_type}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["count"], 1)
                self.assertEqual(
                    [item["id"] for item in response.json()["results"]],
                    [expected.pk],
                )

    def test_exhibit_type_filter_combines_with_filters_and_pagination(self):
        other = User.objects.create_user(username="other").profile
        matching = [
            Exhibit.objects.create(
                owner=self.profile,
                name=f"MR exhibit {index}",
                slug=f"mr-exhibit-{index}",
                exhibit_type=ExhibitTypes.MR,
            )
            for index in range(2)
        ]
        Exhibit.objects.create(
            owner=other,
            name="Other MR exhibit",
            slug="other-mr-exhibit",
            exhibit_type=ExhibitTypes.MR,
        )
        Exhibit.objects.create(
            owner=self.profile,
            name="Unrelated",
            slug="unrelated-mr",
            exhibit_type=ExhibitTypes.MR,
        )
        response = self.client.get(
            "/api/v2/exhibits/",
            {
                "exhibit_type": "MR",
                "owner": self.profile.pk,
                "profile_id": self.profile.pk,
                "search": "EXHIBIT",
                "limit": 1,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 2)
        self.assertEqual(response.json()["results"][0]["id"], matching[1].pk)
        self.assertIn("exhibit_type=MR", response.json()["next"])
        next_page = self.client.get(response.json()["next"])
        self.assertEqual(next_page.status_code, 200)
        self.assertEqual(next_page.json()["count"], 2)
        self.assertEqual(next_page.json()["results"][0]["id"], matching[0].pk)
        self.assertIsNone(next_page.json()["next"])

    def test_exhibit_type_filter_handles_empty_results_and_invalid_values(self):
        response = self.client.get("/api/v2/exhibits/", {"exhibit_type": "MR"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 0)
        self.assertEqual(response.json()["results"], [])
        for exhibit_type in ("invalid", "", "mr", "ar"):
            with self.subTest(exhibit_type=exhibit_type):
                response = self.client.get(
                    "/api/v2/exhibits/", {"exhibit_type": exhibit_type}
                )
                self.assertEqual(response.status_code, 422)

    def test_exhibit_list_does_not_load_related_content(self):
        for index in range(3):
            exhibit = Exhibit.objects.create(
                owner=self.profile, name=f"Extra {index}", slug=f"extra-{index}"
            )
            exhibit.artworks.set(self.artworks)
            exhibit.augmenteds.add(self.obj)
            exhibit.sounds.add(self.sound)
        with self.assertNumQueries(2):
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

    def test_profile_retains_v1_fields_and_can_be_filtered_by_user(self):
        other = User.objects.create_user(username="another").profile
        response = self.client.get(f"/api/v2/profiles/{self.profile.pk}/")
        self.assertEqual(response.status_code, 200)
        legacy = self.client.get(f"/api/v1/profiles/{self.profile.pk}/").json()
        for field, value in legacy.items():
            self.assertEqual(response.json()[field], value)
        response = self.client.get("/api/v2/profiles/", {"user": other.user_id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [profile["id"] for profile in response.json()["results"]], [other.pk]
        )
        self.assertEqual(
            self.client.get("/api/v2/profiles/", {"user": "invalid"}).status_code, 422
        )

    def test_profile_details_counts_and_collection_links(self):
        self.profile.bio = "Artist biography"
        self.profile.country = "BR"
        self.profile.personal_site = "https://example.test/"
        self.profile.save()
        other = User.objects.create_user(username="other").profile
        foreign_marker = Marker.objects.create(owner=other, source="markers/other.png")
        foreign_object = Object.objects.create(owner=other, source="objects/other.png")
        foreign_sound = Sound.objects.create(owner=other, file="sounds/other.mp3")
        foreign_artwork = Artwork.objects.create(
            author=other, marker=self.marker, augmented=self.obj, title="Other artwork"
        )
        foreign_exhibit = Exhibit.objects.create(
            owner=other, name="Other exhibit", slug="other-exhibit"
        )
        foreign_exhibit.artworks.set(self.artworks)
        expected = {
            self.profile.pk: {
                "artworks": [artwork.pk for artwork in self.artworks],
                "markers": [self.marker.pk],
                "objects": [self.obj.pk],
                "sounds": [self.sound.pk],
                "exhibits": [self.exhibit.pk],
            },
            other.pk: {
                "artworks": [foreign_artwork.pk],
                "markers": [foreign_marker.pk],
                "objects": [foreign_object.pk],
                "sounds": [foreign_sound.pk],
                "exhibits": [foreign_exhibit.pk],
            },
        }
        for secure in (False, True):
            for profile in (self.profile, other):
                with self.subTest(secure=secure, profile=profile.pk):
                    with self.assertNumQueries(1):
                        response = self.client.get(
                            f"/api/v2/profiles/{profile.pk}/", secure=secure
                        )
                    self.assertEqual(response.status_code, 200)
                    data = response.json()
                    self.assertEqual(data["bio"], profile.bio)
                    self.assertEqual(data["country"], profile.country)
                    self.assertEqual(
                        data["country_name"], profile.get_country_display()
                    )
                    self.assertEqual(data["personal_site"], profile.personal_site)
                    scheme = "https" if secure else "http"
                    self.assertEqual(
                        data["public_profile_url"],
                        f"{scheme}://testserver/users/{profile.user.username}/",
                    )
                    for field, ids in expected[profile.pk].items():
                        self.assertEqual(data[f"{field}_count"], len(ids))
                        self.assertEqual(
                            data[field],
                            f"{scheme}://testserver/api/v2/{field}/?profile_id={profile.pk}",
                        )
                        page = self.client.get(data[field] + "&limit=1").json()
                        self.assertEqual(page["count"], len(ids))
                        found = [item["id"] for item in page["results"]]
                        if page["next"]:
                            next_page = self.client.get(page["next"]).json()
                            self.assertEqual(next_page["count"], len(ids))
                            found.extend(item["id"] for item in next_page["results"])
                        self.assertEqual(found, ids)

    def test_empty_profile_fields_and_counts_are_returned_without_extra_queries(self):
        empty = User.objects.create(username="", email="private@example.test").profile
        with self.assertNumQueries(2):
            response = self.client.get("/api/v2/profiles/")
        self.assertEqual(response.status_code, 200)
        profiles = {profile["id"]: profile for profile in response.json()["results"]}
        with self.assertNumQueries(1):
            response = self.client.get(f"/api/v2/profiles/{empty.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), profiles[empty.pk])
        for field in ("bio", "country", "country_name", "personal_site"):
            self.assertEqual(response.json()[field], "")
        self.assertIsNone(response.json()["public_profile_url"])
        for field in ("artworks", "markers", "objects", "sounds", "exhibits"):
            self.assertEqual(response.json()[f"{field}_count"], 0)
        for field in ("email", "password", "last_login", "is_staff", "is_superuser"):
            self.assertNotIn(field, response.json())

    def test_profile_filters_validate_ids_and_handle_missing_profiles(self):
        for endpoint in ("markers", "objects", "artworks", "sounds", "exhibits"):
            with self.subTest(endpoint=endpoint):
                response = self.client.get(
                    f"/api/v2/{endpoint}/", {"profile_id": 99999}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["count"], 0)
                self.assertEqual(response.json()["results"], [])
                for profile_id in ("invalid", ""):
                    self.assertEqual(
                        self.client.get(
                            f"/api/v2/{endpoint}/", {"profile_id": profile_id}
                        ).status_code,
                        422,
                    )

    def test_profile_filters_combine_with_existing_exhibit_filters(self):
        other = User.objects.create_user(username="other").profile
        foreign_artwork = Artwork.objects.create(
            author=other, marker=self.marker, augmented=self.obj, title="Foreign"
        )
        foreign_object = Object.objects.create(owner=other, source="objects/other.png")
        foreign_sound = Sound.objects.create(owner=other, file="sounds/other.mp3")
        self.exhibit.artworks.add(foreign_artwork)
        self.exhibit.augmenteds.set([self.obj, foreign_object])
        self.exhibit.sounds.set([self.sound, foreign_sound])
        for endpoint, ids in (
            ("artworks", [artwork.pk for artwork in self.artworks]),
            ("objects", [self.obj.pk]),
            ("sounds", [self.sound.pk]),
        ):
            with self.subTest(endpoint=endpoint):
                response = self.client.get(
                    f"/api/v2/{endpoint}/",
                    {"profile_id": self.profile.pk, "exhibit_id": self.exhibit.pk},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    [item["id"] for item in response.json()["results"]], ids
                )
        for owner, ids in ((self.profile.pk, [self.exhibit.pk]), (other.pk, [])):
            response = self.client.get(
                "/api/v2/exhibits/",
                {"profile_id": self.profile.pk, "owner": owner, "search": "exhibit"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual([item["id"] for item in response.json()["results"]], ids)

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
