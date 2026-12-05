"""
Permisos por rol — El Tenedor.

Cajero:
  - GET productos / inventario
  - POST ventas y sync offline
  - No puede modificar, borrar ni anular ventas
  - No gestiona inventario, usuarios ni cierre de caja

Administrador:
  - CRUD de catálogo / inventario / caja / bitácora
  - Puede anular ventas (no se borran)

Copropietario:
  - Registra pedidos, consulta la comanda, ajusta inventario y anula
  - No cierra la caja, no consulta la bitácora y no ve la caja remota
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class EsAdministrador(BasePermission):
    """Solo usuarios con rol Administrador."""

    message = "Solo el Administrador puede realizar esta acción."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "es_administrador", False)
        )


class EsCajeroOAdministrador(BasePermission):
    """Solo usuarios con rol Cajero o Administrador."""

    message = "Solo cajero o administrador pueden realizar esta operación."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                getattr(user, "es_cajero", False)
                or getattr(user, "es_administrador", False)
            )
        )


class LecturaTodosEscrituraAdmin(BasePermission):
    """
    GET permitido a Cajero y Administrador.
    POST/PUT/PATCH/DELETE solo Administrador.
    """

    message = "Los cajeros solo pueden consultar; la gestión es exclusiva del Administrador."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return getattr(user, "es_administrador", False)


class PuedeAjustarInventario(BasePermission):
    """Consulta quien opera el turno. El ajuste lo hacen administración y copropietario."""

    message = "Solo administración o el copropietario pueden ajustar el inventario."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return bool(
            getattr(user, "es_administrador", False)
            or getattr(user, "es_copropietario", False)
        )


class PermisoVentas(BasePermission):
    """
    - Listar / recuperar: autenticados (admin ve historial completo; cajero también
      puede listar las propias según la vista).
    - Crear (POST): cajero y administrador.
    - Anular (PATCH): administración o copropietario.
    """

    message = "No tiene permiso para esta operación sobre ventas."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False

        if request.method in SAFE_METHODS:
            return True

        if request.method == "POST":
            return bool(getattr(user, "opera_atencion", False))

        # PUT / PATCH → anulación: administración o copropietario
        return bool(getattr(user, "puede_anular", False))

    def has_object_permission(self, request, view, obj):
        user = request.user
        if request.method in SAFE_METHODS:
            if getattr(user, "es_administrador", False) or getattr(user, "es_copropietario", False):
                return True
            return obj.cajero_id == user.id

        return bool(getattr(user, "puede_anular", False))


class PuedeRegistrarComanda(BasePermission):
    """El pedido de atención lo registra trabajador, cajero o administración."""

    message = "Solo el perfil de atención puede registrar el pedido."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and getattr(user, "opera_atencion", False))


class PuedeLeerComanda(BasePermission):
    """La comanda la consulta cocina. Administración también puede leerla."""

    message = "Solo cocina puede consultar la comanda."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        return bool(
            getattr(user, "es_cocina", False)
            or getattr(user, "es_administrador", False)
            or getattr(user, "es_copropietario", False)
        )


class PermisoEgresos(BasePermission):
    """
    - Listar / ver / registrar egresos: solo cajero y administrador.
    - Anular (PUT/PATCH): solo administrador.
    """

    message = "No tiene permiso para operar egresos de caja."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "es_administrador", False):
            return True
        if getattr(user, "es_cajero", False):
            return request.method in SAFE_METHODS or request.method == "POST"
        return False

    def has_object_permission(self, request, view, obj):
        user = request.user
        if getattr(user, "es_administrador", False):
            return True
        if getattr(user, "es_cajero", False) and request.method in SAFE_METHODS:
            return obj.usuario_id == user.id
        return False


class PermisoGastos(BasePermission):
    """
    Costos y gastos (no afectan la caja).

    - Registrar y ver los propios: solo cajero y administrador.
    - Ver todos, resumen semanal y anular: solo administrador.
    """

    message = "Solo el Administrador puede realizar esta acción sobre costos y gastos."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "es_administrador", False):
            return True
        if not getattr(user, "es_cajero", False):
            return False
        if getattr(view, "action", None) in ("resumen", "resumen_semanal"):
            return False
        return request.method in SAFE_METHODS or request.method == "POST"

    def has_object_permission(self, request, view, obj):
        user = request.user
        if getattr(user, "es_administrador", False):
            return True
        return (
            getattr(user, "es_cajero", False)
            and request.method in SAFE_METHODS
            and obj.usuario_id == user.id
        )
