"""Vistas de productos, recetas de producto y carta pública."""

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..armables import NOMBRE_FURAY, TOPPINGS_PORCION, TOPPINGS_SALSA, es_armable
from ..models import IngredienteReceta, Inventario, Producto
from ..permissions import LecturaTodosEscrituraAdmin, PuedeAjustarInventario
from ..serializers import (
    CartaProductoSerializer,
    IngredienteRecetaSerializer,
    ProductoSerializer,
    necesita_receta,
)


class CartaPagination(PageNumberPagination):
    """La carta entra en una sola página. El POS publicado solo lee la primera."""

    page_size = 500


class ProductoViewSet(viewsets.ModelViewSet):
    """CRUD de productos."""

    queryset = Producto.objects.filter(eliminado=False).prefetch_related("ingredientes_receta__insumo")
    serializer_class = ProductoSerializer
    permission_classes = [LecturaTodosEscrituraAdmin]
    pagination_class = CartaPagination

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["productos_con_stock"] = set(
            Inventario.objects.filter(producto_stock_id__isnull=False).values_list(
                "producto_stock_id", flat=True
            )
        )
        return ctx

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not getattr(user, "es_administrador", False):
            qs = qs.filter(estado=Producto.Estado.ACTIVO)
        return qs

    def perform_destroy(self, instance):
        # Conservar los identificadores utilizados en pedidos, ventas e inventario.
        promociones = Producto.objects.filter(categoria="promociones", estado="activo")
        if any(instance.pk in grupo["productos"] for promo in promociones for grupo in promo.promo_grupos):
            raise serializers.ValidationError(
                {"detail": "Quita el producto de las promociones activas antes de eliminarlo."}
            )
        instance.estado = Producto.Estado.INACTIVO
        instance.eliminado = True
        instance.save(update_fields=["estado", "eliminado", "actualizado_en"])

    @action(detail=True, methods=["get", "put"], permission_classes=[PuedeAjustarInventario])
    @transaction.atomic
    def receta(self, request, pk=None):
        producto = self.get_object()
        if (
            producto.promo_grupos
            or producto.categoria in {
                Producto.Categoria.BEBESTIBLES,
                Producto.Categoria.SALSA_SHAWARMA,
                Producto.Categoria.EXTRA_SHAWARMA,
            }
            or producto.nombre.strip().casefold() in {"salsa extra", "palta extra"}
        ):
            raise serializers.ValidationError({"detail": "Este producto se controla directamente desde Inventario."})
        nombre = producto.nombre.strip().casefold()
        if es_armable(producto) or nombre in TOPPINGS_PORCION or nombre == NOMBRE_FURAY.casefold():
            raise serializers.ValidationError(
                {
                    "detail": (
                        "Este producto no lleva receta: se configura en "
                        "Inventario → Porciones Arma tu Roll / Gohan."
                    )
                }
            )
        if nombre in TOPPINGS_SALSA:
            raise serializers.ValidationError(
                {"detail": "Este topping descuenta 1 unidad de su salsa en Inventario."}
            )
        if producto.categoria == Producto.Categoria.PAPAS and nombre == "papas fritas normales":
            raise serializers.ValidationError(
                {"detail": "Las papas normales solo descuentan su porción de papas congeladas."}
            )
        if request.method == "GET":
            ingredientes = producto.ingredientes_receta.order_by("id")
            return Response(IngredienteRecetaSerializer(ingredientes, many=True).data)

        Producto.objects.select_for_update().get(pk=producto.pk)
        serializer = IngredienteRecetaSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        asignaciones = [
            (item["insumo"].pk, item.get("componente", ""))
            for item in serializer.validated_data
        ]
        if len(asignaciones) != len(set(asignaciones)):
            raise serializers.ValidationError({"detail": "Agrega cada insumo una sola vez por componente."})
        if not asignaciones and producto.estado == Producto.Estado.ACTIVO and necesita_receta(producto):
            raise serializers.ValidationError(
                {
                    "detail": (
                        "Un producto a la venta necesita su receta para descontar el inventario. "
                        "Si quieres quitarla, primero desactiva el producto."
                    )
                }
            )
        # Rolls y gohan armables no llegan aquí (usan porciones); un producto nuevo
        # de esas categorías (ej. Sushi Burger) lleva una receta normal.
        prefijo = {"tablas": "tabla:", "shawarmas": "shawarma:"}.get(producto.categoria)
        if any(
            componente
            and not (
                componente == "opcional" and not prefijo
                or prefijo and componente.startswith(prefijo)
            )
            for _, componente in asignaciones
        ):
            raise serializers.ValidationError({"detail": "El componente no corresponde al producto."})
        if producto.categoria != "shawarmas":
            fijos = {insumo for insumo, componente in asignaciones if not componente}
            por_roll = {insumo for insumo, componente in asignaciones if componente}
            if fijos & por_roll:
                raise serializers.ValidationError(
                    {"detail": "Para un mismo insumo, usa el total fijo o el desglose."}
                )
        producto.ingredientes_receta.all().delete()
        ingredientes = IngredienteReceta.objects.bulk_create(
            [IngredienteReceta(producto=producto, **item) for item in serializer.validated_data]
        )
        return Response(IngredienteRecetaSerializer(ingredientes, many=True).data)


class CartaView(APIView):
    """Carta pública de productos activos para pedidos web."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []  # lectura pública; el cupo estricto es al crear pedidos

    def get(self, request):
        qs = (
            Producto.objects.filter(estado=Producto.Estado.ACTIVO, eliminado=False)
            .prefetch_related("ingredientes_receta__insumo")
            .order_by("categoria", "nombre")
        )
        if request.query_params.get("promociones") == "1":
            qs = qs.filter(categoria=Producto.Categoria.PROMOCIONES)
        momento = timezone.now()
        vigentes = [producto for producto in qs if producto.promocion_vigente(momento)]
        return Response(CartaProductoSerializer(vigentes, many=True).data)
