"""
Serializers DRF — El Tenedor.

Paquete modularizado por dominio con re-exports para compatibilidad de imports.
"""

from ..domain import USUARIO_PEDIDOS_WEB, dia_ya_cerrado
from .caja import (
    CajaDiariaCierreSerializer,
    CajaDiariaSerializer,
    EgresoSerializer,
    GastoSerializer,
)
from .comun import (
    CustomUserSerializer,
    GrupoPromocionSerializer,
    SeleccionRecetaBaseSerializer,
    SeleccionRecetaSerializer,
    UnidadPromocionSerializer,
    normalizar_fecha_sync,
    validar_descuento,
    validar_entrega_y_cobro,
)
from .inventario import (
    IngredientePreparacionSerializer,
    IngredienteRecetaSerializer,
    InventarioSerializer,
    MovimientoInventarioSerializer,
    MovimientoManualSerializer,
    PorcionArmableSerializer,
    descuenta_por_porcion,
    estado_inventario_producto,
    necesita_receta,
    nombre_salsa_liquida,
)
from .pedidos import (
    DetallePedidoCreateSerializer,
    DetallePedidoSerializer,
    HorarioPedidosWebSerializer,
    PedidoCreateSerializer,
    PedidoSerializer,
    ZonaDeliveryPublicaSerializer,
    ZonaDeliverySerializer,
)
from .productos import (
    CartaProductoSerializer,
    OpcionesRecetaSerializer,
    ProductoSerializer,
)
from .ventas import (
    DetalleVentaSerializer,
    PagoVentaSerializer,
    SyncVentaItemSerializer,
    SyncVentasSerializer,
    VentaSerializer,
)

__all__ = [
    "USUARIO_PEDIDOS_WEB",
    "dia_ya_cerrado",
    "validar_entrega_y_cobro",
    "normalizar_fecha_sync",
    "validar_descuento",
    "CustomUserSerializer",
    "SeleccionRecetaBaseSerializer",
    "UnidadPromocionSerializer",
    "SeleccionRecetaSerializer",
    "GrupoPromocionSerializer",
    "IngredienteRecetaSerializer",
    "IngredientePreparacionSerializer",
    "PorcionArmableSerializer",
    "MovimientoInventarioSerializer",
    "MovimientoManualSerializer",
    "nombre_salsa_liquida",
    "descuenta_por_porcion",
    "necesita_receta",
    "estado_inventario_producto",
    "InventarioSerializer",
    "OpcionesRecetaSerializer",
    "ProductoSerializer",
    "CartaProductoSerializer",
    "DetalleVentaSerializer",
    "PagoVentaSerializer",
    "VentaSerializer",
    "SyncVentaItemSerializer",
    "SyncVentasSerializer",
    "CajaDiariaSerializer",
    "EgresoSerializer",
    "GastoSerializer",
    "CajaDiariaCierreSerializer",
    "HorarioPedidosWebSerializer",
    "ZonaDeliverySerializer",
    "ZonaDeliveryPublicaSerializer",
    "DetallePedidoSerializer",
    "DetallePedidoCreateSerializer",
    "PedidoSerializer",
    "PedidoCreateSerializer",
]
