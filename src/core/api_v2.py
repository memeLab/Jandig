from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from ninja import Field, NinjaAPI, Schema
from rest_framework.fields import DateTimeField
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.request import Request

from core.models import Marker, Object

api = NinjaAPI(title="Jandig API", version="2.0", urls_namespace="api-v2")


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
