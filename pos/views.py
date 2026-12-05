"""

Vistas API — El Tenedor.

Incluye ViewSets REST y el endpoint crítico de sincronización offline

POST /api/sync-ventas/ con transaction.atomic por venta e idempotencia por client_uuid.

Las ventas y los pedidos web aceptados descuentan inventario (services_inventario).

Las ventas no se borran: solo se anulan (auditoría de caja).

"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings

from django.db import IntegrityError, transaction

from django.db.models import Count, F, Q, Sum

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
    MovimientoInventario,
    PagoVenta,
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
    IngredientePreparacionSerializer,
    InventarioSerializer,
    MovimientoInventarioSerializer,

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

    validar_descuento,

    validar_entrega_y_cobro,

)
from .horario_pedidos import estado_pedidos_web, pedidos_web_abiertos
from .armables import TOPPINGS_PORCION, TOPPINGS_SALSA, NOMBRE_FURAY, catalogo_porciones, es_armable
from .models import IngredientePreparacion, IngredienteReceta, PorcionArmable
from .serializers import IngredienteRecetaSerializer, PorcionArmableSerializer, necesita_receta
from .services_inventario import (
    descontar_inventario,
    estado_stock,
    registrar_ajuste,
    registrar_compra,
    registrar_merma_manual,
    resolver_anulacion,
    seleccion_para_venta,
)
from .services_pedidos import (
    aceptar_pedido,
    cancelar_pedido,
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





def _rango_dia_local(fecha):
    """Devuelve [inicio, fin) aware para una fecha local (aprovecha índices B-tree)."""
    tz = timezone.get_current_timezone()
    inicio = timezone.make_aware(datetime.combine(fecha, time.min), tz)
    fin = inicio + timedelta(days=1)
    return inicio, fin


def _totales_caja_para_fecha(fecha):

    """

    Calcula el flujo de caja de ventas completadas.

    PagoVenta es la fuente de verdad; las ventas antiguas sin pagos usan

    Venta.metodo_pago como compatibilidad.

    """

    inicio_dia, fin_dia = _rango_dia_local(fecha)

    ventas = (

        Venta.objects.filter(

            fecha_hora__gte=inicio_dia,

            fecha_hora__lt=fin_dia,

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
        fecha_hora__gte=inicio_dia,
        fecha_hora__lt=fin_dia,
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

        "cantidad_ventas": len(movimientos),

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

    caja.total_gastos = resumen_gastos_dia(fecha)["total"]

    caja.save(

        update_fields=[

            "total_egresos",

            "total_gastos",

            "total_efectivo",

            "total_tarjetas",

            "total_debito",

            "total_credito",

            "total_transferencias",

            "total_webpay",

        ]

    )

    return caja


def recalcular_gastos_caja_si_existe(fecha):
    """Si hay cierre para `fecha`, actualiza su total_gastos."""
    try:
        caja = CajaDiaria.objects.get(fecha=fecha)
    except CajaDiaria.DoesNotExist:
        return None
    caja.total_gastos = resumen_gastos_dia(fecha)["total"]
    caja.save(update_fields=["total_gastos"])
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

    queryset = Producto.objects.filter(eliminado=False).prefetch_related("ingredientes_receta__insumo")

    serializer_class = ProductoSerializer

    permission_classes = [LecturaTodosEscrituraAdmin]

    pagination_class = CartaPagination

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["productos_con_stock"] = set(
            Inventario.objects.filter(producto_stock_id__isnull=False).values_list(
                "producto_stock_id", flat=True
            )
        )
        return ctx

    def get_queryset(self):

        qs = super().get_queryset()

        user = self.request.user

        if not getattr(user, "es_administrador", False):

            qs = qs.filter(estado=Producto.Estado.ACTIVO)

        return qs

    def perform_destroy(self, instance):
        # Conservar los identificadores utilizados en pedidos, ventas e inventario.
        promociones = Producto.objects.filter(categoria="promociones", estado="activo")
        if any(instance.pk in grupo["productos"] for promo in promociones
               for grupo in promo.promo_grupos):
            raise serializers.ValidationError({
                "detail": "Quita el producto de las promociones activas antes de eliminarlo."
            })
        instance.estado = Producto.Estado.INACTIVO
        instance.eliminado = True
        instance.save(update_fields=["estado", "eliminado", "actualizado_en"])

    @action(detail=True, methods=["get", "put"], permission_classes=[PuedeAjustarInventario])
    @transaction.atomic
    def receta(self, request, pk=None):
        producto = self.get_object()
        if producto.promo_grupos or producto.categoria in {Producto.Categoria.BEBESTIBLES, Producto.Categoria.SALSA_SHAWARMA, Producto.Categoria.EXTRA_SHAWARMA} or (
            producto.nombre.strip().casefold() in {"salsa extra", "palta extra"}
        ):
            raise serializers.ValidationError({"detail": "Este producto se controla directamente desde Inventario."})
        nombre = producto.nombre.strip().casefold()
        if es_armable(producto) or nombre in TOPPINGS_PORCION or nombre == NOMBRE_FURAY.casefold():
            raise serializers.ValidationError({
                "detail": "Este producto no lleva receta: se configura en Inventario → Porciones Arma tu Roll / Gohan.",
            })
        if nombre in TOPPINGS_SALSA:
            raise serializers.ValidationError({
                "detail": "Este topping descuenta 1 unidad de su salsa en Inventario.",
            })
        if producto.categoria == Producto.Categoria.PAPAS and nombre == "papas fritas normales":
            raise serializers.ValidationError({
                "detail": "Las papas normales solo descuentan su porción de papas congeladas.",
            })
        if request.method == "GET":
            ingredientes = producto.ingredientes_receta.order_by("id")
            return Response(IngredienteRecetaSerializer(ingredientes, many=True).data)

        Producto.objects.select_for_update().get(pk=producto.pk)
        serializer = IngredienteRecetaSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        asignaciones = [
            (item["insumo"].pk, item.get("componente", ""))
            for item in serializer.validated_data
        ]
        if len(asignaciones) != len(set(asignaciones)):
            raise serializers.ValidationError({"detail": "Agrega cada insumo una sola vez por componente."})
        if not asignaciones and producto.estado == Producto.Estado.ACTIVO and necesita_receta(producto):
            raise serializers.ValidationError({"detail": (
                "Un producto a la venta necesita su receta para descontar el inventario. "
                "Si quieres quitarla, primero desactiva el producto."
            )})
        # Rolls y gohan armables no llegan aquí (usan porciones); un producto nuevo
        # de esas categorías (ej. Sushi Burger) lleva una receta normal.
        prefijo = {"tablas": "tabla:", "shawarmas": "shawarma:"}.get(producto.categoria)
        if any(componente and not (
                   componente == "opcional" and not prefijo
                   or prefijo and componente.startswith(prefijo)
               )
               for _, componente in asignaciones):
            raise serializers.ValidationError({"detail": "El componente no corresponde al producto."})
        if producto.categoria != "shawarmas":
            fijos = {insumo for insumo, componente in asignaciones if not componente}
            por_roll = {insumo for insumo, componente in asignaciones if componente}
            if fijos & por_roll:
                raise serializers.ValidationError({
                    "detail": "Para un mismo insumo, usa el total fijo o el desglose."
                })
        producto.ingredientes_receta.all().delete()
        ingredientes = IngredienteReceta.objects.bulk_create([
            IngredienteReceta(producto=producto, **item)
            for item in serializer.validated_data
        ])
        return Response(IngredienteRecetaSerializer(ingredientes, many=True).data)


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

    queryset = Inventario.objects.filter(
        Q(es_insumo=True) | Q(peso_kg__isnull=False) | Q(categoria__in=["bebestibles", "salsas_liquidas"])
    )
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
    
    def perform_destroy(self, instance):
        from django.db.models.deletion import ProtectedError
        if instance.movimientos.exists():
            raise serializers.ValidationError(
                {"detail": "Este insumo tiene movimientos registrados (ventas o mermas); se conserva para el historial."}
            )
        try:
            instance.delete()
        except ProtectedError as exc:
            raise serializers.ValidationError(
                {"detail": "Quita este insumo de las recetas y extras que lo usan antes de eliminarlo."}
            ) from exc

    @transaction.atomic
    def perform_update(self, serializer):
        antes = Inventario.objects.select_for_update().get(pk=serializer.instance.pk)
        insumo = serializer.save()
        registrar_ajuste(insumo, antes, self.request.user)

    @action(detail=False, methods=["get", "put"], url_path="porciones")
    @transaction.atomic
    def porciones(self, request):
        """
        Porciones del Arma tu Roll / Gohan y toppings (sin receta por producto).
        GET: grupos de opciones con sus ingredientes.
        PUT: {"componente": "roll:relleno:Salmón", "ingredientes": [{"insumo": id, "peso_kg": "0.060"}]}
        """
        if request.method == "PUT":
            datos = PorcionArmableSerializer(data=request.data)
            datos.is_valid(raise_exception=True)
            componente = datos.validated_data["componente"]
            PorcionArmable.objects.select_for_update().filter(componente=componente).delete()
            PorcionArmable.objects.bulk_create([
                PorcionArmable(componente=componente, **item)
                for item in datos.validated_data["ingredientes"]
            ])
        actuales = {}
        for porcion in PorcionArmable.objects.select_related("insumo").order_by("id"):
            actuales.setdefault(porcion.componente, []).append({
                "insumo": porcion.insumo_id,
                "insumo_nombre": porcion.insumo.nombre,
                "peso_kg": str(porcion.peso_kg),
            })
        return Response([
            {
                "titulo": grupo["titulo"],
                "componentes": [
                    {"componente": clave, "nombre": nombre, "ingredientes": actuales.get(clave, [])}
                    for clave, nombre in grupo["componentes"]
                ],
            }
            for grupo in catalogo_porciones()
        ])

    @action(detail=True, methods=["get", "put"], url_path="preparacion")
    @transaction.atomic
    def preparacion(self, request, pk=None):
        """
        Receta de una preparación propia (ej. Apanado Furay), por cada 1 kg preparado.
        PUT: [{"insumo": id, "peso_kg": "0.300"}, ...]
        """
        preparacion = self.get_object()
        if not preparacion.es_preparacion:
            raise serializers.ValidationError({"detail": "Este insumo no es una preparación propia."})
        if request.method == "GET":
            componentes = preparacion.componentes_preparacion.select_related("insumo").order_by("id")
            return Response(IngredientePreparacionSerializer(componentes, many=True).data)
        Inventario.objects.select_for_update().get(pk=preparacion.pk)
        serializer = IngredientePreparacionSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        insumos = [item["insumo"] for item in serializer.validated_data]
        if len({insumo.pk for insumo in insumos}) != len(insumos):
            raise serializers.ValidationError({"detail": "Agrega cada insumo una sola vez."})
        if any(_contiene_preparacion(insumo, preparacion.pk) for insumo in insumos):
            raise serializers.ValidationError(
                {"detail": "Una preparación no puede incluirse a sí misma en su receta."}
            )
        preparacion.componentes_preparacion.all().delete()
        componentes = IngredientePreparacion.objects.bulk_create([
            IngredientePreparacion(preparacion=preparacion, **item)
            for item in serializer.validated_data
        ])
        return Response(IngredientePreparacionSerializer(componentes, many=True).data)

    @action(detail=True, methods=["post"], url_path="compra")
    @transaction.atomic
    def compra(self, request, pk=None):
        """Registrar compra: suma lo que llegó. Body: {"peso_kg": "2.500"} o {"cantidad": 24}."""
        insumo = Inventario.objects.select_for_update().get(pk=self.get_object().pk)
        datos = MovimientoManualSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        registrar_compra(
            insumo, request.user,
            peso_kg=datos.validated_data.get("peso_kg"),
            cantidad=datos.validated_data.get("cantidad"),
            nota=datos.validated_data.get("nota", ""),
        )
        insumo.refresh_from_db()
        return Response(InventarioSerializer(insumo).data)

    @action(detail=True, methods=["post"], url_path="merma")
    @transaction.atomic
    def merma(self, request, pk=None):
        """Registrar merma: resta lo que se perdió. Body: {"peso_kg"|"cantidad", "motivo": "vencido"|"otro", "nota"}."""
        insumo = Inventario.objects.select_for_update().get(pk=self.get_object().pk)
        datos = MovimientoManualSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        registrar_merma_manual(
            insumo, request.user,
            motivo=datos.validated_data.get("motivo", ""),
            peso_kg=datos.validated_data.get("peso_kg"),
            cantidad=datos.validated_data.get("cantidad"),
            nota=datos.validated_data.get("nota", ""),
        )
        insumo.refresh_from_db()
        return Response(InventarioSerializer(insumo).data)

    @action(detail=False, methods=["get"], url_path="alertas")
    def alertas(self, request):
        """Insumos agotados o en su mínimo (o por debajo), para avisar en la caja."""
        resultado = []
        for insumo in self.get_queryset().filter(es_preparacion=False):
            estado = estado_stock(insumo)
            if estado not in ("bajo", "agotado"):
                continue
            por_unidad = insumo.categoria in ("bebestibles", "salsas_liquidas")
            resultado.append({
                "id": insumo.pk,
                "nombre": insumo.nombre,
                "estado": estado,
                "unidad": "u" if por_unidad else "kg",
                "existencia": str(insumo.cantidad if por_unidad else insumo.peso_kg),
                "minimo": None if (insumo.minimo_cantidad if por_unidad else insumo.minimo_kg) is None
                else str(insumo.minimo_cantidad if por_unidad else insumo.minimo_kg),
            })
        resultado.sort(key=lambda item: (item["estado"] != "agotado", item["nombre"].casefold()))
        return Response(resultado)

    @action(detail=False, methods=["get"], url_path="mermas")
    def mermas(self, request):
        """Historial de mermas. Filtros opcionales: ?desde=AAAA-MM-DD&hasta=AAAA-MM-DD"""
        from datetime import date

        qs = MovimientoInventario.objects.filter(
            tipo=MovimientoInventario.Tipo.MERMA,
        ).select_related("insumo", "usuario")
        try:
            desde = request.query_params.get("desde")
            hasta = request.query_params.get("hasta")
            if desde:
                inicio_desde, _ = _rango_dia_local(date.fromisoformat(desde))
                qs = qs.filter(creado_en__gte=inicio_desde)
            if hasta:
                _, fin_hasta = _rango_dia_local(date.fromisoformat(hasta))
                qs = qs.filter(creado_en__lt=fin_hasta)
        except ValueError as exc:
            raise serializers.ValidationError({"detail": "Usa fechas con formato AAAA-MM-DD."}) from exc
        return Response(MovimientoInventarioSerializer(qs[:500], many=True).data)


class MovimientoManualSerializer(serializers.Serializer):
    """Cantidad de una compra o merma: kilos o unidades, según el insumo."""
    peso_kg = serializers.DecimalField(
        max_digits=10, decimal_places=3, min_value=Decimal("0.001"), required=False, allow_null=True,
    )
    cantidad = serializers.IntegerField(min_value=1, max_value=100000, required=False, allow_null=True)
    motivo = serializers.ChoiceField(choices=MovimientoInventario.MotivoMerma.choices, required=False)
    nota = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


def _contiene_preparacion(insumo, preparacion_id, profundidad=0):
    """True si `insumo` es la preparación o la incluye en su receta (evita ciclos)."""
    if insumo.pk == preparacion_id or profundidad > 5:
        return True
    if not insumo.es_preparacion:
        return False
    return any(
        _contiene_preparacion(item.insumo, preparacion_id, profundidad + 1)
        for item in insumo.componentes_preparacion.select_related("insumo")
    )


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

        "detalles__producto", "pagos"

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

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        """
        Anulación de venta (solo Administrador).
        Body esperado: {"estado": "anulada", "destino": "merma" | "devolucion"}
        - merma: se preparó; lo descontado queda registrado como pérdida.
        - devolucion: no se preparó; se devuelve exactamente lo descontado.
        Si el día ya tenía cierre, se recalculan los totales de esa caja.
        """
        venta = self.get_object()
        venta = Venta.objects.select_for_update().get(pk=venta.pk)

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

        destino = request.data.get("destino") or ""
        if destino and destino not in Venta.DestinoAnulacion.values:
            return Response({"destino": "Opción no válida."}, status=status.HTTP_400_BAD_REQUEST)
        consumos = venta.movimientos_inventario.filter(
            tipo=MovimientoInventario.Tipo.CONSUMO, resuelto=False,
        )
        if consumos.exists() and not destino:
            return Response(
                {"destino": "Indica si se preparó (merma) o si se devuelve al inventario."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        resolver_anulacion(
            venta.movimientos_inventario.all(), destino, request.user,
            nota=f"Venta #{venta.pk} anulada",
        )
        venta.estado = Venta.Estado.ANULADA
        venta.anulacion_inventario = destino
        venta.save(update_fields=["estado", "anulacion_inventario"])
        pedido = getattr(venta, "pedido_web", None)
        if pedido is not None and pedido.estado != Pedido.Estado.CANCELADO:
            pedido.estado = Pedido.Estado.CANCELADO
            pedido.motivo_cancelacion = Pedido.MotivoCancelacion.OTRO
            pedido.cancelado_por = request.user
            pedido.cancelado_en = timezone.now()
            pedido.save(update_fields=[
                "estado", "motivo_cancelacion", "cancelado_por", "cancelado_en", "actualizado_en",
            ])
        if venta.metodo_pago == Venta.MetodoPago.WEBPAY:
            # Al final: si Transbank rechaza la devolución, se revierte la anulación completa.
            reembolsar_venta_webpay(venta)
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

                    zona = item.get("zona_delivery")
                    if item["tipo_entrega"] == Venta.TipoEntrega.DELIVERY and zona is not None:
                        cobro = zona.precio
                    else:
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

                    pagos_data = item.get("pagos")
                    metodo_pago_legacy = item.get("metodo_pago")
                    metodo_venta = (
                        VentaSerializer._metodo_legacy_desde_pagos(pagos_data)
                        if pagos_data
                        else metodo_pago_legacy
                    )

                    venta = Venta.objects.create(

                        client_uuid=item["client_uuid"],

                        cajero=usuario,

                        fecha_hora=fecha,

                        metodo_pago=metodo_venta,

                        tipo_entrega=item["tipo_entrega"],

                        cobro_delivery=cobro,

                        descuento=item.get("descuento") or Decimal("0.00"),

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
                            seleccion_receta=seleccion_para_venta(producto, det.get("seleccion_receta", {})),

                        )

                        total_detalles += subtotal

                    descuento = validar_descuento(item.get("descuento"), total_detalles)

                    venta.total = (total_detalles + cobro - descuento).quantize(Decimal("0.01"))

                    venta.save(update_fields=["total"])

                    if pagos_data:
                        total_pagos = sum(
                            (pago["monto"] for pago in pagos_data),
                            Decimal("0.00"),
                        ).quantize(Decimal("0.01"))
                        if total_pagos != venta.total:
                            raise serializers.ValidationError(
                                {
                                    "pagos": (
                                        f"La suma de los pagos ({total_pagos}) debe coincidir "
                                        f"con el total de la venta ({venta.total})."
                                    )
                                }
                            )
                        for pago in pagos_data:
                            PagoVenta.objects.create(venta=venta, **pago)
                    elif metodo_pago_legacy in (
                        Venta.MetodoPago.EFECTIVO,
                        Venta.MetodoPago.TRANSFERENCIA,
                        Venta.MetodoPago.WEBPAY,
                    ):
                        PagoVenta.objects.create(
                            venta=venta,
                            metodo=metodo_pago_legacy,
                            monto=venta.total,
                        )

                    descontar_inventario(venta)
                    recalcular_turnos_en(fecha)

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
                inicio_f, fin_f = _rango_dia_local(date.fromisoformat(fecha_str))
                qs = qs.filter(fecha_hora__gte=inicio_f, fecha_hora__lt=fin_f)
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
        hoy = timezone.localtime(ahora).date()
        with transaction.atomic():
            # Bloquea el turno abierto del día (si existe) para serializar egresos concurrentes
            # y sumar su fondo inicial al efectivo físicamente disponible en caja.
            turno_abierto = (
                TurnoCaja.objects.select_for_update()
                .filter(fecha=hoy, estado=TurnoCaja.Estado.ABIERTO)
                .first()
            )
            fondo_inicial = turno_abierto.fondo_inicial if turno_abierto else Decimal("0.00")
            disponible = _totales_caja_para_fecha(hoy)["efectivo_en_caja"] + fondo_inicial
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
        gasto = serializer.save(usuario=self.request.user)
        recalcular_gastos_caja_si_existe(gasto.fecha)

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
        recalcular_gastos_caja_si_existe(gasto.fecha)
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

        inicio_dia, fin_dia = _rango_dia_local(fecha)

        ventas_dia = Venta.objects.filter(
            fecha_hora__gte=inicio_dia, fecha_hora__lt=fin_dia
        )

        completadas = ventas_dia.filter(estado=Venta.Estado.COMPLETADA)

        conteos = ventas_dia.aggregate(
            completadas=Count("id", filter=Q(estado=Venta.Estado.COMPLETADA)),
            anuladas=Count("id", filter=Q(estado=Venta.Estado.ANULADA)),
            retiro=Count(
                "id",
                filter=Q(
                    estado=Venta.Estado.COMPLETADA,
                    tipo_entrega=Venta.TipoEntrega.RETIRO,
                ),
            ),
            delivery=Count(
                "id",
                filter=Q(
                    estado=Venta.Estado.COMPLETADA,
                    tipo_entrega=Venta.TipoEntrega.DELIVERY,
                ),
            ),
        )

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

            "retiro": conteos["retiro"],

            "delivery": conteos["delivery"],

        }

        return Response(

            {

                "fecha": fecha,

                "cantidad_ventas": conteos["completadas"],

                "cantidad_anuladas": conteos["anuladas"],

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

        qs = Producto.objects.filter(estado=Producto.Estado.ACTIVO).prefetch_related("ingredientes_receta__insumo").order_by(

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
                        "codigo": pedido.codigo_seguimiento,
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
            return qs.filter(
                estado__in=(*Pedido.POR_ACEPTAR, Pedido.Estado.ACEPTADO)
            ).select_related("aceptado_por").order_by("creado_en")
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
        import secrets as _secrets

        pedido = Pedido.objects.filter(pk=pk).first()
        codigo = request.query_params.get("codigo") or ""
        if pedido is None or not codigo or not _secrets.compare_digest(
            codigo, pedido.codigo_seguimiento
        ):
            return Response({"detail": "Pedido no encontrado."}, status=status.HTTP_404_NOT_FOUND)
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
        return Response({
            "pedido": pedido.pk,
            "estado": situacion,
            "titulo": titulo,
            "mensaje": mensaje,
            "motivo": pedido.motivo_cancelacion,
        })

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
