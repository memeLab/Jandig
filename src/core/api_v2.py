from django.db.models import Count
from django.http import Http404, HttpRequest
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from ninja import Field, NinjaAPI, Schema
from rest_framework.fields import DateTimeField
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.request import Request

from core import qrcodes
from core.models import Artwork, Marker, Object

api = NinjaAPI(title="Jandig API", version="2.0", urls_namespace="api-v2")


@api.get("/", response=dict[str, str], url_name="api-root")
def api_root(request: HttpRequest) -> dict[str, str]:
    return {
        "markers": request.build_absolute_uri(reverse("api-v2:list_markers")),
        "objects": request.build_absolute_uri(reverse("api-v2:list_objects")),
        "artworks": request.build_absolute_uri(reverse("api-v2:list_artworks")),
    }


def file_url(file, context):
    if not file:
        return None
    return context["request"].build_absolute_uri(file.url)


class ContentSchema(Schema):
    id: int
    owner: int
    source: str | None
    created: str = Field(json_schema_extra={"format": "date-time"})
    author: str
    title: str
    file_size: int | None
    artworks_count: int
    exhibits_count: int

    @staticmethod
    def resolve_owner(obj):
        return obj.owner_id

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
    sound: int | None

    @staticmethod
    def resolve_audio_description(obj, context):
        return file_url(obj.audio_description, context)

    @staticmethod
    def resolve_sound(obj):
        return obj.sound_id


class ArtworkSchema(Schema):
    id: int
    author: int
    marker: int
    augmented: int
    title: str
    description: str
    created: str = Field(json_schema_extra={"format": "date-time"})
    exhibits_count: int
    scale_x: float
    scale_y: float
    position_x: float
    position_y: float
    sound: int | None

    @staticmethod
    def resolve_author(obj):
        return obj.author_id

    @staticmethod
    def resolve_marker(obj):
        return obj.marker_id

    @staticmethod
    def resolve_augmented(obj):
        return obj.augmented_id

    @staticmethod
    def resolve_created(obj):
        return DateTimeField().to_representation(obj.created)

    @staticmethod
    def resolve_exhibits_count(obj):
        return obj.api_exhibits_count

    @staticmethod
    def resolve_sound(obj):
        return obj.sound_id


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
    request, limit: str | None = None, offset: str | None = None, format: str = "json"
):
    check_format(format)
    return paginate(request, content_queryset(Marker))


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
    request, limit: str | None = None, offset: str | None = None, format: str = "json"
):
    check_format(format)
    return paginate(request, content_queryset(Object))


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
    request, limit: str | None = None, offset: str | None = None, format: str = "json"
):
    check_format(format)
    return paginate(request, artwork_queryset())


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
