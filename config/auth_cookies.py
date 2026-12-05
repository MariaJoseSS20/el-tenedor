"""
Autenticación JWT mediante cookies HttpOnly (con respaldo en cabecera Bearer).

El navegador envía automáticamente las cookies protegidas (`HttpOnly`, `Secure`
en producción y `SameSite`), evitando exponer el token de sesión en localStorage
frente a ataques XSS. Los clientes API y tests que usan `Authorization: Bearer`
siguen funcionando sin cambios.
"""

from urllib.parse import urlparse

from django.conf import settings
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS
from rest_framework_simplejwt.authentication import JWTAuthentication

ACCESS_COOKIE_NAME = "el_tenedor_access"
REFRESH_COOKIE_NAME = "el_tenedor_refresh"


def _cookie_options(max_age: int) -> dict:
    en_produccion = not settings.DEBUG
    return {
        "httponly": True,
        "secure": en_produccion,
        "samesite": "None" if en_produccion else "Lax",
        "path": "/",
        "max_age": max_age,
    }


def set_auth_cookies(response, access_token: str, refresh_token: str | None = None):
    """Adjunta cookies HttpOnly de sesión (access y opcionalmente refresh)."""
    access_age = int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds())
    response.set_cookie(
        ACCESS_COOKIE_NAME, access_token, **_cookie_options(access_age)
    )
    if refresh_token:
        refresh_age = int(
            settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()
        )
        response.set_cookie(
            REFRESH_COOKIE_NAME, refresh_token, **_cookie_options(refresh_age)
        )
    return response


def clear_auth_cookies(response):
    """Elimina las cookies de sesión JWT al cerrar sesión."""
    samesite = "None" if not settings.DEBUG else "Lax"
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/", samesite=samesite)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/", samesite=samesite)
    return response


def _origen_permitido(request) -> bool:
    """
    Protección anti-CSRF para peticiones autenticadas mediante cookie HttpOnly.
    Verifica que Origin (o Referer) pertenezca a los orígenes confiables o al
    mismo host de la API.
    """
    origin = (request.META.get("HTTP_ORIGIN") or "").strip().rstrip("/")
    if not origin:
        referer = (request.META.get("HTTP_REFERER") or "").strip()
        if referer:
            parsed = urlparse(referer)
            if parsed.scheme and parsed.netloc:
                origin = f"{parsed.scheme}://{parsed.netloc}"

    if not origin:
        # En producción (SameSite=None) un navegador siempre envía Origin en POST/PATCH/DELETE.
        # En desarrollo/tests locales permitimos peticiones sin cabecera Origin.
        return bool(settings.DEBUG)

    scheme = "https" if request.is_secure() else "http"
    same_origin = f"{scheme}://{request.get_host()}".rstrip("/")
    permitidos = {
        same_origin,
        *(o.rstrip("/") for o in getattr(settings, "CORS_ALLOWED_ORIGINS", [])),
        *(o.rstrip("/") for o in getattr(settings, "CSRF_TRUSTED_ORIGINS", [])),
    }
    return origin in permitidos


class CookieJWTAuthentication(JWTAuthentication):
    """
    Lee el JWT primero desde `Authorization: Bearer` (compatibilidad con
    clientes API/tests) y, si no viene, desde la cookie HttpOnly `el_tenedor_access`.
    En métodos de escritura autenticados por cookie valida el origen (anti-CSRF).
    """

    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            return super().authenticate(request)

        raw_token = request.COOKIES.get(ACCESS_COOKIE_NAME)
        if not raw_token:
            return None

        if request.method not in SAFE_METHODS and not _origen_permitido(request):
            raise PermissionDenied("Origen no autorizado para sesión con cookie.")

        validated_token = self.get_validated_token(raw_token)
        return self.get_user(validated_token), validated_token
