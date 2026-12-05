"""
Turnos de caja — El Tenedor.

Cada día tiene hasta dos turnos. El administrador abre el turno con un fondo
inicial (sencillo), la cajera vende, y el administrador cierra el turno
contando el efectivo. Luego abre el segundo turno con su propio fondo.

Una venta o un egreso pertenece al turno por su hora: entre la apertura y el
cierre del turno. Así no hay que tocar el registro de ventas, la sincronización
offline ni los pedidos web.

El cierre del día (CajaDiaria) suma ambos turnos y agrega los costos y gastos
del día, que se informan pero NO afectan el efectivo.

Rutas (prefijo /api/ y /api/v1/):
  GET  turnos/?fecha=YYYY-MM-DD   cajero y admin
  GET  turnos/actual/             cajero y admin: turno abierto con totales en vivo
  POST turnos/abrir/              solo admin: {"fondo_inicial": "20000"}
  POST turnos/{id}/cerrar/        solo admin: {"efectivo_contado": "45000"}
  GET  turnos/{id}/               cajero y admin
"""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import CajaDiaria, Egreso, Gasto, TurnoCaja, Venta
from .permissions import EsAdministrador, EsCajeroOAdministrador

CERO = Decimal("0.00")

CAMPOS_PAGO = (
    "total_efectivo",
    "total_tarjetas",
    "total_debito",
    "total_credito",
    "total_transferencias",
    "total_webpay",
)

# PagoVenta.metodo -> campo de totales
MAPA_PAGO = {
    "efectivo": "total_efectivo",
    "debito": "total_debito",
    "credito": "total_credito",
    "transferencia": "total_transferencias",
    "webpay": "total_webpay",
}

# Ventas antiguas sin PagoVenta: se usa Venta.metodo_pago
MAPA_LEGACY = {
    Venta.MetodoPago.EFECTIVO: "total_efectivo",
    Venta.MetodoPago.TARJETA: "total_tarjetas",
    Venta.MetodoPago.TRANSFERENCIA: "total_transferencias",
    Venta.MetodoPago.WEBPAY: "total_webpay",
}


# ---------------------------------------------------------------------------
# Cálculos
# ---------------------------------------------------------------------------


def calcular_totales(desde, hasta=None):
    """
    Totales de ventas completadas y egresos activos con fecha_hora en
    [desde, hasta). Si hasta es None, hasta el momento actual.
    """
    ventas = Venta.objects.filter(
        fecha_hora__gte=desde, estado=Venta.Estado.COMPLETADA
    )
    egresos = Egreso.objects.filter(
        fecha_hora__gte=desde, estado=Egreso.Estado.ACTIVO
    )
    if hasta is not None:
        ventas = ventas.filter(fecha_hora__lt=hasta)
        egresos = egresos.filter(fecha_hora__lt=hasta)

    totales = {campo: CERO for campo in CAMPOS_PAGO}
    cantidad = 0
    for venta in ventas.prefetch_related("pagos"):
        cantidad += 1
        pagos = list(venta.pagos.all())
        if pagos:
            for pago in pagos:
                campo = MAPA_PAGO.get(pago.metodo)
                if campo:
                    totales[campo] += pago.monto
        else:
            campo = MAPA_LEGACY.get(venta.metodo_pago)
            if campo:
                totales[campo] += venta.total

    totales["total_egresos"] = egresos.aggregate(t=Sum("monto"))["t"] or CERO
    totales["cantidad_ventas"] = cantidad
    totales["total_ventas"] = sum((totales[c] for c in CAMPOS_PAGO), CERO)
    return totales


def resumen_turno(turno):
    """Totales del turno: guardados si está cerrado, en vivo si está abierto."""
    if turno.estado == TurnoCaja.Estado.CERRADO:
        datos = {campo: getattr(turno, campo) for campo in CAMPOS_PAGO}
        datos["total_egresos"] = turno.total_egresos
        datos["cantidad_ventas"] = turno.cantidad_ventas
        datos["total_ventas"] = sum((datos[c] for c in CAMPOS_PAGO), CERO)
    else:
        datos = calcular_totales(turno.abierto_en)

    esperado = turno.fondo_inicial + datos["total_efectivo"] - datos["total_egresos"]
    datos.update(
        {
            "fondo_inicial": turno.fondo_inicial,
            "efectivo_esperado": esperado,
            "efectivo_contado": turno.efectivo_contado,
            "diferencia": (
                turno.efectivo_contado - esperado
                if turno.efectivo_contado is not None
                else None
            ),
        }
    )
    return datos


def _guardar_totales(turno, totales):
    for campo in CAMPOS_PAGO:
        setattr(turno, campo, totales[campo])
    turno.total_egresos = totales["total_egresos"]
    turno.cantidad_ventas = totales["cantidad_ventas"]
    turno.efectivo_esperado = (
        turno.fondo_inicial + totales["total_efectivo"] - totales["total_egresos"]
    )
    if turno.efectivo_contado is not None:
        turno.diferencia = turno.efectivo_contado - turno.efectivo_esperado


def recalcular_turnos_en(fecha_hora):
    """
    Si se anula una venta o un egreso de un turno ya cerrado, actualiza los
    totales guardados de ese turno. El efectivo contado no cambia.
    """
    turnos = TurnoCaja.objects.filter(
        estado=TurnoCaja.Estado.CERRADO,
        abierto_en__lte=fecha_hora,
        cerrado_en__gt=fecha_hora,
    )
    for turno in turnos:
        _guardar_totales(turno, calcular_totales(turno.abierto_en, turno.cerrado_en))
        turno.save()


def resumen_gastos_dia(fecha):
    """Costos y gastos del día. Se informan: NO afectan el efectivo."""
    gastos = Gasto.objects.filter(fecha=fecha, estado=Gasto.Estado.ACTIVO)
    nombres_medio = dict(Gasto.MedioPago.choices)
    por_medio = [
        {
            "medio_pago": fila["medio_pago"],
            "nombre": nombres_medio.get(fila["medio_pago"], fila["medio_pago"]),
            "monto": fila["monto"],
            "cantidad": fila["cantidad"],
        }
        for fila in gastos.values("medio_pago")
        .annotate(monto=Sum("monto"), cantidad=Count("id"))
        .order_by("-monto")
    ]
    total_costos = (
        gastos.filter(tipo=Gasto.Tipo.COSTO).aggregate(t=Sum("monto"))["t"] or CERO
    )
    total_gastos = (
        gastos.filter(tipo=Gasto.Tipo.GASTO).aggregate(t=Sum("monto"))["t"] or CERO
    )
    return {
        "total": total_costos + total_gastos,
        "total_costos": total_costos,
        "total_gastos": total_gastos,
        "cantidad": gastos.count(),
        "por_medio_pago": por_medio,
    }


def resumen_dia(fecha, totales_dia):
    """
    Datos para el cierre del día: detalle de cada turno, suma de ambos,
    ventas fuera de turno, costos y gastos, y resultado del día.
    `totales_dia` es el cálculo diario existente (_totales_caja_para_fecha).
    """
    turnos = list(
        TurnoCaja.objects.filter(fecha=fecha)
        .select_related("usuario_apertura", "usuario_cierre")
        .order_by("numero")
    )
    detalle = []
    suma = {campo: CERO for campo in CAMPOS_PAGO}
    suma.update(
        {
            "total_ventas": CERO,
            "total_egresos": CERO,
            "cantidad_ventas": 0,
            "fondo_inicial": CERO,
            "efectivo_esperado": CERO,
            "efectivo_contado": CERO,
            "diferencia": CERO,
        }
    )
    for turno in turnos:
        datos = resumen_turno(turno)
        detalle.append(
            {
                "id": turno.id,
                "numero": turno.numero,
                "estado": turno.estado,
                "abierto_en": turno.abierto_en,
                "cerrado_en": turno.cerrado_en,
                "usuario_apertura": turno.usuario_apertura.username,
                "usuario_cierre": (
                    turno.usuario_cierre.username if turno.usuario_cierre else None
                ),
                **datos,
            }
        )
        for campo in (*CAMPOS_PAGO, "total_ventas", "total_egresos",
                      "cantidad_ventas", "fondo_inicial", "efectivo_esperado"):
            suma[campo] += datos[campo]
        if datos["efectivo_contado"] is not None:
            suma["efectivo_contado"] += datos["efectivo_contado"]
            suma["diferencia"] += datos["diferencia"]

    total_ventas_dia = sum((totales_dia[c] for c in CAMPOS_PAGO), CERO)
    gastos = resumen_gastos_dia(fecha)
    return {
        "turnos": detalle,
        "suma_turnos": suma,
        "fuera_de_turno": {
            "cantidad_ventas": totales_dia["cantidad_ventas"] - suma["cantidad_ventas"],
            "total_ventas": total_ventas_dia - suma["total_ventas"],
            "total_egresos": totales_dia["total_egresos"] - suma["total_egresos"],
        },
        "gastos_no_efectivo": gastos,
        "turno_abierto": any(t.estado == TurnoCaja.Estado.ABIERTO for t in turnos),
        # Ventas del día − egresos de caja − costos y gastos registrados.
        "resultado_dia": total_ventas_dia - totales_dia["total_egresos"] - gastos["total"],
    }


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------


class TurnoCajaSerializer(serializers.ModelSerializer):
    usuario_apertura = serializers.SerializerMethodField()
    usuario_cierre = serializers.SerializerMethodField()
    resumen = serializers.SerializerMethodField()

    class Meta:
        model = TurnoCaja
        fields = (
            "id",
            "fecha",
            "numero",
            "estado",
            "fondo_inicial",
            "abierto_en",
            "usuario_apertura",
            "cerrado_en",
            "usuario_cierre",
            "observacion",
            "resumen",
        )
        read_only_fields = fields

    def get_usuario_apertura(self, obj):
        return obj.usuario_apertura.username if obj.usuario_apertura_id else None

    def get_usuario_cierre(self, obj):
        return obj.usuario_cierre.username if obj.usuario_cierre_id else None

    def get_resumen(self, obj):
        return resumen_turno(obj)


class AperturaTurnoSerializer(serializers.Serializer):
    fondo_inicial = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0")
    )
    observacion = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=255
    )


class CierreTurnoSerializer(serializers.Serializer):
    efectivo_contado = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0")
    )
    observacion = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=255
    )


# ---------------------------------------------------------------------------
# Vista
# ---------------------------------------------------------------------------


class TurnoCajaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = TurnoCajaSerializer
    queryset = TurnoCaja.objects.select_related("usuario_apertura", "usuario_cierre")

    def get_permissions(self):
        # Abrir y cerrar turnos: solo la administradora.
        # Consultar el turno (para que el POS sepa si puede vender): cajero y admin.
        if self.action in ("abrir", "cerrar"):
            return [EsAdministrador()]
        return [EsCajeroOAdministrador()]

    def get_queryset(self):
        qs = super().get_queryset()
        fecha_str = self.request.query_params.get("fecha")
        if fecha_str and self.action == "list":
            from datetime import date

            try:
                qs = qs.filter(fecha=date.fromisoformat(fecha_str))
            except ValueError as exc:
                raise serializers.ValidationError(
                    {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."}
                ) from exc
        return qs

    @action(detail=False, methods=["get"], url_path="actual")
    def actual(self, request):
        """Turno abierto con totales en vivo, o null si no hay."""
        turno = self.get_queryset().filter(estado=TurnoCaja.Estado.ABIERTO).first()
        if turno is None:
            return Response({"turno": None})
        return Response({"turno": TurnoCajaSerializer(turno).data})

    @action(detail=False, methods=["post"], url_path="abrir")
    def abrir(self, request):
        entrada = AperturaTurnoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        hoy = timezone.localdate()

        if CajaDiaria.objects.filter(fecha=hoy).exists():
            return Response(
                {"detail": "La caja de hoy ya está cerrada. No se pueden abrir turnos."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        abierto = TurnoCaja.objects.filter(estado=TurnoCaja.Estado.ABIERTO).first()
        if abierto is not None:
            return Response(
                {
                    "detail": (
                        f"Ya hay un turno abierto (Turno {abierto.numero} del "
                        f"{abierto.fecha:%d-%m-%Y}). Debe cerrarlo el administrador."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        usados = TurnoCaja.objects.filter(fecha=hoy).count()
        if usados >= 2:
            return Response(
                {"detail": "Ya se usaron los dos turnos de hoy."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                turno = TurnoCaja.objects.create(
                    fecha=hoy,
                    numero=usados + 1,
                    fondo_inicial=entrada.validated_data["fondo_inicial"],
                    observacion=entrada.validated_data["observacion"],
                    usuario_apertura=request.user,
                    abierto_en=timezone.now(),
                )
        except IntegrityError:
            return Response(
                {"detail": "Otro usuario abrió un turno al mismo tiempo. Actualice."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(TurnoCajaSerializer(turno).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="cerrar")
    def cerrar(self, request, pk=None):
        entrada = CierreTurnoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        ahora = timezone.now()
        with transaction.atomic():
            turno = TurnoCaja.objects.select_for_update().get(pk=self.get_object().pk)
            if turno.estado != TurnoCaja.Estado.ABIERTO:
                return Response(
                    {"detail": "El turno ya está cerrado."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            turno.cerrado_en = ahora
            turno.usuario_cierre = request.user
            turno.estado = TurnoCaja.Estado.CERRADO
            turno.efectivo_contado = entrada.validated_data["efectivo_contado"]
            if entrada.validated_data["observacion"]:
                turno.observacion = entrada.validated_data["observacion"]
            _guardar_totales(turno, calcular_totales(turno.abierto_en, ahora))
            turno.save()
        return Response(TurnoCajaSerializer(turno).data)
