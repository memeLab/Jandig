import json
import logging
from io import BytesIO

from botocore.exceptions import BotoCoreError, ClientError
from django.contrib import admin, messages
from django.core.files import File
from django.core.files.base import ContentFile
from django.db import DatabaseError
from django.db.models import Count
from django.utils.html import format_html
from PIL import Image
from pymarker import remove_borders_from_image

from core.marker_utils import generate_marker_variants
from core.media_dimensions import extract_dimensions
from core.models import Artwork, Exhibit, Feedback, Marker, Object, Sound
from core.sound_filenames import (
    OldFileNotRemoved,
    rename_to_generated_name,
    with_generated_name,
    with_legacy_name,
)
from core.spritesheet_converter import gif_to_spritesheet
from core.utils import filesizeformat, get_admin_url

log = logging.getLogger(__name__)

# Each rename reads a file and writes it back to storage inside the request,
# so one run of the admin action is capped to stay well inside the timeout.
MAX_SOUND_RENAMES_PER_RUN = 25

HTML_LINK = '<a href="{}">{}</a>'


def get_user_profile_path():
    """Get the user profile path"""
    return get_admin_url() + "users/profile/?id={}"


def create_link_to_related_artworks(obj, artworks_list):
    """Link to related Artworks"""
    if obj._artworks_count == 0:
        return obj._artworks_count
    artworks_list = ",".join([str(artwork.id) for artwork in artworks_list])

    link = get_admin_url() + "core/artwork/?id__in=" + str(artworks_list)
    return format_html(HTML_LINK, link, obj._artworks_count)


@admin.action(description="Highlight selected content")
def highlight_content(modeladmin, request, queryset):
    updated = queryset.update(highlighted=True)
    modeladmin.message_user(request, f"{updated} item(s) highlighted.")


@admin.action(description="Remove highlight from selected content")
def unhighlight_content(modeladmin, request, queryset):
    updated = queryset.update(highlighted=False)
    modeladmin.message_user(request, f"{updated} item(s) no longer highlighted.")


class BaseMarkerObjectAdmin(admin.ModelAdmin):
    list_display = [
        "title",
        "image_preview",
        "id",
        "_owner",
        "author",
        "artworks_count",
        "exhibits_count",
        "created",
        "modified",
        "filesize",
        "highlighted",
    ]
    search_fields = ["title", "id"]
    ordering = ["-created"]

    def get_queryset(self, request):
        queryset = (
            super()
            .get_queryset(request)
            .select_related("owner", "owner__user")
            .prefetch_related("artworks", "artworks__exhibits")
        )
        queryset = queryset.annotate(
            _artworks_count=Count("artworks", distinct=True),
            _exhibits_count=Count("artworks__exhibits", distinct=True),
        )
        return queryset

    def artworks_count(self, obj):
        return create_link_to_related_artworks(obj, obj.artworks.all())

    artworks_count.short_description = "Artworks Count"
    artworks_count.allow_tags = True
    artworks_count.admin_order_field = "_artworks_count"

    def exhibits_count(self, obj):
        return obj._exhibits_count

    exhibits_count.admin_order_field = "_exhibits_count"

    def filesize(self, obj):
        """File size in human-readable format"""
        return filesizeformat(obj.file_size)

    filesize.short_description = "File Size"
    filesize.admin_order_field = "file_size"

    def _owner(self, obj):
        """Display the owner of the object"""
        link = get_user_profile_path().format(obj.owner.id)
        return format_html(HTML_LINK, link, obj.owner.user.username)


@admin.action(description="Regenerate Marker With Inner Border")
def regenerate_marker_white_border(modeladmin, request, queryset):
    """
    Regenerate markers with white inner border.
    This action will regenerate the marker images with a white inner border.
    """
    for marker in queryset:
        generate_marker_variants(marker, inner_border=True)


@admin.action(description="Regenerate Marker Without Inner Border")
def regenerate_marker_no_inner_border(modeladmin, request, queryset):
    """Regenerate markers without inner border.
    This action will regenerate the marker images without a white inner border.
    """
    for marker in queryset:
        generate_marker_variants(marker, inner_border=False)


@admin.action(description="Remove Border")
def remove_border(modeladmin, request, queryset):
    """Remove border from markers and regenerate all variants.
    This action will strip borders from the current source, save as original,
    then regenerate all variants.
    """
    for marker in queryset:
        with Image.open(marker.source) as image:
            pil_image = remove_borders_from_image(image)
            blob = BytesIO()
            pil_image.save(blob, "PNG")
            filename = f"markers/{marker.pk}/original.png"
            marker.source.save(filename, File(blob), save=True)
        generate_marker_variants(marker, inner_border=False)


@admin.register(Marker)
class MarkerAdmin(BaseMarkerObjectAdmin):
    list_filter = ["highlighted"]
    actions = [
        highlight_content,
        unhighlight_content,
        regenerate_marker_white_border,
        regenerate_marker_no_inner_border,
        remove_border,
    ]

    def image_preview(self, obj):
        return format_html(obj.as_html(height=64, width=64, thumbnail=True), "")


@admin.action(description="Generate spritesheets for selected GIF objects")
def generate_spritesheets(modeladmin, request, queryset):
    """Generate (or regenerate) PNG spritesheets and metadata JSON for GIF objects.

    Running this action twice replaces the existing spritesheet and metadata
    files, keeping only the original GIF source unchanged.
    """
    for obj in queryset.filter(file_extension="gif"):
        if not obj.source:
            continue

        try:
            storage = obj.source.storage

            with obj.source.open("rb") as f:
                png_bytes, metadata = gif_to_spritesheet(f)

            # Save spritesheet PNG to objects/<pk>/spritesheet.png
            spritesheet_path = f"objects/{obj.pk}/spritesheet.png"
            _save_to_storage(storage, spritesheet_path, png_bytes)
            obj.spritesheet_file.name = spritesheet_path

            # Save metadata JSON to objects/<pk>/metadata.json
            metadata_path = f"objects/{obj.pk}/metadata.json"
            _save_to_storage(
                storage, metadata_path, json.dumps(metadata).encode("utf-8")
            )
            obj.spritesheet_metadata.name = metadata_path

            obj.save()
        except (
            OSError,
            ValueError,
            Image.DecompressionBombError,
            DatabaseError,
            BotoCoreError,
            ClientError,
        ) as e:
            modeladmin.message_user(
                request,
                f"Failed to generate spritesheet for Object {obj.pk}: {e}",
                level="error",
            )


def _save_to_storage(storage, path, content_bytes):
    """Save content to storage, deleting existing file first for idempotency."""
    try:
        if storage.exists(path):
            storage.delete(path)
    except Exception:
        log.exception("Failed to delete existing file at path: %s", path)
    storage.save(path, ContentFile(content_bytes))


class SpritesheetFilter(admin.SimpleListFilter):
    title = "spritesheet status"
    parameter_name = "has_spritesheet"

    def lookups(self, request, model_admin):
        return [
            ("yes", "Has spritesheet"),
            ("no", "Missing spritesheet (GIF only)"),
        ]

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.exclude(spritesheet_file="").exclude(spritesheet_file=None)
        if self.value() == "no":
            from django.db.models import Q

            return queryset.filter(file_extension="gif").filter(
                Q(spritesheet_file="") | Q(spritesheet_file=None)
            )
        return queryset


@admin.register(Object)
class ObjectAdmin(BaseMarkerObjectAdmin):
    list_display = BaseMarkerObjectAdmin.list_display + [
        "file_extension",
        "has_spritesheet",
    ]
    search_fields = ["title", "id"]
    list_filter = ["file_extension", SpritesheetFilter, "highlighted"]
    actions = [
        generate_spritesheets,
        "populate_dimensions",
        highlight_content,
        unhighlight_content,
    ]

    def image_preview(self, obj):
        return format_html(obj.as_html(height=64, width=64), "")

    def has_spritesheet(self, obj):
        return bool(obj.spritesheet_file and obj.spritesheet_metadata)

    @admin.action(description="Populate width/height dimensions for selected objects")
    def populate_dimensions(self, request, queryset):
        updated = 0
        for obj in queryset:
            try:
                thumbnail = obj.thumbnail if obj.is_3d else None
                with obj.source.open("rb") as f:
                    if thumbnail:
                        with thumbnail.open("rb") as thumb_file:
                            dims = extract_dimensions(f, obj.file_extension, thumb_file)
                    else:
                        dims = extract_dimensions(f, obj.file_extension)

                if dims:
                    obj.width, obj.height = dims
                    obj.save(update_fields=["width", "height"])
                    updated += 1
            except (
                OSError,
                ValueError,
                DatabaseError,
                BotoCoreError,
                ClientError,
            ) as e:
                self.message_user(
                    request,
                    f"Failed for Object {obj.pk}: {e}",
                    level="error",
                )
        self.message_user(request, f"Updated dimensions for {updated} object(s).")


@admin.register(Artwork)
class ArtworkAdmin(admin.ModelAdmin):
    list_filter = ["highlighted"]
    actions = [highlight_content, unhighlight_content]
    list_display = [
        "title",
        "id",
        "_author",
        "marker_preview",
        "augmented_preview",
        "exhibits_count",
        "created",
        "modified",
        "scale",
        "position",
    ]
    search_fields = ["title", "id"]
    ordering = ["-created"]

    def get_queryset(self, request):
        queryset = (
            super()
            .get_queryset(request)
            .select_related("author", "author__user", "marker", "augmented")
            .prefetch_related("exhibits")
        )
        queryset = queryset.annotate(
            _exhibits_count=Count("exhibits", distinct=True),
        )
        return queryset

    def exhibits_count(self, obj):
        """Link to related Artworks"""
        if obj._exhibits_count == 0:
            return obj._exhibits_count
        exhibit_list = ",".join([str(exhibit.id) for exhibit in obj.exhibits.all()])

        link = get_admin_url() + "core/exhibit/?id__in=" + str(exhibit_list)
        return format_html(HTML_LINK, link, obj._exhibits_count)

    exhibits_count.admin_order_field = "_exhibits_count"
    exhibits_count.short_description = "Exhibits Count"

    def marker_preview(self, obj):
        return format_html(obj.marker.as_html(height=64, width=64, thumbnail=True), "")

    marker_preview.short_description = "Marker"
    marker_preview.allow_tags = True

    def augmented_preview(self, obj):
        return format_html(obj.augmented.as_html(height=64, width=64), "")

    augmented_preview.short_description = "Augmented Object"
    augmented_preview.allow_tags = True

    def _author(self, obj):
        """Display the author of the Artwork"""
        link = get_user_profile_path().format(obj.author.id)
        return format_html(HTML_LINK, link, obj.author.user.username)

    def scale(self, obj):
        """Display the scale of the artwork"""
        return f"{obj.scale_x} x {obj.scale_y}"

    def position(self, obj):
        """Display the position of the artwork"""
        return f"x: {obj.position_x} y: {obj.position_y}"


@admin.register(Exhibit)
class ExhibitAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "slug",
        "_owner",
        "artworks_count",
        "augmenteds_count",
        "created",
        "modified",
    ]
    list_filter = ["exhibit_type", "highlighted"]
    actions = [highlight_content, unhighlight_content]
    search_fields = ["name", "slug"]
    ordering = ["-created"]

    def get_queryset(self, request):
        queryset = (
            super()
            .get_queryset(request)
            .select_related("owner", "owner__user")
            .prefetch_related("artworks", "augmenteds")
        )
        queryset = queryset.annotate(
            _artworks_count=Count("artworks", distinct=True),
            _augmenteds_count=Count("augmenteds", distinct=True),
        )
        return queryset

    def artworks_count(self, obj):
        return create_link_to_related_artworks(obj, obj.artworks.all())

    artworks_count.short_description = "Artworks Count"
    artworks_count.admin_order_field = "_artworks_count"
    artworks_count.allow_tags = True

    def augmenteds_count(self, obj):
        """Count of Objects in the exhibit"""
        if obj._augmenteds_count == 0:
            return obj._augmenteds_count
        augmenteds_list = ",".join(
            [str(augmented.id) for augmented in obj.augmenteds.all()]
        )

        link = get_admin_url() + "core/object/?id__in=" + str(augmenteds_list)
        return format_html(HTML_LINK, link, obj._augmenteds_count)

    augmenteds_count.short_description = "Augmenteds Count"
    augmenteds_count.admin_order_field = "_augmenteds_count"
    augmenteds_count.allow_tags = True

    def _owner(self, obj):
        """Display the owner of the object"""
        link = get_user_profile_path().format(obj.owner.id)
        return format_html(HTML_LINK, link, obj.owner.user.username)


class SoundFilenameFilter(admin.SimpleListFilter):
    """Find the sounds still stored under their uploader's filename (#991)."""

    title = "file name"
    parameter_name = "file_name"

    def lookups(self, request, model_admin):
        return [
            ("legacy", "Uploader's file name (legacy)"),
            ("generated", "Generated file name"),
        ]

    def queryset(self, request, queryset):
        if self.value() == "legacy":
            return with_legacy_name(queryset)
        if self.value() == "generated":
            return with_generated_name(queryset)
        return queryset


@admin.register(Sound)
class SoundAdmin(admin.ModelAdmin):
    list_filter = ["highlighted", SoundFilenameFilter]
    actions = [
        highlight_content,
        unhighlight_content,
        "rename_files_to_generated_names",
    ]
    list_display = [
        "title",
        "preview",
        "_owner",
        "created",
        "modified",
    ]

    def _owner(self, obj):
        """Display the owner of the object"""
        link = get_user_profile_path().format(obj.owner.id)
        return format_html(HTML_LINK, link, obj.owner.user.username)

    def preview(self, obj):
        return format_html(obj.as_html(), "")

    @admin.action(
        description="Rename files of selected sounds to generated names",
        permissions=["change"],
    )
    def rename_files_to_generated_names(self, request, queryset):
        """Backfill for #991, run by hand on the sounds that predate #982.

        Safe to repeat: sounds that already have a generated name are skipped,
        and a file that fails is left as it was, so it can be selected again.
        One run handles at most MAX_SOUND_RENAMES_PER_RUN sounds and says how
        many of the selection are left.
        """
        selected = queryset.count()
        legacy = with_legacy_name(queryset).order_by("pk")
        pending = legacy.count()
        renamed = failed = 0
        for sound in legacy[:MAX_SOUND_RENAMES_PER_RUN]:
            old_name = sound.file.name
            try:
                rename_to_generated_name(sound)
            except OldFileNotRemoved as error:
                # The sound itself is fine; only the old object lingers.
                log.exception("Renamed sound %s but kept %s", sound.pk, old_name)
                self.message_user(
                    request,
                    f"Renamed {old_name} (sound {sound.pk}) to {error.new_name}, "
                    "but the old file could not be removed from storage.",
                    level=messages.WARNING,
                )
            except Exception:
                # One unreadable or unwritable file must not stop the others.
                failed += 1
                log.exception("Could not rename sound %s (%s)", sound.pk, old_name)
                self.message_user(
                    request,
                    f"Could not rename {old_name} (sound {sound.pk}). "
                    "It was left as it was.",
                    level=messages.ERROR,
                )
                continue
            renamed += 1

        summary = f"Renamed {renamed} sound file(s)."
        if selected - pending:
            summary += f" {selected - pending} needed no rename."
        left = pending - renamed - failed
        if left:
            summary += (
                f" {left} more selected sound(s) still have a legacy name: "
                f"a run renames at most {MAX_SOUND_RENAMES_PER_RUN}, "
                "so run the action again."
            )
        self.message_user(
            request, summary, level=messages.SUCCESS if renamed else messages.WARNING
        )


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ["__str__", "kind", "email", "handled", "created"]
    list_filter = ["kind", "handled"]
    list_editable = ["handled"]
    search_fields = ["description", "email"]
    readonly_fields = ["kind", "description", "email", "attachment", "created"]
