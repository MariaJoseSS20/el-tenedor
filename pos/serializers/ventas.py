"""Serializers de ventas online y sincronización offline."""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from ..domain import dia_ya_cerrado
from ..models import DetalleVenta, PagoVenta, Producto, Venta, ZonaDelivery
from ..services_inventario import descontar_inventario, seleccion_para_venta
from .comun import (
    CustomUserSerializer,
    SeleccionRecetaSerializer,
    validar_descuento,
    validar_entrega_y_cobro,
)


class DetalleVentaSerializer(serializers.ModelSerializer):
    seleccion_receta = SeleccionRecetaSerializer(required=False)
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)

    class Meta:
        model = DetalleVenta
        fields = ("id", "producto", "producto_nombre", "cantidad", "subtotal", "notas", "seleccion_receta")
        read_only_fields = ("id", "subtotal")

    def validate_cantidad(self, value):
        if value is None or value < 1:
            raise serializers.ValidationError("La cantidad debe ser al menos 1.")
        return value


class PagoVentaSerializer(serializers.ModelSerializer):
    """Pago individual asociado a una venta."""

    class Meta:
        model = PagoVenta
        fields = ("id", "metodo", "monto")
        read_only_fields = ("id",)

    def validate_monto(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("El monto del pago debe ser mayor que 0.")
        return value


class VentaSerializer(serializers.ModelSerializer):
    """
    Serializer anidado: crea Venta + DetalleVenta + PagoVenta.
    El cajero se toma del usuario autenticado (trazabilidad).
    fecha_hora es solo lectura: la fija el servidor.
    `pagos` permite registrar uno o varios medios de pago.
    `metodo_pago` se conserva temporalmente por compatibilidad con el sistema anterior.
    """

    detalles = DetalleVentaSerializer(many=True)
    pagos = PagoVentaSerializer(many=True, required=False)
    neto = serializers.SerializerMethodField()
    iva = serializers.SerializerMethodField()
    metodo_pago = serializers.ChoiceField(
        choices=Venta.MetodoPago.choices,
        required=False,
    )
    descuento = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        default=Decimal("0.00"),
        min_value=Decimal("0"),
    )
    cajero = CustomUserSerializer(read_only=True)
    cajero_id = serializers.PrimaryKeyRelatedField(source="cajero", read_only=True)
    zona_delivery = serializers.PrimaryKeyRelatedField(
        queryset=ZonaDelivery.objects.all(),
        required=False,
        allow_null=True,
        write_only=True,
    )

    class Meta:
        model = Venta
        fields = (
            "id",
            "client_uuid",
            "cajero",
            "cajero_id",
            "fecha_hora",
            "neto",
            "iva",
            "total",
            "metodo_pago",
            "tipo_entrega",
            "cobro_delivery",
            "descuento",
            "zona_delivery",
            "estado",
            "anulacion_inventario",
            "avisos_inventario",
            "notas",
            "detalles",
            "pagos",
            "creado_en",
        )
        read_only_fields = (
            "id",
            "total",
            "estado",
            "anulacion_inventario",
            "avisos_inventario",
            "creado_en",
            "cajero",
            "cajero_id",
            "fecha_hora",
        )

    def get_neto(self, obj):
        total = Decimal(obj.total or 0)
        return (total / Decimal("1.19")).quantize(Decimal("0.01"))

    def get_iva(self, obj):
        total = Decimal(obj.total or 0)
        neto = (total / Decimal("1.19")).quantize(Decimal("0.01"))
        return (total - neto).quantize(Decimal("0.01"))

    def validate_detalles(self, value):
        if not value:
            raise serializers.ValidationError("La venta debe incluir al menos un detalle.")
        if len(value) > 50:
            raise serializers.ValidationError("Una venta puede incluir hasta 50 líneas.")
        return value

    def validate_pagos(self, value):
        if not value:
            raise serializers.ValidationError("La lista de pagos no puede estar vacía.")
        return value

    def validate(self, attrs):
        tipo = attrs.get("tipo_entrega")
        zona = attrs.pop("zona_delivery", None)
        if tipo == Venta.TipoEntrega.DELIVERY:
            if zona is None:
                raise serializers.ValidationError(
                    {"zona_delivery": "Elige una zona de delivery."}
                )
            attrs["cobro_delivery"] = zona.precio
        else:
            attrs["cobro_delivery"] = Decimal("0.00")
        validar_entrega_y_cobro(tipo, attrs["cobro_delivery"])
        if not attrs.get("pagos") and not attrs.get("metodo_pago"):
            raise serializers.ValidationError(
                {"pagos": "Indique al menos un pago para la venta."}
            )
        descuento = attrs.get("descuento") or Decimal("0.00")
        request = self.context.get("request")
        if descuento > 0 and (
            request is None or not getattr(request.user, "es_administrador", False)
        ):
            raise PermissionDenied("Solo el Administrador puede aplicar descuentos en ventas.")
        return attrs

    def _validar_y_obtener_productos(self, detalles_data):
        """Valida que los productos existan y estén activos."""
        ids = {item["producto"].pk for item in detalles_data}
        productos = {
            p.pk: p
            for p in Producto.objects.filter(pk__in=ids)
        }
        momento = timezone.now()
        for producto_id in ids:
            producto = productos.get(producto_id)
            if producto is None:
                raise serializers.ValidationError(
                    {"detalles": f"Producto id={producto_id} no existe."}
                )
            if producto.estado != Producto.Estado.ACTIVO:
                raise serializers.ValidationError(
                    {"detalles": f"El producto '{producto.nombre}' está inactivo."}
                )
            if not producto.promocion_vigente(momento):
                raise serializers.ValidationError(
                    {"detalles": f"La promoción «{producto.nombre}» ya no está vigente. Revisa el pedido."}
                )
        return productos

    @staticmethod
    def _metodo_legacy_desde_pagos(pagos_data):
        """
        Mantiene Venta.metodo_pago mientras el resto del proyecto migra a PagoVenta.
        Débito/crédito se representan temporalmente como 'tarjeta' en el campo antiguo.
        """
        metodos = {p["metodo"] for p in pagos_data}
        if PagoVenta.MetodoPago.WEBPAY in metodos:
            return Venta.MetodoPago.WEBPAY
        if (
            PagoVenta.MetodoPago.DEBITO in metodos
            or PagoVenta.MetodoPago.CREDITO in metodos
        ):
            return Venta.MetodoPago.TARJETA
        if PagoVenta.MetodoPago.EFECTIVO in metodos:
            return Venta.MetodoPago.EFECTIVO
        return Venta.MetodoPago.TRANSFERENCIA

    @transaction.atomic
    def create(self, validated_data):
        detalles_data = validated_data.pop("detalles")
        pagos_data = validated_data.pop("pagos", None)
        metodo_pago_legacy = validated_data.get("metodo_pago")
        if pagos_data:
            validated_data["metodo_pago"] = self._metodo_legacy_desde_pagos(pagos_data)
        request = self.context["request"]
        validated_data["cajero"] = request.user
        validated_data["estado"] = Venta.Estado.COMPLETADA
        validated_data["fecha_hora"] = timezone.now()
        if dia_ya_cerrado(validated_data["fecha_hora"]):
            raise serializers.ValidationError(
                {
                    "detail": (
                        "No se pueden registrar ventas: la caja del día ya está cerrada."
                    )
                }
            )
        productos = self._validar_y_obtener_productos(detalles_data)
        venta = Venta.objects.create(**validated_data)
        total_detalles = Decimal("0.00")
        for item in detalles_data:
            producto = productos[item["producto"].pk]
            cantidad = item["cantidad"]
            subtotal = (producto.precio * cantidad).quantize(Decimal("0.01"))
            DetalleVenta.objects.create(
                venta=venta,
                producto=producto,
                cantidad=cantidad,
                subtotal=subtotal,
                notas=item.get("notas") or "",
                seleccion_receta=seleccion_para_venta(producto, item.get("seleccion_receta", {})),
            )
            total_detalles += subtotal
        cobro = validated_data.get("cobro_delivery") or Decimal("0.00")
        descuento = validar_descuento(validated_data.get("descuento"), total_detalles)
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
        return venta


class SyncVentaItemSerializer(serializers.Serializer):
    """
    Ítem del lote offline. La validación de negocio (fecha, delivery, productos)
    se hace por ítem en la vista para no bloquear el resto del lote.
    """

    client_uuid = serializers.UUIDField(required=True)
    fecha_hora = serializers.DateTimeField(required=False, allow_null=True)
    metodo_pago = serializers.ChoiceField(choices=Venta.MetodoPago.choices, required=False)
    pagos = PagoVentaSerializer(many=True, required=False)
    tipo_entrega = serializers.ChoiceField(choices=Venta.TipoEntrega.choices)
    cobro_delivery = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        default=Decimal("0.00"),
    )
    zona_delivery = serializers.PrimaryKeyRelatedField(
        queryset=ZonaDelivery.objects.all(),
        required=False,
        allow_null=True,
    )
    descuento = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        default=Decimal("0.00"),
        min_value=Decimal("0"),
    )
    notas = serializers.CharField(required=False, allow_blank=True, default="")
    detalles = DetalleVentaSerializer(many=True)

    def validate_detalles(self, value):
        if not value:
            raise serializers.ValidationError("Cada venta debe incluir al menos un detalle.")
        if len(value) > 50:
            raise serializers.ValidationError("Cada venta puede incluir hasta 50 líneas.")
        return value

    def validate_pagos(self, value):
        if not value:
            raise serializers.ValidationError("La lista de pagos no puede estar vacía.")
        return value

    def validate(self, attrs):
        if not attrs.get("pagos") and not attrs.get("metodo_pago"):
            raise serializers.ValidationError(
                {"pagos": "Indique al menos un pago o método de pago para la venta."}
            )
        return attrs


class SyncVentasSerializer(serializers.Serializer):
    """
    Payload de POST /api/sync-ventas/
    Espera un array JSON de ventas (también acepta {"ventas": [...]}).
    Solo valida estructura del lote; cada ítem se valida al procesarlo.
    """

    ventas = serializers.ListField(
        child=serializers.DictField(), allow_empty=False, max_length=100
    )

    def to_internal_value(self, data):
        if isinstance(data, list):
            data = {"ventas": data}
        return super().to_internal_value(data)

    def validate_ventas(self, value):
        if not value:
            raise serializers.ValidationError("El lote de sincronización está vacío.")
        uuids = []
        for item in value:
            uid = item.get("client_uuid")
            if uid is None:
                raise serializers.ValidationError(
                    "Cada venta debe incluir client_uuid."
                )
            uuids.append(str(uid))
        if len(uuids) != len(set(uuids)):
            raise serializers.ValidationError(
                "Hay client_uuid duplicados dentro del mismo lote."
            )
        return value
