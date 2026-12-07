"""Vistas de pedidos web, Webpay, horario de pedidos y zonas de delivery."""

import secrets
import sys
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.shortcuts import redirect
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .. import webpay
from ..clientes import leer_sesion_cliente
from ..models import HorarioPedidosWeb, Pedido, Venta, ZonaDelivery
from ..permissions import EsAdministrador, EsCajeroOAdministrador, LecturaTodosEscrituraAdmin
from ..serializers import (
    HorarioPedidosWebSerializer,
    PedidoCreateSerializer,
    PedidoSerializer,
    ZonaDeliveryPublicaSerializer,
    ZonaDeliverySerializer,
)
from ..services_caja import recalcular_caja_si_existe
from ..services_inventario import faltantes_por_pedidos
from ..services_pedidos import (
    aceptar_pedido,
    cancelar_pedido,
    confirmar_pago_autorizado,
    crear_pedido_desde_payload,
    crear_venta_desde_pedido,
    iniciar_pago_webpay,
    marcar_pedido_rechazado,
)


def _views_pkg():
    """Resuelve el paquete `pos.views` para que los mocks `patch('pos.views....')` funcionen."""
    return sys.modules["pos.views"]


def _frontend_pedir_redirect(params: dict) -> str:
    base = settings.FRONTEND_PEDIR_URL
    qs = urlencode({k: v for k, v in params.items() if v is not None})
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}{qs}" if qs else base


def resumen_estado_pedido(pedido) -> dict:
    """Estado del pedido en palabras para el cliente (seguimiento y «Mis pedidos»)."""
    if pedido.estado == Pedido.Estado.CANCELADO:
        if pedido.motivo_cancelacion == Pedido.MotivoCancelacion.SIN_STOCK:
            titulo = "Pedido cancelado por insuficiencia de stock"
        else:
            titulo = "Pedido cancelado por el local"
        mensaje = "Por favor, contáctate con el local."
        if pedido.metodo_pago == Pedido.MetodoPago.WEBPAY:
            mensaje += " Se solicitó la devolución de tu pago a Webpay."
        situacion = "cancelado"
    elif pedido.estado in Pedido.POR_ACEPTAR:
        titulo, situacion = "Esperando confirmación del local", "por_aceptar"
        mensaje = "Tu pedido llegó. Te avisaremos aquí cuando el local lo acepte."
    elif pedido.estado in (Pedido.Estado.ACEPTADO, Pedido.Estado.RECIBIDO):
        titulo, situacion = "¡Pedido aceptado!", "aceptado"
        mensaje = "El local aceptó tu pedido y lo está preparando."
    elif pedido.estado == Pedido.Estado.ESPERANDO_PAGO:
        titulo, situacion = "Esperando el pago", "esperando_pago"
        mensaje = "Aún no se confirma el pago con Webpay."
    else:
        titulo, situacion = "Compra no realizada", "rechazado"
        mensaje = "El pago no se completó. No se cobró nada."
    return {"estado": situacion, "titulo": titulo, "mensaje": mensaje}


class PedidosAnonThrottle(AnonRateThrottle):
    scope = "pedidos"


class ZonaDeliveryViewSet(viewsets.ModelViewSet):
    """
    Tarifas de delivery que configura el administrador.
    Cajero: solo consulta. Administrador: crear, editar y eliminar.
    """

    queryset = ZonaDelivery.objects.all()
    serializer_class = ZonaDeliverySerializer
    permission_classes = [LecturaTodosEscrituraAdmin]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]


class ZonasDeliveryPublicasView(APIView):
    """Zonas de delivery para la carta web. El precio lo fija el servidor al cobrar."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []  # lectura pública; el cupo estricto es al crear pedidos

    def get(self, request):
        qs = ZonaDelivery.objects.all()
        return Response(ZonaDeliveryPublicaSerializer(qs, many=True).data)


class HorarioPedidosView(APIView):
    """Indica si la carta pública acepta pedidos ahora."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []  # lectura pública; el cupo estricto es al crear pedidos

    def get(self, request):
        return Response(_views_pkg().estado_pedidos_web())


class HorarioPedidosConfigView(APIView):
    """
    Configuración editable del horario de pedidos web.
    GET: cajero y admin. PUT/PATCH: solo administrador.
    """

    permission_classes = [LecturaTodosEscrituraAdmin]

    def get_object(self):
        return HorarioPedidosWeb.get_solo()

    def get(self, request):
        return Response(HorarioPedidosWebSerializer(self.get_object()).data)

    def put(self, request):
        return self._guardar(request, partial=False)

    def patch(self, request):
        return self._guardar(request, partial=True)

    def _guardar(self, request, partial):
        obj = self.get_object()
        serializer = HorarioPedidosWebSerializer(obj, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class PedidoRetornoView(APIView):
    """
    Retorno de Webpay.
    - token_ws: commit; si AUTHORIZED → venta + redirect ok
    - TBK_TOKEN: cliente anuló en Webpay → rechazado
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return self._manejar(request)

    def post(self, request):
        return self._manejar(request)

    def _manejar(self, request):
        data = request.data if request.method == "POST" else request.query_params
        token_ws = data.get("token_ws") or ""
        tbk_token = data.get("TBK_TOKEN") or ""

        if tbk_token and not token_ws:
            pedido = Pedido.objects.filter(webpay_token=tbk_token).first()
            if pedido:
                marcar_pedido_rechazado(pedido)
            return redirect(
                _frontend_pedir_redirect({"pago": "anulado", "pedido": pedido.pk if pedido else ""})
            )

        if not token_ws:
            return redirect(_frontend_pedir_redirect({"pago": "error"}))

        pedido = Pedido.objects.filter(webpay_token=token_ws).first()
        if pedido is None:
            return redirect(_frontend_pedir_redirect({"pago": "error"}))

        # Idempotencia: ya confirmado
        if pedido.estado in (Pedido.Estado.PAGADO, Pedido.Estado.ACEPTADO, Pedido.Estado.RECIBIDO):
            return redirect(
                _frontend_pedir_redirect(
                    {"pago": "ok", "pedido": pedido.pk, "codigo": pedido.codigo_seguimiento}
                )
            )

        try:
            commit = webpay.commit_transaction(token_ws)
        except Exception:  # noqa: BLE001
            marcar_pedido_rechazado(pedido)
            return redirect(_frontend_pedir_redirect({"pago": "rechazado", "pedido": pedido.pk}))

        if (commit.status or "").upper() == "AUTHORIZED":
            try:
                confirmar_pago_autorizado(pedido, commit)
            except serializers.ValidationError:
                marcar_pedido_rechazado(pedido)
                return redirect(_frontend_pedir_redirect({"pago": "error", "pedido": pedido.pk}))

            pedido.refresh_from_db()
            return redirect(
                _frontend_pedir_redirect(
                    {"pago": "ok", "pedido": pedido.pk, "codigo": pedido.codigo_seguimiento}
                )
            )

        marcar_pedido_rechazado(pedido)
        return redirect(_frontend_pedir_redirect({"pago": "rechazado", "pedido": pedido.pk}))


class PedidoViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """
    Pedidos web. Nunca se aceptan solos.
    - POST (público): crea el pedido (e inicia Webpay si corresponde).
    - GET {id}/estado/?codigo=... (público): el cliente consulta su pedido.
    - GET list (cajero y admin): pedidos por aceptar y aceptados sin entregar,
      con los insumos que faltan.
    - POST {id}/aceptar/ (solo Administrador): descuenta inventario, aunque quede negativo.
    - POST {id}/cancelar/ (solo Administrador): {"motivo": "sin_stock"|"otro",
      "destino": "merma"|"devolucion" si ya estaba aceptado}. Devuelve el pago Webpay.
    - POST {id}/recibir/ (cajero y admin): pedido aceptado, entregado o retirado.
    """

    serializer_class = PedidoSerializer
    http_method_names = ["get", "post", "head", "options"]
    queryset = Pedido.objects.prefetch_related("detalles__producto").select_related(
        "venta", "zona_delivery"
    )

    def initialize_request(self, request, *args, **kwargs):
        # Fija self.action antes de get_authenticators() para que create/estado
        # no intenten autenticar cookies JWT vencidas en el navegador del cliente.
        if hasattr(self, "action_map"):
            self.action = self.action_map.get(request.method.lower())
        return super().initialize_request(request, *args, **kwargs)

    def get_authenticators(self):
        # Endpoints públicos: una cookie JWT vencida en el navegador no debe bloquear al cliente.
        if getattr(self, "action", None) in ("create", "estado"):
            return []
        return super().get_authenticators()

    def get_permissions(self):
        if self.action in ("create", "estado"):
            return [AllowAny()]
        if self.action in ("aceptar", "cancelar"):
            return [EsAdministrador()]
        return [EsCajeroOAdministrador()]

    def get_throttles(self):
        if self.action == "create":
            return [PedidosAnonThrottle()]
        return super().get_throttles()

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list":
            return (
                qs.filter(estado__in=(*Pedido.POR_ACEPTAR, Pedido.Estado.ACEPTADO))
                .select_related("aceptado_por")
                .order_by("creado_en")
            )
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        items = list(page) if page is not None else list(queryset)
        ctx = self.get_serializer_context()
        ctx["faltantes_por_pedido"] = faltantes_por_pedidos(items)
        serializer = self.get_serializer(items, many=True, context=ctx)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):
        pkg = _views_pkg()
        if not pkg.pedidos_web_abiertos():
            estado = pkg.estado_pedidos_web()
            return Response({"detail": estado["mensaje"]}, status=status.HTTP_403_FORBIDDEN)

        serializer = PedidoCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pedido = crear_pedido_desde_payload(serializer.validated_data)
        cliente = leer_sesion_cliente(request)
        if cliente is not None:
            pedido.cliente = cliente
            pedido.save(update_fields=["cliente"])

        if pedido.metodo_pago == Pedido.MetodoPago.TIENDA:
            return Response(
                {
                    "pedido_id": pedido.pk,
                    "codigo": pedido.codigo_seguimiento,
                    "metodo_pago": pedido.metodo_pago,
                    "total": str(pedido.total),
                },
                status=status.HTTP_201_CREATED,
            )

        return_url = f"{settings.PUBLIC_API_BASE_URL}/api/pedidos/retorno/"
        try:
            pago = iniciar_pago_webpay(pedido, return_url)
        except Exception as exc:  # noqa: BLE001
            marcar_pedido_rechazado(pedido)
            return Response(
                {"detail": f"No se pudo iniciar el pago con Webpay: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(
            {
                "pedido_id": pago["pedido_id"],
                "token": pago["token"],
                "url": pago["url"],
                "total": str(pedido.total),
            },
            status=status.HTTP_201_CREATED,
        )

    # Sin autenticación: un token vencido en el navegador del cliente no debe bloquearlo.
    @action(detail=True, methods=["get"], url_path="estado", authentication_classes=[])
    def estado(self, request, pk=None):
        """Seguimiento público: requiere la clave entregada al cliente al pedir."""
        pedido = Pedido.objects.filter(pk=pk).first()
        codigo = request.query_params.get("codigo") or ""
        if pedido is None or not codigo or not secrets.compare_digest(
            codigo, pedido.codigo_seguimiento
        ):
            return Response({"detail": "Pedido no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        resumen = resumen_estado_pedido(pedido)
        titulo, mensaje, situacion = resumen["titulo"], resumen["mensaje"], resumen["estado"]
        return Response(
            {
                "pedido": pedido.pk,
                "estado": situacion,
                "titulo": titulo,
                "mensaje": mensaje,
                "motivo": pedido.motivo_cancelacion,
            }
        )

    @action(detail=True, methods=["post"], url_path="aceptar")
    def aceptar(self, request, pk=None):
        """Solo el Administrador. Acepta aunque falte stock (el inventario queda en negativo)."""
        pedido = aceptar_pedido(self.get_object(), request.user)
        return Response(PedidoSerializer(pedido).data)

    @action(detail=True, methods=["post"], url_path="cancelar")
    def cancelar(self, request, pk=None):
        """Solo el Administrador. Ver docstring de la clase para el cuerpo."""
        pedido = self.get_object()
        venta_fecha = pedido.venta.fecha_hora if pedido.venta_id else None
        pedido = cancelar_pedido(
            pedido,
            request.user,
            motivo=request.data.get("motivo") or Pedido.MotivoCancelacion.SIN_STOCK,
            destino=request.data.get("destino") or "",
        )
        if venta_fecha:
            recalcular_caja_si_existe(venta_fecha)
        return Response(PedidoSerializer(pedido).data)

    @action(detail=True, methods=["post"], url_path="recibir")
    @transaction.atomic
    def recibir(self, request, pk=None):
        pedido = Pedido.objects.select_for_update().get(pk=self.get_object().pk)
        if pedido.estado != Pedido.Estado.ACEPTADO:
            return Response(
                {"detail": "Solo se pueden marcar como recibidos los pedidos aceptados por el Administrador."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if pedido.venta_id is None:
            metodo_req = (request.data.get("metodo_pago") or "").strip().lower()
            metodos_validos = {
                Venta.MetodoPago.EFECTIVO,
                Venta.MetodoPago.TARJETA,
                Venta.MetodoPago.TRANSFERENCIA,
            }
            metodo = metodo_req if metodo_req in metodos_validos else Venta.MetodoPago.EFECTIVO
            crear_venta_desde_pedido(
                pedido,
                metodo_pago=metodo,
                cajero=request.user,
                nuevo_estado=Pedido.Estado.RECIBIDO,
            )
        else:
            pedido.estado = Pedido.Estado.RECIBIDO
            pedido.save(update_fields=["estado", "actualizado_en"])

        return Response(PedidoSerializer(pedido).data)
