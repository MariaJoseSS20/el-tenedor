"""Vistas de reportes operativos."""

from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import DetalleVenta, Venta
from ..permissions import EsAdministrador
from ..services_caja import rango_dia_local, totales_caja_para_fecha
from .comun import parse_fecha_query


class ReporteDiarioView(APIView):
    """
    Reporte operativo del día — solo Administrador.
    GET /api/reportes/diario/?fecha=YYYY-MM-DD
    """

    permission_classes = [EsAdministrador]

    def get(self, request, *args, **kwargs):
        try:
            fecha = parse_fecha_query(request)
        except serializers.ValidationError as exc:
            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)

        inicio_dia, fin_dia = rango_dia_local(fecha)
        ventas_dia = Venta.objects.filter(fecha_hora__gte=inicio_dia, fecha_hora__lt=fin_dia)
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
            .annotate(cantidad=Sum("cantidad"), monto=Sum("subtotal"))
            .order_by("-cantidad", "nombre")
        )
        for row in por_producto:
            row["monto"] = str(row["monto"] or Decimal("0.00"))

        totales_pago = totales_caja_para_fecha(fecha)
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
                "por_entrega": {
                    "retiro": conteos["retiro"],
                    "delivery": conteos["delivery"],
                },
                "por_producto": por_producto,
            }
        )
