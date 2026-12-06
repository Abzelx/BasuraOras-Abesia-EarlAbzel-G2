from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("pickups.urls")),
]

if settings.DEBUG:
    # Serve uploaded profile photos while developing.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # The free host has no separate file server, so Django serves the uploaded profile photos itself.
    # They live on the server's disk and are lost on redeploy (see README, "Known limitation").
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]
