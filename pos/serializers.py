"""
Serializers DRF — El Tenedor.
Incluye Venta anidada con DetalleVenta y el payload de sync offline masivo.
Las ventas descuentan inventario por receta (ver services_inventario).
"""
from types import SimpleNamespace
import base64
import binascii
from io import BytesIO
from datetime import timedelta
from decimal import Decimal
from django.db.models import Q
from PIL import Image, ImageOps, UnidentifiedImageError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from .services_inventario import descontar_inventario, estado_stock, faltantes_de, seleccion_para_venta
from .models import IngredientePreparacion, IngredienteReceta, MovimientoInventario
from .models import (
    CajaDiaria,
    CustomUser,
    DetallePedido,
    DetalleVenta,
    Egreso,
    Gasto,
    Inventario,
    PagoVenta,
    Pedido,
    Producto,
    Venta,
    HorarioPedidosWeb,
    ZonaDelivery,
)
USUARIO_PEDIDOS_WEB = "pedidos-web"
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


def dia_ya_cerrado(fecha_hora):
    """True si existe CajaDiaria para la fecha local de fecha_hora."""
    fecha = timezone.localtime(fecha_hora).date()
    return CajaDiaria.objects.filter(fecha=fecha).exists()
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
        child=serializers.RegexField(r"^(tabla:[0-9]{1,2}:[0-8]|insumo:[1-9][0-9]*|shawarma:ingrediente:.+)$", max_length=100),
        required=False, max_length=40,
    )
    elegidos = serializers.ListField(
        child=serializers.CharField(max_length=100),
        required=False, max_length=8,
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


class IngredienteRecetaSerializer(serializers.ModelSerializer):
    insumo = serializers.PrimaryKeyRelatedField(
        queryset=Inventario.objects.filter(Q(es_insumo=True) | Q(peso_kg__isnull=False)),
    )
    peso_kg = serializers.DecimalField(
        max_digits=10, decimal_places=3, min_value=Decimal("0.001"),
    )

    class Meta:
        model = IngredienteReceta
        fields = ("insumo", "peso_kg", "componente")
        validators = []


class IngredientePreparacionSerializer(serializers.ModelSerializer):
    """Ingrediente de una preparación propia, por cada 1 kg preparado."""
    # Mismo criterio que las recetas de productos: incluye los insumos antiguos con peso
    # (Pollo, Carne, Lechuga, Palta) que no estaban marcados como insumo.
    insumo = serializers.PrimaryKeyRelatedField(
        queryset=Inventario.objects.filter(Q(es_insumo=True) | Q(peso_kg__isnull=False))
        .exclude(categoria__in=["bebestibles", "salsas_liquidas"]),
    )
    insumo_nombre = serializers.CharField(source="insumo.nombre", read_only=True)
    peso_kg = serializers.DecimalField(max_digits=10, decimal_places=3, min_value=Decimal("0.001"))

    class Meta:
        model = IngredientePreparacion
        fields = ("insumo", "insumo_nombre", "peso_kg")


class PorcionArmableSerializer(serializers.Serializer):
    """Ingredientes de una opción del Arma tu Roll / Gohan (gramos por porción)."""
    componente = serializers.ChoiceField(choices=[])
    ingredientes = IngredientePreparacionSerializer(many=True, max_length=10)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .armables import COMPONENTES_VALIDOS
        self.fields["componente"].choices = sorted(COMPONENTES_VALIDOS)

    def validate_ingredientes(self, ingredientes):
        insumos = [item["insumo"].pk for item in ingredientes]
        if len(set(insumos)) != len(insumos):
            raise serializers.ValidationError("Agrega cada insumo una sola vez.")
        return ingredientes


class MovimientoInventarioSerializer(serializers.ModelSerializer):
    insumo_nombre = serializers.CharField(source="insumo.nombre", read_only=True)
    usuario_nombre = serializers.SerializerMethodField()
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    motivo_display = serializers.CharField(source="get_motivo_merma_display", read_only=True)

    class Meta:
        model = MovimientoInventario
        fields = (
            "id", "tipo", "tipo_display", "motivo_merma", "motivo_display",
            "insumo", "insumo_nombre", "peso_kg", "cantidad",
            "producto_nombre", "venta", "pedido", "usuario_nombre", "nota", "creado_en",
        )
        read_only_fields = fields

    def get_usuario_nombre(self, movimiento):
        usuario = movimiento.usuario
        if usuario is None:
            return ""
        return usuario.get_full_name() or usuario.username


def nombre_salsa_liquida(nombre):
    """Las salsas líquidas se llaman «Salsa …» para no confundirlas con el insumo
    del mismo nombre (ej. «Salsa Ciboulette» y la ciboulette fresca)."""
    nombre = (nombre or "").strip()
    if not nombre or nombre.casefold().startswith("salsa"):
        return nombre
    return f"Salsa {nombre}"


def descuenta_por_porcion(categoria, nombre):
    """
    Productos que descuentan un peso fijo por porción de un insumo:
    extras de shawarma, palta extra y productos comprados listos
    (papas fritas y aros de cebolla, que se compran congelados).
    """
    nombre = (nombre or "").strip().casefold()
    return (
        categoria == Producto.Categoria.EXTRA_SHAWARMA
        or (categoria == Producto.Categoria.AGREGADOS and nombre == "palta extra")
        or categoria == Producto.Categoria.PAPAS
        or nombre.startswith("aros de cebolla")
    )


def necesita_receta(producto):
    """Productos que solo descuentan inventario si tienen receta."""
    from .armables import TOPPINGS_PORCION, TOPPINGS_SALSA, NOMBRE_FURAY, es_armable
    nombre = producto.nombre.strip().casefold()
    if producto.categoria == Producto.Categoria.PROMOCIONES or es_armable(producto):
        return False
    if producto.categoria in {Producto.Categoria.BEBESTIBLES, Producto.Categoria.SALSA_SHAWARMA}:
        return False
    if nombre in TOPPINGS_SALSA or nombre in TOPPINGS_PORCION or nombre in {"salsa extra", NOMBRE_FURAY.casefold()}:
        return False
    if producto.categoria == Producto.Categoria.PAPAS:
        return nombre != "papas fritas normales"
    return not descuenta_por_porcion(producto.categoria, producto.nombre)


def estado_inventario_producto(producto, productos_con_stock=None):
    """
    Cómo descuenta inventario un producto y si le falta algo.
    Devuelve {"descuenta": bool, "aviso": str}. «descuenta» es False cuando una
    venta de este producto hoy no restaría nada del inventario.
    """
    from .armables import ingredientes_de_descripcion
    recetas = list(producto.ingredientes_receta.all())
    avisos = []
    descuenta = True
    if producto.categoria in {Producto.Categoria.BEBESTIBLES, Producto.Categoria.SALSA_SHAWARMA}:
        if productos_con_stock is not None:
            tiene_stock = producto.pk in productos_con_stock
        else:
            tiene_stock = Inventario.objects.filter(producto_stock=producto).exists()
        if not tiene_stock:
            descuenta = False
            avisos.append("Sin vincular en Inventario")
    if descuenta_por_porcion(producto.categoria, producto.nombre) and not (
        producto.extra_insumo_id and producto.extra_peso_kg
    ):
        descuenta = False
        avisos.append("Falta la porción en gramos")
    if necesita_receta(producto) and not recetas:
        descuenta = False
        avisos.append("Sin receta: no descuenta")
    if producto.categoria == Producto.Categoria.SHAWARMAS and recetas:
        en_descripcion = {parte.casefold() for parte in ingredientes_de_descripcion(producto.descripcion)}
        sueltos = sorted({
            r.componente.split(":", 2)[2] for r in recetas
            if r.componente.startswith("shawarma:ingrediente:")
            and r.componente.split(":", 2)[2].casefold() not in en_descripcion
        })
        if sueltos:
            avisos.append(
                "Revisa la receta: " + ", ".join(sueltos)
                + " ya no está en la descripción (quitarlo en la caja no lo restaría)"
            )
    return {"descuenta": descuenta, "aviso": " · ".join(avisos)}


class InventarioSerializer(serializers.ModelSerializer):
    # La existencia puede quedar negativa por ventas (el local no deja de vender).
    # Solo se exige >= 0 cuando alguien escribe un valor nuevo a mano.
    cantidad = serializers.IntegerField(
        min_value=-2147483648, max_value=2147483647, required=False, allow_null=True,
    )

    peso_kg = serializers.DecimalField(
        max_digits=10, decimal_places=3, required=False, allow_null=True,
    )
    componentes_preparacion = serializers.SerializerMethodField()
    estado_stock = serializers.SerializerMethodField()
    minimo_kg = serializers.DecimalField(
        max_digits=10, decimal_places=3, min_value=Decimal("0"), required=False, allow_null=True,
    )
    minimo_cantidad = serializers.IntegerField(min_value=0, required=False, allow_null=True)

    def get_estado_stock(self, insumo):
        return estado_stock(insumo)

    def get_componentes_preparacion(self, insumo):
        if not insumo.es_preparacion:
            return []
        return IngredientePreparacionSerializer(
            insumo.componentes_preparacion.select_related("insumo").order_by("id"), many=True,
        ).data

    def _sin_negativo_nuevo(self, campo, valor):
        anterior = getattr(self.instance, campo, None) if self.instance else None
        if valor is not None and valor < 0 and valor != anterior:
            raise serializers.ValidationError("Ingresa una existencia de 0 o más.")
        return valor

    def validate_peso_kg(self, valor):
        return self._sin_negativo_nuevo("peso_kg", valor)

    def validate_cantidad(self, valor):
        return self._sin_negativo_nuevo("cantidad", valor)
    volumen_litros = serializers.DecimalField(
        max_digits=8, decimal_places=3, min_value=Decimal("0.001"), required=False, allow_null=True,
    )

    def validate(self, attrs):
        instancia = self.instance
        categoria = attrs.get("categoria", getattr(instancia, "categoria", "otros"))
        sabor = attrs.get("sabor_extra", getattr(instancia, "sabor_extra", None))
        if sabor and categoria != "salsas_liquidas":
            raise serializers.ValidationError({"sabor_extra": "El sabor solo corresponde al inventario de salsas."})
        por_volumen = categoria in {"bebestibles", "salsas_liquidas"}
        if instancia and categoria != instancia.categoria and (
            por_volumen or instancia.categoria in {"bebestibles", "salsas_liquidas"}
        ):
            raise serializers.ValidationError({"categoria": "Crea un registro aparte para cambiar el tipo de inventario."})
        if por_volumen:
            producto = attrs.get("producto_stock", getattr(instancia, "producto_stock", None))
            if instancia is None:
                attrs.setdefault("cantidad", None)
            if producto:
                es_bebida = producto.categoria == Producto.Categoria.BEBESTIBLES
                es_salsa = producto.categoria == Producto.Categoria.SALSA_SHAWARMA or (
                    producto.nombre.strip().casefold() == "salsa extra"
                )
                if not (es_bebida if categoria == "bebestibles" else es_salsa):
                    raise serializers.ValidationError({"producto_stock": "El producto debe corresponder a la categoría del inventario."})
            attrs["peso_kg"] = None
        else:
            attrs["es_insumo"] = True
            if instancia is None:
                attrs.setdefault("peso_kg", None)
            if any(campo in attrs for campo in ("volumen_litros", "cantidad", "producto_stock")):
                raise serializers.ValidationError({"categoria": "Estos campos corresponden al inventario por unidades."})
        # Una sola regla: la categoría «Preparaciones propias» define la preparación.
        attrs["es_preparacion"] = categoria == "preparaciones"
        if attrs["es_preparacion"]:
            # No guarda existencia: se descuentan los ingredientes de su receta.
            attrs["peso_kg"] = None
        if categoria == "salsas_liquidas" and attrs.get("nombre"):
            attrs["nombre"] = nombre_salsa_liquida(attrs["nombre"])
        return attrs

    class Meta:
        model = Inventario
        fields = (
            "id",
            "nombre",
            "peso_kg",
            "categoria",
            "unidad_peso",
            "volumen_litros",
            "sabor_extra",
            "cantidad",
            "producto_stock",
            "unidad_minimo",
            "minimo_kg",
            "minimo_cantidad",
            "estado_stock",
            "es_preparacion",
            "componentes_preparacion",
            "notas",
            "ultima_actualizacion",
        )
        read_only_fields = ("ultima_actualizacion", "componentes_preparacion", "es_preparacion", "estado_stock")
    def validate_nombre(self, value):
        nombre = value.strip()
        if not nombre:
            raise serializers.ValidationError(
                "El nombre del insumo no puede estar vacío."
            )
        return nombre
class OpcionesRecetaSerializer(serializers.ModelSerializer):
    ingredientes_opcionales = serializers.SerializerMethodField()

    def get_ingredientes_opcionales(self, producto):
        return [
            {"clave": f"insumo:{item.insumo_id}", "nombre": item.insumo.nombre}
            for item in producto.ingredientes_receta.all()
            if item.componente == "opcional"
        ]


class ProductoSerializer(OpcionesRecetaSerializer):
    extra_insumo = serializers.PrimaryKeyRelatedField(
        queryset=Inventario.objects.filter(Q(es_insumo=True) | Q(peso_kg__isnull=False)), required=False, allow_null=True,
    )
    extra_peso_kg = serializers.DecimalField(
        max_digits=10, decimal_places=3, min_value=Decimal("0.001"), required=False, allow_null=True,
    )
    promo_grupos = GrupoPromocionSerializer(many=True, required=False, max_length=20)
    promo_dias = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=6), required=False
    )
    promo_desde = serializers.TimeField(format="%H:%M", required=False, allow_null=True)
    promo_hasta = serializers.TimeField(format="%H:%M", required=False, allow_null=True)
    inventario = serializers.SerializerMethodField()
    nombre_fijo = serializers.SerializerMethodField()

    def get_inventario(self, producto):
        return estado_inventario_producto(
            producto,
            productos_con_stock=self.context.get("productos_con_stock"),
        )

    def get_nombre_fijo(self, producto):
        from .armables import es_producto_del_sistema
        return es_producto_del_sistema(producto)

    def create(self, validated_data):
        # Un producto nuevo que se descuenta por receta queda inactivo hasta tener receta.
        producto = SimpleNamespace(nombre=validated_data.get("nombre", ""), categoria=validated_data.get("categoria"))
        if validated_data.get("estado", Producto.Estado.ACTIVO) == Producto.Estado.ACTIVO and necesita_receta(producto):
            validated_data["estado"] = Producto.Estado.INACTIVO
        return super().create(validated_data)

    class Meta:
        model = Producto
        fields = (
            "id",
            "nombre",
            "descripcion",
            "precio",
            "categoria",
            "codigo_barras",
            "ingredientes_opcionales",
            "extra_insumo",
            "extra_peso_kg",
            "imagen",
            "promo_dias",
            "promo_desde",
            "promo_hasta",
            "promo_fin",
            "promo_grupos",
            "estado",
            "inventario",
            "nombre_fijo",
            "creado_en",
            "actualizado_en",
        )
        read_only_fields = ("creado_en", "actualizado_en")
    def validate(self, attrs):
        from .armables import es_producto_del_sistema
        instancia = self.instance
        if instancia and es_producto_del_sistema(instancia) and (
            attrs.get("nombre", instancia.nombre).strip() != instancia.nombre.strip()
            or attrs.get("categoria", instancia.categoria) != instancia.categoria
        ):
            raise serializers.ValidationError({"nombre": (
                f"«{instancia.nombre}» no se puede renombrar ni cambiar de categoría: el sistema lo usa por su "
                "nombre para descontar el inventario. Puedes cambiar su precio, foto o descripción, o desactivarlo."
            )})
        if instancia and attrs.get("estado") == Producto.Estado.ACTIVO and instancia.estado != Producto.Estado.ACTIVO:
            candidato = SimpleNamespace(nombre=attrs.get("nombre", instancia.nombre),
                                        categoria=attrs.get("categoria", instancia.categoria))
            if necesita_receta(candidato) and not instancia.ingredientes_receta.exists():
                raise serializers.ValidationError({"estado": (
                    "Agrega la receta antes de activar este producto, para que cada venta descuente el inventario."
                )})
        categoria = attrs.get("categoria", getattr(self.instance, "categoria", None))
        nombre = attrs.get("nombre", getattr(self.instance, "nombre", "")).strip().casefold()
        por_peso = descuenta_por_porcion(categoria, nombre)
        if por_peso:
            insumo = attrs.get("extra_insumo", getattr(self.instance, "extra_insumo", None))
            peso = attrs.get("extra_peso_kg", getattr(self.instance, "extra_peso_kg", None))
            if peso is not None and insumo is None:
                raise serializers.ValidationError({"extra_insumo": "Selecciona el insumo de la porción."})
        elif self.instance and self.instance.extra_insumo_id:
            attrs.update(extra_insumo=None, extra_peso_kg=None)
        elif any(attrs.get(campo) is not None for campo in ("extra_insumo", "extra_peso_kg")):
            raise serializers.ValidationError({"extra_insumo": "Este producto se configura con otro tipo de descuento."})
        if categoria == Producto.Categoria.PROMOCIONES:
            if "promo_grupos" in attrs:
                grupos = attrs["promo_grupos"]
                ids = {pk for grupo in grupos for pk in grupo["productos"]}
                permitidos = set(Producto.objects.filter(
                    pk__in=ids, estado=Producto.Estado.ACTIVO,
                ).exclude(categoria=Producto.Categoria.PROMOCIONES).values_list("pk", flat=True))
                if ids != permitidos or (self.instance and self.instance.pk in ids):
                    raise serializers.ValidationError({"promo_grupos": "Elige productos activos de la carta."})
                if sum(grupo["cantidad"] for grupo in grupos) > 40 or any(
                    len(set(grupo["productos"])) != len(grupo["productos"]) for grupo in grupos
                ):
                    raise serializers.ValidationError({"promo_grupos": "Usa hasta 40 unidades y evita repetir opciones en un grupo."})
            desde = attrs.get("promo_desde", getattr(self.instance, "promo_desde", None))
            hasta = attrs.get("promo_hasta", getattr(self.instance, "promo_hasta", None))
            if (desde is None) != (hasta is None) or (desde is not None and desde >= hasta):
                raise serializers.ValidationError({
                    "promo_hasta": "Indica un inicio y un término posterior dentro del mismo día."
                })
        elif any(campo in attrs for campo in ("promo_dias", "promo_desde", "promo_hasta", "promo_fin", "promo_grupos")) or (
            self.instance and self.instance.categoria == Producto.Categoria.PROMOCIONES
        ):
            attrs.update(promo_dias=[], promo_desde=None, promo_hasta=None, promo_fin=None, promo_grupos=[])
        return attrs

    def validate_imagen(self, value):
        if not value:
            return ""
        prefix, _, encoded = value.partition(",")
        if prefix not in {"data:image/jpeg;base64", "data:image/png;base64", "data:image/webp;base64"} or len(encoded) > 1_400_000:
            raise serializers.ValidationError("Adjunta una imagen JPG, PNG o WebP de hasta 1 MB.")
        try:
            raw = base64.b64decode(encoded, validate=True)
            if len(raw) > 1_048_576:
                raise ValueError
            with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
                if image.width * image.height > 16_000_000:
                    raise ValueError
                thumbnail = ImageOps.exif_transpose(image)
                thumbnail.thumbnail((640, 640))
                output = BytesIO()
                thumbnail.save(output, format="WEBP", quality=78)
        except (ValueError, binascii.Error, UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise serializers.ValidationError("La imagen no es válida o supera el tamaño permitido.")
        return "data:image/webp;base64," + base64.b64encode(output.getvalue()).decode("ascii")

    def validate_precio(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("El precio debe ser mayor que 0.")
        return value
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
    ventas = serializers.ListField(child=serializers.DictField(), allow_empty=False)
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


class CartaProductoSerializer(OpcionesRecetaSerializer):
    """Catálogo público: solo campos necesarios para armar el pedido."""
    promo_desde = serializers.TimeField(format="%H:%M", read_only=True)
    promo_hasta = serializers.TimeField(format="%H:%M", read_only=True)

    class Meta:
        model = Producto
        fields = (
            "id", "nombre", "descripcion", "precio", "categoria", "imagen",
            "promo_dias", "promo_desde", "promo_hasta", "promo_fin", "ingredientes_opcionales", "promo_grupos",
        )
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
            item["seleccion_receta"] = seleccion_para_venta(productos[item["producto"].pk], item.get("seleccion_receta", {}))
        attrs["_productos"] = productos
        return attrs
