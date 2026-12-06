"""Serializers y helpers de inventario, recetas, preparaciones y movimientos."""

from decimal import Decimal

from django.db.models import Q
from rest_framework import serializers

from ..armables import (
    COMPONENTES_VALIDOS,
    NOMBRE_FURAY,
    TOPPINGS_PORCION,
    TOPPINGS_SALSA,
    es_armable,
    ingredientes_de_descripcion,
)
from ..models import (
    IngredientePreparacion,
    IngredienteReceta,
    Inventario,
    MovimientoInventario,
    Producto,
)
from ..services_inventario import estado_stock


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
    peso_kg = serializers.DecimalField(
        max_digits=10, decimal_places=3, min_value=Decimal("0.001"),
    )

    class Meta:
        model = IngredientePreparacion
        fields = ("insumo", "insumo_nombre", "peso_kg")


class PorcionArmableSerializer(serializers.Serializer):
    """Ingredientes de una opción del Arma tu Roll / Gohan (gramos por porción)."""

    componente = serializers.ChoiceField(choices=[])
    ingredientes = IngredientePreparacionSerializer(many=True, max_length=10)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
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


class MovimientoManualSerializer(serializers.Serializer):
    """Cantidad de una compra o merma: kilos o unidades, según el insumo."""

    peso_kg = serializers.DecimalField(
        max_digits=10, decimal_places=3, min_value=Decimal("0.001"), required=False, allow_null=True,
    )
    cantidad = serializers.IntegerField(min_value=1, max_value=100000, required=False, allow_null=True)
    motivo = serializers.ChoiceField(choices=MovimientoInventario.MotivoMerma.choices, required=False)
    nota = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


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
    volumen_litros = serializers.DecimalField(
        max_digits=8, decimal_places=3, min_value=Decimal("0.001"), required=False, allow_null=True,
    )

    def get_estado_stock(self, insumo):
        return estado_stock(insumo)

    def get_componentes_preparacion(self, insumo):
        if not insumo.es_preparacion:
            return []
        componentes = sorted(insumo.componentes_preparacion.all(), key=lambda c: c.id)
        return IngredientePreparacionSerializer(componentes, many=True).data

    def _sin_negativo_nuevo(self, campo, valor):
        anterior = getattr(self.instance, campo, None) if self.instance else None
        if valor is not None and valor < 0 and valor != anterior:
            raise serializers.ValidationError("Ingresa una existencia de 0 o más.")
        return valor

    def validate_peso_kg(self, valor):
        return self._sin_negativo_nuevo("peso_kg", valor)

    def validate_cantidad(self, valor):
        return self._sin_negativo_nuevo("cantidad", valor)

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
