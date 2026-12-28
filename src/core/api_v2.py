from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404, HttpRequest
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from ninja import Field, NinjaAPI, Schema
from rest_framework.fields import DateTimeField
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.request import Request

from core import qrcodes
from core.models import Artwork, Exhibit, ExhibitTypes, Marker, Object, Sound
from users.models import Profile

api = NinjaAPI(title="Jandig API", version="2.0", urls_namespace="api-v2")


@api.get("/", response=dict[str, str], url_name="api-root")
def api_root(request: HttpRequest) -> dict[str, str]:
    return {
        "markers": request.build_absolute_uri(reverse("api-v2:list_markers")),
        "objects": request.build_absolute_uri(reverse("api-v2:list_objects")),
        "artworks": request.build_absolute_uri(reverse("api-v2:list_artworks")),
        "profiles": request.build_absolute_uri(reverse("api-v2:list_profiles")),
        "sounds": request.build_absolute_uri(reverse("api-v2:list_sounds")),
        "exhibits": request.build_absolute_uri(reverse("api-v2:list_exhibits")),
        "docs": request.build_absolute_uri(reverse("api-v2:openapi-view")),
    }


def relationship_url(view_name, object_id, context):
    if object_id is None:
        return None
    path = reverse(f"api-v2:{view_name}", args=[object_id])
    return context["request"].build_absolute_uri(path)


def collection_url(view_name, context, **filters):
    path = reverse(f"api-v2:{view_name}", query=filters)
    return context["request"].build_absolute_uri(path)


def file_url(file, context):
    if not file:
        return None
    return context["request"].build_absolute_uri(file.url)


class ContentSchema(Schema):
    id: int
    owner: str
    source: str | None
    created: str = Field(json_schema_extra={"format": "date-time"})
    author: str
    title: str
    file_size: int | None
    artworks_count: int
    exhibits_count: int

    @staticmethod
    def resolve_owner(obj, context):
        return relationship_url("get_profile", obj.owner_id, context)

    @staticmethod
    def resolve_created(obj):
        return DateTimeField().to_representation(obj.created)

    @staticmethod
    def resolve_source(obj, context):
        return file_url(obj.source, context)

    @staticmethod
    def resolve_artworks_count(obj):
        return obj.api_artworks_count


class MarkerSchema(ContentSchema):
    marker_img: str | None
    print_img: str | None
    thumb_img: str | None

    @staticmethod
    def resolve_marker_img(obj, context):
        return file_url(obj.marker_img, context)

    @staticmethod
    def resolve_print_img(obj, context):
        return file_url(obj.print_img, context)

    @staticmethod
    def resolve_thumb_img(obj, context):
        return file_url(obj.thumb_img, context)


class ObjectSchema(ContentSchema):
    audio_description: str | None
    sound: str | None

    @staticmethod
    def resolve_audio_description(obj, context):
        return file_url(obj.audio_description, context)

    @staticmethod
    def resolve_sound(obj, context):
        return relationship_url("get_sound", obj.sound_id, context)


class ArtworkSchema(Schema):
    id: int
    author: str
    marker: str
    augmented: str
    title: str
    description: str
    created: str = Field(json_schema_extra={"format": "date-time"})
    exhibits_count: int
    scale_x: float
    scale_y: float
    position_x: float
    position_y: float
    sound: str | None

    @staticmethod
    def resolve_author(obj, context):
        return relationship_url("get_profile", obj.author_id, context)

    @staticmethod
    def resolve_marker(obj, context):
        return relationship_url("get_marker", obj.marker_id, context)

    @staticmethod
    def resolve_augmented(obj, context):
        return relationship_url("get_object", obj.augmented_id, context)

    @staticmethod
    def resolve_created(obj):
        return DateTimeField().to_representation(obj.created)

    @staticmethod
    def resolve_exhibits_count(obj):
        return obj.api_exhibits_count

    @staticmethod
    def resolve_sound(obj, context):
        return relationship_url("get_sound", obj.sound_id, context)


class ProfileSchema(Schema):
    id: int
    username: str = Field(validation_alias="user.username")
    user_id: int
    bio: str
    country: str
    country_name: str = Field(validation_alias="get_country_display")
    personal_site: str
    public_profile_url: str | None
    artworks_count: int = Field(validation_alias="api_artworks_count")
    markers_count: int = Field(validation_alias="api_markers_count")
    objects_count: int = Field(validation_alias="api_objects_count")
    sounds_count: int = Field(validation_alias="api_sounds_count")
    exhibits_count: int = Field(validation_alias="api_exhibits_count")
    artworks: str
    markers: str
    objects: str
    sounds: str
    exhibits: str

    @staticmethod
    def resolve_public_profile_url(obj, context):
        if not obj.user.username:
            return None
        path = reverse("public-profile", kwargs={"username": obj.user.username})
        return context["request"].build_absolute_uri(path)

    @staticmethod
    def resolve_artworks(obj, context):
        return collection_url("list_artworks", context, profile_id=obj.pk)

    @staticmethod
    def resolve_markers(obj, context):
        return collection_url("list_markers", context, profile_id=obj.pk)

    @staticmethod
    def resolve_objects(obj, context):
        return collection_url("list_objects", context, profile_id=obj.pk)

    @staticmethod
    def resolve_sounds(obj, context):
        return collection_url("list_sounds", context, profile_id=obj.pk)

    @staticmethod
    def resolve_exhibits(obj, context):
        return collection_url("list_exhibits", context, profile_id=obj.pk)


class SoundSchema(Schema):
    id: int
    owner: str
    file: str | None
    created: str = Field(json_schema_extra={"format": "date-time"})
    author: str
    title: str
    artworks_count: int
    objects_count: int
    exhibits_count: int

    @staticmethod
    def resolve_owner(obj, context):
        return relationship_url("get_profile", obj.owner_id, context)

    @staticmethod
    def resolve_file(obj, context):
        return file_url(obj.file, context)

    @staticmethod
    def resolve_created(obj):
        return DateTimeField().to_representation(obj.created)

    @staticmethod
    def resolve_artworks_count(obj):
        return obj.api_artworks_count

    @staticmethod
    def resolve_exhibits_count(obj):
        return obj.api_exhibits_count


class ExhibitSchema(Schema):
    id: int
    owner: str
    name: str
    slug: str
    artworks: str
    augmenteds: str
    sounds: str
    artworks_count: int
    augmenteds_count: int
    sounds_count: int
    created: str = Field(json_schema_extra={"format": "date-time"})
    exhibit_type: ExhibitTypes

    @staticmethod
    def resolve_owner(obj, context):
        return relationship_url("get_profile", obj.owner_id, context)

    @staticmethod
    def resolve_artworks(obj, context):
        return collection_url("list_artworks", context, exhibit_id=obj.pk)

    @staticmethod
    def resolve_augmenteds(obj, context):
        return collection_url("list_objects", context, exhibit_id=obj.pk)

    @staticmethod
    def resolve_sounds(obj, context):
        return collection_url("list_sounds", context, exhibit_id=obj.pk)

    @staticmethod
    def resolve_artworks_count(obj):
        return obj.api_artworks_count

    @staticmethod
    def resolve_augmenteds_count(obj):
        return obj.api_augmenteds_count

    @staticmethod
    def resolve_sounds_count(obj):
        return obj.api_sounds_count

    @staticmethod
    def resolve_created(obj):
        return DateTimeField().to_representation(obj.created)


class MarkerPage(Schema):
    count: int
    next: str | None
    previous: str | None
    results: list[MarkerSchema]


class ObjectPage(Schema):
    count: int
    next: str | None
    previous: str | None
    results: list[ObjectSchema]


class ArtworkPage(Schema):
    count: int
    next: str | None
    previous: str | None
    results: list[ArtworkSchema]


class ProfilePage(Schema):
    count: int
    next: str | None
    previous: str | None
    results: list[ProfileSchema]


class SoundPage(Schema):
    count: int
    next: str | None
    previous: str | None
    results: list[SoundSchema]


class ExhibitPage(Schema):
    count: int
    next: str | None
    previous: str | None
    results: list[ExhibitSchema]


def profile_content_count(model, owner_field):
    counts = (
        model.objects.filter(**{owner_field: OuterRef("pk")})
        .order_by()
        .values(owner_field)
        .annotate(total=Count("pk"))
        .values("total")
    )
    return Coalesce(Subquery(counts), 0)


def profile_queryset():
    return (
        Profile.objects.select_related("user")
        .annotate(
            api_artworks_count=profile_content_count(Artwork, "author_id"),
            api_markers_count=profile_content_count(Marker, "owner_id"),
            api_objects_count=profile_content_count(Object, "owner_id"),
            api_sounds_count=profile_content_count(Sound, "owner_id"),
            api_exhibits_count=profile_content_count(Exhibit, "owner_id"),
        )
        .order_by("id")
    )


def exhibit_queryset():
    return Exhibit.objects.annotate(
        api_artworks_count=Count("artworks", distinct=True),
        api_augmenteds_count=Count("augmenteds", distinct=True),
        api_sounds_count=Count("sounds", distinct=True),
    ).order_by("-id")


def sound_queryset():
    return Sound.objects.annotate(
        api_artworks_count=Count("artworks", distinct=True),
        objects_count=Count("ar_objects", distinct=True),
        api_exhibits_count=Count("exhibits", distinct=True),
    ).order_by("id")


def artwork_queryset():
    return Artwork.objects.annotate(
        api_exhibits_count=Count("exhibits", distinct=True)
    ).order_by("id")


def content_queryset(model):
    return model.objects.annotate(
        api_artworks_count=Count("artworks", distinct=True),
        exhibits_count=Count("artworks__exhibits", distinct=True),
    ).order_by("id")


def paginate(request, queryset):
    paginator = LimitOffsetPagination()
    results = paginator.paginate_queryset(queryset, Request(request))
    return {
        "count": paginator.count,
        "next": paginator.get_next_link(),
        "previous": paginator.get_previous_link(),
        "results": results,
    }


def check_format(format, *, detail=False):
    if format not in (("json", "modal") if detail else ("json",)):
        raise Http404


@api.get("/markers/", response=MarkerPage, tags=["markers"])
def list_markers(
    request,
    limit: str | None = None,
    offset: str | None = None,
    format: str = "json",
    profile_id: int | None = None,
):
    check_format(format)
    queryset = content_queryset(Marker)
    if profile_id is not None:
        queryset = queryset.filter(owner_id=profile_id)
    return paginate(request, queryset)


@api.get("/markers/{marker_id}/", response=MarkerSchema, tags=["markers"])
def get_marker(request, marker_id: int, format: str = "json"):
    check_format(format, detail=True)
    marker = get_object_or_404(content_queryset(Marker), pk=marker_id)
    if format == "modal":
        return render(
            request,
            "core/templates/marker_modal.jinja2",
            {"marker": marker, "go_back_url": request.GET.get("go_back_url")},
        )
    return marker


@api.get("/objects/", response=ObjectPage, tags=["objects"])
def list_objects(
    request,
    limit: str | None = None,
    offset: str | None = None,
    format: str = "json",
    exhibit_id: int | None = None,
    profile_id: int | None = None,
):
    check_format(format)
    queryset = content_queryset(Object)
    if exhibit_id is not None:
        queryset = queryset.filter(exhibits__id=exhibit_id)
    if profile_id is not None:
        queryset = queryset.filter(owner_id=profile_id)
    return paginate(request, queryset)


@api.get("/objects/{object_id}/", response=ObjectSchema, tags=["objects"])
def get_object(request, object_id: int, format: str = "json"):
    check_format(format, detail=True)
    obj = get_object_or_404(content_queryset(Object), pk=object_id)
    if format == "modal":
        return render(
            request,
            "core/templates/object_modal.jinja2",
            {"ar_object": obj, "go_back_url": request.GET.get("go_back_url")},
        )
    return obj


@api.get("/artworks/", response=ArtworkPage, tags=["artworks"])
def list_artworks(
    request,
    limit: str | None = None,
    offset: str | None = None,
    format: str = "json",
    exhibit_id: int | None = None,
    profile_id: int | None = None,
):
    check_format(format)
    queryset = artwork_queryset()
    if exhibit_id is not None:
        queryset = queryset.filter(exhibits__id=exhibit_id)
    if profile_id is not None:
        queryset = queryset.filter(author_id=profile_id)
    return paginate(request, queryset)


@api.get("/artworks/{artwork_id}/", response=ArtworkSchema, tags=["artworks"])
def get_artwork(request, artwork_id: int, format: str = "json"):
    check_format(format, detail=True)
    artwork = get_object_or_404(artwork_queryset(), pk=artwork_id)
    if format == "modal":
        return render(
            request,
            "core/templates/artwork_modal.jinja2",
            {
                "artwork": artwork,
                "qr_code": qrcodes.inline_svg(qrcodes.artwork_url(request, artwork)),
            },
        )
    return artwork


@api.get("/profiles/", response=ProfilePage, tags=["profiles"])
def list_profiles(
    request,
    limit: str | None = None,
    offset: str | None = None,
    format: str = "json",
    user: int | None = None,
):
    check_format(format)
    queryset = profile_queryset()
    if user is not None:
        queryset = queryset.filter(user_id=user)
    return paginate(request, queryset)


@api.get("/profiles/{profile_id}/", response=ProfileSchema, tags=["profiles"])
def get_profile(request, profile_id: int, format: str = "json"):
    check_format(format)
    return get_object_or_404(profile_queryset(), pk=profile_id)


@api.get("/sounds/", response=SoundPage, tags=["sounds"])
def list_sounds(
    request,
    limit: str | None = None,
    offset: str | None = None,
    format: str = "json",
    exhibit_id: int | None = None,
    profile_id: int | None = None,
):
    check_format(format)
    queryset = sound_queryset()
    if exhibit_id is not None:
        queryset = queryset.filter(exhibits__id=exhibit_id)
    if profile_id is not None:
        queryset = queryset.filter(owner_id=profile_id)
    return paginate(request, queryset)


@api.get("/sounds/{sound_id}/", response=SoundSchema, tags=["sounds"])
def get_sound(request, sound_id: int, format: str = "json"):
    check_format(format, detail=True)
    sound = get_object_or_404(sound_queryset(), pk=sound_id)
    if format == "modal":
        return render(
            request,
            "core/templates/sound_modal.jinja2",
            {"sound": sound, "go_back_url": request.GET.get("go_back_url")},
        )
    return sound


@api.get("/exhibits/", response=ExhibitPage, tags=["exhibits"])
def list_exhibits(
    request,
    limit: str | None = None,
    offset: str | None = None,
    format: str = "json",
    owner: int | None = None,
    search: str | None = None,
    profile_id: int | None = None,
    exhibit_type: ExhibitTypes | None = None,
):
    check_format(format)
    queryset = exhibit_queryset()
    if owner is not None:
        queryset = queryset.filter(owner_id=owner)
    if profile_id is not None:
        queryset = queryset.filter(owner_id=profile_id)
    if search:
        queryset = queryset.filter(name__icontains=search)
    if exhibit_type is not None:
        queryset = queryset.filter(exhibit_type=exhibit_type)
    return paginate(request, queryset)


@api.get("/exhibits/{exhibit_id}/", response=ExhibitSchema, tags=["exhibits"])
def get_exhibit(request, exhibit_id: int, format: str = "json"):
    check_format(format)
    return get_object_or_404(exhibit_queryset(), pk=exhibit_id)
