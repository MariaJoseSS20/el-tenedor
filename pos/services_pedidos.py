"""
Servicios de pedidos web: creación, confirmación Webpay, aceptación por el
Administrador, cancelación y venta asociada.

Flujo: el cliente pide → queda "por aceptar" (pagado con Webpay o por pagar en
tienda) → el Administrador lo acepta (se descuenta el inventario, aunque quede
en negativo) o lo cancela (si pagó con Webpay, se devuelve el dinero).
Un pedido web nunca se acepta automáticamente.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .services_inventario import (
    descontar_inventario,
    descontar_inventario_pedido,
    resolver_anulacion,
)
from .models import CustomUser, DetallePedido, DetalleVenta, Pedido, Venta
from .domain import USUARIO_PEDIDOS_WEB, dia_ya_cerrado
from . import webpay


def usuario_pedidos_web() -> CustomUser:
    user, created = CustomUser.objects.get_or_create(
        username=USUARIO_PEDIDOS_WEB,
        defaults={
            "rol": CustomUser.Rol.CAJERO,
            "is_active": True,
            "first_name": "Pedidos",
            "last_name": "Web",
        },
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    return user


def generar_buy_order() -> str:
    """Orden de compra única, máximo 26 caracteres (límite Webpay)."""
    return f"P{uuid.uuid4().hex[:24]}"


def notas_pedido_para_venta(pedido: Pedido) -> str:
    parts = [
        f"Cliente: {pedido.nombre_cliente}",
        f"Tel: {pedido.telefono}",
    ]
    if pedido.tipo_entrega == Venta.TipoEntrega.DELIVERY and pedido.zona_nombre:
        cobertura = f" ({pedido.zona_descripcion})" if pedido.zona_descripcion else ""
        parts.append(f"Zona: {pedido.zona_nombre}{cobertura}")
    if pedido.tipo_entrega == Venta.TipoEntrega.DELIVERY and pedido.direccion:
        parts.append(f"Dirección: {pedido.direccion}")
    if pedido.notas:
        parts.append(pedido.notas)
    parts.append(
        "Pago en tienda"
        if pedido.metodo_pago == Pedido.MetodoPago.TIENDA
        else "Pagado con Webpay"
    )
    return " || ".join(parts)


@transaction.atomic
def crear_pedido_desde_payload(validated_data: dict) -> Pedido:
    productos = validated_data.pop("_productos")
    detalles_data = validated_data.pop("detalles")
    cobro = validated_data.pop("_cobro_delivery", Decimal("0.00"))
    zona = validated_data.pop("zona_delivery", None)
    metodo = validated_data.pop("metodo_pago", Pedido.MetodoPago.WEBPAY)
    estado = (
        Pedido.Estado.EN_TIENDA
        if metodo == Pedido.MetodoPago.TIENDA
        else Pedido.Estado.ESPERANDO_PAGO
    )

    pedido = Pedido.objects.create(
        nombre_cliente=validated_data["nombre_cliente"],
        telefono=validated_data["telefono"],
        tipo_entrega=validated_data["tipo_entrega"],
        direccion=validated_data.get("direccion") or "",
        notas=validated_data.get("notas") or "",
        cobro_delivery=cobro,
        zona_delivery=zona,
        zona_nombre=zona.nombre if zona is not None else "",
        zona_descripcion=zona.descripcion if zona is not None else "",
        total=Decimal("0.00"),
        estado=estado,
        metodo_pago=metodo,
        buy_order=generar_buy_order(),
    )

    total_detalles = Decimal("0.00")
    for item in detalles_data:
        producto = productos[item["producto"].pk]
        cantidad = item["cantidad"]
        subtotal = (producto.precio * cantidad).quantize(Decimal("0.01"))
        DetallePedido.objects.create(
            pedido=pedido,
            producto=producto,
            cantidad=cantidad,
            subtotal=subtotal,
            notas=item.get("notas") or "",
            seleccion_receta=item.get("seleccion_receta", {}),
        )
        total_detalles += subtotal

    pedido.total = total_detalles + cobro
    pedido.save(update_fields=["total"])
    return pedido


def iniciar_pago_webpay(pedido: Pedido, return_url: str) -> dict:
    result = webpay.create_transaction(
        buy_order=pedido.buy_order,
        session_id=str(pedido.pk),
        amount=pedido.total,
        return_url=return_url,
    )
    pedido.webpay_token = result.token
    pedido.save(update_fields=["webpay_token", "actualizado_en"])
    return {"token": result.token, "url": result.url, "pedido_id": pedido.pk}


@transaction.atomic
def crear_venta_desde_pedido(
    pedido: Pedido,
    *,
    metodo_pago: str | None = None,
    cajero: CustomUser | None = None,
    nuevo_estado: str | None = None,
) -> Venta:
    pedido_guardado = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if pedido_guardado.venta_id:
        pedido.venta = pedido_guardado.venta
        pedido.estado = pedido_guardado.estado
        return pedido.venta

    ahora = timezone.now()
    if dia_ya_cerrado(ahora):
        raise serializers.ValidationError(
            {"detail": "La caja del día ya está cerrada; no se puede confirmar el pago."}
        )

    metodo = metodo_pago or (
        Venta.MetodoPago.EFECTIVO
        if pedido.metodo_pago == Pedido.MetodoPago.TIENDA
        else Venta.MetodoPago.WEBPAY
    )

    venta = Venta.objects.create(
        client_uuid=uuid.uuid4(),
        cajero=cajero or usuario_pedidos_web(),
        fecha_hora=ahora,
        metodo_pago=metodo,
        tipo_entrega=pedido.tipo_entrega,
        cobro_delivery=pedido.cobro_delivery,
        estado=Venta.Estado.COMPLETADA,
        notas=notas_pedido_para_venta(pedido),
        total=Decimal("0.00"),
    )

    total_detalles = Decimal("0.00")
    for det in pedido.detalles.select_related("producto"):
        DetalleVenta.objects.create(
            venta=venta,
            producto=det.producto,
            cantidad=det.cantidad,
            subtotal=det.subtotal,
            notas=det.notas or "",
            seleccion_receta=det.seleccion_receta,
        )
        total_detalles += det.subtotal

    venta.total = total_detalles + (pedido.cobro_delivery or Decimal("0.00"))
    venta.save(update_fields=["total"])
    if pedido_guardado.aceptado_en:
        # El inventario se descontó al aceptar: se asocia a la venta.
        pedido_guardado.movimientos_inventario.update(venta=venta)
        if pedido_guardado.avisos_inventario:
            venta.avisos_inventario = pedido_guardado.avisos_inventario
            venta.save(update_fields=["avisos_inventario"])
    else:
        descontar_inventario(venta)
    pedido.venta = venta
    pedido.estado = nuevo_estado or Pedido.Estado.PAGADO
    pedido.save(update_fields=["venta", "estado", "actualizado_en"])
    return venta


def confirmar_pago_autorizado(pedido: Pedido, commit) -> Pedido:
    """
    Webpay autorizó el pago: el pedido queda pagado y POR ACEPTAR.
    No se crea la venta ni se descuenta inventario hasta que el Administrador acepte.
    Idempotente: si ya estaba pagado (o más adelante en el flujo), no cambia nada.
    """
    if pedido.estado in (
        Pedido.Estado.PAGADO,
        Pedido.Estado.ACEPTADO,
        Pedido.Estado.RECIBIDO,
    ):
        return pedido

    if pedido.estado != Pedido.Estado.ESPERANDO_PAGO:
        raise serializers.ValidationError(
            {"detail": "El pedido no está esperando confirmación de pago."}
        )

    pedido.authorization_code = commit.authorization_code or pedido.authorization_code
    pedido.estado = Pedido.Estado.PAGADO
    pedido.save(update_fields=["authorization_code", "estado", "actualizado_en"])
    return pedido


@transaction.atomic
def aceptar_pedido(pedido: Pedido, usuario: CustomUser) -> Pedido:
    """
    El Administrador acepta el pedido. Se descuenta el inventario aunque falte
    stock (puede quedar en negativo). Si se pagó con Webpay se crea la venta.
    """
    pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if pedido.estado not in Pedido.POR_ACEPTAR:
        raise serializers.ValidationError(
            {"detail": "Este pedido ya no está esperando aceptación."}
        )
    ahora = timezone.now()
    pedido.aceptado_por = usuario
    pedido.aceptado_en = ahora
    pedido.save(update_fields=["aceptado_por", "aceptado_en", "actualizado_en"])
    descontar_inventario_pedido(pedido, usuario)
    if pedido.metodo_pago == Pedido.MetodoPago.WEBPAY:
        crear_venta_desde_pedido(pedido, nuevo_estado=Pedido.Estado.ACEPTADO)
    else:
        pedido.estado = Pedido.Estado.ACEPTADO
        pedido.save(update_fields=["estado", "actualizado_en"])
    pedido.refresh_from_db()
    return pedido


@transaction.atomic
def cancelar_pedido(
    pedido: Pedido,
    usuario: CustomUser,
    *,
    motivo: str = Pedido.MotivoCancelacion.SIN_STOCK,
    destino: str = "",
) -> Pedido:
    """
    El Administrador cancela un pedido web.
    - Por aceptar: no se tocó el inventario; si pagó con Webpay se devuelve el dinero.
    - Aceptado (aún no entregado): hay que indicar el destino del inventario
      ("merma" si se preparó, "devolucion" si no se alcanzó a preparar).
    """
    pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if pedido.estado not in (*Pedido.POR_ACEPTAR, Pedido.Estado.ACEPTADO):
        raise serializers.ValidationError(
            {"detail": "Solo se pueden cancelar pedidos por aceptar o aceptados sin entregar."}
        )
    if motivo not in Pedido.MotivoCancelacion.values:
        raise serializers.ValidationError({"motivo": "Motivo de cancelación no válido."})
    aceptado = pedido.estado == Pedido.Estado.ACEPTADO
    if aceptado and destino not in Venta.DestinoAnulacion.values:
        raise serializers.ValidationError(
            {"destino": "Indica si el pedido se preparó (merma) o no (devolver al inventario)."}
        )

    if aceptado:
        resolver_anulacion(
            pedido.movimientos_inventario.all(), destino, usuario,
            nota=f"Pedido web #{pedido.pk} cancelado",
        )
        if pedido.venta_id:
            venta = Venta.objects.select_for_update().get(pk=pedido.venta_id)
            venta.estado = Venta.Estado.ANULADA
            venta.anulacion_inventario = destino
            venta.save(update_fields=["estado", "anulacion_inventario"])

    pedido.estado = Pedido.Estado.CANCELADO
    pedido.motivo_cancelacion = motivo
    pedido.cancelado_por = usuario
    pedido.cancelado_en = timezone.now()
    pedido.save(update_fields=[
        "estado", "motivo_cancelacion", "cancelado_por", "cancelado_en", "actualizado_en",
    ])
    # Al final: si Transbank rechaza la devolución, la transacción se revierte
    # y el pedido queda como estaba.
    if pedido.metodo_pago == Pedido.MetodoPago.WEBPAY and pedido.webpay_token:
        reembolsar_pedido_webpay(pedido)
    return pedido


def reembolsar_pedido_webpay(pedido: Pedido) -> None:
    """Devuelve el pago Webpay de un pedido. Lanza ValidationError si falla."""
    _reembolsar(pedido.webpay_token, pedido.total)


def marcar_pedido_rechazado(pedido: Pedido) -> Pedido:
    """Solo un pedido que aún esperaba el pago puede quedar con pago rechazado."""
    if pedido.estado != Pedido.Estado.ESPERANDO_PAGO:
        return pedido
    if pedido.estado != Pedido.Estado.RECHAZADO:
        pedido.estado = Pedido.Estado.RECHAZADO
        pedido.save(update_fields=["estado", "actualizado_en"])
    return pedido


def reembolsar_venta_webpay(venta: Venta) -> None:
    """Pide refund a Transbank. Lanza ValidationError si falla."""
    pedido = getattr(venta, "pedido_web", None)
    if pedido is None or not pedido.webpay_token:
        raise serializers.ValidationError(
            {"detail": "No hay token Webpay asociado a esta venta."}
        )
    _reembolsar(pedido.webpay_token, venta.total)


def _reembolsar(token, monto) -> None:
    try:
        result = webpay.refund_transaction(token, monto)
    except Exception as exc:  # noqa: BLE001 — SDK / red
        raise serializers.ValidationError(
            {"detail": f"Transbank no aceptó el reembolso: {exc}"}
        ) from exc

    # REVERSED o response_code 0 suelen indicar éxito.
    tipo = (result.type or "").upper()
    if result.response_code not in (0, None) and tipo not in (
        "REVERSED",
        "NULLIFIED",
    ):
        raise serializers.ValidationError(
            {
                "detail": (
                    "Transbank rechazó el reembolso "
                    f"(type={result.type}, code={result.response_code})."
                )
            }
        )
