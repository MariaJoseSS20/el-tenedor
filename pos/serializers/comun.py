"""Validadores y serializers compartidos entre dominios del POS."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from ..models import CustomUser, Inventario, Producto, Venta


def validar_entrega_y_cobro(tipo, cobro):
    """Misma regla para venta online y sync offline."""
    if cobro is None:
        cobro = Decimal("0.00")
    if tipo == Venta.TipoEntrega.RETIRO and cobro > 0:
        raise serializers.ValidationError(
            {"cobro_delivery": "Retiro en local no debe incluir cobro de delivery."}
        )
    if tipo == Venta.TipoEntrega.DELIVERY and cobro < 0:
        raise serializers.ValidationError(
            {"cobro_delivery": "Indique un cobro de delivery válido (>= 0)."}
        )
    return cobro


def normalizar_fecha_sync(fecha):
    """
    Acepta la fecha del dispositivo solo si no es futura (margen 2 min)
    y no es anterior al inicio del día local (TIME_ZONE del proyecto).
    Si no viene, usa ahora del servidor.
    """
    ahora = timezone.now()
    if fecha is None:
        return ahora
    if timezone.is_naive(fecha):
        fecha = timezone.make_aware(fecha, timezone.get_current_timezone())
    if fecha > ahora + timedelta(minutes=2):
        raise serializers.ValidationError(
            {"fecha_hora": "La fecha de la venta no puede ser futura."}
        )
    inicio_dia = timezone.localtime(ahora).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    if timezone.localtime(fecha) < inicio_dia:
        raise serializers.ValidationError(
            {
                "fecha_hora": (
                    "La venta offline solo se acepta con fecha del día local actual."
                )
            }
        )
    return fecha


def validar_descuento(descuento, total_productos):
    """
    El descuento es un monto exacto en pesos, 0 o mayor, y menor que el
    valor de los productos (el delivery no se descuenta).
    """
    descuento = descuento or Decimal("0.00")
    if descuento < 0:
        raise serializers.ValidationError(
            {"descuento": "El descuento no puede ser negativo."}
        )
    if descuento > 0 and descuento >= total_productos:
        raise serializers.ValidationError(
            {"descuento": "El descuento debe ser menor que el total de los productos."}
        )
    return descuento


class CustomUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomUser
        fields = ("id", "username", "first_name", "last_name", "email", "rol")
        read_only_fields = fields


class SeleccionRecetaBaseSerializer(serializers.Serializer):
    sabor_extra = serializers.ChoiceField(choices=Inventario.SABORES_EXTRA, required=False)
    salsa_incluida = serializers.IntegerField(min_value=1, required=False)

    def validate_salsa_incluida(self, valor):
        if not Producto.objects.filter(
            pk=valor, categoria=Producto.Categoria.SALSA_SHAWARMA,
        ).exists():
            raise serializers.ValidationError("Selecciona una salsa de shawarma válida.")
        return valor

    omitidos = serializers.ListField(
        child=serializers.RegexField(
            r"^(tabla:[0-9]{1,2}:[0-8]|insumo:[1-9][0-9]*|shawarma:ingrediente:.+)$",
            max_length=100,
        ),
        required=False,
        max_length=40,
    )
    elegidos = serializers.ListField(
        child=serializers.CharField(max_length=100),
        required=False,
        max_length=8,
    )


class UnidadPromocionSerializer(SeleccionRecetaBaseSerializer):
    producto = serializers.IntegerField(min_value=1)


class SeleccionRecetaSerializer(SeleccionRecetaBaseSerializer):
    unidades_promo = UnidadPromocionSerializer(many=True, required=False, max_length=40)


class GrupoPromocionSerializer(serializers.Serializer):
    cantidad = serializers.IntegerField(min_value=1, max_value=40)
    productos = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=100,
    )
