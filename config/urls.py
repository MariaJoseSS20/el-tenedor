"""
URLs del proyecto config — El Tenedor.
"""

from django.conf import settings
from django.contrib import admin
from django.contrib.staticfiles.views import serve as staticfiles_serve
from django.urls import include, path, re_path
from django.views.decorators.cache import cache_control

from config.auth_views import (
    LogoutView,
    RegistroView,
    ThrottledTokenObtainPairView,
    ThrottledTokenRefreshView,
)

def api_patterns():
    """Rutas de la API. Se montan en /api/ y en /api/v1/."""
    return [
        path("token/", ThrottledTokenObtainPairView.as_view(), name="token_obtain_pair"),
        path(
            "token/refresh/",
            ThrottledTokenRefreshView.as_view(),
            name="token_refresh",
        ),
        path("logout/", LogoutView.as_view(), name="logout"),
        path("registro/", RegistroView.as_view(), name="registro"),
        path("", include("pos.urls")),
    ]


urlpatterns = [
    path("admin/", admin.site.urls),
    # /api/ lo sigue usando la PWA ya publicada.
    path("api/", include(api_patterns())),
    # Prefijo versionado que pide la pauta: /api/v1/recursos/
    path("api/v1/", include(api_patterns())),
]

# CSS/JS del admin en producción si WhiteNoise no encuentra staticfiles/ en el slug.
# insecure=True permite servir con DEBUG=False (solo para estos estáticos de Django).
if not settings.DEBUG:
    urlpatterns += [
        re_path(
            r"^static/(?P<path>.*)$",
            cache_control(max_age=86400)(staticfiles_serve),
            kwargs={"insecure": True},
        ),
    ]
