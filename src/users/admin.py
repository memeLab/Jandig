from typing import Any

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.db.models.query import QuerySet
from django.http import HttpRequest
from django.utils.html import format_html

from core.utils import get_admin_url
from users.models import Profile

admin.site.unregister(User)

HTML_LINK = '<a href="{}">{}</a>'


class NoArtFilter(admin.SimpleListFilter):
    title = "Art Qtdy"

    # Parameter for the filter that will be used in the URL query.
    parameter_name = "art_qtd"

    def lookups(self, request, model_admin):
        return [
            ("no_artwork", "Zero Artworks"),
            ("no_marker", "Zero Markers"),
            ("no_objects", "Zero Objects"),
            ("no_exhibits", "Zero Exhibits"),
            ("no_art", "Zero Content"),
        ]

    def queryset(self, request, queryset):
        conditions = Q()
        if not self.value():
            return queryset
        query = self.value().split(",")
        if "no_artwork" in query or "no_art" in query:
            queryset = queryset.annotate(_artworks_count=Count("artworks"))
            conditions &= Q(_artworks_count=0)
        if "no_marker" in query or "no_art" in query:
            queryset = queryset.annotate(_markers_count=Count("markers"))
            conditions &= Q(_markers_count=0)
        if "no_objects" in query or "no_art" in query:
            queryset = queryset.annotate(_ar_objects_count=Count("ar_objects"))
            conditions &= Q(_ar_objects_count=0)
        if "no_exhibits" in query or "no_art" in query:
            queryset = queryset.annotate(_exhibits_count=Count("exhibits"))
            conditions &= Q(_exhibits_count=0)

        # Apply the filter
        filtered_queryset = queryset.filter(conditions)
        return filtered_queryset


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "user_link",
        "artworks_count",
        "markers_count",
        "ar_objects_count",
        "exhibits_count",
        "created",
        "last_login",
    ]
    ordering = ["-id"]
    list_filter = [NoArtFilter]

    def delete_queryset(self, request, queryset):
        """Delete queryset and related users"""
        for profile in queryset:
            user = profile.user
            profile.delete()
            user.delete()

    def get_queryset(self, request):
        queryset = (
            super()
            .get_queryset(request)
            .select_related("user")
            .prefetch_related("artworks", "markers", "exhibits", "ar_objects")
            .annotate(
                _artworks_count=Count("artworks", distinct=True),
                _markers_count=Count("markers", distinct=True),
                _ar_objects_count=Count("ar_objects", distinct=True),
                _exhibits_count=Count("exhibits", distinct=True),
            )
        )
        return queryset

    @admin.display(description="Artworks Count", ordering="_artworks_count")
    def artworks_count(self, obj):
        """Link to related Artworks"""
        if obj.artworks_count == 0:
            return obj.artworks_count
        artworks_list = ",".join([str(artwork.id) for artwork in obj.artworks.all()])

        link = get_admin_url() + "core/artwork/?id__in=" + str(artworks_list)
        return format_html(HTML_LINK, link, obj.artworks_count)

    @admin.display(description="Markers Count", ordering="_markers_count")
    def markers_count(self, obj):
        """Link to related Markers"""
        if obj.markers_count == 0:
            return obj.markers_count
        markers_list = ",".join([str(marker.id) for marker in obj.markers.all()])

        link = get_admin_url() + "core/marker/?id__in=" + str(markers_list)
        return format_html(HTML_LINK, link, obj.markers_count)

    @admin.display(description="AR Objects Count", ordering="_ar_objects_count")
    def ar_objects_count(self, obj):
        """Link to related AR Objects"""
        if obj.ar_objects_count == 0:
            return obj.ar_objects_count
        ar_objects_list = ",".join(
            [str(ar_object.id) for ar_object in obj.ar_objects.all()]
        )

        link = get_admin_url() + "core/object/?id__in=" + str(ar_objects_list)
        return format_html(HTML_LINK, link, obj.ar_objects_count)

    @admin.display(description="Exhibits Count", ordering="_exhibits_count")
    def exhibits_count(self, obj):
        """Link to related Exhibits"""
        if obj.exhibits_count == 0:
            return obj.exhibits_count
        exhibits_list = ",".join([str(exhibit.id) for exhibit in obj.exhibits.all()])

        link = get_admin_url() + "core/exhibit/?id__in=" + str(exhibits_list)
        return format_html(HTML_LINK, link, obj.exhibits_count)

    @admin.display(description="Created", ordering="user__date_joined")
    def created(self, obj):
        return obj.user.date_joined

    @admin.display(description="Last Login", ordering="user__last_login")
    def last_login(self, obj):
        return obj.user.last_login

    def user_link(self, obj):
        """Link to related User"""
        link = get_admin_url() + "auth/user/?id=" + str(obj.user.id)
        return format_html(HTML_LINK, link, obj.user.username)


@admin.register(User)
class JandigUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "profile_link",
        "last_login",
        "date_joined",
        "is_staff",
    )
    list_filter = ("is_staff", "is_superuser", "is_active", "groups")

    def get_queryset(self, request: HttpRequest) -> QuerySet[Any]:
        queryset = super().get_queryset(request).select_related("profile")
        return queryset

    def profile_link(self, obj):
        """Link to related Profile"""
        link = get_admin_url() + "users/profile/?id=" + str(obj.profile.id)
        return format_html(HTML_LINK, link, obj.username)
