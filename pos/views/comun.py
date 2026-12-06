"""Utilidades compartidas de vistas, perfil de usuario y bitácora."""

from datetime import date

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Bitacora
from ..permissions import EsAdministrador
from ..serializers import CustomUserSerializer


def motivo_validacion(exc):
    """Convierte ValidationError / dict a un texto corto para el cliente."""
    detail = exc.detail if isinstance(exc, serializers.ValidationError) else exc
    if isinstance(detail, dict):
        partes = []
        for key, val in detail.items():
            texto = "; ".join(str(v) for v in val) if isinstance(val, (list, tuple)) else str(val)
            if key in ("detail", "non_field_errors"):
                partes.append(texto)
            else:
                partes.append(f"{key}: {texto}")
        return " | ".join(partes) if partes else str(detail)
    if isinstance(detail, list):
        return "; ".join(str(v) for v in detail)
    return str(detail)


def parse_fecha_query(request):
    fecha_str = request.query_params.get("fecha")
    if not fecha_str:
        return timezone.localdate()
    try:
        return date.fromisoformat(fecha_str)
    except ValueError as exc:
        raise serializers.ValidationError(
            {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."}
        ) from exc


def direccion_ip(request):
    num_proxies = int(getattr(settings, "REST_FRAMEWORK", {}).get("NUM_PROXIES", 0) or 0)
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded and num_proxies > 0:
        partes = [p.strip() for p in forwarded.split(",") if p.strip()]
        if partes:
            idx = max(0, len(partes) - num_proxies)
            return partes[idx]
    return request.META.get("REMOTE_ADDR") or "127.0.0.1"


class MeView(APIView):
    """Perfil del usuario autenticado (rol para la PWA)."""

    def get(self, request):
        return Response(CustomUserSerializer(request.user).data)


class BitacoraListView(APIView):
    """Listado de la traza. Solo administración."""

    permission_classes = [EsAdministrador]
    pagination_class = None

    def permission_denied(self, request, message=None, code=None):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            Bitacora.objects.create(
                usuario=user,
                direccion_ip=direccion_ip(request),
                accion="acceso_denegado",
                detalle="consulta de bitácora",
            )
        super().permission_denied(request, message, code)

    def get(self, request):
        filas = Bitacora.objects.select_related("usuario").order_by("-id")[:500]
        return Response(
            [
                {
                    "id": fila.id,
                    "fecha_hora": fila.fecha_hora,
                    "usuario": fila.usuario.username,
                    "direccion_ip": fila.direccion_ip,
                    "accion": fila.accion,
                    "detalle": fila.detalle,
                }
                for fila in filas
            ]
        )
