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
