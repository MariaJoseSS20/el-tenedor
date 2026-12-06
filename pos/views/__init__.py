"""
Vistas API — El Tenedor.

Paquete modularizado por dominio con re-exports para compatibilidad de imports
(incluyendo `pos.urls` y mocks en tests).
"""

from ..horario_pedidos import estado_pedidos_web, pedidos_web_abiertos
from ..services_caja import recalcular_caja_si_existe, recalcular_gastos_caja_si_existe
from .caja import CajaDiariaViewSet, EgresoViewSet, GastoViewSet
from .comun import BitacoraListView, MeView
from .inventario import InventarioViewSet
from .pedidos import (
    HorarioPedidosConfigView,
    HorarioPedidosView,
    PedidoRetornoView,
    PedidosAnonThrottle,
    PedidoViewSet,
    ZonaDeliveryViewSet,
    ZonasDeliveryPublicasView,
)
from .productos import CartaPagination, CartaView, ProductoViewSet
from .reportes import ReporteDiarioView
from .ventas import ComandaCreateView, ComandaDetailView, SyncVentasView, VentaViewSet

__all__ = [
    "estado_pedidos_web",
    "pedidos_web_abiertos",
    "recalcular_caja_si_existe",
    "recalcular_gastos_caja_si_existe",
    "MeView",
    "BitacoraListView",
    "CartaPagination",
    "ProductoViewSet",
    "CartaView",
    "InventarioViewSet",
    "VentaViewSet",
    "SyncVentasView",
    "ComandaCreateView",
    "ComandaDetailView",
    "CajaDiariaViewSet",
    "EgresoViewSet",
    "GastoViewSet",
    "ReporteDiarioView",
    "PedidosAnonThrottle",
    "ZonaDeliveryViewSet",
    "ZonasDeliveryPublicasView",
    "HorarioPedidosView",
    "HorarioPedidosConfigView",
    "PedidoRetornoView",
    "PedidoViewSet",
]
