"""
Rutas de la app POS — El Tenedor.
"""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BitacoraListView,
    CajaDiariaViewSet,
    CartaView,
    ComandaCreateView,
    ComandaDetailView,
    EgresoViewSet,
    GastoViewSet,
    HorarioPedidosConfigView,
    HorarioPedidosView,
    InventarioViewSet,
    MeView,
    PedidoRetornoView,
    PedidoViewSet,
    ProductoViewSet,
    ReporteDiarioView,
    SyncVentasView,
    VentaViewSet,
    ZonaDeliveryViewSet,
    ZonasDeliveryPublicasView,
)
from .turnos import TurnoCajaViewSet
from .usuarios import UsuarioViewSet

router = DefaultRouter()
router.register(r"productos", ProductoViewSet, basename="producto")
router.register(r"inventario", InventarioViewSet, basename="inventario")
router.register(r"ventas", VentaViewSet, basename="venta")
router.register(r"egresos", EgresoViewSet, basename="egreso")
router.register(r"gastos", GastoViewSet, basename="gasto")
router.register(r"caja-diaria", CajaDiariaViewSet, basename="caja-diaria")
router.register(r"turnos", TurnoCajaViewSet, basename="turno")
router.register(r"pedidos", PedidoViewSet, basename="pedido")
router.register(r"zonas-delivery", ZonaDeliveryViewSet, basename="zona-delivery")
router.register(r"usuarios", UsuarioViewSet, basename="usuario")

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("carta/", CartaView.as_view(), name="carta"),
    path("horario-pedidos/", HorarioPedidosView.as_view(), name="horario-pedidos"),
    path(
        "horario-pedidos/config/",
        HorarioPedidosConfigView.as_view(),
        name="horario-pedidos-config",
    ),
    path(
        "zonas-delivery/publicas/",
        ZonasDeliveryPublicasView.as_view(),
        name="zonas-delivery-publicas",
    ),
    # Retorno Webpay antes del router (no debe interpretarse como pk).
    path("pedidos/retorno/", PedidoRetornoView.as_view(), name="pedido-retorno"),
    # Sync offline: recibe un array de ventas guardadas en IndexedDB.
    path("sync-ventas/", SyncVentasView.as_view(), name="sync-ventas"),
    path("reportes/diario/", ReporteDiarioView.as_view(), name="reporte-diario"),
    path("comandas/", ComandaCreateView.as_view(), name="comanda-create"),
    path("comandas/<int:pk>/", ComandaDetailView.as_view(), name="comanda-detail"),
    path("bitacora/", BitacoraListView.as_view(), name="bitacora"),
    path("", include(router.urls)),
]
