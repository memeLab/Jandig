from django.conf import settings
from django.urls import include, path, re_path

from core.views.static_views import (
    community,
    documentation,
    favicon,
    health_check,
    home,
    manifest,
    me_hotsite,
    privacy_policy,
    robots_txt,
    service_worker,
)
from core.views.views import (
    artwork_preview,
    artwork_qrcode,
    collection,
    convert_gif_to_spritesheet,
    create_artwork,
    create_or_edit_ar_exhibit,
    create_or_edit_mr_exhibit,
    delete,
    edit_artwork,
    edit_marker,
    edit_object,
    edit_sound,
    exhibit,
    exhibit_detail,
    exhibit_qrcode,
    exhibit_select,
    feedback,
    get_element,
    marker_preview,
    marker_upload,
    object_upload,
    related_content,
    see_all,
    sound_upload,
)

urlpatterns = [
    path("", home, name="home"),
    path("artwork/<int:pk>/", artwork_preview, name="artwork-preview"),
    # QR downloads live under /artwork/ and /exhibit/ because the proxy in
    # front of Django only forwards known prefixes (a /qrcode/ prefix 404'd).
    re_path(
        r"^artwork/qrcode/(?P<artwork_id>[0-9]+)\.(?P<file_format>svg|png)$",
        artwork_qrcode,
        name="artwork-qrcode",
    ),
    path("artworks/create/", create_artwork, name="create-artwork"),
    path("artworks/<int:pk>/edit/", edit_artwork, name="edit-artwork"),
    path("collection/", collection, name="collection"),
    path("community/", community, name="community"),
    path("content/delete/", delete, name="delete-content"),
    path("documentation/", documentation, name="documentation"),
    path("feedback/", feedback, name="feedback"),
    path("privacy/", privacy_policy, name="privacy-policy"),
    path("exhibit_select/", exhibit_select, name="exhibit_select"),
    path("exhibit/<int:pk>/", exhibit_detail, name="exhibit-detail"),
    re_path(
        r"^exhibit/qrcode/(?P<slug>[-a-zA-Z0-9_]+)\.(?P<file_format>svg|png)$",
        exhibit_qrcode,
        name="exhibit-qrcode",
    ),
    path("exhibits/create-ar/", create_or_edit_ar_exhibit, name="create-ar-exhibit"),
    path(
        "exhibits/<int:pk>/edit-ar/", create_or_edit_ar_exhibit, name="edit-ar-exhibit"
    ),
    path("exhibits/create-mr/", create_or_edit_mr_exhibit, name="create-mr-exhibit"),
    path(
        "exhibits/<int:pk>/edit-mr/", create_or_edit_mr_exhibit, name="edit-mr-exhibit"
    ),
    path("marker/<int:pk>/", marker_preview, name="marker-preview"),
    path("markers/<int:pk>/edit/", edit_marker, name="edit-marker"),
    path("markers/upload/", marker_upload, name="marker-upload"),
    path("objects/<int:pk>/edit/", edit_object, name="edit-object"),
    path("objects/upload/", object_upload, name="object-upload"),
    path(
        "objects/convert-spritesheet/",
        convert_gif_to_spritesheet,
        name="convert-spritesheet",
    ),
    path("sounds/<int:pk>/edit/", edit_sound, name="edit-sound"),
    path("sounds/upload/", sound_upload, name="sound-upload"),
    path("elements/", get_element, name="get-element"),
    re_path(
        r"^(?:me|ME)\/?$",
        me_hotsite,
        name="mitologia-extendida",
    ),
    path(
        "related-content/<slug:element_type>/<int:pk>/",
        related_content,
        name="related-content",
    ),
    path("sw.js", service_worker, name="sw"),
    path("manifest.json", manifest, name="manifest"),
    path("i18n/", include("django.conf.urls.i18n")),
    re_path(
        r"^see_all(?:/(?P<which>[a-zA-Z-]+))?/$",
        see_all,
        name="see_all",
    ),
    path("robots.txt", robots_txt, name="robots_txt"),
    path("favicon.ico", favicon, name="favicon"),
    path(settings.HEALTH_CHECK_URL, health_check, name="health_check"),
    path("<slug:slug>/", exhibit, name="exhibit"),
]
