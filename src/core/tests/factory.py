import json
import os
import random

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from factory import Faker, LazyAttribute, SubFactory, Trait, post_generation
from factory.django import DjangoModelFactory

from core.marker_utils import generate_marker_variants
from core.models import Artwork, Exhibit, ExhibitTypes, Marker, Object, Sound
from users.tests.factory import ProfileFactory

BASE_COLLECTION_DIR = settings.ROOT_DIR + "collection/"


def choose_random_object_file(_):
    """
    Randomly selects a file from the collection/objects folder.
    """
    objects_dir = os.path.join(BASE_COLLECTION_DIR, "objects/")
    files = [
        f
        for f in os.listdir(objects_dir)
        if os.path.isfile(os.path.join(objects_dir, f))
    ]
    file = random.choice(files)
    file_path = os.path.join(objects_dir, file)
    with open(file_path, "rb") as f:
        return ContentFile(f.read(), name=file)


def choose_random_marker_file(_):
    """
    Randomly selects a file from the collection/markers folder.
    """
    markers_dir = os.path.join(BASE_COLLECTION_DIR, "markers/")
    files = [
        f
        for f in os.listdir(markers_dir)
        if os.path.isfile(os.path.join(markers_dir, f))
    ]
    file = random.choice(files)
    file_path = os.path.join(markers_dir, file)
    with open(file_path, "rb") as f:
        return ContentFile(f.read(), name=file)


def choose_random_sound_file(_):
    """
    Randomly selects a file from the collection/sounds folder.
    """
    sounds_dir = os.path.join(BASE_COLLECTION_DIR, "sounds/")
    files = [
        f for f in os.listdir(sounds_dir) if os.path.isfile(os.path.join(sounds_dir, f))
    ]
    file = random.choice(files)
    file_path = os.path.join(sounds_dir, file)
    with open(file_path, "rb") as f:
        return ContentFile(f.read(), name=file)


class ObjectFactory(DjangoModelFactory):
    class Meta:
        model = Object
        skip_postgeneration_save = True

    owner = SubFactory(ProfileFactory)

    # Randomly select a file from the test_files folder for the source field
    source = LazyAttribute(choose_random_object_file)

    author = Faker("name")
    title = Faker("sentence", nb_words=3)

    file_size = Faker("random_int", min=1000, max=1_000_000)
    file_name_original = Faker("slug")
    file_extension = LazyAttribute(lambda obj: obj.source.name.split(".")[-1])

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        file_fields = (
            "source",
            "audio_description",
            "thumbnail",
            "spritesheet_file",
            "spritesheet_metadata",
        )
        files = {name: kwargs.pop(name) for name in file_fields if name in kwargs}
        with transaction.atomic(using=cls._meta.database):
            # File upload paths require the ID assigned by the initial insert.
            obj = super()._create(model_class, *args, **kwargs)
            for name, file in files.items():
                setattr(obj, name, file)
            if files:
                obj.save(update_fields=list(files))
        return obj

    @post_generation
    def generate_spritesheet(obj, create, extracted, **kwargs):
        """Generate fake spritesheet files for GIF objects."""
        if not create:
            return
        if obj.file_extension == "gif":
            fake_png = ContentFile(b"\x89PNG\r\n\x1a\n", name="spritesheet.png")
            obj.spritesheet_file.save(
                f"objects/{obj.pk}/spritesheet.png", fake_png, save=False
            )
            metadata = {"frames": 4, "frameWidth": 100, "frameHeight": 100}
            fake_meta = ContentFile(json.dumps(metadata).encode(), name="metadata.json")
            obj.spritesheet_metadata.save(
                f"objects/{obj.pk}/metadata.json", fake_meta, save=False
            )
        obj.save()


class MarkerFactory(DjangoModelFactory):
    class Meta:
        model = Marker
        skip_postgeneration_save = True

    owner = SubFactory(ProfileFactory)

    # Randomly select a file from the test_files folder for the source field
    source = LazyAttribute(choose_random_marker_file)

    title = Faker("sentence", nb_words=3)
    author = Faker("name")

    file_size = Faker("random_int", min=1000, max=1_000_000)

    @post_generation
    def generate_variants(obj, create, extracted, **kwargs):
        if not create or extracted is False:
            return
        generate_marker_variants(obj)


class ArtworkFactory(DjangoModelFactory):
    class Meta:
        model = Artwork

    author = SubFactory(ProfileFactory)  # Use ProfileFactory for the author
    marker = SubFactory(MarkerFactory)  # Use MarkerFactory for the marker
    augmented = SubFactory(ObjectFactory)  # Use ObjectFactory for the augmented object

    title = Faker("sentence", nb_words=3)  # Generate a random title
    description = Faker("text", max_nb_chars=200)  # Generate a random description

    scale_x = LazyAttribute(lambda _: round(random.uniform(0.1, 5), 2))
    scale_y = LazyAttribute(lambda _: round(random.uniform(0.1, 5), 2))
    position_x = LazyAttribute(lambda _: round(random.uniform(-2, 2), 2))
    position_y = LazyAttribute(lambda _: round(random.uniform(-2, 2), 2))


class ExhibitFactory(DjangoModelFactory):
    class Meta:
        model = Exhibit
        skip_postgeneration_save = True

    class Params:
        lightweight = Trait(artworks=[], augmenteds=[])

    owner = SubFactory(ProfileFactory)  # Use ProfileFactory for the owner
    name = Faker("sentence", nb_words=3)  # Generate a random unique name
    slug = LazyAttribute(
        lambda obj: obj.name.lower().replace(" ", "-").replace(".", "")
    )  # Generate a slug based on the name

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        artworks_data = kwargs.pop("artworks", [])
        augmenteds_data = kwargs.pop("augmenteds", [])
        instance = super()._create(model_class, *args, **kwargs)
        if artworks_data:
            instance.artworks.set(artworks_data)
        if augmenteds_data:
            instance.augmenteds.set(augmenteds_data)
        return instance

    @post_generation
    def artworks(self, create, extracted, **kwargs):
        if not create:
            return
        if extracted is not None:
            self.artworks.set(extracted)
        else:
            self.artworks.set(
                [
                    ArtworkFactory(author=self.owner)
                    for _ in range(random.randint(1, 10))
                ]
            )

    @post_generation
    def augmenteds(self, create, extracted, **kwargs):
        if not create:
            return
        if extracted is not None:
            self.augmenteds.set(extracted)
        else:
            augmented = random.randint(0, 5)
            self.augmenteds.set(
                [ObjectFactory(owner=self.owner) for _ in range(augmented)]
            )
            if augmented > 0:
                self.exhibit_type = ExhibitTypes.MR
                self.save()


class SoundFactory(DjangoModelFactory):
    class Meta:
        model = Sound

    owner = SubFactory(ProfileFactory)
    file = LazyAttribute(choose_random_sound_file)
    title = Faker("sentence", nb_words=3)
    author = Faker("name")
