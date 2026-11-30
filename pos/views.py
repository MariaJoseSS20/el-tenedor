"""

Vistas API — El Tenedor.

Incluye ViewSets REST y el endpoint crítico de sincronización offline

POST /api/sync-ventas/ con transaction.atomic por venta e idempotencia por client_uuid.

Sin descuento de stock: el inventario se gestiona aparte.

Las ventas no se borran: solo se anulan (auditoría de caja).

"""

from decimal import Decimal

from django.conf import settings

from django.db import IntegrityError, transaction

from django.db.models import Count, F, Sum

from django.shortcuts import redirect

from django.utils import timezone

from rest_framework import mixins, serializers, status, viewsets

from rest_framework.decorators import action

from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny

from rest_framework.response import Response

from rest_framework.throttling import AnonRateThrottle

from rest_framework.views import APIView

from .models import (
    Bitacora,
    CajaDiaria,
    DetalleVenta,
    Egreso,
    Gasto,
    HorarioPedidosWeb,
    Inventario,
    Pedido,
    Producto,
    TurnoCaja,
    Venta,
    ZonaDelivery,
)
from .permissions import (

    EsAdministrador,

    EsCajeroOAdministrador,

    LecturaTodosEscrituraAdmin,
    PermisoEgresos,
    PermisoGastos,
    PuedeAjustarInventario,
    PermisoVentas,

    PuedeLeerComanda,

    PuedeRegistrarComanda,

)

from .serializers import (

    CajaDiariaCierreSerializer,

    CajaDiariaSerializer,

    CartaProductoSerializer,

    CustomUserSerializer,
    EgresoSerializer,
    GastoSerializer,
    HorarioPedidosWebSerializer,
    InventarioSerializer,

    PedidoCreateSerializer,

    PedidoSerializer,

    ProductoSerializer,

    SyncVentaItemSerializer,

    SyncVentasSerializer,

    VentaSerializer,
    ZonaDeliveryPublicaSerializer,
    ZonaDeliverySerializer,
    dia_ya_cerrado,

    normalizar_fecha_sync,

    validar_entrega_y_cobro,

)
from .horario_pedidos import estado_pedidos_web, pedidos_web_abiertos
from .services_pedidos import (
    crear_venta_desde_pedido,

    confirmar_pago_autorizado,

    crear_pedido_desde_payload,

    iniciar_pago_webpay,

    marcar_pedido_rechazado,

    reembolsar_venta_webpay,

)

from . import webpay
from .turnos import recalcular_turnos_en, resumen_dia, resumen_gastos_dia

def _suma_metodo(ventas_qs, metodo):

    """Compatibilidad con código legado basado en Venta.metodo_pago."""

    return ventas_qs.filter(metodo_pago=metodo).aggregate(t=Sum("total"))["t"] or Decimal("0.00")





def _totales_caja_para_fecha(fecha):

    """

    Calcula el flujo de caja de ventas completadas.

    PagoVenta es la fuente de verdad; las ventas antiguas sin pagos usan

    Venta.metodo_pago como compatibilidad.

    """

    ventas = (

        Venta.objects.filter(

            fecha_hora__date=fecha,

            estado=Venta.Estado.COMPLETADA,

        )

        .select_related("cajero")

        .prefetch_related("pagos")

    )



    totales = {

        "total_efectivo": Decimal("0.00"),

        "total_tarjetas": Decimal("0.00"),

        "total_debito": Decimal("0.00"),

        "total_credito": Decimal("0.00"),

        "total_transferencias": Decimal("0.00"),

        "total_webpay": Decimal("0.00"),

    }

    movimientos = []



    mapa_pago = {

        "efectivo": "total_efectivo",

        "debito": "total_debito",

        "credito": "total_credito",

        "transferencia": "total_transferencias",

        "webpay": "total_webpay",

    }

    mapa_legacy = {

        Venta.MetodoPago.EFECTIVO: "total_efectivo",

        Venta.MetodoPago.TARJETA: "total_tarjetas",

        Venta.MetodoPago.TRANSFERENCIA: "total_transferencias",

        Venta.MetodoPago.WEBPAY: "total_webpay",

    }



    for venta in ventas:

        pagos_venta = list(venta.pagos.all())

        pagos_detalle = []



        if pagos_venta:

            for pago in pagos_venta:

                campo = mapa_pago.get(pago.metodo)

                if campo:

                    totales[campo] += pago.monto

                pagos_detalle.append({"metodo": pago.metodo, "monto": pago.monto})

        else:

            campo = mapa_legacy.get(venta.metodo_pago)

            if campo:

                totales[campo] += venta.total

            pagos_detalle.append(

                {"metodo": venta.metodo_pago, "monto": venta.total}

            )



        movimientos.append(

            {

                "venta_id": venta.id,

                "fecha_hora": venta.fecha_hora,

                "cajero": venta.cajero.username,

                "total": venta.total,

                "tipo_entrega": venta.tipo_entrega,

                "pagos": pagos_detalle,

            }

        )



    egresos = Egreso.objects.filter(
        fecha_hora__date=fecha,
        estado=Egreso.Estado.ACTIVO,
    ).select_related("usuario")
    total_egresos = egresos.aggregate(t=Sum("monto"))["t"] or Decimal("0.00")
    detalle_egresos = [
        {
            "egreso_id": e.id,
            "fecha_hora": e.fecha_hora,
            "usuario": e.usuario.username,
            "descripcion": e.descripcion,
            "monto": e.monto,
        }
        for e in egresos
    ]

    return {

        **totales,

        "total_egresos": total_egresos,

        "efectivo_en_caja": totales["total_efectivo"] - total_egresos,

        "egresos": detalle_egresos,

        "cantidad_ventas": ventas.count(),

        "ventas": ventas,

        "movimientos": movimientos,

    }





def recalcular_caja_si_existe(fecha_hora):

    """Si hay cierre para la fecha local de la venta, actualiza sus totales."""

    recalcular_turnos_en(fecha_hora)

    fecha = timezone.localtime(fecha_hora).date()

    try:

        caja = CajaDiaria.objects.get(fecha=fecha)

    except CajaDiaria.DoesNotExist:

        return None



    totales = _totales_caja_para_fecha(fecha)

    caja.total_efectivo = totales["total_efectivo"]

    caja.total_tarjetas = totales["total_tarjetas"]

    caja.total_debito = totales["total_debito"]

    caja.total_credito = totales["total_credito"]

    caja.total_transferencias = totales["total_transferencias"]

    caja.total_webpay = totales["total_webpay"]

    caja.total_egresos = totales["total_egresos"]

    caja.save(

        update_fields=[

            "total_egresos",

            "total_efectivo",

            "total_tarjetas",

            "total_debito",

            "total_credito",

            "total_transferencias",

            "total_webpay",

        ]

    )

    return caja





def _frontend_pedir_redirect(params: dict) -> str:

    from urllib.parse import urlencode

    base = settings.FRONTEND_PEDIR_URL

    qs = urlencode({k: v for k, v in params.items() if v is not None})

    sep = "&" if "?" in base else "?"

    return f"{base}{sep}{qs}" if qs else base

class PedidosAnonThrottle(AnonRateThrottle):

    scope = "pedidos"

def _motivo_validacion(exc):

    """Convierte ValidationError / dict a un texto corto para el cliente."""

    if isinstance(exc, serializers.ValidationError):

        detail = exc.detail

    else:

        detail = exc

    if isinstance(detail, dict):

        partes = []

        for key, val in detail.items():

            if isinstance(val, (list, tuple)):

                texto = "; ".join(str(v) for v in val)

            else:

                texto = str(val)

            if key in ("detail", "non_field_errors"):

                partes.append(texto)

            else:

                partes.append(f"{key}: {texto}")

        return " | ".join(partes) if partes else str(detail)

    if isinstance(detail, list):

        return "; ".join(str(v) for v in detail)

    return str(detail)

class MeView(APIView):

    """Perfil del usuario autenticado (rol para la PWA)."""

    def get(self, request):

        return Response(CustomUserSerializer(request.user).data)

class CartaPagination(PageNumberPagination):
    """La carta entra en una sola página. El POS publicado solo lee la primera."""

    page_size = 500


class ProductoViewSet(viewsets.ModelViewSet):

    """

    CRUD de productos.

    Cajero: solo lectura. Administrador: CRUD completo.

    """

    queryset = Producto.objects.all()

    serializer_class = ProductoSerializer

    permission_classes = [LecturaTodosEscrituraAdmin]

    pagination_class = CartaPagination

    def get_queryset(self):

        qs = super().get_queryset()

        user = self.request.user

        if not getattr(user, "es_administrador", False):

            qs = qs.filter(estado=Producto.Estado.ACTIVO)

        return qs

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


class InventarioViewSet(viewsets.ModelViewSet):
    """
    Inventario manual de insumos por peso.
    La edición está reservada a administración y copropietarios.
    """

    queryset = Inventario.objects.filter(peso_kg__isnull=False)
    serializer_class = InventarioSerializer
    permission_classes = [PuedeAjustarInventario]

    http_method_names = [
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
    ]
    
class VentaViewSet(

    mixins.CreateModelMixin,

    mixins.RetrieveModelMixin,

    mixins.ListModelMixin,

    mixins.UpdateModelMixin,

    viewsets.GenericViewSet,

):

    """

    Ventas del local.

    - POST: cajero y admin (registro rápido / online).

    - GET: cajero ve las propias; admin ve el historial completo.

    - PATCH (anular): solo administrador.

    - Sin DELETE: las ventas se anulan para conservar auditoría.

    """

    serializer_class = VentaSerializer

    permission_classes = [PermisoVentas]

    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    queryset = Venta.objects.select_related("cajero").prefetch_related(

        "detalles__producto"

    )

    def get_queryset(self):

        qs = super().get_queryset()

        user = self.request.user

        if not (
            getattr(user, "es_administrador", False)
            or getattr(user, "es_copropietario", False)
        ):

            qs = qs.filter(cajero=user)

        return qs

    def perform_create(self, serializer):

        serializer.save()

    def partial_update(self, request, *args, **kwargs):

        """

        Anulación de venta (solo Administrador).

        Body esperado: {"estado": "anulada"}

        Si el día ya tenía cierre, se recalculan los totales de esa caja.

        """

        venta = self.get_object()

        nuevo_estado = request.data.get("estado")

        if nuevo_estado != Venta.Estado.ANULADA:

            return Response(

                {"detail": "Solo se permite cambiar el estado a 'anulada'."},

                status=status.HTTP_400_BAD_REQUEST,

            )

        if venta.estado == Venta.Estado.ANULADA:

            return Response(

                {"detail": "La venta ya está anulada."},

                status=status.HTTP_400_BAD_REQUEST,

            )

        if venta.metodo_pago == Venta.MetodoPago.WEBPAY:

            try:

                reembolsar_venta_webpay(venta)

            except serializers.ValidationError as exc:

                return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)

        venta.estado = Venta.Estado.ANULADA

        venta.save(update_fields=["estado"])

        recalcular_caja_si_existe(venta.fecha_hora)

        return Response(VentaSerializer(venta, context={"request": request}).data)

    def update(self, request, *args, **kwargs):

        if kwargs.get("partial"):

            return self.partial_update(request, *args, **kwargs)

        return Response(

            {"detail": "Use PATCH con {\"estado\": \"anulada\"} para anular."},

            status=status.HTTP_405_METHOD_NOT_ALLOWED,

        )

class SyncVentasView(APIView):

    """

    Endpoint crítico de operatividad offline.

    La PWA guarda ventas en IndexedDB sin internet y, al recuperar señal,

    envía el lote a POST /api/sync-ventas/.

    Garantías:

    - Cada venta del lote en su propia transaction.atomic.

    - Una inválida va a "rechazadas" y no bloquea las demás.

    - Idempotencia: client_uuid ya existentes se omiten (no duplican).

    - Permisos: cajero y administrador autenticados (JWT).

    """

    permission_classes = [PermisoVentas]

    def post(self, request, *args, **kwargs):

        serializer = SyncVentasSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        ventas_data = serializer.validated_data["ventas"]

        resultado = self._procesar_lote(request.user, ventas_data)

        return Response(resultado, status=status.HTTP_201_CREATED)

    def _procesar_lote(self, usuario, ventas_data):

        # Validar cada ítem por separado (rechazo parcial).

        items_ok = []

        rechazadas = []

        for raw in ventas_data:

            item_ser = SyncVentaItemSerializer(data=raw)

            if not item_ser.is_valid():

                uid = str(raw.get("client_uuid") or "?")

                rechazadas.append(

                    {

                        "client_uuid": uid,

                        "motivo": _motivo_validacion(item_ser.errors),

                    }

                )

                continue

            items_ok.append(item_ser.validated_data)

        uuids = [item["client_uuid"] for item in items_ok]

        existentes = set(

            Venta.objects.filter(client_uuid__in=uuids).values_list(

                "client_uuid", flat=True

            )

        )

        pendientes = [

            item for item in items_ok if item["client_uuid"] not in existentes

        ]

        omitidas = [

            str(item["client_uuid"])

            for item in items_ok

            if item["client_uuid"] in existentes

        ]

        if not pendientes and not rechazadas:

            return {

                "creadas": [],

                "omitidas_idempotentes": omitidas,

                "rechazadas": [],

                "mensaje": "Todas las ventas del lote ya estaban sincronizadas.",

            }

        producto_ids = {

            det["producto"].pk

            for item in pendientes

            for det in item["detalles"]

        }

        productos = {

            p.pk: p for p in Producto.objects.filter(pk__in=producto_ids)

        }

        creadas = []

        for item in pendientes:

            uuid_str = str(item["client_uuid"])

            try:

                with transaction.atomic():

                    cobro = item.get("cobro_delivery") or Decimal("0.00")

                    validar_entrega_y_cobro(item["tipo_entrega"], cobro)

                    try:

                        fecha = normalizar_fecha_sync(item.get("fecha_hora"))

                    except serializers.ValidationError as exc:

                        raise serializers.ValidationError(exc.detail) from exc

                    if dia_ya_cerrado(fecha):

                        raise serializers.ValidationError(

                            {

                                "detail": (

                                    "No se pueden registrar ventas: "

                                    "la caja del día ya está cerrada."

                                )

                            }

                        )

                    for det in item["detalles"]:

                        producto = productos.get(det["producto"].pk)

                        if producto is None:

                            raise serializers.ValidationError(

                                {

                                    "detalles": (

                                        f"Producto id={det['producto'].pk} no existe."

                                    )

                                }

                            )

                        if producto.estado != Producto.Estado.ACTIVO:

                            raise serializers.ValidationError(

                                {

                                    "detalles": (

                                        f"Producto '{producto.nombre}' está inactivo."

                                    )

                                }

                            )

                        if not producto.promocion_vigente(fecha):
                            raise serializers.ValidationError({
                                "detalles": f"La promoción «{producto.nombre}» no estaba vigente al registrar la venta."
                            })

                    venta = Venta.objects.create(

                        client_uuid=item["client_uuid"],

                        cajero=usuario,

                        fecha_hora=fecha,

                        metodo_pago=item["metodo_pago"],

                        tipo_entrega=item["tipo_entrega"],

                        cobro_delivery=cobro,

                        estado=Venta.Estado.COMPLETADA,

                        notas=item.get("notas") or "",

                        total=Decimal("0.00"),

                    )

                    total_detalles = Decimal("0.00")

                    for det in item["detalles"]:

                        producto = productos[det["producto"].pk]

                        cantidad = det["cantidad"]

                        subtotal = (producto.precio * cantidad).quantize(

                            Decimal("0.01")

                        )

                        DetalleVenta.objects.create(

                            venta=venta,

                            producto=producto,

                            cantidad=cantidad,

                            subtotal=subtotal,

                            notas=det.get("notas") or "",

                        )

                        total_detalles += subtotal

                    venta.total = total_detalles + cobro

                    venta.save(update_fields=["total"])

                    creadas.append(

                        {

                            "id": venta.id,

                            "client_uuid": uuid_str,

                            "total": str(venta.total),

                        }

                    )

            except IntegrityError:

                omitidas.append(uuid_str)

            except serializers.ValidationError as exc:

                rechazadas.append(

                    {"client_uuid": uuid_str, "motivo": _motivo_validacion(exc)}

                )

        partes = [f"Sincronizadas {len(creadas)} venta(s)."]

        if rechazadas:

            partes.append(f"{len(rechazadas)} rechazada(s).")

        return {

            "creadas": creadas,

            "omitidas_idempotentes": omitidas,

            "rechazadas": rechazadas,

            "mensaje": " ".join(partes),

        }

class CajaDiariaViewSet(

    mixins.CreateModelMixin,

    mixins.RetrieveModelMixin,

    mixins.ListModelMixin,

    viewsets.GenericViewSet,

):

    """

    Cierre de caja diario — solo Administrador.

    Al crear, calcula totales desde ventas Completadas de la fecha.

    """

    queryset = CajaDiaria.objects.select_related("usuario_cierre").all()

    permission_classes = [EsAdministrador]

    def permission_denied(self, request, message=None, code=None):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            Bitacora.objects.create(
                usuario=user,
                direccion_ip=_direccion_ip(request),
                accion="acceso_denegado",
                detalle="cierre de caja",
            )
        super().permission_denied(request, message, code)

    def get_serializer_class(self):

        if self.action == "create":

            return CajaDiariaCierreSerializer

        return CajaDiariaSerializer

    def create(self, request, *args, **kwargs):

        serializer = CajaDiariaCierreSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        fecha = serializer.validated_data["fecha"]

        if CajaDiaria.objects.filter(fecha=fecha).exists():

            return Response(

                {"detail": f"Ya existe un cierre de caja para {fecha}."},

                status=status.HTTP_400_BAD_REQUEST,

            )

        if TurnoCaja.objects.filter(
            fecha=fecha, estado=TurnoCaja.Estado.ABIERTO
        ).exists():
            return Response(
                {"detail": "Hay un turno abierto. Ciérrelo antes de cerrar el día."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        totales = _totales_caja_para_fecha(fecha)

        try:

            caja = CajaDiaria.objects.create(

                fecha=fecha,

                total_efectivo=totales["total_efectivo"],

                total_tarjetas=totales["total_tarjetas"],

                total_debito=totales["total_debito"],

                total_credito=totales["total_credito"],

                total_transferencias=totales["total_transferencias"],

                total_webpay=totales["total_webpay"],

                total_egresos=totales["total_egresos"],
                total_gastos=resumen_gastos_dia(fecha)["total"],

                usuario_cierre=request.user,

            )

        except IntegrityError:

            return Response(

                {"detail": f"Ya existe un cierre de caja para {fecha}."},

                status=status.HTTP_400_BAD_REQUEST,

            )

        return Response(

            CajaDiariaSerializer(caja).data,

            status=status.HTTP_201_CREATED,

        )

    @action(detail=False, methods=["get"], url_path="preview")
    def preview(self, request):
        """
        Vista previa del cierre sin persistir.
        Incluye totales por medio de pago y detalle del flujo de caja.
        También informa si la caja de esa fecha ya fue cerrada.
        """
        fecha_str = request.query_params.get("fecha")

        if fecha_str:
            from datetime import date

            try:
                fecha = date.fromisoformat(fecha_str)
            except ValueError:
                return Response(
                    {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            fecha = timezone.localdate()

        totales = _totales_caja_para_fecha(fecha)
        caja_cerrada = CajaDiaria.objects.filter(fecha=fecha).first()

        data = {
            "fecha": fecha,
            "total_efectivo": totales["total_efectivo"],
            "total_tarjetas": totales["total_tarjetas"],
            "total_debito": totales["total_debito"],
            "total_credito": totales["total_credito"],
            "total_transferencias": totales["total_transferencias"],
            "total_webpay": totales["total_webpay"],
            "total_egresos": totales["total_egresos"],
            "efectivo_en_caja": totales["efectivo_en_caja"],
            "egresos": totales["egresos"],
            "cantidad_ventas": totales["cantidad_ventas"],
            "movimientos": totales["movimientos"],
            "cerrada": caja_cerrada is not None,
            "cerrado_en": (
                caja_cerrada.cerrado_en if caja_cerrada is not None else None
            ),
            "usuario_cierre": (
                caja_cerrada.usuario_cierre.username
                if caja_cerrada is not None and caja_cerrada.usuario_cierre
                else None
            ),
        }

        data.update(resumen_dia(fecha, totales))

        data["total_general"] = (
            data["total_efectivo"]
            + data["total_tarjetas"]
            + data["total_debito"]
            + data["total_credito"]
            + data["total_transferencias"]
            + data["total_webpay"]
        )

        return Response(data)


class EgresoViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Salidas de efectivo de la caja.

    - POST: cajero y administrador. Se registra con la hora actual y se
      descuenta del efectivo en caja del día.
    - GET: cajero ve los propios; administrador ve todos. Filtro ?fecha=YYYY-MM-DD.
    - PATCH {"estado": "anulado"}: solo administrador. No se borran.
    - GET efectivo-disponible/: efectivo de ventas, egresos y efectivo en caja.
    """

    serializer_class = EgresoSerializer
    permission_classes = [PermisoEgresos]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    queryset = Egreso.objects.select_related("usuario")

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not getattr(user, "es_administrador", False):
            qs = qs.filter(usuario=user)
        fecha_str = self.request.query_params.get("fecha")
        if fecha_str and self.action == "list":
            from datetime import date

            try:
                qs = qs.filter(fecha_hora__date=date.fromisoformat(fecha_str))
            except ValueError as exc:
                raise serializers.ValidationError(
                    {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."}
                ) from exc
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ahora = timezone.now()
        if dia_ya_cerrado(ahora):
            return Response(
                {"detail": "La caja de hoy ya está cerrada. No se pueden registrar egresos."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        monto = serializer.validated_data["monto"]
        with transaction.atomic():
            disponible = _totales_caja_para_fecha(timezone.localtime(ahora).date())[
                "efectivo_en_caja"
            ]
            if monto > disponible:
                return Response(
                    {
                        "detail": (
                            "No hay suficiente efectivo en caja. "
                            f"Disponible: ${disponible:,.0f}".replace(",", ".")
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            egreso = serializer.save(usuario=request.user, fecha_hora=ahora)

        return Response(
            self.get_serializer(egreso).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        """Anulación (solo Administrador). Body: {"estado": "anulado"}."""
        egreso = self.get_object()
        if request.data.get("estado") != Egreso.Estado.ANULADO:
            return Response(
                {"detail": "Solo se permite cambiar el estado a 'anulado'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if egreso.estado == Egreso.Estado.ANULADO:
            return Response(
                {"detail": "El egreso ya está anulado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        egreso.estado = Egreso.Estado.ANULADO
        egreso.save(update_fields=["estado"])
        recalcular_caja_si_existe(egreso.fecha_hora)
        return Response(self.get_serializer(egreso).data)

    def update(self, request, *args, **kwargs):
        if kwargs.get("partial"):
            return self.partial_update(request, *args, **kwargs)
        return Response(
            {"detail": "Use PATCH con {\"estado\": \"anulado\"} para anular."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    @action(detail=False, methods=["get"], url_path="efectivo-disponible")
    def efectivo_disponible(self, request):
        """Efectivo de ventas del día menos egresos activos."""
        try:
            fecha = _parse_fecha_query(request)
        except serializers.ValidationError as exc:
            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)
        totales = _totales_caja_para_fecha(fecha)
        return Response(
            {
                "fecha": fecha,
                "total_efectivo": totales["total_efectivo"],
                "total_egresos": totales["total_egresos"],
                "efectivo_en_caja": totales["efectivo_en_caja"],
                "cerrada": CajaDiaria.objects.filter(fecha=fecha).exists(),
            }
        )


def _semana_de(fecha):
    """Lunes y domingo de la semana que contiene `fecha`."""
    from datetime import timedelta

    lunes = fecha - timedelta(days=fecha.weekday())
    return lunes, lunes + timedelta(days=6)


class GastoViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Costos y gastos del negocio. NO afectan la caja.

    - POST: cajero y administrador.
    - GET: cajero ve los propios; administrador ve todos.
      Filtros: ?desde=YYYY-MM-DD&hasta=YYYY-MM-DD
    - PATCH {"estado": "anulado"}: solo administrador. No se borran.
    - GET resumen/?desde=&hasta=: solo administrador (día, semana, mes o rango).
    - GET resumen-semanal/?fecha=YYYY-MM-DD: atajo de la semana (lunes a domingo).
    - Filtros de listado: ?tipo=&categoria=&medio_pago=&estado=
    """

    serializer_class = GastoSerializer
    permission_classes = [PermisoGastos]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    queryset = Gasto.objects.select_related("usuario")

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not getattr(user, "es_administrador", False):
            qs = qs.filter(usuario=user)
        if self.action == "list":
            from datetime import date

            params = self.request.query_params
            for param, lookup in (("desde", "fecha__gte"), ("hasta", "fecha__lte")):
                valor = params.get(param)
                if not valor:
                    continue
                try:
                    qs = qs.filter(**{lookup: date.fromisoformat(valor)})
                except ValueError as exc:
                    raise serializers.ValidationError(
                        {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."}
                    ) from exc
            for campo in ("tipo", "categoria", "medio_pago", "estado"):
                valor = params.get(campo)
                if valor:
                    qs = qs.filter(**{campo: valor})
        return qs

    def perform_create(self, serializer):
        serializer.save(usuario=self.request.user)

    def partial_update(self, request, *args, **kwargs):
        """Anulación (solo Administrador). Body: {"estado": "anulado"}."""
        gasto = self.get_object()
        if request.data.get("estado") != Gasto.Estado.ANULADO:
            return Response(
                {"detail": "Solo se permite cambiar el estado a 'anulado'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if gasto.estado == Gasto.Estado.ANULADO:
            return Response(
                {"detail": "El registro ya está anulado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        gasto.estado = Gasto.Estado.ANULADO
        gasto.save(update_fields=["estado"])
        return Response(self.get_serializer(gasto).data)

    def update(self, request, *args, **kwargs):
        if kwargs.get("partial"):
            return self.partial_update(request, *args, **kwargs)
        return Response(
            {"detail": "Use PATCH con {\"estado\": \"anulado\"} para anular."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    @action(detail=False, methods=["get"], url_path="resumen")
    def resumen(self, request):
        """
        Resumen de un período cualquiera (solo Administrador).
        ?desde=YYYY-MM-DD&hasta=YYYY-MM-DD (por defecto, hoy).
        """
        from datetime import date

        hoy = timezone.localdate()
        try:
            desde = date.fromisoformat(request.query_params.get("desde") or str(hoy))
            hasta = date.fromisoformat(request.query_params.get("hasta") or str(desde))
        except ValueError:
            return Response(
                {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if desde > hasta:
            return Response(
                {"detail": "La fecha 'desde' no puede ser posterior a 'hasta'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(_resumen_gastos(desde, hasta))

    @action(detail=False, methods=["get"], url_path="resumen-semanal")
    def resumen_semanal(self, request):
        """Atajo: semana de lunes a domingo que contiene ?fecha=."""
        try:
            fecha = _parse_fecha_query(request)
        except serializers.ValidationError as exc:
            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)
        desde, hasta = _semana_de(fecha)
        return Response(_resumen_gastos(desde, hasta))


def _resumen_gastos(desde, hasta):
    """Ventas, costos, gastos y resultado entre dos fechas (inclusive)."""
    gastos = Gasto.objects.filter(
        fecha__gte=desde,
        fecha__lte=hasta,
        estado=Gasto.Estado.ACTIVO,
    )
    total_costos = (
        gastos.filter(tipo=Gasto.Tipo.COSTO).aggregate(t=Sum("monto"))["t"]
        or Decimal("0.00")
    )
    total_gastos = (
        gastos.filter(tipo=Gasto.Tipo.GASTO).aggregate(t=Sum("monto"))["t"]
        or Decimal("0.00")
    )
    total_ventas = (
        Venta.objects.filter(
            fecha_hora__date__gte=desde,
            fecha_hora__date__lte=hasta,
            estado=Venta.Estado.COMPLETADA,
        ).aggregate(t=Sum("total"))["t"]
        or Decimal("0.00")
    )

    nombres_categoria = dict(Gasto.Categoria.choices)
    por_categoria = [
        {
            "categoria": row["categoria"],
            "nombre": nombres_categoria.get(row["categoria"], row["categoria"]),
            "tipo": row["tipo"],
            "monto": row["monto"],
            "cantidad": row["cantidad"],
        }
        for row in gastos.values("categoria", "tipo")
        .annotate(monto=Sum("monto"), cantidad=Count("id"))
        .order_by("-monto")
    ]

    return {
        "desde": desde,
        "hasta": hasta,
        "total_ventas": total_ventas,
        "total_costos": total_costos,
        "total_gastos": total_gastos,
        "resultado": total_ventas - total_costos - total_gastos,
        "por_categoria": por_categoria,
    }


def _parse_fecha_query(request):

    fecha_str = request.query_params.get("fecha")

    if not fecha_str:

        return timezone.localdate()

    from datetime import date

    try:

        return date.fromisoformat(fecha_str)

    except ValueError as exc:

        raise serializers.ValidationError(

            {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."}

        ) from exc

class ReporteDiarioView(APIView):

    """

    Reporte operativo del día — solo Administrador.

    GET /api/reportes/diario/?fecha=YYYY-MM-DD

    """

    permission_classes = [EsAdministrador]

    def get(self, request, *args, **kwargs):

        try:

            fecha = _parse_fecha_query(request)

        except serializers.ValidationError as exc:

            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)

        ventas_dia = Venta.objects.filter(fecha_hora__date=fecha)

        completadas = ventas_dia.filter(estado=Venta.Estado.COMPLETADA)

        anuladas = ventas_dia.filter(estado=Venta.Estado.ANULADA)

        por_producto = list(

            DetalleVenta.objects.filter(venta__in=completadas)

            .values(nombre=F("producto__nombre"))

            .annotate(

                cantidad=Sum("cantidad"),

                monto=Sum("subtotal"),

            )

            .order_by("-cantidad", "nombre")

        )

        for row in por_producto:

            row["monto"] = str(row["monto"] or Decimal("0.00"))

        totales_pago = _totales_caja_para_fecha(fecha)

        total_efectivo = totales_pago["total_efectivo"]

        total_tarjetas = totales_pago["total_tarjetas"]

        total_debito = totales_pago["total_debito"]

        total_credito = totales_pago["total_credito"]

        total_transferencias = totales_pago["total_transferencias"]

        total_webpay = totales_pago["total_webpay"]

        total_general = (

            total_efectivo

            + total_tarjetas

            + total_debito

            + total_credito

            + total_transferencias

            + total_webpay

        )

        por_entrega = {

            "retiro": completadas.filter(

                tipo_entrega=Venta.TipoEntrega.RETIRO

            ).count(),

            "delivery": completadas.filter(

                tipo_entrega=Venta.TipoEntrega.DELIVERY

            ).count(),

        }

        return Response(

            {

                "fecha": fecha,

                "cantidad_ventas": completadas.count(),

                "cantidad_anuladas": anuladas.count(),

                "total_efectivo": str(total_efectivo),

                "total_tarjetas": str(total_tarjetas),

                "total_debito": str(total_debito),

                "total_credito": str(total_credito),

                "total_transferencias": str(total_transferencias),

                "total_webpay": str(total_webpay),

                "total_general": str(total_general),

                "total_egresos": str(totales_pago["total_egresos"]),

                "efectivo_en_caja": str(totales_pago["efectivo_en_caja"]),

                "por_entrega": por_entrega,

                "por_producto": por_producto,

            }

        )

class CartaView(APIView):

    """Carta pública de productos activos para pedidos web."""

    permission_classes = [AllowAny]

    authentication_classes = []
    throttle_classes = []  # lectura pública; el cupo estricto es al crear pedidos

    def get(self, request):

        qs = Producto.objects.filter(estado=Producto.Estado.ACTIVO).order_by(

            "categoria", "nombre"

        )

        if request.query_params.get("promociones") == "1":
            qs = qs.filter(categoria=Producto.Categoria.PROMOCIONES)
        momento = timezone.now()
        vigentes = [producto for producto in qs if producto.promocion_vigente(momento)]
        return Response(CartaProductoSerializer(vigentes, many=True).data)


class HorarioPedidosView(APIView):
    """Indica si la carta pública acepta pedidos ahora."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []  # lectura pública; el cupo estricto es al crear pedidos

    def get(self, request):
        return Response(estado_pedidos_web())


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
        serializer = HorarioPedidosWebSerializer(
            obj, data=request.data, partial=partial
        )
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

                _frontend_pedir_redirect(

                    {

                        "pago": "anulado",

                        "pedido": pedido.pk if pedido else "",

                    }

                )

            )

        if not token_ws:

            return redirect(_frontend_pedir_redirect({"pago": "error"}))

        pedido = Pedido.objects.filter(webpay_token=token_ws).first()

        if pedido is None:

            return redirect(_frontend_pedir_redirect({"pago": "error"}))

        # Idempotencia: ya confirmado

        if pedido.estado == Pedido.Estado.PAGADO and pedido.venta_id:

            return redirect(

                _frontend_pedir_redirect(

                    {"pago": "ok", "pedido": pedido.pk, "venta": pedido.venta_id}

                )

            )

        try:

            commit = webpay.commit_transaction(token_ws)

        except Exception:  # noqa: BLE001

            marcar_pedido_rechazado(pedido)

            return redirect(

                _frontend_pedir_redirect({"pago": "rechazado", "pedido": pedido.pk})

            )

        if (commit.status or "").upper() == "AUTHORIZED":

            try:

                confirmar_pago_autorizado(pedido, commit)

            except serializers.ValidationError:

                marcar_pedido_rechazado(pedido)

                return redirect(

                    _frontend_pedir_redirect(

                        {"pago": "error", "pedido": pedido.pk}

                    )

                )

            pedido.refresh_from_db()

            return redirect(

                _frontend_pedir_redirect(

                    {

                        "pago": "ok",

                        "pedido": pedido.pk,

                        "venta": pedido.venta_id or "",

                    }

                )

            )

        marcar_pedido_rechazado(pedido)

        return redirect(

            _frontend_pedir_redirect({"pago": "rechazado", "pedido": pedido.pk})

        )

class PedidoViewSet(

    mixins.CreateModelMixin,

    mixins.RetrieveModelMixin,

    mixins.ListModelMixin,

    viewsets.GenericViewSet,

):

    """

    Pedidos web.

    - POST (público): crea pedido e inicia Webpay.

    - GET list (auth): solo pagados pendientes de recepción.

    - POST {id}/recibir/ (auth): marca recibido en cocina.

    """

    serializer_class = PedidoSerializer

    http_method_names = ["get", "post", "head", "options"]

    queryset = Pedido.objects.prefetch_related("detalles__producto").select_related(
        "venta", "zona_delivery"
    )

    def get_permissions(self):

        if self.action == "create":

            return [AllowAny()]

        return [EsCajeroOAdministrador()]

    def get_throttles(self):

        if self.action == "create":

            return [PedidosAnonThrottle()]

        return super().get_throttles()

    def get_queryset(self):

        qs = super().get_queryset()

        if self.action == "list":

            return qs.filter(
                estado__in=(Pedido.Estado.PAGADO, Pedido.Estado.EN_TIENDA)
            )

        return qs

    def create(self, request, *args, **kwargs):
        if not pedidos_web_abiertos():
            estado = estado_pedidos_web()
            return Response(
                {"detail": estado["mensaje"]},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = PedidoCreateSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        pedido = crear_pedido_desde_payload(serializer.validated_data)

        if pedido.metodo_pago == Pedido.MetodoPago.TIENDA:
            return Response(
                {
                    "pedido_id": pedido.pk,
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

    @action(detail=True, methods=["post"], url_path="recibir")

    def recibir(self, request, pk=None):

        pedido = self.get_object()

        if pedido.estado not in (Pedido.Estado.PAGADO, Pedido.Estado.EN_TIENDA):

            return Response(

                {"detail": "Solo se pueden recibir pedidos pagados o por cobrar en tienda."},

                status=status.HTTP_400_BAD_REQUEST,

            )

        if pedido.venta_id is None:
            metodo_req = (request.data.get("metodo_pago") or "").strip().lower()
            metodos_validos = {
                Venta.MetodoPago.EFECTIVO,
                Venta.MetodoPago.TARJETA,
                Venta.MetodoPago.TRANSFERENCIA,
            }
            metodo = (
                metodo_req
                if metodo_req in metodos_validos
                else Venta.MetodoPago.EFECTIVO
            )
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


def _direccion_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or "127.0.0.1"


class ComandaCreateView(APIView):
    """Registra el pedido de atención. La comanda es la lectura de esa misma venta."""

    permission_classes = [PuedeRegistrarComanda]

    def post(self, request):
        modalidad = request.data.get("modalidad")
        lineas = request.data.get("lineas")
        if modalidad not in (Venta.TipoEntrega.RETIRO, Venta.TipoEntrega.DELIVERY):
            return Response(
                {"modalidad": "La modalidad debe ser retiro o delivery."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not isinstance(lineas, list) or not lineas:
            return Response(
                {"lineas": "El pedido debe incluir al menos una línea."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        payload = {
            "metodo_pago": Venta.MetodoPago.EFECTIVO,
            "tipo_entrega": modalidad,
            "cobro_delivery": "0",
            "detalles": [
                {
                    "producto": linea.get("producto"),
                    "cantidad": linea.get("cantidad"),
                    "notas": linea.get("observacion") or "",
                }
                for linea in lineas
            ],
        }
        serializer = VentaSerializer(data=payload, context={"request": request})
        serializer.is_valid(raise_exception=True)
        venta = serializer.save()
        return Response({"id": venta.id}, status=status.HTTP_201_CREATED)


class ComandaDetailView(APIView):
    """Consulta de cocina. No incluye teléfono ni dirección."""

    permission_classes = [PuedeLeerComanda]

    def get(self, request, pk):
        venta = (
            Venta.objects.prefetch_related("detalles__producto").filter(pk=pk).first()
        )
        if venta is None:
            return Response(
                {"detail": "No existe esa comanda."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {
                "id": venta.id,
                "modalidad": venta.tipo_entrega,
                "lineas": [
                    {
                        "producto": detalle.producto.nombre,
                        "cantidad": detalle.cantidad,
                        "observacion": detalle.notas,
                    }
                    for detalle in venta.detalles.all()
                ],
            }
        )


class BitacoraListView(APIView):
    """Listado de la traza. Solo administración."""

    permission_classes = [EsAdministrador]
    pagination_class = None

    def permission_denied(self, request, message=None, code=None):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            Bitacora.objects.create(
                usuario=user,
                direccion_ip=_direccion_ip(request),
                accion="acceso_denegado",
                detalle="consulta de bitácora",
            )
        super().permission_denied(request, message, code)

    def get(self, request):
        filas = Bitacora.objects.select_related("usuario").order_by("id")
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
