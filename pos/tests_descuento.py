"""
Tests del descuento por monto exacto en la venta.
Se ejecutan junto con el resto: python manage.py test pos
"""

import uuid
from decimal import Decimal

from rest_framework import status

from pos.models import PagoVenta, Venta
from pos.tests import BaseAPITest


class DescuentoVentaTests(BaseAPITest):
    def crear(self, descuento=None, cantidad=2, pagos=None, metodo="efectivo", usuario=None):
        """Venta del producto de prueba ($5.000 c/u)."""
        self.auth(usuario or self.admin)
        data = {
            "metodo_pago": metodo,
            "tipo_entrega": "retiro",
            "cobro_delivery": "0",
            "detalles": [{"producto": self.producto.id, "cantidad": cantidad}],
        }
        if descuento is not None:
            data["descuento"] = descuento
        if pagos is not None:
            data["pagos"] = pagos
        return self.client.post("/api/ventas/", data, format="json")

    def test_sin_descuento_no_cambia_nada(self):
        r = self.crear(usuario=self.cajero)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(Decimal(r.data["descuento"]), Decimal("0.00"))
        self.assertEqual(Decimal(r.data["total"]), Decimal("10000.00"))

    def test_cajero_no_puede_aplicar_descuento(self):
        r = self.crear(
            descuento="1500",
            pagos=[{"metodo": "efectivo", "monto": "8500"}],
            usuario=self.cajero,
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN, r.data)
        self.assertEqual(Venta.objects.count(), 0)

    def test_descuento_exacto_rebaja_el_total(self):
        r = self.crear(
            descuento="1500",
            pagos=[{"metodo": "efectivo", "monto": "8500"}],
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(Decimal(r.data["descuento"]), Decimal("1500.00"))
        self.assertEqual(Decimal(r.data["total"]), Decimal("8500.00"))
        venta = Venta.objects.get(pk=r.data["id"])
        self.assertEqual(venta.descuento, Decimal("1500.00"))
        self.assertEqual(
            PagoVenta.objects.get(venta=venta).monto, Decimal("8500.00")
        )

    def test_pagos_deben_cuadrar_con_total_descontado(self):
        r = self.crear(
            descuento="1500",
            pagos=[{"metodo": "efectivo", "monto": "10000"}],
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Venta.objects.count(), 0)

    def test_descuento_negativo_rechazado(self):
        r = self.crear(descuento="-100")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Venta.objects.count(), 0)

    def test_descuento_igual_o_mayor_al_total_rechazado(self):
        for monto in ("10000", "12000"):
            r = self.crear(descuento=monto)
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, monto)
        self.assertEqual(Venta.objects.count(), 0)

    def test_cierre_de_caja_usa_total_con_descuento(self):
        self.crear(descuento="1000", pagos=[{"metodo": "efectivo", "monto": "9000"}])
        self.auth(self.admin)
        r = self.client.get("/api/caja-diaria/preview/")
        self.assertEqual(r.data["total_efectivo"], Decimal("9000.00"))

    def test_venta_offline_con_descuento_solo_admin(self):
        self.auth(self.admin)
        lote = [
            {
                "client_uuid": str(uuid.uuid4()),
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "descuento": "500",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            {
                "client_uuid": str(uuid.uuid4()),
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "descuento": "9000",  # mayor que $5.000: se rechaza
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
        ]
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(len(r.data["creadas"]), 1)
        self.assertEqual(len(r.data["rechazadas"]), 1)
        venta = Venta.objects.get()
        self.assertEqual(venta.descuento, Decimal("500.00"))
        self.assertEqual(venta.total, Decimal("4500.00"))

    def test_venta_offline_cajero_con_descuento_rechazada(self):
        self.auth(self.cajero)
        lote = [
            {
                "client_uuid": str(uuid.uuid4()),
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "descuento": "500",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
        ]
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(len(r.data["creadas"]), 0)
        self.assertEqual(len(r.data["rechazadas"]), 1)
        self.assertEqual(Venta.objects.count(), 0)
