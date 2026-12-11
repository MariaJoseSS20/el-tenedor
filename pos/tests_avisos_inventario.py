"""
Avisos de inventario: ventas de productos sin receta o con insumos sin stock.

La venta nunca se bloquea: se guarda, se avisa y queda en el historial
«Ventas sin stock» (/api/inventario/sin-stock/).
"""

import uuid
from decimal import Decimal

from rest_framework import status

from pos.models import IngredienteReceta, Inventario, MovimientoInventario, Producto, Venta
from pos.tests import BaseAPITest


class AvisosInventarioTests(BaseAPITest):
    def vender(self, producto, cantidad=1):
        return self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": producto.pk, "cantidad": cantidad}],
        }, format="json")

    def con_receta(self, insumo, gramos="0.150"):
        producto = Producto.objects.create(
            nombre="Roll Salmón", precio=Decimal("6000.00"), categoria=Producto.Categoria.SUSHI,
        )
        IngredienteReceta.objects.create(producto=producto, insumo=insumo, peso_kg=gramos)
        return producto

    def test_producto_sin_receta_se_vende_y_avisa(self):
        self.auth(self.cajero)
        r = self.vender(self.producto)  # «Roll Test» no tiene receta
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(len(r.data["avisos_inventario"]), 1)
        aviso = r.data["avisos_inventario"][0]
        self.assertEqual(aviso["tipo"], "sin_descuento")
        self.assertEqual(aviso["producto"], "Roll Test")
        self.assertIn("Sin receta", aviso["motivo"])
        self.assertFalse(MovimientoInventario.objects.exists())

    def test_insumo_sin_existencia_queda_en_negativo_y_avisa(self):
        salmon = Inventario.objects.create(nombre="Salmón")  # nunca contado
        producto = self.con_receta(salmon)
        self.auth(self.cajero)
        r = self.vender(producto)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        salmon.refresh_from_db()
        self.assertEqual(salmon.peso_kg, Decimal("-0.150"))
        self.assertEqual(r.data["avisos_inventario"], [{
            "tipo": "sin_stock", "insumo": "Salmón", "unidad": "kg",
            "disponible": "0", "falta": "0.150", "sin_registro": True,
        }])

    def test_stock_insuficiente_avisa_cuanto_falto(self):
        salmon = Inventario.objects.create(nombre="Salmón", peso_kg="0.100")
        producto = self.con_receta(salmon)
        self.auth(self.cajero)
        r = self.vender(producto)
        aviso = r.data["avisos_inventario"][0]
        self.assertEqual(aviso["tipo"], "sin_stock")
        self.assertEqual(Decimal(aviso["falta"]), Decimal("0.050"))
        self.assertFalse(aviso["sin_registro"])
        salmon.refresh_from_db()
        self.assertEqual(salmon.peso_kg, Decimal("-0.050"))

    def test_con_stock_suficiente_no_hay_avisos(self):
        salmon = Inventario.objects.create(nombre="Salmón", peso_kg="1.000")
        producto = self.con_receta(salmon)
        self.auth(self.cajero)
        r = self.vender(producto)
        self.assertEqual(r.data["avisos_inventario"], [])
        self.assertEqual(Venta.objects.get(pk=r.data["id"]).avisos_inventario, [])

    def test_venta_sin_internet_tambien_guarda_avisos(self):
        self.auth(self.cajero)
        lote = [{
            "client_uuid": str(uuid.uuid4()), "metodo_pago": "efectivo",
            "tipo_entrega": "retiro", "detalles": [{"producto": self.producto.pk, "cantidad": 1}],
        }]
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        venta = Venta.objects.get()
        self.assertEqual(venta.avisos_inventario[0]["tipo"], "sin_descuento")

    def test_historial_sin_stock_lista_solo_ventas_con_avisos(self):
        salmon = Inventario.objects.create(nombre="Salmón", peso_kg="1.000")
        con_stock = self.con_receta(salmon)
        self.auth(self.cajero)
        fantasma = self.vender(self.producto).data["id"]
        self.vender(con_stock)

        self.auth(self.admin)
        r = self.client.get("/api/inventario/sin-stock/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual([(item["origen"], item["id"]) for item in r.data], [("venta", fantasma)])
        self.assertEqual(r.data[0]["usuario"], self.cajero.username)
        self.assertEqual(r.data[0]["avisos"][0]["producto"], "Roll Test")

        r = self.client.get("/api/inventario/sin-stock/?desde=no-es-fecha")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cajero_no_ve_historial_sin_stock(self):
        self.auth(self.cajero)
        r = self.client.get("/api/inventario/sin-stock/")
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_anular_venta_que_no_desconto_avisa(self):
        self.auth(self.cajero)
        venta_id = self.vender(self.producto).data["id"]
        self.auth(self.admin)
        r = self.client.patch(
            f"/api/ventas/{venta_id}/", {"estado": "anulada", "destino": "merma"}, format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data["estado"], "anulada")
        self.assertIn("no descontó inventario", r.data["aviso_inventario"])
        self.assertFalse(MovimientoInventario.objects.filter(tipo="merma").exists())

    def test_anular_venta_que_desconto_no_trae_aviso(self):
        salmon = Inventario.objects.create(nombre="Salmón", peso_kg="1.000")
        producto = self.con_receta(salmon)
        self.auth(self.cajero)
        venta_id = self.vender(producto).data["id"]
        self.auth(self.admin)
        r = self.client.patch(
            f"/api/ventas/{venta_id}/", {"estado": "anulada", "destino": "merma"}, format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertNotIn("aviso_inventario", r.data)
        self.assertTrue(MovimientoInventario.objects.filter(tipo="merma").exists())
