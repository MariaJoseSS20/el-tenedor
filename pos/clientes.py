"""
Cuentas de clientes de la página de pedidos web.

Los clientes NO son usuarios del POS: viven en su propia tabla (Cliente) y su
sesión es una cookie firmada aparte (`el_tenedor_cliente`). Ninguna ruta del
personal acepta esa cookie, y estas rutas no aceptan las del personal.

Rutas públicas (prefijo /api/ y /api/v1/):
  POST   clientes/registro/            inicia el registro y envía un código al correo
  POST   clientes/verificar-registro/  confirma el código y crea la cuenta
  POST   clientes/reenviar-codigo/     reenvía un código de verificación
  POST   clientes/ingresar/            inicia sesión con correo y contraseña
  POST   clientes/salir/               cierra la sesión
  GET    clientes/yo/                  datos del cliente con sesión
  PATCH  clientes/yo/                  actualiza nombre, apellidos, teléfono, dirección y RUT
  DELETE clientes/yo/                  pide borrar: valida clave y envía código al correo
  POST   clientes/confirmar-borrado/   confirma el código y borra la cuenta
  POST   clientes/reenviar-codigo-borrado/  reenvía el código de borrado
  GET    clientes/pedidos/             sus pedidos con el estado de cada uno
  POST   clientes/recuperar/           envía un correo con un enlace para cambiar la contraseña
  POST   clientes/restablecer/         cambia la contraseña con el enlace del correo

Datos personales: se pide solo lo necesario para despachar el pedido. El RUT es
opcional (solo para factura). El consentimiento queda registrado con su fecha y
la versión de la política de privacidad.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from config.auth_cookies import _cookie_options, _origen_permitido

from .models import (
    Cliente,
    Pedido,
    RecuperacionClaveCliente,
    VerificacionBorradoCliente,
    VerificacionRegistroCliente,
)

logger = logging.getLogger(__name__)

SESION_COOKIE = "el_tenedor_cliente"
# Respaldo para navegadores que bloquean cookies entre sitios (Safari en iPhone):
# la página guarda la misma sesión firmada y la manda en esta cabecera.
SESION_HEADER = "HTTP_X_CLIENTE_SESION"
SESION_SALT = "pos.clientes.sesion"
SESION_DIAS = 30
RECUPERACION_MINUTOS = 60
VERIFICACION_MINUTOS = 15
VERIFICACION_MAX_INTENTOS = 5


# ---------------------------------------------------------------------------
# RUT
# ---------------------------------------------------------------------------


def normalizar_rut(valor: str) -> str:
    """'12.345.678-5' -> '12345678-5'. Vacío -> ''. Lanza ValueError si no es válido."""
    limpio = re.sub(r"[^0-9kK]", "", valor or "").upper()
    if not limpio:
        return ""
    if len(limpio) < 2:
        raise ValueError("RUT incompleto.")
    cuerpo, dv = limpio[:-1], limpio[-1]
    if not cuerpo.isdigit() or not 6 <= len(cuerpo) <= 8:
        raise ValueError("RUT inválido.")
    suma, factor = 0, 2
    for d in reversed(cuerpo):
        suma += int(d) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - (suma % 11)
    esperado = "0" if resto == 11 else "K" if resto == 10 else str(resto)
    if dv != esperado:
        raise ValueError("El dígito verificador del RUT no coincide.")
    return f"{int(cuerpo)}-{dv}"


# ---------------------------------------------------------------------------
# Sesión del cliente (cookie firmada, separada de la del personal)
# ---------------------------------------------------------------------------


def _valor_sesion(request) -> tuple[str, bool]:
    """(sesión firmada, viene_de_cookie). Primero la cabecera, luego la cookie."""
    cabecera = (request.META.get(SESION_HEADER) or "").strip()
    if cabecera:
        return cabecera, False
    return request.COOKIES.get(SESION_COOKIE) or "", True


def leer_sesion_cliente(request) -> Cliente | None:
    """Cliente de la sesión (cabecera o cookie), o None. Nunca lanza."""
    valor, _ = _valor_sesion(request)
    if not valor:
        return None
    try:
        datos = signing.loads(valor, salt=SESION_SALT, max_age=SESION_DIAS * 86400)
        return Cliente.objects.filter(
            pk=int(datos["c"]), version_sesion=int(datos["v"])
        ).first()
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None


def poner_sesion(response, cliente: Cliente):
    valor = signing.dumps({"c": cliente.pk, "v": cliente.version_sesion}, salt=SESION_SALT)
    response.set_cookie(SESION_COOKIE, valor, **_cookie_options(SESION_DIAS * 86400))
    if isinstance(response.data, dict):
        response.data["sesion"] = valor
    return response


def quitar_sesion(response):
    samesite = "None" if not settings.DEBUG else "Lax"
    response.delete_cookie(SESION_COOKIE, path="/", samesite=samesite)
    return response


class ClientesThrottle(AnonRateThrottle):
    """Límite por IP para registro, ingreso y recuperación de contraseña."""

    scope = "clientes"


class _VistaCliente(APIView):
    """Base: sin autenticación del personal; la sesión del cliente se lee a mano."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def cliente_o_401(self, request):
        cliente = leer_sesion_cliente(request)
        if cliente is None:
            return None, Response(
                {"detail": "Inicia sesión para continuar."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        _, por_cookie = _valor_sesion(request)
        # Anti-CSRF solo para la cookie: una cabecera propia no la envía otro sitio.
        if (
            por_cookie
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and not _origen_permitido(request)
        ):
            return None, Response(
                {"detail": "Origen no autorizado."}, status=status.HTTP_403_FORBIDDEN
            )
        return cliente, None


# ---------------------------------------------------------------------------
# Serializadores
# ---------------------------------------------------------------------------


def _validar_clave(password: str, cliente: Cliente | None = None) -> None:
    try:
        validate_password(password, cliente)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages)) from exc


class _CamposCliente(serializers.Serializer):
    nombre = serializers.CharField(max_length=60)
    apellidos = serializers.CharField(max_length=80)
    telefono = serializers.CharField(max_length=30)
    direccion = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    rut = serializers.CharField(max_length=14, required=False, allow_blank=True, default="")

    def validate_nombre(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Escribe tu nombre.")
        return value

    def validate_apellidos(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Escribe tus apellidos.")
        return value

    def validate_telefono(self, value):
        value = value.strip()
        if len(re.sub(r"\D", "", value)) < 8:
            raise serializers.ValidationError("Ingresa un teléfono válido (ej: +56 9 1234 5678).")
        return value

    def validate_direccion(self, value):
        return (value or "").strip()

    def validate_rut(self, value):
        try:
            return normalizar_rut(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc


class RegistroClienteSerializer(_CamposCliente):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    acepta_privacidad = serializers.BooleanField()

    def validate_email(self, value):
        value = value.strip().lower()
        if Cliente.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "Ya existe una cuenta con ese correo. Ingresa o recupera tu contraseña."
            )
        return value

    def validate_acepta_privacidad(self, value):
        if value is not True:
            raise serializers.ValidationError(
                "Debes aceptar la política de privacidad para crear tu cuenta."
            )
        return value

    def validate(self, attrs):
        _validar_clave(
            attrs["password"],
            Cliente(email=attrs.get("email", ""), nombre=attrs.get("nombre", ""),
                    apellidos=attrs.get("apellidos", "")),
        )
        return attrs


class PerfilClienteSerializer(serializers.ModelSerializer):
    rut = serializers.CharField(max_length=14, required=False, allow_blank=True)

    class Meta:
        model = Cliente
        fields = (
            "email", "nombre", "apellidos", "telefono", "direccion", "rut",
            "creado_en", "acepta_privacidad_en", "version_privacidad",
        )
        read_only_fields = ("email", "creado_en", "acepta_privacidad_en", "version_privacidad")

    validate_nombre = _CamposCliente.validate_nombre
    validate_apellidos = _CamposCliente.validate_apellidos
    validate_telefono = _CamposCliente.validate_telefono
    validate_direccion = _CamposCliente.validate_direccion
    validate_rut = _CamposCliente.validate_rut


def _resumen_pedido(pedido: Pedido) -> dict:
    from .views.pedidos import resumen_estado_pedido

    estado = resumen_estado_pedido(pedido)
    if pedido.estado == Pedido.Estado.RECIBIDO:
        estado = {
            "estado": "entregado",
            "titulo": "Pedido entregado",
            "mensaje": "¡Gracias por tu compra!",
        }
    return {
        "id": pedido.pk,
        "codigo": pedido.codigo_seguimiento,
        "creado_en": pedido.creado_en,
        "total": str(pedido.total),
        "tipo_entrega": pedido.tipo_entrega,
        "metodo_pago": pedido.metodo_pago,
        "estado": estado["estado"],
        "titulo": estado["titulo"],
        "mensaje": estado["mensaje"],
        "detalles": [
            {
                "producto": d.producto.nombre if d.producto_id else "",
                "cantidad": d.cantidad,
                "subtotal": str(d.subtotal),
                "notas": d.notas,
            }
            for d in pedido.detalles.all()
        ],
    }


# ---------------------------------------------------------------------------
# Vistas
# ---------------------------------------------------------------------------


class RegistroClienteView(_VistaCliente):
    """Guarda el registro pendiente y envía un código OTP al correo. Aún no crea la cuenta."""

    throttle_classes = [ClientesThrottle]

    def post(self, request):
        serializer = RegistroClienteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = dict(serializer.validated_data)
        password = datos.pop("password")
        datos.pop("acepta_privacidad")
        codigo = _guardar_verificacion_pendiente(datos, password)
        try:
            _enviar_codigo_verificacion(datos["email"], datos["nombre"], codigo)
        except Exception:  # noqa: BLE001 — servidor de correo
            logger.exception("No se pudo enviar el código de verificación a %s", datos["email"])
            VerificacionRegistroCliente.objects.filter(email__iexact=datos["email"]).delete()
            return Response(
                {"detail": "No pudimos enviar el correo. Revisa el correo e intenta de nuevo en un momento."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "detail": "Te enviamos un código a tu correo. Ingrésalo para terminar de crear tu cuenta.",
                "pendiente": True,
                "email": datos["email"],
            }
        )


class VerificarRegistroClienteView(_VistaCliente):
    throttle_classes = [ClientesThrottle]

    def post(self, request):
        email = str(request.data.get("email") or "").strip().lower()
        codigo = str(request.data.get("codigo") or "").strip()
        if not email or not codigo:
            return Response(
                {"detail": "Escribe el correo y el código de 6 dígitos."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            pendiente = (
                VerificacionRegistroCliente.objects.select_for_update()
                .filter(email__iexact=email)
                .first()
            )
            if pendiente is None:
                return Response(
                    {"detail": "No hay un registro pendiente para ese correo. Vuelve a crear la cuenta."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if pendiente.expira_en < timezone.now():
                pendiente.delete()
                return Response(
                    {"detail": "El código venció. Vuelve a crear la cuenta o pide un código nuevo."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if _hash_token(codigo) != pendiente.codigo_hash:
                pendiente.intentos += 1
                if pendiente.intentos >= VERIFICACION_MAX_INTENTOS:
                    pendiente.delete()
                    return Response(
                        {"detail": "Demasiados intentos. Vuelve a crear la cuenta para pedir un código nuevo."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                pendiente.save(update_fields=["intentos"])
                return Response(
                    {"detail": "El código no es correcto. Revisa el correo e intenta de nuevo."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if Cliente.objects.filter(email__iexact=pendiente.email).exists():
                pendiente.delete()
                return Response(
                    {"detail": "Ya existe una cuenta con ese correo. Ingresa o recupera tu contraseña."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            ahora = timezone.now()
            cliente = Cliente(
                email=pendiente.email,
                password=pendiente.password,
                nombre=pendiente.nombre,
                apellidos=pendiente.apellidos,
                telefono=pendiente.telefono,
                direccion=pendiente.direccion,
                rut=pendiente.rut,
                acepta_privacidad_en=ahora,
                ultimo_ingreso=ahora,
            )
            cliente.save()
            pendiente.delete()
        return poner_sesion(
            Response(PerfilClienteSerializer(cliente).data, status=status.HTTP_201_CREATED),
            cliente,
        )


class ReenviarCodigoRegistroView(_VistaCliente):
    throttle_classes = [ClientesThrottle]

    def post(self, request):
        email = str(request.data.get("email") or "").strip().lower()
        pendiente = VerificacionRegistroCliente.objects.filter(email__iexact=email).first() if email else None
        if pendiente is not None:
            codigo = _generar_codigo_otp()
            pendiente.codigo_hash = _hash_token(codigo)
            pendiente.expira_en = timezone.now() + timedelta(minutes=VERIFICACION_MINUTOS)
            pendiente.intentos = 0
            pendiente.save(update_fields=["codigo_hash", "expira_en", "intentos"])
            try:
                _enviar_codigo_verificacion(pendiente.email, pendiente.nombre, codigo)
            except Exception:  # noqa: BLE001
                logger.exception("No se pudo reenviar el código de verificación a %s", pendiente.email)
                return Response(
                    {"detail": "No pudimos enviar el correo. Intenta de nuevo en un momento."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
        return Response(
            {"detail": "Si hay un registro pendiente, te enviamos un código nuevo a ese correo."}
        )


class IngresoClienteView(_VistaCliente):
    throttle_classes = [ClientesThrottle]

    def post(self, request):
        email = str(request.data.get("email") or "").strip().lower()
        password = str(request.data.get("password") or "")
        cliente = Cliente.objects.filter(email__iexact=email).first() if email else None
        if cliente is None or not cliente.check_password(password):
            return Response(
                {"detail": "Correo o contraseña incorrectos."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        cliente.ultimo_ingreso = timezone.now()
        cliente.save(update_fields=["ultimo_ingreso"])
        return poner_sesion(Response(PerfilClienteSerializer(cliente).data), cliente)


class SalidaClienteView(_VistaCliente):
    def post(self, request):
        return quitar_sesion(Response({"detail": "Sesión cerrada."}))


class PerfilClienteView(_VistaCliente):
    def get(self, request):
        cliente, error = self.cliente_o_401(request)
        if error:
            return quitar_sesion(error)
        return Response(PerfilClienteSerializer(cliente).data)

    def patch(self, request):
        cliente, error = self.cliente_o_401(request)
        if error:
            return error
        serializer = PerfilClienteSerializer(cliente, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request):
        """Pide borrar la cuenta: motivo + contraseña, luego envía un código al correo."""
        cliente, error = self.cliente_o_401(request)
        if error:
            return error
        password = str(request.data.get("password") or "")
        if not cliente.check_password(password):
            return Response(
                {"password": ["Escribe tu contraseña para confirmar."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            motivo, detalle = _normalizar_motivo_borrado(
                str(request.data.get("motivo") or ""),
                str(request.data.get("motivo_detalle") or ""),
            )
        except ValueError as exc:
            msg = str(exc)
            clave = (
                "motivo_detalle"
                if "cuéntanos" in msg.casefold()
                else "motivo"
            )
            return Response({clave: [msg]}, status=status.HTTP_400_BAD_REQUEST)
        codigo = _guardar_verificacion_borrado(
            cliente, motivo=motivo, motivo_detalle=detalle
        )
        try:
            _enviar_codigo_borrado(cliente.email, cliente.nombre, codigo)
        except Exception:  # noqa: BLE001
            logger.exception("No se pudo enviar el código de borrado a %s", cliente.pk)
            VerificacionBorradoCliente.objects.filter(cliente=cliente).delete()
            return Response(
                {"detail": "No pudimos enviar el correo. Intenta de nuevo en un momento."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "detail": "Te enviamos un código a tu correo. Ingrésalo para eliminar la cuenta.",
                "pendiente": True,
            }
        )


class ConfirmarBorradoClienteView(_VistaCliente):
    throttle_classes = [ClientesThrottle]

    def post(self, request):
        cliente, error = self.cliente_o_401(request)
        if error:
            return error
        codigo = str(request.data.get("codigo") or "").strip()
        if not codigo:
            return Response(
                {"detail": "Escribe el código de 6 dígitos."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            pendiente = (
                VerificacionBorradoCliente.objects.select_for_update()
                .filter(cliente=cliente)
                .first()
            )
            if pendiente is None:
                return Response(
                    {"detail": "No hay una eliminación pendiente. Vuelve a pedirlo."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if pendiente.expira_en < timezone.now():
                pendiente.delete()
                return Response(
                    {"detail": "El código venció. Vuelve a pedir eliminar la cuenta."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if _hash_token(codigo) != pendiente.codigo_hash:
                pendiente.intentos += 1
                if pendiente.intentos >= VERIFICACION_MAX_INTENTOS:
                    pendiente.delete()
                    return Response(
                        {"detail": "Demasiados intentos. Vuelve a pedir eliminar la cuenta."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                pendiente.save(update_fields=["intentos"])
                return Response(
                    {"detail": "El código no es correcto. Revisa el correo e intenta de nuevo."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            logger.info(
                "Cliente %s eliminó su cuenta. Motivo=%s detalle=%s",
                cliente.pk,
                pendiente.motivo,
                pendiente.motivo_detalle,
            )
            pendiente.delete()
            cliente.delete()
        return quitar_sesion(Response(status=status.HTTP_204_NO_CONTENT))


class ReenviarCodigoBorradoView(_VistaCliente):
    throttle_classes = [ClientesThrottle]

    def post(self, request):
        cliente, error = self.cliente_o_401(request)
        if error:
            return error
        pendiente = VerificacionBorradoCliente.objects.filter(cliente=cliente).first()
        if pendiente is None:
            return Response(
                {"detail": "No hay una eliminación pendiente. Vuelve a pedir eliminar la cuenta."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        codigo = _guardar_verificacion_borrado(
            cliente,
            motivo=pendiente.motivo,
            motivo_detalle=pendiente.motivo_detalle,
        )
        try:
            _enviar_codigo_borrado(cliente.email, cliente.nombre, codigo)
        except Exception:  # noqa: BLE001
            logger.exception("No se pudo reenviar el código de borrado a %s", cliente.pk)
            return Response(
                {"detail": "No pudimos enviar el correo. Intenta de nuevo en un momento."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"detail": "Te enviamos un código nuevo a tu correo."})


class MisPedidosClienteView(_VistaCliente):
    def get(self, request):
        cliente, error = self.cliente_o_401(request)
        if error:
            return quitar_sesion(error)
        pedidos = (
            cliente.pedidos.prefetch_related("detalles__producto")
            .order_by("-creado_en")[:50]
        )
        return Response([_resumen_pedido(p) for p in pedidos])


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _generar_codigo_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _enviar_codigo_verificacion(email: str, nombre: str, codigo: str) -> None:
    send_mail(
        "El Tenedor: tu código de verificación",
        (
            f"Hola {nombre}:\n\n"
            "Para terminar de crear tu cuenta en El Tenedor, ingresa este código "
            f"en la página (válido {VERIFICACION_MINUTOS} minutos):\n\n"
            f"  {codigo}\n\n"
            "Si no pediste crear una cuenta, ignora este correo.\n"
        ),
        settings.DEFAULT_FROM_EMAIL,
        [email],
        fail_silently=False,
    )


def _enviar_codigo_borrado(email: str, nombre: str, codigo: str) -> None:
    send_mail(
        "El Tenedor: confirma eliminar tu cuenta",
        (
            f"Hola {nombre}:\n\n"
            "Pediste eliminar tu cuenta en El Tenedor. Para confirmarlo, ingresa este código "
            f"en la página (válido {VERIFICACION_MINUTOS} minutos):\n\n"
            f"  {codigo}\n\n"
            "Si no fuiste tú, ignora este correo: tu cuenta no se borra.\n"
        ),
        settings.DEFAULT_FROM_EMAIL,
        [email],
        fail_silently=False,
    )


MOTIVOS_BORRADO = {
    "ya_no_pido": "Ya no hago pedidos aquí",
    "sin_cuenta": "Prefiero pedir sin cuenta",
    "privacidad": "Me preocupa la privacidad de mis datos",
    "problema": "Tuve un problema con un pedido o el servicio",
    "otro": "Otro motivo",
}


def _normalizar_motivo_borrado(motivo: str, detalle: str) -> tuple[str, str]:
    motivo = (motivo or "").strip()
    detalle = (detalle or "").strip()[:280]
    if motivo not in MOTIVOS_BORRADO:
        raise ValueError("Elige por qué quieres eliminar tu cuenta.")
    if motivo == "otro" and len(detalle) < 3:
        raise ValueError("Cuéntanos brevemente el motivo.")
    return motivo, detalle if motivo == "otro" else ""


def _guardar_verificacion_borrado(
    cliente: Cliente, *, motivo: str = "", motivo_detalle: str = ""
) -> str:
    codigo = _generar_codigo_otp()
    VerificacionBorradoCliente.objects.filter(cliente=cliente).delete()
    VerificacionBorradoCliente.objects.create(
        cliente=cliente,
        motivo=motivo,
        motivo_detalle=motivo_detalle,
        codigo_hash=_hash_token(codigo),
        expira_en=timezone.now() + timedelta(minutes=VERIFICACION_MINUTOS),
        intentos=0,
    )
    return codigo


def _guardar_verificacion_pendiente(datos: dict, password: str) -> str:
    """Crea/reemplaza el pendiente y devuelve el código en claro (solo para enviarlo)."""
    codigo = _generar_codigo_otp()
    VerificacionRegistroCliente.objects.filter(email__iexact=datos["email"]).delete()
    VerificacionRegistroCliente.objects.create(
        email=datos["email"],
        password=make_password(password),
        nombre=datos["nombre"],
        apellidos=datos["apellidos"],
        telefono=datos["telefono"],
        direccion=datos.get("direccion") or "",
        rut=datos.get("rut") or "",
        codigo_hash=_hash_token(codigo),
        expira_en=timezone.now() + timedelta(minutes=VERIFICACION_MINUTOS),
        intentos=0,
    )
    return codigo


class RecuperarClaveClienteView(_VistaCliente):
    throttle_classes = [ClientesThrottle]

    def post(self, request):
        email = str(request.data.get("email") or "").strip().lower()
        cliente = Cliente.objects.filter(email__iexact=email).first() if email else None
        if cliente is not None:
            token = secrets.token_urlsafe(32)
            RecuperacionClaveCliente.objects.create(
                cliente=cliente,
                token_hash=_hash_token(token),
                expira_en=timezone.now() + timedelta(minutes=RECUPERACION_MINUTOS),
            )
            enlace = f"{settings.FRONTEND_PEDIR_URL}?recuperar={token}"
            try:
                send_mail(
                    "El Tenedor: cambia tu contraseña",
                    (
                        f"Hola {cliente.nombre}:\n\n"
                        "Pediste cambiar la contraseña de tu cuenta en El Tenedor. "
                        f"Abre este enlace en los próximos {RECUPERACION_MINUTOS} minutos:\n\n"
                        f"{enlace}\n\n"
                        "Si no fuiste tú, ignora este correo: tu contraseña no cambia.\n"
                    ),
                    settings.DEFAULT_FROM_EMAIL,
                    [cliente.email],
                    fail_silently=False,
                )
            except Exception:  # noqa: BLE001 — servidor de correo
                logger.exception("No se pudo enviar el correo de recuperación a %s", cliente.pk)
        # Misma respuesta exista o no la cuenta: no revela qué correos están registrados.
        return Response(
            {"detail": "Si el correo tiene una cuenta, te enviamos un enlace para cambiar la contraseña."}
        )


class RestablecerClaveClienteView(_VistaCliente):
    throttle_classes = [ClientesThrottle]

    def post(self, request):
        token = str(request.data.get("token") or "")
        password = str(request.data.get("password") or "")
        if not token:
            return Response({"detail": "Enlace inválido."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            rec = (
                RecuperacionClaveCliente.objects.select_for_update()
                .select_related("cliente")
                .filter(token_hash=_hash_token(token), usado_en__isnull=True)
                .first()
            )
            if rec is None or rec.expira_en < timezone.now():
                return Response(
                    {"detail": "El enlace venció o ya se usó. Pide uno nuevo."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            cliente = rec.cliente
            if len(password) < 8:
                return Response(
                    {"password": ["La contraseña debe tener al menos 8 caracteres."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                validate_password(password, cliente)
            except DjangoValidationError as exc:
                return Response({"password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
            cliente.set_password(password)
            cliente.version_sesion += 1  # cierra las demás sesiones
            cliente.ultimo_ingreso = timezone.now()
            cliente.save(update_fields=["password", "version_sesion", "ultimo_ingreso"])
            rec.usado_en = timezone.now()
            rec.save(update_fields=["usado_en"])
            cliente.recuperaciones.filter(usado_en__isnull=True).update(usado_en=timezone.now())
        return poner_sesion(Response(PerfilClienteSerializer(cliente).data), cliente)
