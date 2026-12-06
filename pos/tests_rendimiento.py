"""
Tests de rendimiento y prevención de consultas N+1 — El Tenedor.
"""

from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from .models import Inventario, PagoVenta, Producto, Venta
from .tests import BaseAPITest


class RendimientoQueriesTests(BaseAPITest):
    def test_listado_ventas_no_genera_n_mas_1_por_pagos(self):
        self.auth(self.admin)
        for i in range(8):
            venta = Venta.objects.create(
                cajero=self.cajero,
                metodo_pago=Venta.MetodoPago.TARJETA,
                tipo_entrega=Venta.TipoEntrega.RETIRO,
                total=Decimal("5000.00"),
            )
            PagoVenta.objects.create(
                venta=venta,
                metodo=PagoVenta.MetodoPago.DEBITO,
                monto=Decimal("5000.00"),
            )

        with CaptureQueriesContext(connection) as ctx:
            r = self.client.get("/api/ventas/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(len(r.data["results"]), 8)
        # Paginación (count + select ventas) + prefetch detalles + prefetch pagos <= 6 queries
        self.assertLessEqual(
            len(ctx),
            6,
            f"Se esperaban <=6 queries en /api/ventas/, hubo {len(ctx)}",
        )

    def test_listado_productos_no_genera_n_mas_1_por_bebestibles_y_salsas(self):
        self.auth(self.admin)
        for i in range(10):
            prod = Producto.objects.create(
                nombre=f"Bebida {i}",
                precio=Decimal("1500.00"),
                categoria=Producto.Categoria.BEBESTIBLES,
            )
            if i % 2 == 0:
                Inventario.objects.create(
                    nombre=f"Stock Bebida {i}",
                    categoria="bebestibles",
                    cantidad=12,
                    producto_stock=prod,
                )

        with CaptureQueriesContext(connection) as ctx:
            r = self.client.get("/api/productos/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(r.data["results"]), 10)
        # Sin N+1: count + productos + prefetch recetas + 1 query de stock vinculado <= 6 queries
        self.assertLessEqual(
            len(ctx),
            6,
            f"Se esperaban <=6 queries en /api/productos/, hubo {len(ctx)}",
        )

    def test_listado_pedidos_no_genera_n_mas_1_por_faltantes(self):
        from pos.models import DetallePedido, IngredienteReceta, Pedido

        insumo = Inventario.objects.create(nombre="Arroz", peso_kg=Decimal("0.050"), es_insumo=True)
        IngredienteReceta.objects.create(producto=self.producto, insumo=insumo, peso_kg=Decimal("0.100"))

        for i in range(10):
            ped = Pedido.objects.create(
                nombre_cliente=f"Cliente {i}",
                telefono="+56912345678",
                tipo_entrega=Venta.TipoEntrega.RETIRO,
                estado=Pedido.Estado.EN_TIENDA,
                metodo_pago=Pedido.MetodoPago.TIENDA,
                buy_order=f"TESTORD{i:05d}",
                total=Decimal("5000.00"),
            )
            DetallePedido.objects.create(
                pedido=ped,
                producto=self.producto,
                cantidad=1,
                subtotal=Decimal("5000.00"),
            )

        self.auth(self.admin)
        with CaptureQueriesContext(connection) as ctx:
            r = self.client.get("/api/pedidos/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(len(r.data["results"]), 10)
        self.assertTrue(all(len(p["faltantes"]) == 1 for p in r.data["results"]))
        # Antes eran ~70+ queries para 10 pedidos; en bloque debe mantenerse <= 15
        self.assertLessEqual(
            len(ctx),
            15,
            f"Se esperaban <=15 queries en /api/pedidos/, hubo {len(ctx)}",
        )

