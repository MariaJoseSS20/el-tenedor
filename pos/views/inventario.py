"""Vistas de inventario, porciones armables, preparaciones, compras y mermas."""

from datetime import date

from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from ..armables import catalogo_porciones
from ..models import (
    IngredientePreparacion,
    Inventario,
    MovimientoInventario,
    Pedido,
    PorcionArmable,
    Venta,
)
from ..permissions import PuedeAjustarInventario
from ..serializers import (
    IngredientePreparacionSerializer,
    InventarioSerializer,
    MovimientoInventarioSerializer,
    MovimientoManualSerializer,
    PorcionArmableSerializer,
)
from ..services_caja import rango_dia_local
from ..services_inventario import (
    estado_stock,
    registrar_ajuste,
    registrar_compra,
    registrar_merma_manual,
)


def _contiene_preparacion(insumo, preparacion_id, profundidad=0):
    """True si `insumo` es la preparación o la incluye en su receta (evita ciclos)."""
    if insumo.pk == preparacion_id or profundidad > 5:
        return True
    if not insumo.es_preparacion:
        return False
    return any(
        _contiene_preparacion(item.insumo, preparacion_id, profundidad + 1)
        for item in insumo.componentes_preparacion.select_related("insumo")
    )


class InventarioViewSet(viewsets.ModelViewSet):
    """
    Inventario manual de insumos por peso.
    La edición está reservada a administración y copropietarios.
    """

    queryset = Inventario.objects.filter(
        Q(es_insumo=True) | Q(peso_kg__isnull=False) | Q(categoria__in=["bebestibles", "salsas_liquidas"])
    ).prefetch_related("componentes_preparacion__insumo")
    serializer_class = InventarioSerializer
    permission_classes = [PuedeAjustarInventario]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def perform_destroy(self, instance):
        if instance.movimientos.exists():
            raise serializers.ValidationError(
                {"detail": "Este insumo tiene movimientos registrados (ventas o mermas); se conserva para el historial."}
            )
        try:
            instance.delete()
        except ProtectedError as exc:
            raise serializers.ValidationError(
                {"detail": "Quita este insumo de las recetas y extras que lo usan antes de eliminarlo."}
            ) from exc

    @transaction.atomic
    def perform_update(self, serializer):
        antes = Inventario.objects.select_for_update().get(pk=serializer.instance.pk)
        insumo = serializer.save()
        registrar_ajuste(insumo, antes, self.request.user)

    @action(detail=False, methods=["get", "put"], url_path="porciones")
    @transaction.atomic
    def porciones(self, request):
        """
        Porciones del Arma tu Roll / Gohan y toppings (sin receta por producto).
        GET: grupos de opciones con sus ingredientes.
        PUT: {"componente": "roll:relleno:Salmón", "ingredientes": [{"insumo": id, "peso_kg": "0.060"}]}
        """
        if request.method == "PUT":
            datos = PorcionArmableSerializer(data=request.data)
            datos.is_valid(raise_exception=True)
            componente = datos.validated_data["componente"]
            PorcionArmable.objects.select_for_update().filter(componente=componente).delete()
            PorcionArmable.objects.bulk_create(
                [PorcionArmable(componente=componente, **item) for item in datos.validated_data["ingredientes"]]
            )
        actuales = {}
        for porcion in PorcionArmable.objects.select_related("insumo").order_by("id"):
            actuales.setdefault(porcion.componente, []).append(
                {
                    "insumo": porcion.insumo_id,
                    "insumo_nombre": porcion.insumo.nombre,
                    "peso_kg": str(porcion.peso_kg),
                }
            )
        return Response(
            [
                {
                    "titulo": grupo["titulo"],
                    "componentes": [
                        {"componente": clave, "nombre": nombre, "ingredientes": actuales.get(clave, [])}
                        for clave, nombre in grupo["componentes"]
                    ],
                }
                for grupo in catalogo_porciones()
            ]
        )

    @action(detail=True, methods=["get", "put"], url_path="preparacion")
    @transaction.atomic
    def preparacion(self, request, pk=None):
        """
        Receta de una preparación propia (ej. Apanado Furay), por cada 1 kg preparado.
        PUT: [{"insumo": id, "peso_kg": "0.300"}, ...]
        """
        preparacion = self.get_object()
        if not preparacion.es_preparacion:
            raise serializers.ValidationError({"detail": "Este insumo no es una preparación propia."})
        if request.method == "GET":
            componentes = preparacion.componentes_preparacion.select_related("insumo").order_by("id")
            return Response(IngredientePreparacionSerializer(componentes, many=True).data)
        Inventario.objects.select_for_update().get(pk=preparacion.pk)
        serializer = IngredientePreparacionSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        insumos = [item["insumo"] for item in serializer.validated_data]
        if len({insumo.pk for insumo in insumos}) != len(insumos):
            raise serializers.ValidationError({"detail": "Agrega cada insumo una sola vez."})
        if any(_contiene_preparacion(insumo, preparacion.pk) for insumo in insumos):
            raise serializers.ValidationError(
                {"detail": "Una preparación no puede incluirse a sí misma en su receta."}
            )
        preparacion.componentes_preparacion.all().delete()
        componentes = IngredientePreparacion.objects.bulk_create(
            [IngredientePreparacion(preparacion=preparacion, **item) for item in serializer.validated_data]
        )
        return Response(IngredientePreparacionSerializer(componentes, many=True).data)

    @action(detail=True, methods=["post"], url_path="compra")
    @transaction.atomic
    def compra(self, request, pk=None):
        """Registrar compra: suma lo que llegó. Body: {"peso_kg": "2.500"} o {"cantidad": 24}."""
        insumo = Inventario.objects.select_for_update().get(pk=self.get_object().pk)
        datos = MovimientoManualSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        registrar_compra(
            insumo,
            request.user,
            peso_kg=datos.validated_data.get("peso_kg"),
            cantidad=datos.validated_data.get("cantidad"),
            nota=datos.validated_data.get("nota", ""),
        )
        insumo.refresh_from_db()
        return Response(InventarioSerializer(insumo).data)

    @action(detail=True, methods=["post"], url_path="merma")
    @transaction.atomic
    def merma(self, request, pk=None):
        """Registrar merma: resta lo que se perdió. Body: {"peso_kg"|"cantidad", "motivo": "vencido"|"otro", "nota"}."""
        insumo = Inventario.objects.select_for_update().get(pk=self.get_object().pk)
        datos = MovimientoManualSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        registrar_merma_manual(
            insumo,
            request.user,
            motivo=datos.validated_data.get("motivo", ""),
            peso_kg=datos.validated_data.get("peso_kg"),
            cantidad=datos.validated_data.get("cantidad"),
            nota=datos.validated_data.get("nota", ""),
        )
        insumo.refresh_from_db()
        return Response(InventarioSerializer(insumo).data)

    @action(detail=False, methods=["get"], url_path="alertas")
    def alertas(self, request):
        """Insumos agotados o en su mínimo (o por debajo), para avisar en la caja."""
        resultado = []
        for insumo in self.get_queryset().filter(es_preparacion=False):
            estado = estado_stock(insumo)
            if estado not in ("bajo", "agotado"):
                continue
            por_unidad = insumo.categoria in ("bebestibles", "salsas_liquidas")
            minimo_val = insumo.minimo_cantidad if por_unidad else insumo.minimo_kg
            resultado.append(
                {
                    "id": insumo.pk,
                    "nombre": insumo.nombre,
                    "estado": estado,
                    "unidad": "u" if por_unidad else "kg",
                    "existencia": str(insumo.cantidad if por_unidad else insumo.peso_kg),
                    "minimo": None if minimo_val is None else str(minimo_val),
                }
            )
        resultado.sort(key=lambda item: (item["estado"] != "agotado", item["nombre"].casefold()))
        return Response(resultado)

    @action(detail=False, methods=["get"], url_path="sin-stock")
    def sin_stock(self, request):
        """
        Historial de ventas y pedidos web que no se pudieron descontar bien:
        productos sin descuento (sin receta u otra configuración) o insumos sin
        stock suficiente. Filtros opcionales: ?desde=AAAA-MM-DD&hasta=AAAA-MM-DD
        """
        user = request.user
        if not (getattr(user, "es_administrador", False) or getattr(user, "es_copropietario", False)):
            raise PermissionDenied("Solo administración o el copropietario ven este historial.")
        ventas = Venta.objects.select_related("cajero").only(
            "id", "fecha_hora", "estado", "avisos_inventario", "cajero__username",
        )
        pedidos = Pedido.objects.filter(venta__isnull=True, aceptado_en__isnull=False).select_related(
            "aceptado_por",
        ).only("id", "aceptado_en", "estado", "avisos_inventario", "aceptado_por__username")
        try:
            desde = request.query_params.get("desde")
            hasta = request.query_params.get("hasta")
            if desde:
                inicio_desde, _ = rango_dia_local(date.fromisoformat(desde))
                ventas = ventas.filter(fecha_hora__gte=inicio_desde)
                pedidos = pedidos.filter(aceptado_en__gte=inicio_desde)
            if hasta:
                _, fin_hasta = rango_dia_local(date.fromisoformat(hasta))
                ventas = ventas.filter(fecha_hora__lt=fin_hasta)
                pedidos = pedidos.filter(aceptado_en__lt=fin_hasta)
        except ValueError as exc:
            raise serializers.ValidationError({"detail": "Usa fechas con formato AAAA-MM-DD."}) from exc

        resultado = [
            {
                "origen": "venta", "id": v.pk, "fecha": v.fecha_hora, "estado": v.estado,
                "usuario": v.cajero.username if v.cajero_id else "",
                "avisos": v.avisos_inventario,
            }
            for v in ventas.order_by("-fecha_hora")[:1000]
            if v.avisos_inventario
        ]
        resultado += [
            {
                "origen": "pedido", "id": p.pk, "fecha": p.aceptado_en, "estado": p.estado,
                "usuario": p.aceptado_por.username if p.aceptado_por_id else "",
                "avisos": p.avisos_inventario,
            }
            for p in pedidos.order_by("-aceptado_en")[:500]
            if p.avisos_inventario
        ]
        resultado.sort(key=lambda item: item["fecha"], reverse=True)
        return Response(resultado[:500])

    @action(detail=False, methods=["get"], url_path="mermas")
    def mermas(self, request):
        """Historial de mermas. Filtros opcionales: ?desde=AAAA-MM-DD&hasta=AAAA-MM-DD"""
        qs = MovimientoInventario.objects.filter(
            tipo=MovimientoInventario.Tipo.MERMA,
        ).select_related("insumo", "usuario")
        try:
            desde = request.query_params.get("desde")
            hasta = request.query_params.get("hasta")
            if desde:
                inicio_desde, _ = rango_dia_local(date.fromisoformat(desde))
                qs = qs.filter(creado_en__gte=inicio_desde)
            if hasta:
                _, fin_hasta = rango_dia_local(date.fromisoformat(hasta))
                qs = qs.filter(creado_en__lt=fin_hasta)
        except ValueError as exc:
            raise serializers.ValidationError({"detail": "Usa fechas con formato AAAA-MM-DD."}) from exc
        return Response(MovimientoInventarioSerializer(qs[:500], many=True).data)
