"""Serializers de caja diaria, egresos y gastos."""

from django.utils import timezone
from rest_framework import serializers

from ..models import CajaDiaria, Egreso, Gasto
from .comun import CustomUserSerializer


class CajaDiariaSerializer(serializers.ModelSerializer):
    usuario_cierre = CustomUserSerializer(read_only=True)
    efectivo_en_caja = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )
    total_general = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = CajaDiaria
        fields = (
            "id",
            "fecha",
            "total_efectivo",
            "total_tarjetas",
            "total_debito",
            "total_credito",
            "total_transferencias",
            "total_webpay",
            "total_egresos",
            "total_gastos",
            "efectivo_en_caja",
            "total_general",
            "usuario_cierre",
            "cerrado_en",
        )
        read_only_fields = (
            "total_egresos",
            "total_gastos",
            "efectivo_en_caja",
            "total_efectivo",
            "total_tarjetas",
            "total_debito",
            "total_credito",
            "total_transferencias",
            "total_webpay",
            "total_general",
            "usuario_cierre",
            "cerrado_en",
        )


class EgresoSerializer(serializers.ModelSerializer):
    """Salida de efectivo. El usuario y la fecha los pone el servidor."""

    usuario = serializers.CharField(source="usuario.username", read_only=True)

    class Meta:
        model = Egreso
        fields = (
            "id",
            "fecha_hora",
            "monto",
            "descripcion",
            "usuario",
            "estado",
            "creado_en",
        )
        read_only_fields = ("fecha_hora", "usuario", "estado", "creado_en")

    def validate_monto(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("El monto debe ser mayor a 0.")
        return value

    def validate_descripcion(self, value):
        texto = (value or "").strip()
        if not texto:
            raise serializers.ValidationError("Indica el motivo del egreso.")
        return texto


class GastoSerializer(serializers.ModelSerializer):
    """Costo o gasto del negocio. No afecta la caja."""

    usuario = serializers.CharField(source="usuario.username", read_only=True)
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    categoria_display = serializers.CharField(
        source="get_categoria_display", read_only=True
    )
    medio_pago_display = serializers.CharField(
        source="get_medio_pago_display", read_only=True
    )

    class Meta:
        model = Gasto
        fields = (
            "id",
            "fecha",
            "tipo",
            "tipo_display",
            "categoria",
            "categoria_display",
            "descripcion",
            "monto",
            "medio_pago",
            "medio_pago_display",
            "proveedor",
            "documento",
            "usuario",
            "estado",
            "creado_en",
        )
        read_only_fields = ("usuario", "estado", "creado_en")

    def validate_monto(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("El monto debe ser mayor a 0.")
        return value

    def validate_descripcion(self, value):
        texto = (value or "").strip()
        if not texto:
            raise serializers.ValidationError("Describe el costo o gasto.")
        return texto

    def validate_fecha(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("La fecha no puede ser futura.")
        return value


class CajaDiariaCierreSerializer(serializers.Serializer):
    """Entrada para calcular y persistir el cierre de una fecha."""

    fecha = serializers.DateField(required=True)
