"""Serializers de pedidos web, horarios y zonas de delivery."""

from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from ..domain import dia_ya_cerrado
from ..models import (
    DetallePedido,
    HorarioPedidosWeb,
    Pedido,
    Producto,
    Venta,
    ZonaDelivery,
)
from ..services_inventario import faltantes_de, seleccion_para_venta
from .comun import SeleccionRecetaSerializer


class HorarioPedidosWebSerializer(serializers.ModelSerializer):
    class Meta:
        model = HorarioPedidosWeb
        fields = (
            "habilitado",
            "lunes",
            "martes",
            "miercoles",
            "jueves",
            "viernes",
            "sabado",
            "domingo",
            "turno1_activo",
            "turno1_inicio",
            "turno1_fin",
            "turno2_activo",
            "turno2_inicio",
            "turno2_fin",
            "texto_horario",
            "mensaje_cerrado",
            "tiempo_estimado_delivery",
            "tiempo_estimado_retiro",
            "actualizado_en",
        )
        read_only_fields = ("actualizado_en",)

    def validate(self, attrs):
        instance = getattr(self, "instance", None)

        def val(name, default=None):
            if name in attrs:
                return attrs[name]
            if instance is not None:
                return getattr(instance, name)
            return default

        t1_on = val("turno1_activo", True)
        t2_on = val("turno2_activo", True)
        if not t1_on and not t2_on:
            raise serializers.ValidationError(
                "Activa al menos un turno (1 o 2) para recibir pedidos."
            )
        if t1_on:
            t1i, t1f = val("turno1_inicio"), val("turno1_fin")
            if t1i and t1f and t1i >= t1f:
                raise serializers.ValidationError(
                    {
                        "turno1_fin": "La hora de fin del turno 1 debe ser posterior al inicio."
                    }
                )
        if t2_on:
            t2i, t2f = val("turno2_inicio"), val("turno2_fin")
            if t2i and t2f and t2i >= t2f:
                raise serializers.ValidationError(
                    {
                        "turno2_fin": "La hora de fin del turno 2 debe ser posterior al inicio."
                    }
                )
        return attrs


class ZonaDeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = ZonaDelivery
        fields = (
            "id",
            "nombre",
            "descripcion",
            "precio",
            "creado_en",
            "actualizado_en",
        )
        read_only_fields = ("creado_en", "actualizado_en")

    def validate_nombre(self, value):
        nombre = (value or "").strip()
        if len(nombre) < 2:
            raise serializers.ValidationError("Indique un nombre de al menos 2 caracteres.")
        qs = ZonaDelivery.objects.filter(nombre__iexact=nombre)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe una zona con ese nombre.")
        return nombre

    def validate_descripcion(self, value):
        return (value or "").strip()

    def validate_precio(self, value):
        if value is None or value < 0:
            raise serializers.ValidationError("El precio debe ser 0 o mayor.")
        return value


class ZonaDeliveryPublicaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ZonaDelivery
        fields = ("id", "nombre", "descripcion", "precio")
        read_only_fields = fields


class DetallePedidoSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)

    class Meta:
        model = DetallePedido
        fields = ("id", "producto", "producto_nombre", "cantidad", "subtotal", "notas")
        read_only_fields = ("id", "subtotal", "producto_nombre")


class DetallePedidoCreateSerializer(serializers.Serializer):
    seleccion_receta = SeleccionRecetaSerializer(required=False)
    producto = serializers.PrimaryKeyRelatedField(queryset=Producto.objects.all())
    cantidad = serializers.IntegerField(min_value=1)
    notas = serializers.CharField(required=False, allow_blank=True, default="")


class PedidoSerializer(serializers.ModelSerializer):
    detalles = DetallePedidoSerializer(many=True, read_only=True)
    venta_id = serializers.PrimaryKeyRelatedField(source="venta", read_only=True)
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)
    por_aceptar = serializers.SerializerMethodField()
    faltantes = serializers.SerializerMethodField()
    aceptado_por_nombre = serializers.SerializerMethodField()

    def get_por_aceptar(self, pedido):
        return pedido.estado in Pedido.POR_ACEPTAR

    def get_faltantes(self, pedido):
        """Insumos que no alcanzan según la existencia actual (solo pedidos por aceptar)."""
        if pedido.estado not in Pedido.POR_ACEPTAR:
            return []
        precalculados = self.context.get("faltantes_por_pedido")
        if precalculados is not None and pedido.pk in precalculados:
            return precalculados[pedido.pk]
        return faltantes_de(pedido)

    def get_aceptado_por_nombre(self, pedido):
        usuario = pedido.aceptado_por
        if usuario is None:
            return ""
        return usuario.get_full_name() or usuario.username

    class Meta:
        model = Pedido
        fields = (
            "id",
            "nombre_cliente",
            "telefono",
            "tipo_entrega",
            "direccion",
            "notas",
            "cobro_delivery",
            "zona_delivery",
            "zona_nombre",
            "zona_descripcion",
            "total",
            "estado",
            "estado_display",
            "por_aceptar",
            "faltantes",
            "aceptado_por_nombre",
            "aceptado_en",
            "motivo_cancelacion",
            "metodo_pago",
            "buy_order",
            "authorization_code",
            "venta_id",
            "detalles",
            "creado_en",
            "actualizado_en",
        )
        read_only_fields = fields


class PedidoCreateSerializer(serializers.Serializer):
    """Alta pública: el servidor fija precios, delivery y total."""

    nombre_cliente = serializers.CharField(max_length=120)
    telefono = serializers.CharField(max_length=30)
    tipo_entrega = serializers.ChoiceField(choices=Venta.TipoEntrega.choices)
    direccion = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    notas = serializers.CharField(required=False, allow_blank=True, default="")
    zona_delivery = serializers.PrimaryKeyRelatedField(
        queryset=ZonaDelivery.objects.all(),
        required=False,
        allow_null=True,
    )
    detalles = DetallePedidoCreateSerializer(many=True)
    metodo_pago = serializers.ChoiceField(
        choices=Pedido.MetodoPago.choices,
        required=False,
        default=Pedido.MetodoPago.WEBPAY,
    )

    def validate_nombre_cliente(self, value):
        nombre = (value or "").strip()
        if len(nombre) < 2:
            raise serializers.ValidationError("Indique el nombre del cliente.")
        return nombre

    def validate_telefono(self, value):
        tel = (value or "").strip()
        if len(tel) < 8:
            raise serializers.ValidationError("Indique un teléfono válido.")
        return tel

    def validate_detalles(self, value):
        if not value:
            raise serializers.ValidationError("El pedido debe incluir al menos un ítem.")
        if len(value) > 50:
            raise serializers.ValidationError("El pedido puede incluir hasta 50 ítems.")
        return value

    def validate(self, attrs):
        tipo = attrs.get("tipo_entrega")
        direccion = (attrs.get("direccion") or "").strip()
        if tipo == Venta.TipoEntrega.DELIVERY and not direccion:
            raise serializers.ValidationError(
                {"direccion": "La dirección es obligatoria para delivery."}
            )
        zona = attrs.get("zona_delivery")
        if tipo == Venta.TipoEntrega.DELIVERY:
            if zona is None:
                raise serializers.ValidationError(
                    {"zona_delivery": "Elige una zona de delivery."}
                )
            attrs["_cobro_delivery"] = zona.precio
        else:
            attrs["zona_delivery"] = None
            attrs["_cobro_delivery"] = Decimal("0.00")
        if tipo == Venta.TipoEntrega.RETIRO:
            attrs["direccion"] = ""
        else:
            attrs["direccion"] = direccion
        if dia_ya_cerrado(timezone.now()):
            raise serializers.ValidationError(
                {
                    "detail": (
                        "No se pueden recibir pedidos: la caja del día ya está cerrada."
                    )
                }
            )
        ids = {item["producto"].pk for item in attrs["detalles"]}
        productos = {
            p.pk: p
            for p in Producto.objects.filter(pk__in=ids, estado=Producto.Estado.ACTIVO)
        }
        momento = timezone.now()
        for item in attrs["detalles"]:
            producto = productos.get(item["producto"].pk)
            if producto is None:
                raise serializers.ValidationError(
                    {
                        "detalles": (
                            f"El producto '{item['producto'].nombre}' no está disponible."
                        )
                    }
                )
            if not producto.promocion_vigente(momento):
                raise serializers.ValidationError(
                    {"detalles": f"La promoción «{producto.nombre}» ya no está vigente. Revisa el pedido."}
                )
        for item in attrs["detalles"]:
            item["seleccion_receta"] = seleccion_para_venta(
                productos[item["producto"].pk], item.get("seleccion_receta", {})
            )
        attrs["_productos"] = productos
        return attrs
