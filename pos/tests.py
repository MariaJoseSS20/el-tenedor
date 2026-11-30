"""
Tests del MVP El Tenedor: roles, ventas, sync offline, anulación y caja.
Sin control de stock (inventario es catálogo 1:1).
"""

import base64
import uuid
from io import BytesIO
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

from PIL import Image

from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from pos.horario_pedidos import MENSAJE_CERRADO, estado_pedidos_web
from pos.models import (
    Bitacora,
    CajaDiaria,
    CustomUser,
    Egreso,
    Gasto,
    Inventario,
    Producto,
    Venta,
    ZonaDelivery,
)


class BaseAPITest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_user(
            username="admin_test",
            password="pass1234",
            rol=CustomUser.Rol.ADMINISTRADOR,
        )
        self.cajero = CustomUser.objects.create_user(
            username="cajero_test",
            password="pass1234",
            rol=CustomUser.Rol.CAJERO,
        )
        self.producto = Producto.objects.create(
            nombre="Roll Test",
            precio=Decimal("5000.00"),
            categoria=Producto.Categoria.SUSHI,
        )

    def auth(self, user):
        self.client.force_authenticate(user=user)


class RolesYVentasTests(BaseAPITest):
    def test_cajero_no_puede_crear_producto(self):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/productos/",
            {
                "nombre": "X",
                "precio": "1000",
                "categoria": "sushi",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_cajero_crea_venta(self):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 2}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(r.data["total"]), Decimal("10000.00"))
        self.assertEqual(r.data["cajero"]["username"], "cajero_test")

    def test_cajero_no_puede_anular(self):
        self.auth(self.cajero)
        venta = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "tarjeta",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        ).data
        r = self.client.patch(
            f"/api/ventas/{venta['id']}/",
            {"estado": "anulada"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_anula_venta(self):
        self.auth(self.cajero)
        venta = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 3}],
            },
            format="json",
        ).data

        self.auth(self.admin)
        r = self.client.patch(
            f"/api/ventas/{venta['id']}/",
            {"estado": "anulada"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["estado"], "anulada")

    def test_no_se_puede_borrar_venta(self):
        self.auth(self.cajero)
        venta = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        ).data

        self.auth(self.admin)
        r = self.client.delete(f"/api/ventas/{venta['id']}/")
        self.assertEqual(r.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(Venta.objects.filter(pk=venta["id"]).exists())

    def test_cantidad_cero_rechazada(self):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 0}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Venta.objects.count(), 0)

    def test_precio_negativo_rechazado(self):
        self.auth(self.admin)
        r = self.client.post(
            "/api/productos/",
            {
                "nombre": "Malo",
                "precio": "-1000",
                "categoria": "agregados",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_precio_cero_rechazado(self):
        self.auth(self.admin)
        r = self.client.post(
            "/api/productos/",
            {
                "nombre": "Gratis",
                "precio": "0",
                "categoria": "agregados",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_fecha_hora_cliente_ignorada_en_venta_online(self):
        self.auth(self.cajero)
        ayer = (timezone.now() - timedelta(days=3)).isoformat()
        antes = timezone.now()
        r = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "fecha_hora": ayer,
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        venta = Venta.objects.get(pk=r.data["id"])
        self.assertGreaterEqual(venta.fecha_hora, antes - timedelta(seconds=5))
        self.assertNotEqual(
            timezone.localtime(venta.fecha_hora).date(),
            (timezone.now() - timedelta(days=3)).date(),
        )


class SyncOfflineTests(BaseAPITest):
    def _lote(self, *cantidades):
        items = []
        for cantidad in cantidades:
            items.append(
                {
                    "client_uuid": str(uuid.uuid4()),
                    "metodo_pago": "efectivo",
                    "tipo_entrega": "retiro",
                    "cobro_delivery": "0",
                    "detalles": [{"producto": self.producto.id, "cantidad": cantidad}],
                }
            )
        return items

    def test_sync_lote_atomico_e_idempotente(self):
        self.auth(self.cajero)
        lote = self._lote(2, 3)
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 2)

        r2 = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r2.data["creadas"]), 0)
        self.assertEqual(len(r2.data["omitidas_idempotentes"]), 2)
        self.assertEqual(Venta.objects.count(), 2)

    def test_sync_producto_inactivo_va_a_rechazadas(self):
        self.producto.estado = Producto.Estado.INACTIVO
        self.producto.save(update_fields=["estado"])
        self.auth(self.cajero)
        lote = self._lote(1)
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 0)
        self.assertEqual(len(r.data["rechazadas"]), 1)
        self.assertEqual(Venta.objects.count(), 0)

    def test_sync_lote_mixto_una_valida_una_inactiva(self):
        inactivo = Producto.objects.create(
            nombre="Inactivo",
            precio=Decimal("1000.00"),
            categoria=Producto.Categoria.AGREGADOS,
            estado=Producto.Estado.INACTIVO,
        )
        self.auth(self.cajero)
        uuid_ok = str(uuid.uuid4())
        uuid_bad = str(uuid.uuid4())
        lote = [
            {
                "client_uuid": uuid_ok,
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            {
                "client_uuid": uuid_bad,
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": inactivo.id, "cantidad": 1}],
            },
        ]
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 1)
        self.assertEqual(r.data["creadas"][0]["client_uuid"], uuid_ok)
        self.assertEqual(len(r.data["rechazadas"]), 1)
        self.assertEqual(r.data["rechazadas"][0]["client_uuid"], uuid_bad)
        self.assertEqual(Venta.objects.count(), 1)

    def test_sync_idempotente_si_uuid_ya_existe(self):
        """Simula carrera: UUID ya insertado antes del create del lote."""
        self.auth(self.cajero)
        client_uuid = str(uuid.uuid4())
        Venta.objects.create(
            client_uuid=client_uuid,
            cajero=self.cajero,
            metodo_pago=Venta.MetodoPago.EFECTIVO,
            tipo_entrega=Venta.TipoEntrega.RETIRO,
            cobro_delivery=Decimal("0.00"),
            total=Decimal("5000.00"),
            estado=Venta.Estado.COMPLETADA,
        )
        lote = [
            {
                "client_uuid": client_uuid,
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            }
        ]
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 0)
        self.assertEqual(len(r.data["omitidas_idempotentes"]), 1)
        self.assertEqual(Venta.objects.count(), 1)

    def test_sync_retiro_con_delivery_rechazado(self):
        self.auth(self.cajero)
        lote = [
            {
                "client_uuid": str(uuid.uuid4()),
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "2500",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            }
        ]
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 0)
        self.assertEqual(len(r.data["rechazadas"]), 1)
        self.assertEqual(Venta.objects.count(), 0)

    def test_sync_fecha_ayer_rechazada(self):
        self.auth(self.cajero)
        ayer = (timezone.now() - timedelta(days=1)).isoformat()
        lote = [
            {
                "client_uuid": str(uuid.uuid4()),
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "fecha_hora": ayer,
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            }
        ]
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 0)
        self.assertEqual(len(r.data["rechazadas"]), 1)

    def test_sync_fecha_futura_rechazada(self):
        self.auth(self.cajero)
        futura = (timezone.now() + timedelta(hours=5)).isoformat()
        lote = [
            {
                "client_uuid": str(uuid.uuid4()),
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "fecha_hora": futura,
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            }
        ]
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 0)
        self.assertEqual(len(r.data["rechazadas"]), 1)


class CajaDiariaTests(BaseAPITest):
    def test_cajero_no_cierra_caja(self):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/caja-diaria/",
            {"fecha": str(timezone.localdate())},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_cierra_caja_calculada(self):
        self.auth(self.cajero)
        self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        )
        ciudad = ZonaDelivery.objects.get(nombre="Ciudad")
        self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "tarjeta",
                "tipo_entrega": "delivery",
                "cobro_delivery": "1",
                "zona_delivery": ciudad.id,
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        )

        self.auth(self.admin)
        fecha = str(timezone.localdate())
        r = self.client.post("/api/caja-diaria/", {"fecha": fecha}, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(r.data["total_efectivo"]), Decimal("5000.00"))
        self.assertEqual(Decimal(r.data["total_tarjetas"]), Decimal("8500.00"))
        self.assertTrue(CajaDiaria.objects.filter(fecha=fecha).exists())

    def test_venta_rechazada_si_caja_del_dia_cerrada(self):
        self.auth(self.admin)
        fecha = timezone.localdate()
        CajaDiaria.objects.create(
            fecha=fecha,
            total_efectivo=Decimal("0.00"),
            total_tarjetas=Decimal("0.00"),
            total_transferencias=Decimal("0.00"),
            usuario_cierre=self.admin,
        )
        self.auth(self.cajero)
        r = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Venta.objects.count(), 0)

    def test_anular_recalcula_caja_cerrada(self):
        self.auth(self.cajero)
        venta = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        ).data

        self.auth(self.admin)
        fecha = str(timezone.localdate())
        self.client.post("/api/caja-diaria/", {"fecha": fecha}, format="json")
        caja = CajaDiaria.objects.get(fecha=fecha)
        self.assertEqual(caja.total_efectivo, Decimal("5000.00"))

        r = self.client.patch(
            f"/api/ventas/{venta['id']}/",
            {"estado": "anulada"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        caja.refresh_from_db()
        self.assertEqual(caja.total_efectivo, Decimal("0.00"))


class InventarioTests(BaseAPITest):
    def test_solo_muestra_insumos_por_peso(self):
        self.auth(self.admin)
        anterior = Inventario.objects.create(nombre="Bandejas", cantidad=10)
        insumo = Inventario.objects.create(nombre="Arroz", peso_kg="2.500")
        listado = self.client.get("/api/inventario/")
        self.assertEqual(listado.status_code, status.HTTP_200_OK)
        self.assertContains(listado, insumo.nombre)
        self.assertNotContains(listado, anterior.nombre)
        self.assertEqual(self.client.get(f"/api/inventario/{anterior.pk}/").status_code, 404)

    def test_peso_es_obligatorio(self):
        self.auth(self.admin)
        resultado = self.client.post("/api/inventario/", {"nombre": "Arroz", "cantidad": 2}, format="json")
        self.assertEqual(resultado.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("peso_kg", resultado.data)

    def test_cajero_no_crea_inventario(self):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/inventario/",
            {"nombre": "Arroz", "peso_kg": "5.000", "notas": ""},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)


    def test_admin_registra_y_actualiza_insumo_por_peso(self):
        self.auth(self.admin)
        crear = self.client.post(
            "/api/inventario/", {"nombre": "Arroz", "peso_kg": "1.250"}, format="json"
        )
        self.assertEqual(crear.status_code, status.HTTP_201_CREATED)
        url = f"/api/inventario/{crear.data['id']}/"
        actualizar = self.client.patch(url, {"peso_kg": "0.375"}, format="json")
        self.assertEqual(actualizar.status_code, status.HTTP_200_OK)
        self.assertEqual(actualizar.data["peso_kg"], "0.375")
        self.assertEqual(self.client.patch(url, {"peso_kg": "-1"}, format="json").status_code, 400)
        self.auth(self.cajero)
        self.assertEqual(self.client.patch(url, {"peso_kg": "1"}, format="json").status_code, 403)


class ImagenProductoTests(BaseAPITest):
    def test_imagen_de_producto_se_muestra_en_carta_y_se_puede_quitar(self):
        self.auth(self.admin)
        url = f"/api/productos/{self.producto.id}/"
        imagen = BytesIO()
        Image.new("RGB", (16, 16)).save(imagen, format="PNG")
        data = "data:image/png;base64," + base64.b64encode(imagen.getvalue()).decode("ascii")
        resultado = self.client.patch(url, {"imagen": data}, format="json")
        self.assertEqual(resultado.status_code, status.HTTP_200_OK)
        guardada = resultado.data["imagen"]
        self.assertTrue(guardada.startswith("data:image/webp;base64,"))

        self.auth(None)
        carta = self.client.get("/api/carta/")
        self.assertEqual(carta.status_code, status.HTTP_200_OK)
        self.assertContains(carta, guardada)

        self.auth(self.admin)
        invalida = self.client.patch(url, {"imagen": "data:image/png;base64,AAAA"}, format="json")
        self.assertEqual(invalida.status_code, status.HTTP_400_BAD_REQUEST)
        quitar = self.client.patch(url, {"imagen": ""}, format="json")
        self.assertEqual(quitar.status_code, status.HTTP_200_OK)
        self.assertEqual(quitar.data["imagen"], "")


class ReporteDiarioTests(BaseAPITest):
    def test_cajero_no_ve_reporte(self):
        self.auth(self.cajero)
        r = self.client.get("/api/reportes/diario/")
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_reporte_por_producto(self):
        self.auth(self.cajero)
        self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 2}],
            },
            format="json",
        )
        self.auth(self.admin)
        fecha = str(timezone.localdate())
        r = self.client.get(f"/api/reportes/diario/?fecha={fecha}")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["cantidad_ventas"], 1)
        self.assertEqual(Decimal(r.data["total_general"]), Decimal("10000.00"))
        self.assertEqual(len(r.data["por_producto"]), 1)
        self.assertEqual(r.data["por_producto"][0]["nombre"], "Roll Test")
        self.assertEqual(r.data["por_producto"][0]["cantidad"], 2)


class PedidosWebpayTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        from unittest.mock import patch

        self._patcher_create = patch("pos.webpay.create_transaction")
        self._patcher_commit = patch("pos.webpay.commit_transaction")
        self._patcher_refund = patch("pos.webpay.refund_transaction")
        self._patcher_throttle = patch(
            "pos.views.PedidoViewSet.get_throttles", return_value=[]
        )
        self._patcher_horario = patch("pos.views.pedidos_web_abiertos", return_value=True)
        self.mock_create = self._patcher_create.start()
        self.mock_commit = self._patcher_commit.start()
        self.mock_refund = self._patcher_refund.start()
        self._patcher_throttle.start()
        self._patcher_horario.start()
        self.addCleanup(self._patcher_create.stop)
        self.addCleanup(self._patcher_commit.stop)
        self.addCleanup(self._patcher_refund.stop)
        self.addCleanup(self._patcher_throttle.stop)
        self.addCleanup(self._patcher_horario.stop)

        from pos.webpay import WebpayCommitResult, WebpayCreateResult, WebpayRefundResult

        self.mock_create.return_value = WebpayCreateResult(
            token="tok-test-abc",
            url="https://webpay.example/init",
        )
        self.mock_commit.return_value = WebpayCommitResult(
            status="AUTHORIZED",
            authorization_code="AUTH1",
            amount=Decimal("5000"),
            buy_order="Ptest",
            response_code=0,
        )
        self.mock_refund.return_value = WebpayRefundResult(
            type="REVERSED",
            response_code=0,
            authorization_code="R1",
        )

    def _payload(self, **overrides):
        data = {
            "nombre_cliente": "Ana Cliente",
            "telefono": "+56912345678",
            "tipo_entrega": "retiro",
            "direccion": "",
            "notas": "",
            "detalles": [{"producto": self.producto.id, "cantidad": 1}],
        }
        data.update(overrides)
        return data

    def test_anonimo_ve_carta(self):
        r = self.client.get("/api/carta/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        producto = next(p for p in r.data if p["id"] == self.producto.pk)
        self.assertEqual(producto["nombre"], "Roll Test")
        self.assertNotIn("estado", producto)

    def test_api_v1_expone_la_misma_carta(self):
        r = self.client.get("/api/v1/carta/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data, self.client.get("/api/carta/").data)

    def test_anonimo_no_lista_pedidos_ni_ventas(self):
        self.assertEqual(self.client.get("/api/pedidos/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.get("/api/ventas/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_crear_pedido_precio_servidor_e_inicia_webpay(self):
        r = self.client.post("/api/pedidos/", self._payload(), format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["token"], "tok-test-abc")
        self.assertEqual(r.data["url"], "https://webpay.example/init")
        self.assertEqual(Decimal(r.data["total"]), Decimal("5000.00"))
        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=r.data["pedido_id"])
        self.assertEqual(pedido.estado, Pedido.Estado.ESPERANDO_PAGO)
        self.assertEqual(pedido.webpay_token, "tok-test-abc")
        self.assertEqual(pedido.metodo_pago, "webpay")
        self.mock_create.assert_called_once()

    def test_promocion_solo_se_muestra_y_cobra_dentro_del_horario_local(self):
        punto_de_venta = ZoneInfo("America/Punta_Arenas")
        self.auth(self.admin)
        crear = self.client.post("/api/productos/", {
            "nombre": "2x1 martes y jueves",
            "descripcion": "Incluye dos shawarmas",
            "precio": "8000",
            "categoria": "promociones",
            "promo_dias": [1, 3],
            "promo_desde": "12:00",
            "promo_hasta": "17:00",
            "promo_fin": "2026-12-03",
        }, format="json")
        self.assertEqual(crear.status_code, status.HTTP_201_CREATED, crear.data)
        producto_id = crear.data["id"]
        invalidar = self.client.patch(f"/api/productos/{producto_id}/", {"promo_hasta": "11:59"}, format="json")
        self.assertEqual(invalidar.status_code, status.HTTP_400_BAD_REQUEST)
        detalle = [{"producto": producto_id, "cantidad": 1}]

        casos = (
            (1, 11, 59, False),  # martes, antes de abrir
            (1, 12, 0, True),    # inicio incluido
            (1, 16, 59, True),
            (1, 17, 0, False),   # término excluido
            (2, 13, 0, False),   # miércoles, día sin promoción
            (3, 13, 0, True),    # fecha de término incluida
            (8, 13, 0, False),   # otro martes, después del término
        )
        for dia, hora, minuto, disponible in casos:
            with self.subTest(dia=dia, hora=hora, minuto=minuto), patch(
                "django.utils.timezone.now", return_value=datetime(2026, 12, dia, hora, minuto, tzinfo=punto_de_venta)
            ):
                self.auth(None)
                carta = self.client.get("/api/carta/?promociones=1")
                self.assertEqual([p["id"] for p in carta.data], [producto_id] if disponible else [])
                if disponible:
                    self.assertEqual(carta.data[0]["descripcion"], "Incluye dos shawarmas")
                pedido = self.client.post(
                    "/api/pedidos/", self._payload(metodo_pago="tienda", detalles=detalle), format="json"
                )
                self.assertEqual(pedido.status_code, 201 if disponible else 400, pedido.data)
                if disponible:
                    self.assertEqual(Decimal(pedido.data["total"]), Decimal("8000"))
                self.auth(self.cajero)
                venta = self.client.post(
                    "/api/ventas/",
                    {"tipo_entrega": "retiro", "metodo_pago": "efectivo", "detalles": detalle},
                    format="json",
                )
                self.assertEqual(venta.status_code, 201 if disponible else 400, venta.data)

    def test_precio_fijo_y_extras_shawarma_en_pedido_web_y_venta(self):
        from pos.models import Pedido

        shawarma = Producto.objects.create(nombre="Shawarma prueba", precio=5000, categoria="shawarmas")
        salsa = Producto.objects.get(nombre="Cilantro", categoria="salsas_shawarma")
        extra = Producto.objects.get(nombre="Palta", categoria="extras_shawarma")
        carne = Producto.objects.get(nombre="Pollo extra", categoria="extras_shawarma")
        self.auth(self.admin)
        crear = self.client.post(
            "/api/productos/",
            {"nombre": "Lunes 2x1", "precio": "8500", "categoria": "promociones"},
            format="json",
        )
        self.assertEqual(crear.status_code, status.HTTP_201_CREATED)
        promo = crear.data["id"]
        editar = self.client.patch(f"/api/productos/{promo}/", {"precio": "8000"}, format="json")
        self.assertEqual(editar.status_code, status.HTTP_200_OK)
        self.auth(None)
        self.assertContains(self.client.get("/api/carta/"), "Lunes 2x1")

        detalles = [
            {"producto": shawarma.pk, "cantidad": 2, "notas": "Salsa: Ajo (incluida), Cilantro"},
            {"producto": salsa.pk, "cantidad": 2},
            {"producto": extra.pk, "cantidad": 2},
            {"producto": carne.pk, "cantidad": 2},
            {"producto": promo, "cantidad": 1},
        ]
        esperado = Decimal("22200")
        r = self.client.post(
            "/api/pedidos/", self._payload(metodo_pago="tienda", detalles=detalles), format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(Pedido.objects.get(pk=r.data["pedido_id"]).total, esperado)

        self.auth(self.cajero)
        venta = self.client.post(
            "/api/ventas/",
            {"tipo_entrega": "retiro", "metodo_pago": "efectivo", "detalles": detalles},
            format="json",
        )
        self.assertEqual(venta.status_code, status.HTTP_201_CREATED, venta.data)
        self.assertEqual(Venta.objects.get(pk=venta.data["id"]).total, esperado)

    def test_pagar_en_tienda_no_abre_webpay(self):
        from pos.models import Pedido

        self.mock_create.reset_mock()
        r = self.client.post(
            "/api/pedidos/",
            self._payload(metodo_pago="tienda"),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["metodo_pago"], "tienda")
        self.assertNotIn("url", r.data)
        pedido = Pedido.objects.get(pk=r.data["pedido_id"])
        self.assertEqual(pedido.estado, Pedido.Estado.EN_TIENDA)
        self.assertEqual(pedido.metodo_pago, Pedido.MetodoPago.TIENDA)
        self.mock_create.assert_not_called()

        self.auth(self.cajero)
        lista = self.client.get("/api/pedidos/")
        self.assertEqual(lista.status_code, status.HTTP_200_OK)
        ids = [p["id"] for p in lista.data["results"]] if "results" in lista.data else [
            p["id"] for p in lista.data
        ]
        self.assertIn(pedido.pk, ids)
        recibido = self.client.post(f"/api/pedidos/{pedido.pk}/recibir/")
        self.assertEqual(recibido.status_code, status.HTTP_200_OK)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.RECIBIDO)
        self.assertIsNotNone(pedido.venta_id)
        self.assertEqual(pedido.venta.total, pedido.total)
        self.assertEqual(pedido.venta.metodo_pago, Venta.MetodoPago.EFECTIVO)

        # Verifica que la venta del pedido web en tienda aparezca en caja y reporte diario (sin duplicar)
        self.auth(self.admin)
        preview = self.client.get("/api/caja-diaria/preview/")
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(preview.data["total_efectivo"]), pedido.total)
        self.assertEqual(preview.data["cantidad_ventas"], 1)

        reporte = self.client.get("/api/reportes/diario/")
        self.assertEqual(reporte.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(reporte.data["total_general"]), pedido.total)
        self.assertEqual(reporte.data["cantidad_ventas"], 1)

    def test_delivery_sin_direccion_rechazado(self):
        r = self.client.post(
            "/api/pedidos/",
            self._payload(tipo_entrega="delivery", direccion=""),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delivery_sin_zona_rechazado(self):
        r = self.client.post(
            "/api/pedidos/",
            self._payload(tipo_entrega="delivery", direccion="Calle 1"),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delivery_usa_precio_de_la_zona(self):
        ciudad = ZonaDelivery.objects.get(nombre="Ciudad")
        rural = ZonaDelivery.objects.get(nombre="Rural")
        r = self.client.post(
            "/api/pedidos/",
            self._payload(
                tipo_entrega="delivery",
                direccion="Calle 1",
                zona_delivery=ciudad.id,
                cobro_delivery="1",
            ),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(r.data["total"]), Decimal("8500.00"))

        r2 = self.client.post(
            "/api/pedidos/",
            self._payload(
                tipo_entrega="delivery",
                direccion="Camino rural 9",
                zona_delivery=rural.id,
            ),
            format="json",
        )
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(r2.data["total"]), Decimal("10000.00"))

    def test_pago_autorizado_crea_venta_y_aparece_en_bandeja(self):
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        r = self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        self.assertEqual(r.status_code, status.HTTP_302_FOUND)
        self.assertIn("pago=ok", r.url)

        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=created["pedido_id"])
        self.assertEqual(pedido.estado, Pedido.Estado.PAGADO)
        self.assertIsNotNone(pedido.venta_id)
        self.assertEqual(pedido.venta.metodo_pago, Venta.MetodoPago.WEBPAY)
        self.assertEqual(pedido.venta.estado, Venta.Estado.COMPLETADA)

        self.auth(self.cajero)
        lista = self.client.get("/api/pedidos/")
        self.assertEqual(lista.status_code, status.HTTP_200_OK)
        ids = [p["id"] for p in lista.data["results"]]
        self.assertIn(pedido.id, ids)

    def test_pago_rechazado_no_crea_venta(self):
        from pos.webpay import WebpayCommitResult

        self.mock_commit.return_value = WebpayCommitResult(
            status="FAILED",
            authorization_code="",
            amount=Decimal("0"),
            buy_order="Ptest",
            response_code=-1,
        )
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        r = self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        self.assertEqual(r.status_code, status.HTTP_302_FOUND)
        self.assertIn("pago=rechazado", r.url)

        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=created["pedido_id"])
        self.assertEqual(pedido.estado, Pedido.Estado.RECHAZADO)
        self.assertIsNone(pedido.venta_id)
        self.assertEqual(Venta.objects.count(), 0)

    def test_anular_en_webpay_con_tbk_token(self):
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        r = self.client.get("/api/pedidos/retorno/", {"TBK_TOKEN": "tok-test-abc"})
        self.assertEqual(r.status_code, status.HTTP_302_FOUND)
        self.assertIn("pago=anulado", r.url)
        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=created["pedido_id"])
        self.assertEqual(pedido.estado, Pedido.Estado.RECHAZADO)
        self.assertEqual(Venta.objects.count(), 0)

    def test_confirmar_dos_veces_no_duplica_venta(self):
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=created["pedido_id"])
        self.assertEqual(Venta.objects.count(), 1)
        self.assertEqual(pedido.estado, Pedido.Estado.PAGADO)

    def test_cliente_no_impone_precio(self):
        r = self.client.post(
            "/api/pedidos/",
            {
                **self._payload(),
                "detalles": [
                    {
                        "producto": self.producto.id,
                        "cantidad": 1,
                        "subtotal": "1",
                        "precio": "1",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(r.data["total"]), Decimal("5000.00"))

    def test_anular_venta_webpay_pide_reembolso(self):
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=created["pedido_id"])
        self.auth(self.admin)
        r = self.client.patch(
            f"/api/ventas/{pedido.venta_id}/",
            {"estado": "anulada"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.mock_refund.assert_called_once()
        pedido.venta.refresh_from_db()
        self.assertEqual(pedido.venta.estado, Venta.Estado.ANULADA)

    def test_anular_falla_si_reembolso_rechazado(self):
        from pos.webpay import WebpayRefundResult

        self.mock_refund.return_value = WebpayRefundResult(
            type="FAILED",
            response_code=99,
            authorization_code="",
        )
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=created["pedido_id"])
        self.auth(self.admin)
        r = self.client.patch(
            f"/api/ventas/{pedido.venta_id}/",
            {"estado": "anulada"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        pedido.venta.refresh_from_db()
        self.assertEqual(pedido.venta.estado, Venta.Estado.COMPLETADA)

    def test_recibir_saca_de_bandeja(self):
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        self.auth(self.cajero)
        r = self.client.post(f"/api/pedidos/{created['pedido_id']}/recibir/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        lista = self.client.get("/api/pedidos/")
        ids = [p["id"] for p in lista.data["results"]]
        self.assertNotIn(created["pedido_id"], ids)

    def test_pedido_rechazado_no_suma_caja(self):
        from pos.webpay import WebpayCommitResult

        self.mock_commit.return_value = WebpayCommitResult(
            status="FAILED",
            authorization_code="",
            amount=Decimal("0"),
            buy_order="Px",
            response_code=-1,
        )
        self.client.post("/api/pedidos/", self._payload(), format="json")
        self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        self.auth(self.admin)
        preview = self.client.get("/api/caja-diaria/preview/")
        self.assertEqual(preview.data["cantidad_ventas"], 0)
        self.assertEqual(Decimal(preview.data["total_webpay"]), Decimal("0.00"))


class ZonaDeliveryTests(BaseAPITest):
    def test_anonimo_ve_zonas_configuradas(self):
        r = self.client.get("/api/zonas-delivery/publicas/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        nombres = [z["nombre"] for z in r.data]
        self.assertEqual(nombres, ["Ciudad", "Rural"])
        ciudad = next(z for z in r.data if z["nombre"] == "Ciudad")
        self.assertEqual(Decimal(ciudad["precio"]), Decimal("3500.00"))

    def test_cajero_no_crea_ni_edita(self):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/zonas-delivery/",
            {"nombre": "Nueva", "precio": "1000"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_crea_edita_y_elimina(self):
        self.auth(self.admin)
        r = self.client.post(
            "/api/zonas-delivery/",
            {
                "nombre": "Norte",
                "descripcion": "Hasta el río",
                "precio": "4200",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        zona_id = r.data["id"]

        edit = self.client.patch(
            f"/api/zonas-delivery/{zona_id}/",
            {"precio": "4500"},
            format="json",
        )
        self.assertEqual(edit.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(edit.data["precio"]), Decimal("4500.00"))

        deleted = self.client.delete(f"/api/zonas-delivery/{zona_id}/")
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(ZonaDelivery.objects.filter(pk=zona_id).exists())

    def test_eliminar_zona_usada_conserva_el_pedido(self):
        from pos.models import Pedido

        zona = ZonaDelivery.objects.get(nombre="Ciudad")
        pedido = Pedido.objects.create(
            nombre_cliente="Ana",
            telefono="+56912345678",
            tipo_entrega=Venta.TipoEntrega.DELIVERY,
            direccion="Calle 1",
            cobro_delivery=zona.precio,
            total=zona.precio,
            buy_order="Pzonatest00000000000001",
            zona_delivery=zona,
            zona_nombre=zona.nombre,
            zona_descripcion=zona.descripcion,
        )
        self.auth(self.admin)
        r = self.client.delete(f"/api/zonas-delivery/{zona.id}/")
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)
        pedido.refresh_from_db()
        self.assertIsNone(pedido.zona_delivery_id)
        self.assertEqual(pedido.zona_nombre, "Ciudad")
        self.assertEqual(pedido.cobro_delivery, Decimal("3500.00"))


class HorarioPedidosTests(BaseAPITest):
    TZ = ZoneInfo("America/Punta_Arenas")

    def _local(self, y, m, d, hh, mm):
        return datetime(y, m, d, hh, mm, tzinfo=self.TZ)

    def test_abierto_en_ventana_almuerzo(self):
        # Lunes 12:00
        estado = estado_pedidos_web(self._local(2026, 10, 5, 12, 0))
        self.assertTrue(estado["abierto"])

    def test_abierto_hasta_fin_ventana(self):
        estado = estado_pedidos_web(self._local(2026, 10, 5, 15, 45))
        self.assertTrue(estado["abierto"])
        estado = estado_pedidos_web(self._local(2026, 10, 5, 15, 46))
        self.assertFalse(estado["abierto"])

    def test_cerrado_entre_turnos(self):
        estado = estado_pedidos_web(self._local(2026, 10, 5, 16, 30))
        self.assertFalse(estado["abierto"])

    def test_abierto_noche(self):
        estado = estado_pedidos_web(self._local(2026, 10, 5, 20, 0))
        self.assertTrue(estado["abierto"])

    def test_cerrado_domingo(self):
        # Domingo 13:00
        estado = estado_pedidos_web(self._local(2026, 10, 4, 13, 0))
        self.assertFalse(estado["abierto"])
        self.assertEqual(estado["mensaje"], MENSAJE_CERRADO)

    def test_endpoint_publico_horario(self):
        r = self.client.get("/api/horario-pedidos/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIn("abierto", r.data)
        self.assertIn("horario", r.data)

    def test_crear_pedido_fuera_de_horario_rechazado(self):
        with patch("pos.views.pedidos_web_abiertos", return_value=False):
            with patch(
                "pos.views.estado_pedidos_web",
                return_value={"mensaje": MENSAJE_CERRADO, "abierto": False},
            ):
                r = self.client.post(
                    "/api/pedidos/",
                    {
                        "nombre_cliente": "Ana",
                        "telefono": "+56912345678",
                        "tipo_entrega": "retiro",
                        "detalles": [{"producto": self.producto.id, "cantidad": 1}],
                    },
                    format="json",
                )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("no recibimos pedidos", r.data["detail"].lower())

    def test_admin_puede_editar_horario(self):
        self.auth(self.admin)
        r = self.client.get("/api/horario-pedidos/config/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertTrue(r.data["habilitado"])
        patch = self.client.patch(
            "/api/horario-pedidos/config/",
            {"domingo": True, "habilitado": False},
            format="json",
        )
        self.assertEqual(patch.status_code, status.HTTP_200_OK)
        self.assertTrue(patch.data["domingo"])
        self.assertFalse(patch.data["habilitado"])
        estado = self.client.get("/api/horario-pedidos/")
        self.assertFalse(estado.data["abierto"])

    def test_cajero_no_edita_horario(self):
        self.auth(self.cajero)
        r = self.client.patch(
            "/api/horario-pedidos/config/",
            {"habilitado": False},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)


class RegistroYPaginacionTests(BaseAPITest):
    def test_registro_crea_cajero_y_emite_jwt(self):
        r = self.client.post(
            "/api/registro/",
            {
                "username": "nuevo_cajero",
                "password": "Segura123!",
                "password_confirm": "Segura123!",
                "first_name": "Nuevo",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", r.data)
        self.assertIn("refresh", r.data)
        self.assertEqual(r.data["user"]["username"], "nuevo_cajero")
        self.assertEqual(r.data["user"]["rol"], CustomUser.Rol.CAJERO)
        user = CustomUser.objects.get(username="nuevo_cajero")
        self.assertEqual(user.rol, CustomUser.Rol.CAJERO)

    def test_registro_no_permite_usuario_duplicado(self):
        r = self.client.post(
            "/api/registro/",
            {
                "username": "cajero_test",
                "password": "Segura123!",
                "password_confirm": "Segura123!",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_listas_paginadas(self):
        self.auth(self.admin)
        r = self.client.get("/api/productos/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIn("results", r.data)
        self.assertIn("count", r.data)
        self.assertTrue(any(p["nombre"] == "Roll Test" for p in r.data["results"]))

    def test_login_reemplaza_el_hash_lento(self):
        from django.contrib.auth.hashers import PBKDF2PasswordHasher

        lento = PBKDF2PasswordHasher()
        lento.iterations = 1_500_000
        self.admin.password = lento.encode("ClaveLenta123", "salto-fijo")
        self.admin.save(update_fields=["password"])

        r = self.client.post(
            "/api/token/",
            {"username": "admin_test", "password": "ClaveLenta123"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.password.startswith("pbkdf2_sha256$100000$"))


class CopropietarioTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.dueno = CustomUser.objects.create_user(
            username="copropietario_test",
            password="pass1234",
            rol=CustomUser.Rol.COPROPIETARIO,
        )

    def _venta_del_cajero(self):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        return r.data["id"]

    def test_copropietario_anula_y_no_cierra_ni_ve_bitacora(self):
        venta_id = self._venta_del_cajero()

        self.auth(self.dueno)
        anulada = self.client.patch(
            f"/api/ventas/{venta_id}/",
            {"estado": "anulada"},
            format="json",
        )
        self.assertEqual(anulada.status_code, status.HTTP_200_OK)
        self.assertEqual(anulada.data["estado"], "anulada")

        cierre = self.client.post(
            "/api/caja-diaria/",
            {"fecha": str(timezone.localdate())},
            format="json",
        )
        self.assertEqual(cierre.status_code, status.HTTP_403_FORBIDDEN)

        bitacora = self.client.get("/api/bitacora/")
        self.assertEqual(bitacora.status_code, status.HTTP_403_FORBIDDEN)

        self.auth(self.admin)
        filas = self.client.get("/api/bitacora/").data
        acciones = {(f["usuario"], f["detalle"]) for f in filas}
        self.assertIn(("copropietario_test", "cierre de caja"), acciones)
        self.assertIn(("copropietario_test", "consulta de bitácora"), acciones)

    def test_copropietario_ajusta_inventario(self):
        self.auth(self.dueno)
        r = self.client.post(
            "/api/inventario/",
            {"nombre": "Arroz", "peso_kg": "4.125", "notas": "compra"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["peso_kg"], "4.125")


class ComandaYBitacoraTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.trabajador = CustomUser.objects.create_user(
            username="trabajador_test",
            password="pass1234",
            rol=CustomUser.Rol.TRABAJADOR,
        )
        self.cocina = CustomUser.objects.create_user(
            username="cocina_test",
            password="pass1234",
            rol=CustomUser.Rol.COCINA,
        )
        self.shawarma = Producto.objects.create(
            nombre="Shawarma",
            precio=Decimal("6500.00"),
            categoria=Producto.Categoria.SHAWARMAS,
        )
        self.gohan = Producto.objects.create(
            nombre="Gohan",
            precio=Decimal("7000.00"),
            categoria=Producto.Categoria.GOHAN,
        )

    def test_comanda_sin_telefono_ni_direccion(self):
        self.auth(self.trabajador)
        creado = self.client.post(
            "/api/comandas/",
            {
                "modalidad": "retiro",
                "lineas": [
                    {"producto": self.shawarma.id, "cantidad": 1, "observacion": ""},
                    {
                        "producto": self.gohan.id,
                        "cantidad": 2,
                        "observacion": "sin sésamo",
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(creado.status_code, status.HTTP_201_CREATED)
        identificador = creado.data["id"]

        self.auth(self.cocina)
        comanda = self.client.get(f"/api/comandas/{identificador}/")
        self.assertEqual(comanda.status_code, status.HTTP_200_OK)
        self.assertEqual(comanda.data["id"], identificador)
        self.assertEqual(comanda.data["modalidad"], "retiro")
        self.assertEqual(
            comanda.data["lineas"],
            [
                {"producto": "Shawarma", "cantidad": 1, "observacion": ""},
                {"producto": "Gohan", "cantidad": 2, "observacion": "sin sésamo"},
            ],
        )
        self.assertNotIn("telefono", comanda.data)
        self.assertNotIn("direccion", comanda.data)

    def test_cierre_denegado_queda_en_bitacora_y_clave_invalida(self):
        self.auth(self.trabajador)
        cierre = self.client.post(
            "/api/caja-diaria/",
            {"fecha": str(timezone.localdate())},
            format="json",
        )
        self.assertEqual(cierre.status_code, status.HTTP_403_FORBIDDEN)

        self.auth(self.admin)
        bitacora = self.client.get("/api/bitacora/")
        self.assertEqual(bitacora.status_code, status.HTTP_200_OK)
        self.assertEqual(len(bitacora.data), 1)
        fila = bitacora.data[0]
        self.assertEqual(fila["usuario"], "trabajador_test")
        self.assertEqual(fila["accion"], "acceso_denegado")
        self.assertEqual(fila["detalle"], "cierre de caja")
        self.assertTrue(fila["fecha_hora"])
        self.assertTrue(fila["direccion_ip"])
        self.assertEqual(Bitacora.objects.count(), 1)

        self.client.force_authenticate(user=None)
        ingreso = self.client.post(
            "/api/token/",
            {"username": "trabajador_test", "password": "clave-distinta"},
            format="json",
        )
        self.assertEqual(ingreso.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn("access", ingreso.data)

        self.auth(self.admin)
        aceptado = self.client.post(
            "/api/caja-diaria/",
            {"fecha": str(timezone.localdate())},
            format="json",
        )
        self.assertEqual(aceptado.status_code, status.HTTP_201_CREATED)


class EgresoTests(BaseAPITest):
    """Salidas de efectivo: cajero y admin registran; se descuentan de la caja."""

    def venta_efectivo(self, cantidad=2):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": cantidad}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_cajero_registra_egreso_y_descuenta_efectivo(self):
        self.venta_efectivo()  # 10.000 en efectivo
        self.auth(self.cajero)
        r = self.client.post(
            "/api/v1/egresos/",
            {"monto": "3000", "descripcion": "Compra de hielo"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["usuario"], self.cajero.username)
        self.assertEqual(r.data["estado"], "activo")

        r = self.client.get("/api/v1/egresos/efectivo-disponible/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(r.data["total_efectivo"]), Decimal("10000.00"))
        self.assertEqual(Decimal(r.data["total_egresos"]), Decimal("3000.00"))
        self.assertEqual(Decimal(r.data["efectivo_en_caja"]), Decimal("7000.00"))

    def test_admin_registra_egreso(self):
        self.venta_efectivo()
        self.auth(self.admin)
        r = self.client.post(
            "/api/egresos/",
            {"monto": "1500", "descripcion": "Pago gas"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_egreso_requiere_login(self):
        r = self.client.post(
            "/api/egresos/",
            {"monto": "1000", "descripcion": "X"},
            format="json",
        )
        self.assertIn(
            r.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_egreso_monto_invalido_o_sin_motivo(self):
        self.venta_efectivo()
        self.auth(self.cajero)
        r = self.client.post(
            "/api/egresos/", {"monto": "0", "descripcion": "X"}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self.client.post(
            "/api/egresos/", {"monto": "100", "descripcion": "  "}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_egreso_no_supera_efectivo_en_caja(self):
        self.venta_efectivo(cantidad=1)  # 5.000
        self.auth(self.cajero)
        r = self.client.post(
            "/api/egresos/",
            {"monto": "6000", "descripcion": "Proveedor"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Egreso.objects.count(), 0)

    def test_egreso_rechazado_si_caja_cerrada(self):
        self.venta_efectivo()
        self.auth(self.admin)
        self.client.post(
            "/api/caja-diaria/", {"fecha": str(timezone.localdate())}, format="json"
        )
        self.auth(self.cajero)
        r = self.client.post(
            "/api/egresos/", {"monto": "100", "descripcion": "X"}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cierre_y_preview_incluyen_egresos(self):
        self.venta_efectivo()
        self.auth(self.cajero)
        self.client.post(
            "/api/egresos/", {"monto": "2500", "descripcion": "Bolsas"}, format="json"
        )
        self.auth(self.admin)
        preview = self.client.get("/api/caja-diaria/preview/").data
        self.assertEqual(Decimal(preview["total_egresos"]), Decimal("2500.00"))
        self.assertEqual(Decimal(preview["efectivo_en_caja"]), Decimal("7500.00"))
        self.assertEqual(len(preview["egresos"]), 1)

        r = self.client.post(
            "/api/caja-diaria/", {"fecha": str(timezone.localdate())}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(r.data["total_egresos"]), Decimal("2500.00"))
        self.assertEqual(Decimal(r.data["efectivo_en_caja"]), Decimal("7500.00"))

        reporte = self.client.get("/api/reportes/diario/").data
        self.assertEqual(Decimal(reporte["efectivo_en_caja"]), Decimal("7500.00"))

    def test_cajero_ve_solo_sus_egresos_y_no_anula(self):
        self.venta_efectivo()
        self.auth(self.admin)
        propio_admin = self.client.post(
            "/api/egresos/", {"monto": "1000", "descripcion": "Admin"}, format="json"
        ).data
        self.auth(self.cajero)
        propio = self.client.post(
            "/api/egresos/", {"monto": "1000", "descripcion": "Cajero"}, format="json"
        ).data

        r = self.client.get("/api/egresos/")
        ids = [e["id"] for e in r.data["results"]]
        self.assertEqual(ids, [propio["id"]])

        r = self.client.get(f"/api/egresos/{propio_admin['id']}/")
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

        r = self.client.patch(
            f"/api/egresos/{propio['id']}/", {"estado": "anulado"}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_anula_egreso_y_recalcula_caja_cerrada(self):
        self.venta_efectivo()
        self.auth(self.cajero)
        egreso = self.client.post(
            "/api/egresos/", {"monto": "4000", "descripcion": "Proveedor"}, format="json"
        ).data
        self.auth(self.admin)
        fecha = str(timezone.localdate())
        self.client.post("/api/caja-diaria/", {"fecha": fecha}, format="json")
        caja = CajaDiaria.objects.get(fecha=fecha)
        self.assertEqual(caja.total_egresos, Decimal("4000.00"))

        r = self.client.patch(
            f"/api/egresos/{egreso['id']}/", {"estado": "anulado"}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["estado"], "anulado")
        caja.refresh_from_db()
        self.assertEqual(caja.total_egresos, Decimal("0.00"))
        self.assertEqual(caja.efectivo_en_caja, Decimal("10000.00"))

    def test_egreso_no_se_borra(self):
        self.venta_efectivo()
        self.auth(self.admin)
        egreso = self.client.post(
            "/api/egresos/", {"monto": "100", "descripcion": "X"}, format="json"
        ).data
        r = self.client.delete(f"/api/egresos/{egreso['id']}/")
        self.assertEqual(r.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


class GastoTests(BaseAPITest):
    """Costos y gastos: registro aparte que no afecta la caja."""

    def payload(self, **extra):
        data = {
            "fecha": str(timezone.localdate()),
            "tipo": "costo",
            "categoria": "insumos",
            "descripcion": "Salmón para la semana",
            "monto": "45000",
            "medio_pago": "duena",
            "proveedor": "Pesquera Sur",
            "documento": "F-1234",
        }
        data.update(extra)
        return data

    def test_cajero_y_admin_registran(self):
        self.auth(self.cajero)
        r = self.client.post("/api/gastos/", self.payload(), format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["usuario"], self.cajero.username)
        self.assertEqual(r.data["estado"], "activo")

        self.auth(self.admin)
        r = self.client.post(
            "/api/v1/gastos/",
            self.payload(tipo="gasto", categoria="arriendo", descripcion="Arriendo local"),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_gasto_no_afecta_caja(self):
        self.auth(self.cajero)
        self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        )
        self.client.post(
            "/api/gastos/",
            self.payload(monto="3000", medio_pago="efectivo"),
            format="json",
        )
        r = self.client.get("/api/egresos/efectivo-disponible/")
        self.assertEqual(Decimal(r.data["efectivo_en_caja"]), Decimal("5000.00"))
        self.assertEqual(Decimal(r.data["total_egresos"]), Decimal("0.00"))

    def test_gasto_puede_superar_efectivo_y_ser_de_dias_anteriores(self):
        self.auth(self.cajero)
        ayer = timezone.localdate() - timedelta(days=1)
        r = self.client.post(
            "/api/gastos/",
            self.payload(fecha=str(ayer), monto="999999"),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_validaciones(self):
        self.auth(self.cajero)
        manana = timezone.localdate() + timedelta(days=1)
        for extra in (
            {"monto": "0"},
            {"descripcion": "   "},
            {"fecha": str(manana)},
            {"tipo": "otro"},
            {"categoria": "inexistente"},
        ):
            r = self.client.post("/api/gastos/", self.payload(**extra), format="json")
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, extra)
        self.assertEqual(Gasto.objects.count(), 0)

    def test_cajero_ve_solo_los_suyos_y_no_anula_ni_ve_resumen(self):
        self.auth(self.admin)
        del_admin = self.client.post("/api/gastos/", self.payload(), format="json").data
        self.auth(self.cajero)
        propio = self.client.post("/api/gastos/", self.payload(), format="json").data

        r = self.client.get("/api/gastos/")
        self.assertEqual([g["id"] for g in r.data["results"]], [propio["id"]])
        r = self.client.get(f"/api/gastos/{del_admin['id']}/")
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)
        r = self.client.patch(
            f"/api/gastos/{propio['id']}/", {"estado": "anulado"}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        r = self.client.get("/api/gastos/resumen-semanal/")
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_anula_y_no_se_borra(self):
        self.auth(self.admin)
        g = self.client.post("/api/gastos/", self.payload(), format="json").data
        r = self.client.patch(f"/api/gastos/{g['id']}/", {"estado": "anulado"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["estado"], "anulado")
        r = self.client.delete(f"/api/gastos/{g['id']}/")
        self.assertEqual(r.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_filtro_por_rango(self):
        self.auth(self.admin)
        hoy = timezone.localdate()
        self.client.post("/api/gastos/", self.payload(), format="json")
        self.client.post(
            "/api/gastos/",
            self.payload(fecha=str(hoy - timedelta(days=10))),
            format="json",
        )
        r = self.client.get(f"/api/gastos/?desde={hoy - timedelta(days=2)}&hasta={hoy}")
        self.assertEqual(r.data["count"], 1)

    def test_resumen_semanal(self):
        hoy = timezone.localdate()
        lunes = hoy - timedelta(days=hoy.weekday())
        self.auth(self.cajero)
        self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 10}],
            },
            format="json",
        )  # 50.000
        self.auth(self.admin)
        self.client.post("/api/gastos/", self.payload(monto="20000"), format="json")
        self.client.post(
            "/api/gastos/",
            self.payload(tipo="gasto", categoria="servicios", monto="8000"),
            format="json",
        )
        anulado = self.client.post(
            "/api/gastos/", self.payload(monto="1000"), format="json"
        ).data
        self.client.patch(
            f"/api/gastos/{anulado['id']}/", {"estado": "anulado"}, format="json"
        )
        # Semana anterior: no debe contar
        self.client.post(
            "/api/gastos/",
            self.payload(fecha=str(lunes - timedelta(days=1)), monto="7777"),
            format="json",
        )

        r = self.client.get(f"/api/gastos/resumen-semanal/?fecha={hoy}")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(str(r.data["desde"]), str(lunes))
        self.assertEqual(Decimal(r.data["total_ventas"]), Decimal("50000.00"))
        self.assertEqual(Decimal(r.data["total_costos"]), Decimal("20000.00"))
        self.assertEqual(Decimal(r.data["total_gastos"]), Decimal("8000.00"))
        self.assertEqual(Decimal(r.data["resultado"]), Decimal("22000.00"))
        self.assertEqual(len(r.data["por_categoria"]), 2)

    def test_resumen_por_rango_y_mes(self):
        hoy = timezone.localdate()
        self.auth(self.admin)
        self.client.post("/api/gastos/", self.payload(monto="1000"), format="json")
        self.client.post(
            "/api/gastos/",
            self.payload(tipo="gasto", categoria="sueldos", monto="2000",
                         fecha=str(hoy - timedelta(days=3))),
            format="json",
        )
        # Solo hoy
        r = self.client.get(f"/api/gastos/resumen/?desde={hoy}&hasta={hoy}")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(r.data["total_costos"]), Decimal("1000.00"))
        self.assertEqual(Decimal(r.data["total_gastos"]), Decimal("0.00"))
        # Rango de 5 días
        r = self.client.get(
            f"/api/gastos/resumen/?desde={hoy - timedelta(days=4)}&hasta={hoy}"
        )
        self.assertEqual(Decimal(r.data["total_gastos"]), Decimal("2000.00"))
        # Rango invertido
        r = self.client.get(
            f"/api/gastos/resumen/?desde={hoy}&hasta={hoy - timedelta(days=1)}"
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        # Cajero no ve el resumen
        self.auth(self.cajero)
        r = self.client.get("/api/gastos/resumen/")
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_filtros_de_listado(self):
        self.auth(self.admin)
        self.client.post("/api/gastos/", self.payload(), format="json")
        self.client.post(
            "/api/gastos/",
            self.payload(tipo="gasto", categoria="arriendo", medio_pago="transferencia"),
            format="json",
        )
        self.assertEqual(self.client.get("/api/gastos/?tipo=gasto").data["count"], 1)
        self.assertEqual(
            self.client.get("/api/gastos/?categoria=insumos").data["count"], 1
        )
        self.assertEqual(
            self.client.get("/api/gastos/?medio_pago=transferencia").data["count"], 1
        )

