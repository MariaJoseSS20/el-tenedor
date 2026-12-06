"""Serializers de productos y catálogo público de la carta."""

import base64
import binascii
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace

from django.db.models import Q
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers

from ..armables import es_producto_del_sistema
from ..models import Inventario, Producto
from .comun import GrupoPromocionSerializer
from .inventario import (
    descuenta_por_porcion,
    estado_inventario_producto,
    necesita_receta,
)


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
        queryset=Inventario.objects.filter(Q(es_insumo=True) | Q(peso_kg__isnull=False)),
        required=False,
        allow_null=True,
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
            candidato = SimpleNamespace(
                nombre=attrs.get("nombre", instancia.nombre),
                categoria=attrs.get("categoria", instancia.categoria),
            )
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
