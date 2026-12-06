"""
Usuarios del equipo — solo el Administrador.

El Administrador crea cuentas, cambia el rol, restablece la contraseña y
desactiva o reactiva cuentas. Las cuentas NO se borran: ventas, turnos,
egresos, gastos y movimientos guardan quién los hizo. Una cuenta desactivada
no puede iniciar sesión, y su sesión abierta deja de valer en la siguiente
petición (SimpleJWT rechaza usuarios inactivos).

Al crear o editar solo se ofrecen los roles Administrador y Cajero. Los demás
roles del modelo siguen existiendo por compatibilidad, pero no se asignan aquí.

Protecciones:
- Nadie se desactiva ni se cambia el rol a sí mismo.
- Siempre queda al menos un Administrador activo.

Rutas (prefijo /api/ y /api/v1/):
  GET   usuarios/                 lista (sin la cuenta interna de pedidos web)
  POST  usuarios/                 {"username","first_name","last_name","rol","password"}
  PATCH usuarios/{id}/            {"first_name","last_name","rol"}
  POST  usuarios/{id}/desactivar/
  POST  usuarios/{id}/activar/
  POST  usuarios/{id}/cambiar-clave/   {"password"}
"""

from __future__ import annotations

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Bitacora, CustomUser
from .permissions import EsAdministrador
from .serializers import USUARIO_PEDIDOS_WEB

ROLES_ASIGNABLES = (
    (CustomUser.Rol.ADMINISTRADOR.value, "Administrador"),
    (CustomUser.Rol.CAJERO.value, "Cajero"),
)


def _validar_clave(password: str, user: CustomUser | None) -> None:
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": list(exc.messages)}) from exc


def _quedan_otros_admins(user: CustomUser) -> bool:
    return (
        CustomUser.objects.filter(rol=CustomUser.Rol.ADMINISTRADOR, is_active=True)
        .exclude(pk=user.pk)
        .exists()
    )


class UsuarioSerializer(serializers.ModelSerializer):
    rol = serializers.ChoiceField(choices=ROLES_ASIGNABLES)
    rol_nombre = serializers.CharField(source="get_rol_display", read_only=True)
    password = serializers.CharField(
        write_only=True, required=False, min_length=8, style={"input_type": "password"}
    )

    class Meta:
        model = CustomUser
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "rol",
            "rol_nombre",
            "is_active",
            "last_login",
            "date_joined",
            "password",
        )
        read_only_fields = ("is_active", "last_login", "date_joined")

    def to_representation(self, instance):
        # Muestra el rol real aunque sea uno antiguo que ya no se asigna.
        data = super().to_representation(instance)
        data["rol"] = instance.rol
        return data

    def validate_username(self, value):
        username = (value or "").strip()
        if not username:
            raise serializers.ValidationError("El usuario es obligatorio.")
        if username.lower() == USUARIO_PEDIDOS_WEB:
            raise serializers.ValidationError("Ese nombre de usuario está reservado.")
        existe = CustomUser.objects.filter(username__iexact=username)
        if self.instance is not None:
            existe = existe.exclude(pk=self.instance.pk)
        if existe.exists():
            raise serializers.ValidationError("Ese usuario ya existe.")
        return username

    def validate(self, attrs):
        if self.instance is None:
            password = attrs.get("password")
            if not password:
                raise serializers.ValidationError({"password": "Escribe una contraseña."})
            _validar_clave(
                password,
                CustomUser(
                    username=attrs.get("username", ""),
                    first_name=attrs.get("first_name", ""),
                    last_name=attrs.get("last_name", ""),
                ),
            )
        elif "password" in attrs:
            raise serializers.ValidationError(
                {"password": "Para cambiar la contraseña usa «Restablecer contraseña»."}
            )

        usuario = self.instance
        actor = self.context["request"].user
        nuevo_rol = attrs.get("rol")
        if usuario is not None and nuevo_rol and nuevo_rol != usuario.rol:
            if usuario.pk == actor.pk:
                raise serializers.ValidationError({"rol": "No puedes cambiar tu propio rol."})
            if (
                usuario.rol == CustomUser.Rol.ADMINISTRADOR
                and usuario.is_active
                and not _quedan_otros_admins(usuario)
            ):
                raise serializers.ValidationError(
                    {"rol": "Debe quedar al menos un Administrador activo."}
                )
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = CustomUser(**validated_data)
        user.set_password(password)
        user.save()
        return user


class UsuarioViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = UsuarioSerializer
    permission_classes = [EsAdministrador]
    http_method_names = ["get", "post", "patch", "head", "options"]
    pagination_class = None

    def get_queryset(self):
        return (
            CustomUser.objects.exclude(username=USUARIO_PEDIDOS_WEB)
            .order_by("-is_active", "username")
        )

    def _bitacora(self, accion: str, usuario: CustomUser) -> None:
        from .views import _direccion_ip  # import local: views importa muchos módulos

        Bitacora.objects.create(
            usuario=self.request.user,
            direccion_ip=_direccion_ip(self.request),
            accion=accion,
            detalle=f"usuario {usuario.username}"[:255],
        )

    @transaction.atomic
    def perform_create(self, serializer):
        user = serializer.save()
        self._bitacora("usuario_creado", user)

    @transaction.atomic
    def perform_update(self, serializer):
        user = serializer.save()
        self._bitacora("usuario_editado", user)

    @action(detail=True, methods=["post"])
    def desactivar(self, request, pk=None):
        with transaction.atomic():
            usuario = CustomUser.objects.select_for_update().get(pk=self.get_object().pk)
            if usuario.pk == request.user.pk:
                return Response(
                    {"detail": "No puedes desactivar tu propia cuenta."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if (
                usuario.rol == CustomUser.Rol.ADMINISTRADOR
                and usuario.is_active
                and not _quedan_otros_admins(usuario)
            ):
                return Response(
                    {"detail": "Debe quedar al menos un Administrador activo."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if usuario.is_active:
                usuario.is_active = False
                usuario.save(update_fields=["is_active"])
                self._bitacora("usuario_desactivado", usuario)
        return Response(self.get_serializer(usuario).data)

    @action(detail=True, methods=["post"])
    def activar(self, request, pk=None):
        usuario = self.get_object()
        if not usuario.is_active:
            usuario.is_active = True
            usuario.save(update_fields=["is_active"])
            self._bitacora("usuario_activado", usuario)
        return Response(self.get_serializer(usuario).data)

    @action(detail=True, methods=["post"], url_path="cambiar-clave")
    def cambiar_clave(self, request, pk=None):
        usuario = self.get_object()
        password = request.data.get("password") or ""
        if len(password) < 8:
            return Response(
                {"password": ["La contraseña debe tener al menos 8 caracteres."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        _validar_clave(password, usuario)
        usuario.set_password(password)
        usuario.save(update_fields=["password"])
        self._bitacora("usuario_clave", usuario)
        return Response({"detail": f"Contraseña de {usuario.username} actualizada."})
