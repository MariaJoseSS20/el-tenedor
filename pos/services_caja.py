"""
Servicios de caja diaria y gastos — El Tenedor.

Centraliza los cálculos de flujo de caja diario, recálculo de cierres existentes
y resúmenes de costos/gastos por período.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from .models import CajaDiaria, Egreso, Gasto, Venta
from .turnos import recalcular_turnos_en, resumen_gastos_dia


def rango_dia_local(fecha):
    """Devuelve [inicio, fin) aware para una fecha local (aprovecha índices B-tree)."""
    tz = timezone.get_current_timezone()
    inicio = timezone.make_aware(datetime.combine(fecha, time.min), tz)
    fin = inicio + timedelta(days=1)
    return inicio, fin


def semana_de(fecha):
    """Lunes y domingo de la semana que contiene `fecha`."""
    lunes = fecha - timedelta(days=fecha.weekday())
    return lunes, lunes + timedelta(days=6)


def totales_caja_para_fecha(fecha):
    """
    Calcula el flujo de caja de ventas completadas.
    PagoVenta es la fuente de verdad; las ventas antiguas sin pagos usan
    Venta.metodo_pago como compatibilidad.
    """
    inicio_dia, fin_dia = rango_dia_local(fecha)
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
            pagos_detalle.append({"metodo": venta.metodo_pago, "monto": venta.total})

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

    totales = totales_caja_para_fecha(fecha)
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


def resumen_gastos(desde, hasta):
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
    inicio_rango, _ = rango_dia_local(desde)
    _, fin_rango = rango_dia_local(hasta)
    total_ventas = (
        Venta.objects.filter(
            fecha_hora__gte=inicio_rango,
            fecha_hora__lt=fin_rango,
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
