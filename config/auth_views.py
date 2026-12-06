"""
Vistas JWT con throttling estricto en login/refresh (anti fuerza bruta).
Registro público crea solo cajeros (no se puede auto-asignar administrador).
"""

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from config.auth_cookies import (
    CookieJWTAuthentication,
    REFRESH_COOKIE_NAME,
    _origen_permitido,
    clear_auth_cookies,
    set_auth_cookies,
)
from pos.models import CustomUser
from pos.serializers import CustomUserSerializer


class LoginRateThrottle(AnonRateThrottle):
    """Límite por IP para obtención y refresco de tokens."""

    scope = "login"


class ThrottledTokenObtainPairView(TokenObtainPairView):
    throttle_classes = [LoginRateThrottle]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == status.HTTP_200_OK:
            set_auth_cookies(
                response,
                response.data.get("access", ""),
                response.data.get("refresh"),
            )
        return response


class ThrottledTokenRefreshView(TokenRefreshView):
    throttle_classes = [LoginRateThrottle]

    def post(self, request, *args, **kwargs):
        data = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        if not data.get("refresh"):
            cookie_refresh = request.COOKIES.get(REFRESH_COOKIE_NAME)
            if cookie_refresh:
                if not _origen_permitido(request):
                    raise PermissionDenied("Origen no autorizado para refrescar sesión.")
                data["refresh"] = cookie_refresh
        serializer = self.get_serializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0]) from exc
        response = Response(serializer.validated_data, status=status.HTTP_200_OK)
        set_auth_cookies(
            response,
            serializer.validated_data.get("access", ""),
            serializer.validated_data.get("refresh"),
        )
        return response


class LogoutView(APIView):
    """POST /api/logout/ — revoca el refresh token y borra las cookies HttpOnly de sesión."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        cookie_refresh = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if cookie_refresh and not _origen_permitido(request):
            raise PermissionDenied("Origen no autorizado para cerrar sesión.")
        raw_refresh = (
            (request.data.get("refresh") if isinstance(request.data, dict) else None)
            or cookie_refresh
        )
        if raw_refresh:
            try:
                RefreshToken(raw_refresh).blacklist()
            except TokenError:
                pass
        response = Response({"detail": "Sesión cerrada."}, status=status.HTTP_200_OK)
        clear_auth_cookies(response)
        return response


class RegistroSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    first_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    last_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    email = serializers.EmailField(required=False, allow_blank=True, default="")

    def validate_username(self, value):
        username = value.strip()
        if not username:
            raise serializers.ValidationError("El usuario es obligatorio.")
        if CustomUser.objects.filter(username__iexact=username).exists():
            raise serializers.ValidationError("Ese usuario ya existe.")
        return username

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError(
                {"password_confirm": "Las contraseñas no coinciden."}
            )
        validate_password(attrs["password"])
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        password = validated_data.pop("password")
        # Solo cajero: el rol administrador se asigna desde el admin Django.
        user = CustomUser(
            username=validated_data["username"],
            first_name=validated_data.get("first_name", "").strip(),
            last_name=validated_data.get("last_name", "").strip(),
            email=validated_data.get("email", "").strip(),
            rol=CustomUser.Rol.CAJERO,
        )
        user.set_password(password)
        try:
            user.save()
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"username": "Ese usuario ya existe."}
            ) from exc
        return user


class RegistroView(APIView):
    """
    POST /api/registro/ — alta de cajero + emisión de JWT.
    En desarrollo local (`ALLOW_PUBLIC_REGISTRATION=True`) admite registro público.
    En producción queda restringido al Administrador para evitar altas no autorizadas.
    """

    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]
    authentication_classes = [CookieJWTAuthentication]

    def get_authenticators(self):
        if getattr(settings, "ALLOW_PUBLIC_REGISTRATION", False):
            return []
        return super().get_authenticators()

    def post(self, request):
        if not getattr(settings, "ALLOW_PUBLIC_REGISTRATION", False):
            user_req = getattr(request, "user", None)
            if not (
                user_req
                and user_req.is_authenticated
                and getattr(user_req, "es_administrador", False)
            ):
                return Response(
                    {"detail": "El registro público está deshabilitado. Solo el Administrador puede crear usuarios."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        serializer = RegistroSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        response = Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": CustomUserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )
        # Solo sobreescribe cookies de sesión cuando es autoregistro público.
        if getattr(settings, "ALLOW_PUBLIC_REGISTRATION", False):
            set_auth_cookies(response, str(refresh.access_token), str(refresh))
        return response
