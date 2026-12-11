"""Vistas de ventas online, sincronización offline y comandas de cocina."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from ..domain import dia_ya_cerrado
from ..models import DetalleVenta, MovimientoInventario, PagoVenta, Pedido, Producto, Venta
from ..permissions import PermisoVentas, PuedeLeerComanda, PuedeRegistrarComanda
from ..serializers import (
    SyncVentaItemSerializer,
    SyncVentasSerializer,
    VentaSerializer,
    normalizar_fecha_sync,
    validar_descuento,
    validar_entrega_y_cobro,
)
from ..services_caja import recalcular_caja_si_existe
from ..services_inventario import (
    descontar_inventario,
    resolver_anulacion,
    seleccion_para_venta,
)
from ..services_pedidos import reembolsar_venta_webpay
from ..turnos import recalcular_turnos_en
from .comun import motivo_validacion


class VentaViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Ventas del local.
    - POST: cajero y admin (registro rápido / online).
    - GET: cajero ve las propias; admin ve el historial completo.
    - PATCH (anular): solo administrador.
    - Sin DELETE: las ventas se anulan para conservar auditoría.
    """

    serializer_class = VentaSerializer
    permission_classes = [PermisoVentas]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    queryset = Venta.objects.select_related("cajero").prefetch_related("detalles__producto", "pagos")

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not (
            getattr(user, "es_administrador", False)
            or getattr(user, "es_copropietario", False)
        ):
            qs = qs.filter(cajero=user)
        return qs

    def perform_create(self, serializer):
        serializer.save()

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        """
        Anulación de venta (solo Administrador).
        Body esperado: {"estado": "anulada", "destino": "merma" | "devolucion"}
        - merma: se preparó; lo descontado queda registrado como pérdida.
        - devolucion: no se preparó; se devuelve exactamente lo descontado.
        Si el día ya tenía cierre, se recalculan los totales de esa caja.
        """
        venta = self.get_object()
        venta = Venta.objects.select_for_update().get(pk=venta.pk)

        if request.data.get("estado") != Venta.Estado.ANULADA:
            return Response(
                {"detail": "Solo se permite cambiar el estado a 'anulada'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if venta.estado == Venta.Estado.ANULADA:
            return Response(
                {"detail": "La venta ya está anulada."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        destino = request.data.get("destino") or ""
        if destino and destino not in Venta.DestinoAnulacion.values:
            return Response({"destino": "Opción no válida."}, status=status.HTTP_400_BAD_REQUEST)
        consumos = venta.movimientos_inventario.filter(
            tipo=MovimientoInventario.Tipo.CONSUMO, resuelto=False,
        )
        hubo_consumo = consumos.exists()
        if hubo_consumo and not destino:
            return Response(
                {"destino": "Indica si se preparó (merma) o si se devuelve al inventario."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        resolver_anulacion(
            venta.movimientos_inventario.all(),
            destino,
            request.user,
            nota=f"Venta #{venta.pk} anulada",
        )
        venta.estado = Venta.Estado.ANULADA
        venta.anulacion_inventario = destino
        venta.save(update_fields=["estado", "anulacion_inventario"])
        pedido = getattr(venta, "pedido_web", None)
        if pedido is not None and pedido.estado != Pedido.Estado.CANCELADO:
            pedido.estado = Pedido.Estado.CANCELADO
            pedido.motivo_cancelacion = Pedido.MotivoCancelacion.OTRO
            pedido.cancelado_por = request.user
            pedido.cancelado_en = timezone.now()
            pedido.save(
                update_fields=[
                    "estado", "motivo_cancelacion", "cancelado_por", "cancelado_en", "actualizado_en",
                ]
            )
        if venta.metodo_pago == Venta.MetodoPago.WEBPAY:
            # Al final: si Transbank rechaza la devolución, se revierte la anulación completa.
            reembolsar_venta_webpay(venta)
        recalcular_caja_si_existe(venta.fecha_hora)

        datos = VentaSerializer(venta, context={"request": request}).data
        if not hubo_consumo:
            datos["aviso_inventario"] = (
                "Esta venta no descontó inventario (sin receta o sin stock registrado), "
                "así que no hay merma ni devolución que registrar."
            )
        return Response(datos)

    def update(self, request, *args, **kwargs):
        if kwargs.get("partial"):
            return self.partial_update(request, *args, **kwargs)
        return Response(
            {"detail": 'Use PATCH con {"estado": "anulada"} para anular.'},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class SyncVentasView(APIView):
    """
    Endpoint crítico de operatividad offline.
    La PWA guarda ventas en IndexedDB sin internet y, al recuperar señal,
    envía el lote a POST /api/sync-ventas/.
    Garantías:
    - Cada venta del lote en su propia transaction.atomic.
    - Una inválida va a "rechazadas" y no bloquea las demás.
    - Idempotencia: client_uuid ya existentes se omiten (no duplican).
    - Permisos: cajero y administrador autenticados (JWT).
    """

    permission_classes = [PermisoVentas]

    def post(self, request, *args, **kwargs):
        serializer = SyncVentasSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ventas_data = serializer.validated_data["ventas"]
        resultado = self._procesar_lote(request.user, ventas_data)
        return Response(resultado, status=status.HTTP_201_CREATED)

    def _procesar_lote(self, usuario, ventas_data):
        # Validar cada ítem por separado (rechazo parcial).
        items_ok = []
        rechazadas = []
        for raw in ventas_data:
            item_ser = SyncVentaItemSerializer(data=raw)
            if not item_ser.is_valid():
                uid = str(raw.get("client_uuid") or "?")
                rechazadas.append({"client_uuid": uid, "motivo": motivo_validacion(item_ser.errors)})
                continue
            items_ok.append(item_ser.validated_data)

        uuids = [item["client_uuid"] for item in items_ok]
        existentes = set(
            Venta.objects.filter(client_uuid__in=uuids).values_list("client_uuid", flat=True)
        )
        pendientes = [item for item in items_ok if item["client_uuid"] not in existentes]
        omitidas = [str(item["client_uuid"]) for item in items_ok if item["client_uuid"] in existentes]

        if not pendientes and not rechazadas:
            return {
                "creadas": [],
                "omitidas_idempotentes": omitidas,
                "rechazadas": [],
                "mensaje": "Todas las ventas del lote ya estaban sincronizadas.",
            }

        producto_ids = {det["producto"].pk for item in pendientes for det in item["detalles"]}
        productos = {p.pk: p for p in Producto.objects.filter(pk__in=producto_ids)}

        creadas = []
        for item in pendientes:
            uuid_str = str(item["client_uuid"])
            try:
                with transaction.atomic():
                    zona = item.get("zona_delivery")
                    if item["tipo_entrega"] == Venta.TipoEntrega.DELIVERY and zona is not None:
                        cobro = zona.precio
                    else:
                        cobro = item.get("cobro_delivery") or Decimal("0.00")

                    validar_entrega_y_cobro(item["tipo_entrega"], cobro)
                    try:
                        fecha = normalizar_fecha_sync(item.get("fecha_hora"))
                    except serializers.ValidationError as exc:
                        raise serializers.ValidationError(exc.detail) from exc

                    if dia_ya_cerrado(fecha):
                        raise serializers.ValidationError(
                            {"detail": "No se pueden registrar ventas: la caja del día ya está cerrada."}
                        )

                    for det in item["detalles"]:
                        producto = productos.get(det["producto"].pk)
                        if producto is None:
                            raise serializers.ValidationError(
                                {"detalles": f"Producto id={det['producto'].pk} no existe."}
                            )
                        if producto.estado != Producto.Estado.ACTIVO:
                            raise serializers.ValidationError(
                                {"detalles": f"Producto '{producto.nombre}' está inactivo."}
                            )
                        if not producto.promocion_vigente(fecha):
                            raise serializers.ValidationError(
                                {"detalles": f"La promoción «{producto.nombre}» no estaba vigente al registrar la venta."}
                            )

                    pagos_data = item.get("pagos")
                    metodo_pago_legacy = item.get("metodo_pago")
                    metodo_venta = (
                        VentaSerializer._metodo_legacy_desde_pagos(pagos_data)
                        if pagos_data
                        else metodo_pago_legacy
                    )

                    descuento_solicitado = item.get("descuento") or Decimal("0.00")
                    if descuento_solicitado > 0 and not getattr(usuario, "es_administrador", False):
                        raise serializers.ValidationError(
                            {"descuento": "Solo el Administrador puede aplicar descuentos en ventas."}
                        )

                    venta = Venta.objects.create(
                        client_uuid=item["client_uuid"],
                        cajero=usuario,
                        fecha_hora=fecha,
                        metodo_pago=metodo_venta,
                        tipo_entrega=item["tipo_entrega"],
                        cobro_delivery=cobro,
                        descuento=descuento_solicitado,
                        estado=Venta.Estado.COMPLETADA,
                        notas=item.get("notas") or "",
                        total=Decimal("0.00"),
                    )

                    total_detalles = Decimal("0.00")
                    for det in item["detalles"]:
                        producto = productos[det["producto"].pk]
                        cantidad = det["cantidad"]
                        subtotal = (producto.precio * cantidad).quantize(Decimal("0.01"))
                        DetalleVenta.objects.create(
                            venta=venta,
                            producto=producto,
                            cantidad=cantidad,
                            subtotal=subtotal,
                            notas=det.get("notas") or "",
                            seleccion_receta=seleccion_para_venta(producto, det.get("seleccion_receta", {})),
                        )
                        total_detalles += subtotal

                    descuento = validar_descuento(item.get("descuento"), total_detalles)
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
                    recalcular_turnos_en(fecha)

                    creadas.append({"id": venta.id, "client_uuid": uuid_str, "total": str(venta.total)})
            except IntegrityError:
                omitidas.append(uuid_str)
            except serializers.ValidationError as exc:
                rechazadas.append({"client_uuid": uuid_str, "motivo": motivo_validacion(exc)})

        partes = [f"Sincronizadas {len(creadas)} venta(s)."]
        if rechazadas:
            partes.append(f"{len(rechazadas)} rechazada(s).")

        return {
            "creadas": creadas,
            "omitidas_idempotentes": omitidas,
            "rechazadas": rechazadas,
            "mensaje": " ".join(partes),
        }


class ComandaCreateView(APIView):
    """Registra el pedido de atención. La comanda es la lectura de esa misma venta."""

    permission_classes = [PuedeRegistrarComanda]

    def post(self, request):
        modalidad = request.data.get("modalidad")
        lineas = request.data.get("lineas")
        if modalidad not in (Venta.TipoEntrega.RETIRO, Venta.TipoEntrega.DELIVERY):
            return Response(
                {"modalidad": "La modalidad debe ser retiro o delivery."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not isinstance(lineas, list) or not lineas:
            return Response(
                {"lineas": "El pedido debe incluir al menos una línea."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        payload = {
            "metodo_pago": Venta.MetodoPago.EFECTIVO,
            "tipo_entrega": modalidad,
            "cobro_delivery": "0",
            "detalles": [
                {
                    "producto": linea.get("producto"),
                    "cantidad": linea.get("cantidad"),
                    "notas": linea.get("observacion") or "",
                }
                for linea in lineas
            ],
        }
        if modalidad == Venta.TipoEntrega.DELIVERY and request.data.get("zona_delivery") is not None:
            payload["zona_delivery"] = request.data.get("zona_delivery")
        serializer = VentaSerializer(data=payload, context={"request": request})
        serializer.is_valid(raise_exception=True)
        venta = serializer.save()
        return Response({"id": venta.id}, status=status.HTTP_201_CREATED)


class ComandaDetailView(APIView):
    """Consulta de cocina. No incluye teléfono ni dirección."""

    permission_classes = [PuedeLeerComanda]

    def get(self, request, pk):
        venta = Venta.objects.prefetch_related("detalles__producto").filter(pk=pk).first()
        if venta is None:
            return Response(
                {"detail": "No existe esa comanda."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {
                "id": venta.id,
                "modalidad": venta.tipo_entrega,
                "lineas": [
                    {
                        "producto": detalle.producto.nombre,
                        "cantidad": detalle.cantidad,
                        "observacion": detalle.notas,
                    }
                    for detalle in venta.detalles.all()
                ],
            }
        )
