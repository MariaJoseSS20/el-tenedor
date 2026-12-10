"""
Tests del MVP El Tenedor: roles, ventas, sync offline, anulación, caja e
inventario por peso (consumo, aviso de stock, merma y devolución).
"""

import base64
import uuid
from io import BytesIO
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

from PIL import Image

from django.core.cache import cache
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
    IngredienteReceta,
    PorcionArmable,
    Producto,
    Venta,
    ZonaDelivery,
)


class BaseAPITest(TestCase):
    def setUp(self):
        # El límite de peticiones (throttling) se guarda en caché y se acumulaba
        # entre pruebas, haciendo fallar las últimas con 429.
        cache.clear()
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
        insumo = Inventario.objects.create(nombre="Salmón", peso_kg="1.000")
        IngredienteReceta.objects.create(
            producto=self.producto, insumo=insumo, peso_kg="0.060",
        )
        lote = self._lote(2, 3)
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 2)

        r2 = self.client.post("/api/sync-ventas/", lote, format="json")
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r2.data["creadas"]), 0)
        self.assertEqual(len(r2.data["omitidas_idempotentes"]), 2)
        self.assertEqual(Venta.objects.count(), 2)
        insumo.refresh_from_db()
        self.assertEqual(insumo.peso_kg, Decimal("0.700"))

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
    def test_bebida_pendiente_descuenta_despues_del_conteo(self):
        bebida = Producto.objects.create(nombre="Bebida test", precio=1500, categoria="bebestibles")
        self.auth(self.admin)
        r = self.client.post("/api/inventario/", {
            "nombre": bebida.nombre, "categoria": "bebestibles", "producto_stock": bebida.pk,
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIsNone(r.data["cantidad"])
        url = f"/api/inventario/{r.data['id']}/"
        venta = {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": bebida.pk, "cantidad": 1}],
        }
        self.assertEqual(self.client.post("/api/ventas/", venta, format="json").status_code, 201)
        self.assertIsNone(self.client.get(url).data["cantidad"])
        self.assertEqual(self.client.patch(url, {"cantidad": 6}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/ventas/", venta, format="json").status_code, 201)
        self.assertEqual(self.client.get(url).data["cantidad"], 5)

    def test_salsas_extra_descuentan_por_sabor_sin_consumir_stock_generico(self):
        salsa = Producto.objects.create(nombre="Salsa extra", precio=800, categoria="agregados")
        generico = Inventario.objects.create(
            nombre="Salsa extra", categoria="salsas_liquidas", producto_stock=salsa, cantidad=9,
        )
        self.auth(self.admin)
        sabores = []
        for sabor in ("Ajo", "Soya"):
            insumo = Inventario.objects.get(sabor_extra=sabor)
            alta = self.client.patch(f"/api/inventario/{insumo.pk}/", {
                "cantidad": 6,
            }, format="json")
            self.assertEqual(alta.status_code, 200, alta.data)
            sabores.append(alta.data["id"])
        self.auth(self.cajero)
        venta = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [
                {"producto": salsa.pk, "cantidad": 2, "seleccion_receta": {"sabor_extra": "Ajo"}},
                {"producto": salsa.pk, "cantidad": 1, "seleccion_receta": {"sabor_extra": "Soya"}},
            ],
        }, format="json")
        self.assertEqual(venta.status_code, 201, venta.data)
        self.assertEqual(Decimal(venta.data["total"]), Decimal("2400"))
        self.assertEqual(Inventario.objects.get(pk=sabores[0]).cantidad, 4)
        self.assertEqual(Inventario.objects.get(pk=sabores[1]).cantidad, 5)
        generico.refresh_from_db()
        self.assertEqual(generico.cantidad, 9)

    def test_descuenta_porcion_extra_y_salsa_incluida_sin_cobrarla(self):
        shawarma = Producto.objects.create(nombre="Shawarma", precio=7500, categoria="shawarmas")
        salsa = Producto.objects.create(nombre="Ajo", precio=500, categoria="salsas_shawarma")
        stock = Inventario.objects.create(
            nombre="Ajo", categoria="salsas_liquidas", producto_stock=salsa, cantidad=7,
        )
        palta = Inventario.objects.create(nombre="Palta", peso_kg="1.000")
        self.auth(self.admin)
        extra = self.client.post("/api/productos/", {
            "nombre": "Extra palta", "precio": 600, "categoria": "extras_shawarma",
            "extra_insumo": palta.pk, "extra_peso_kg": "0.030",
        }, format="json")
        self.assertEqual(extra.status_code, 201, extra.data)
        self.auth(self.cajero)
        venta = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [
                {"producto": shawarma.pk, "cantidad": 2,
                 "seleccion_receta": {"salsa_incluida": salsa.pk}},
                {"producto": extra.data["id"], "cantidad": 2},
            ],
        }, format="json")
        self.assertEqual(venta.status_code, 201, venta.data)
        self.assertEqual(Decimal(venta.data["total"]), Decimal("16200"))
        palta.refresh_from_db()
        stock.refresh_from_db()
        self.assertEqual(palta.peso_kg, Decimal("0.940"))
        self.assertEqual(stock.cantidad, 5)

    def test_promocion_cobra_precio_fijo_y_descuenta_componentes_personalizados(self):
        shawarma = Producto.objects.create(nombre="Shawarma", precio=6000, categoria="shawarmas")
        bebida = Producto.objects.create(nombre="Fanta", precio=1500, categoria="bebestibles")
        lechuga = Inventario.objects.create(nombre="Lechuga", peso_kg="1.000")
        stock = Inventario.objects.create(nombre="Fanta", categoria="bebestibles",
            producto_stock=bebida, cantidad=7)
        IngredienteReceta.objects.create(producto=shawarma, insumo=lechuga,
            peso_kg="0.030", componente="shawarma:ingrediente:Lechuga")
        self.auth(self.admin)
        alta = self.client.post("/api/productos/", {
            "nombre": "2 shawarmas y bebida", "categoria": "promociones", "precio": 10000,
            "promo_grupos": [{"cantidad": 2, "productos": [shawarma.pk]},
                            {"cantidad": 1, "productos": [bebida.pk]}],
        }, format="json")
        self.assertEqual(alta.status_code, 201, alta.data)
        promo = alta.data["id"]
        bloqueo = self.client.delete(f"/api/productos/{bebida.pk}/")
        self.assertEqual(bloqueo.status_code, 400)
        self.auth(self.cajero)
        detalle = {"producto": promo, "cantidad": 1, "seleccion_receta": {"unidades_promo": [
            {"producto": shawarma.pk, "omitidos": ["shawarma:ingrediente:Lechuga"]},
            {"producto": shawarma.pk},
            {"producto": bebida.pk},
        ]}}
        datos = {"metodo_pago": "efectivo", "tipo_entrega": "retiro", "detalles": [detalle]}
        invalida = self.client.post("/api/ventas/", {
            **datos, "detalles": [{**detalle, "seleccion_receta": {}}],
        }, format="json")
        self.assertEqual(invalida.status_code, 400)
        venta = self.client.post("/api/ventas/", datos, format="json")
        self.assertEqual(venta.status_code, 201, venta.data)
        registro = Venta.objects.get(pk=venta.data["id"])
        self.assertEqual(registro.total, Decimal("10000"))
        self.assertEqual(registro.detalles.count(), 1)
        lechuga.refresh_from_db()
        stock.refresh_from_db()
        self.assertEqual(lechuga.peso_kg, Decimal("0.970"))
        self.assertEqual(stock.cantidad, 6)
        self.auth(self.admin)
        self.assertEqual(self.client.delete(f"/api/productos/{promo}/").status_code, 204)
        producto_eliminado = registro.detalles.get().producto
        self.assertEqual(producto_eliminado.estado, "inactivo")
        self.assertTrue(producto_eliminado.eliminado)
        self.assertEqual(self.client.get(f"/api/productos/{promo}/").status_code, 404)
        self.assertEqual(self.client.patch(f"/api/productos/{promo}/", {
            "estado": "activo",
        }, format="json").status_code, 404)
        self.assertNotContains(self.client.get("/api/productos/"), "2 shawarmas y bebida")
        self.assertNotContains(self.client.get("/api/carta/"), "2 shawarmas y bebida")
        self.assertEqual(self.client.delete(f"/api/productos/{bebida.pk}/").status_code, 204)

    def test_shawarma_sin_lechuga_solo_descuenta_lo_preparado(self):
        producto = Producto.objects.create(
            nombre="Shawarma mixto", precio=6500, categoria="shawarmas",
        )
        lechuga = Inventario.objects.create(nombre="Lechuga", peso_kg="1.000")
        pollo = Inventario.objects.create(nombre="Pollo", peso_kg="1.000")
        self.auth(self.admin)
        respuesta = self.client.put(f"/api/productos/{producto.pk}/receta/", [
            {"insumo": lechuga.pk, "peso_kg": "0.030", "componente": "shawarma:ingrediente:Lechuga"},
            {"insumo": pollo.pk, "peso_kg": "0.080", "componente": "shawarma:ingrediente:Pollo"},
        ], format="json")
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        self.auth(self.cajero)
        respuesta = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": producto.pk, "cantidad": 2,
                          "seleccion_receta": {"omitidos": ["shawarma:ingrediente:Lechuga"]}}],
        }, format="json")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        lechuga.refresh_from_db()
        pollo.refresh_from_db()
        self.assertEqual(lechuga.peso_kg, Decimal("1.000"))
        self.assertEqual(pollo.peso_kg, Decimal("0.840"))

    def test_receta_general_publica_opciones_sin_pesos_y_omite_insumo(self):
        insumo = Inventario.objects.create(nombre="Lechuga", peso_kg="1.000")
        IngredienteReceta.objects.create(
            producto=self.producto, insumo=insumo, peso_kg="0.030", componente="opcional",
        )
        carta = self.client.get("/api/carta/")
        item = next(item for item in carta.data if item["id"] == self.producto.pk)
        self.assertEqual(item["ingredientes_opcionales"], [{
            "clave": f"insumo:{insumo.pk}", "nombre": "Lechuga",
        }])
        self.auth(self.cajero)
        respuesta = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": self.producto.pk, "cantidad": 1,
                          "seleccion_receta": {"omitidos": [f"insumo:{insumo.pk}"]}}],
        }, format="json")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        insumo.refresh_from_db()
        self.assertEqual(insumo.peso_kg, Decimal("1.000"))

    def test_tabla_descuenta_por_linea_y_conserva_envoltura(self):
        tabla = Producto.objects.create(
            nombre="Tabla 108 Bocados", precio=47000, categoria="tablas",
        )
        palta = Inventario.objects.create(nombre="Palta", peso_kg="1.000")
        receta = [
            {"insumo": palta.pk, "peso_kg": "0.030", "componente": "tabla:0:2"},
            {"insumo": palta.pk, "peso_kg": "0.040", "componente": "tabla:5:9"},
        ]
        self.auth(self.admin)
        url = f"/api/productos/{tabla.pk}/receta/"
        respuesta = self.client.put(url, receta, format="json")
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        duplicada = self.client.put(url, receta + [receta[0]], format="json")
        self.assertEqual(duplicada.status_code, 400)
        self.auth(self.cajero)
        # Las tablas vienen definidas: no se puede quitar ni cambiar ingredientes.
        con_cambios = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": tabla.pk, "cantidad": 1,
                          "seleccion_receta": {"omitidos": ["tabla:0:2"]}}],
        }, format="json")
        self.assertEqual(con_cambios.status_code, 400)
        lote = [{
            "client_uuid": str(uuid.uuid4()), "metodo_pago": "efectivo",
            "tipo_entrega": "retiro", "detalles": [
                {"producto": tabla.pk, "cantidad": 2},
                {"producto": tabla.pk, "cantidad": 1},
            ],
        }]
        for _ in range(2):
            respuesta = self.client.post("/api/sync-ventas/", lote, format="json")
            self.assertEqual(respuesta.status_code, 201, respuesta.data)
        palta.refresh_from_db()
        # 3 tablas x (30 g + 40 g) = 210 g, una sola vez aunque se sincronice dos veces.
        self.assertEqual(palta.peso_kg, Decimal("0.790"))

    def test_roll_descuenta_solo_opciones_elegidas(self):
        roll = Producto.objects.create(
            nombre="Arma tu Roll · Panko", precio=5000, categoria="rolls",
        )
        palta = Inventario.objects.create(nombre="Palta", peso_kg="1.000")
        pollo = Inventario.objects.create(nombre="Pollo", peso_kg="1.000")
        PorcionArmable.objects.create(componente="roll:acompanamiento:Palta", insumo=palta, peso_kg="0.030")
        PorcionArmable.objects.create(componente="roll:relleno:Pollo teriyaki", insumo=pollo, peso_kg="0.080")
        self.auth(self.cajero)
        respuesta = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": roll.pk, "cantidad": 2,
                          "seleccion_receta": {"elegidos": ["roll:relleno:Pollo teriyaki"]}}],
        }, format="json")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        palta.refresh_from_db()
        pollo.refresh_from_db()
        self.assertEqual(palta.peso_kg, Decimal("1.000"))
        self.assertEqual(pollo.peso_kg, Decimal("0.840"))

    def test_bebestible_sin_receta_descuenta_al_cobrar(self):
        producto = Producto.objects.create(
            nombre="Fanta 350 ml", precio=1500, categoria=Producto.Categoria.BEBESTIBLES,
        )
        insumo = Inventario.objects.create(
            nombre="Fanta", categoria="bebestibles", cantidad=7, producto_stock=producto,
        )
        self.auth(self.cajero)
        venta = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": producto.pk, "cantidad": 2}],
        }, format="json")
        self.assertEqual(venta.status_code, 201, venta.data)
        insumo.refresh_from_db()
        self.assertEqual(insumo.cantidad, 5)

    def test_stock_por_unidades_se_descuenta_una_vez_al_sincronizar(self):
        items = []
        self.auth(self.admin)
        for nombre, categoria, categoria_stock in (
            ("Agua mineral", Producto.Categoria.BEBESTIBLES, "bebestibles"),
            ("Ají Verde", Producto.Categoria.SALSA_SHAWARMA, "salsas_liquidas"),
        ):
            producto = Producto.objects.create(nombre=nombre, precio=500, categoria=categoria)
            respuesta = self.client.post("/api/inventario/", {
                "nombre": nombre, "categoria": categoria_stock,
                "cantidad": 12, "producto_stock": producto.pk,
            }, format="json")
            self.assertEqual(respuesta.status_code, 201, respuesta.data)
            items.append((producto.pk, respuesta.data["id"]))

        self.auth(self.cajero)
        lote = [{
            "client_uuid": str(uuid.uuid4()), "metodo_pago": "efectivo",
            "tipo_entrega": "retiro", "cobro_delivery": "0",
            "detalles": [{"producto": producto, "cantidad": 3} for producto, _ in items],
        }]
        for _ in range(2):
            respuesta = self.client.post("/api/sync-ventas/", lote, format="json")
            self.assertEqual(respuesta.status_code, 201, respuesta.data)
        for _, insumo in items:
            self.assertEqual(Inventario.objects.get(pk=insumo).cantidad, 9)

    def test_bebestible_se_registra_por_envases_y_no_se_agrega_a_recetas(self):
        self.auth(self.admin)
        respuesta = self.client.post("/api/inventario/", {
            "nombre": "Agua mineral", "categoria": "bebestibles",
            "volumen_litros": "0.500", "cantidad": 12,
        }, format="json")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        bebida = respuesta.data
        self.assertIsNone(bebida["peso_kg"])
        self.assertEqual(bebida["volumen_litros"], "0.500")
        self.assertEqual(bebida["cantidad"], 12)
        self.assertContains(self.client.get("/api/inventario/"), "Agua mineral")
        receta = [{"insumo": bebida["id"], "peso_kg": "0.050"}]
        url = f"/api/productos/{self.producto.pk}/receta/"
        self.assertEqual(self.client.put(url, receta, format="json").status_code, 400)

    def test_receta_administrable_y_descuento_por_cantidad_en_caja(self):
        insumo = Inventario.objects.create(nombre="Pollo", peso_kg="1.500")
        receta = [{"insumo": insumo.pk, "peso_kg": "0.080"}]
        url = f"/api/productos/{self.producto.pk}/receta/"
        self.auth(self.admin)
        self.assertEqual(self.client.put(url, receta, format="json").status_code, 200)
        self.assertEqual(self.client.put(url, receta * 2, format="json").status_code, 400)
        self.assertEqual(self.client.get(url).data, [{**receta[0], "componente": ""}])
        self.assertEqual(self.client.delete(f"/api/inventario/{insumo.pk}/").status_code, 400)
        self.auth(self.cajero)
        self.assertEqual(self.client.put(url, [], format="json").status_code, 403)
        venta = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo",
            "tipo_entrega": "retiro",
            "detalles": [{"producto": self.producto.pk, "cantidad": 2}],
        }, format="json")
        self.assertEqual(venta.status_code, 201, venta.data)
        insumo.refresh_from_db()
        self.assertEqual(insumo.peso_kg, Decimal("1.340"))

    def test_solo_muestra_insumos_por_peso(self):
        self.auth(self.admin)
        anterior = Inventario.objects.create(nombre="Bandejas", cantidad=10)
        insumo = Inventario.objects.create(nombre="Arroz", peso_kg="2.500")
        listado = self.client.get("/api/inventario/")
        self.assertEqual(listado.status_code, status.HTTP_200_OK)
        self.assertContains(listado, insumo.nombre)
        self.assertNotContains(listado, anterior.nombre)
        self.assertEqual(self.client.get(f"/api/inventario/{anterior.pk}/").status_code, 404)

    def test_insumo_sin_peso_se_puede_editar_vincular_y_quitar(self):
        self.auth(self.admin)
        alta = self.client.post("/api/inventario/", {"nombre": "Insumo pendiente"}, format="json")
        self.assertEqual(alta.status_code, 201, alta.data)
        self.assertIsNone(alta.data["peso_kg"])
        url = f"/api/inventario/{alta.data['id']}/"
        self.assertEqual(self.client.get(url).status_code, 200)
        receta = f"/api/productos/{self.producto.pk}/receta/"
        r = self.client.put(receta, [{"insumo": alta.data["id"], "peso_kg": "0.025"}], format="json")
        self.assertEqual(r.status_code, 200, r.data)
        venta = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": self.producto.pk, "cantidad": 1}],
        }, format="json")
        self.assertEqual(venta.status_code, 201, venta.data)
        # Sin existencia cargada cuenta como 0: el consumo queda a la vista en negativo.
        self.assertEqual(Inventario.objects.get(pk=alta.data["id"]).peso_kg, Decimal("-0.025"))
        r = self.client.patch(url, {"nombre": "Insumo pesado", "peso_kg": "0.500"}, format="json")
        self.assertEqual(r.data["peso_kg"], "0.500")
        self.assertEqual(self.client.delete(url).status_code, 400)
        # Un producto a la venta no puede quedar sin receta: primero se desactiva.
        self.assertEqual(self.client.put(receta, [], format="json").status_code, 400)
        self.client.patch(f"/api/productos/{self.producto.pk}/", {"estado": "inactivo"}, format="json")
        self.assertEqual(self.client.put(receta, [], format="json").status_code, 200)
        # Tiene movimientos registrados: se conserva para no perder el historial.
        self.assertEqual(self.client.delete(url).status_code, 400)
        sin_uso = self.client.post("/api/inventario/", {"nombre": "Insumo sin uso"}, format="json")
        self.assertEqual(self.client.delete(f"/api/inventario/{sin_uso.data['id']}/").status_code, 204)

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

        tabla = Producto.objects.create(
            nombre="Tabla 27 Bocados", precio=16000, categoria="tablas",
        )
        palta = Inventario.objects.create(nombre="Palta", peso_kg="1.000")
        for componente, peso in (("tabla:2:2", "0.030"), ("", "0.040")):
            ingrediente = palta
            if not componente:
                ingrediente = Inventario.objects.create(nombre="Arroz", peso_kg="1.000")
            IngredienteReceta.objects.create(
                producto=tabla, insumo=ingrediente, peso_kg=peso, componente=componente,
            )

        self.mock_create.reset_mock()
        r = self.client.post(
            "/api/pedidos/",
            self._payload(metodo_pago="tienda", detalles=[{
                "producto": tabla.pk, "cantidad": 2,
            }]),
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
        # Nunca se acepta solo: el cajero no puede recibirlo ni aceptarlo.
        self.assertEqual(self.client.post(f"/api/pedidos/{pedido.pk}/recibir/").status_code, 400)
        self.assertEqual(self.client.post(f"/api/pedidos/{pedido.pk}/aceptar/").status_code, 403)
        palta.refresh_from_db()
        self.assertEqual(palta.peso_kg, Decimal("1.000"))
        self.auth(self.admin)
        self.assertEqual(self.client.post(f"/api/pedidos/{pedido.pk}/aceptar/").status_code, 200)
        self.auth(self.cajero)
        recibido = self.client.post(f"/api/pedidos/{pedido.pk}/recibir/")
        self.assertEqual(recibido.status_code, status.HTTP_200_OK)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.RECIBIDO)
        self.assertIsNotNone(pedido.venta_id)
        self.assertEqual(pedido.venta.total, pedido.total)
        self.assertEqual(pedido.venta.metodo_pago, Venta.MetodoPago.EFECTIVO)
        palta.refresh_from_db()
        arroz = IngredienteReceta.objects.get(producto=tabla, componente="").insumo
        # Se descontó una sola vez, al aceptar (2 tablas x 30 g y 2 x 40 g de arroz).
        self.assertEqual(palta.peso_kg, Decimal("0.940"))
        self.assertEqual(arroz.peso_kg, Decimal("0.920"))
        self.assertEqual(pedido.venta.movimientos_inventario.count(), 2)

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

    def _pagar(self):
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        return created

    def _aceptar(self, pedido_id):
        self.auth(self.admin)
        r = self.client.post(f"/api/pedidos/{pedido_id}/aceptar/")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        return r

    def test_pago_autorizado_queda_por_aceptar_sin_venta(self):
        created = self.client.post("/api/pedidos/", self._payload(), format="json").data
        r = self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        self.assertEqual(r.status_code, status.HTTP_302_FOUND)
        self.assertIn("pago=ok", r.url)
        self.assertIn("codigo=", r.url)

        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=created["pedido_id"])
        self.assertEqual(pedido.estado, Pedido.Estado.PAGADO)
        self.assertIsNone(pedido.venta_id)

        self.auth(self.cajero)
        lista = self.client.get("/api/pedidos/")
        self.assertEqual(lista.status_code, status.HTTP_200_OK)
        fila = next(p for p in lista.data["results"] if p["id"] == pedido.id)
        self.assertTrue(fila["por_aceptar"])

        self._aceptar(pedido.pk)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.ACEPTADO)
        self.assertEqual(pedido.aceptado_por, self.admin)
        self.assertEqual(pedido.venta.metodo_pago, Venta.MetodoPago.WEBPAY)
        self.assertEqual(pedido.venta.estado, Venta.Estado.COMPLETADA)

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
        self.assertEqual(Venta.objects.count(), 0)
        self.assertEqual(pedido.estado, Pedido.Estado.PAGADO)
        self._aceptar(pedido.pk)
        self.assertEqual(self.client.post(f"/api/pedidos/{pedido.pk}/aceptar/").status_code, 400)
        self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-test-abc"})
        self.assertEqual(Venta.objects.count(), 1)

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
        created = self._pagar()
        from pos.models import Pedido

        self._aceptar(created["pedido_id"])
        pedido = Pedido.objects.get(pk=created["pedido_id"])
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
        created = self._pagar()
        from pos.models import Pedido

        self._aceptar(created["pedido_id"])
        pedido = Pedido.objects.get(pk=created["pedido_id"])
        r = self.client.patch(
            f"/api/ventas/{pedido.venta_id}/",
            {"estado": "anulada"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        pedido.venta.refresh_from_db()
        self.assertEqual(pedido.venta.estado, Venta.Estado.COMPLETADA)

    def test_recibir_saca_de_bandeja(self):
        created = self._pagar()
        self._aceptar(created["pedido_id"])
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
        self.assertIn("tiempo_estimado_delivery", r.data)
        self.assertIn("tiempo_estimado_retiro", r.data)
        self.assertNotEqual(
            r.data["tiempo_estimado_delivery"], r.data["tiempo_estimado_retiro"]
        )

    def test_admin_edita_tiempos_estimados_delivery_y_retiro(self):
        self.auth(self.admin)
        r = self.client.patch(
            "/api/horario-pedidos/config/",
            {
                "tiempo_estimado_delivery": "Delivery hoy: 45 a 60 min.",
                "tiempo_estimado_retiro": "Retiro en local: 20 min.",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(
            r.data["tiempo_estimado_delivery"], "Delivery hoy: 45 a 60 min."
        )
        self.assertEqual(
            r.data["tiempo_estimado_retiro"], "Retiro en local: 20 min."
        )
        estado = self.client.get("/api/horario-pedidos/")
        self.assertEqual(
            estado.data["tiempo_estimado_delivery"], "Delivery hoy: 45 a 60 min."
        )
        self.assertEqual(
            estado.data["tiempo_estimado_retiro"], "Retiro en local: 20 min."
        )
        # No permite dejar el tiempo estimado vacío (son obligatorios)
        vacio = self.client.patch(
            "/api/horario-pedidos/config/",
            {"tiempo_estimado_retiro": ""},
            format="json",
        )
        self.assertEqual(vacio.status_code, status.HTTP_400_BAD_REQUEST)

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
    def test_cookie_jwt_httponly_y_cabeceras_xss(self):
        # 1. Login emite cookies HttpOnly (access y refresh)
        r = self.client.post(
            "/api/token/",
            {"username": self.cajero.username, "password": "pass1234"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIn("el_tenedor_access", r.cookies)
        self.assertIn("el_tenedor_refresh", r.cookies)
        self.assertTrue(r.cookies["el_tenedor_access"]["httponly"])
        self.assertTrue(r.cookies["el_tenedor_refresh"]["httponly"])

        # Cabeceras de seguridad XSS / clickjacking presentes
        self.assertIn("Content-Security-Policy", r)
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["Referrer-Policy"], "strict-origin-when-cross-origin")

        # 2. /api/me/ autentica usando solo la cookie HttpOnly (sin cabecera Authorization)
        self.client.credentials()
        me = self.client.get("/api/me/")
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertEqual(me.data["username"], self.cajero.username)

        # 3. /api/token/refresh/ funciona leyendo la cookie HttpOnly de refresh (con origen confiable)
        ref = self.client.post(
            "/api/token/refresh/",
            {},
            format="json",
            HTTP_ORIGIN="http://localhost:5180",
        )
        self.assertEqual(ref.status_code, status.HTTP_200_OK)
        self.assertIn("el_tenedor_access", ref.cookies)

        # 4. /api/logout/ revoca el refresh token y limpia las cookies de sesión
        out = self.client.post(
            "/api/logout/",
            {},
            format="json",
            HTTP_ORIGIN="http://localhost:5180",
        )
        self.assertEqual(out.status_code, status.HTTP_200_OK)
        self.assertEqual(out.cookies["el_tenedor_access"].value, "")
        self.assertEqual(out.cookies["el_tenedor_refresh"].value, "")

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

    def test_solo_admin_registra(self):
        self.auth(self.cajero)
        r = self.client.post("/api/gastos/", self.payload(), format="json")
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Gasto.objects.count(), 0)

        self.auth(self.admin)
        r = self.client.post("/api/gastos/", self.payload(), format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["usuario"], self.admin.username)
        self.assertEqual(r.data["estado"], "activo")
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
        self.auth(self.admin)
        self.client.post(
            "/api/gastos/",
            self.payload(monto="3000", medio_pago="efectivo"),
            format="json",
        )
        self.auth(self.cajero)
        r = self.client.get("/api/egresos/efectivo-disponible/")
        self.assertEqual(Decimal(r.data["efectivo_en_caja"]), Decimal("5000.00"))
        self.assertEqual(Decimal(r.data["total_egresos"]), Decimal("0.00"))

    def test_gasto_puede_superar_efectivo_y_ser_de_dias_anteriores(self):
        self.auth(self.admin)
        ayer = timezone.localdate() - timedelta(days=1)
        r = self.client.post(
            "/api/gastos/",
            self.payload(fecha=str(ayer), monto="999999"),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_validaciones(self):
        self.auth(self.admin)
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

    def test_cajero_no_accede_a_costos_y_gastos(self):
        self.auth(self.admin)
        del_admin = self.client.post("/api/gastos/", self.payload(), format="json").data
        self.auth(self.cajero)
        for metodo, url, datos in (
            ("get", "/api/gastos/", None),
            ("get", f"/api/gastos/{del_admin['id']}/", None),
            ("post", "/api/gastos/", self.payload()),
            ("patch", f"/api/gastos/{del_admin['id']}/", {"estado": "anulado"}),
            ("get", "/api/gastos/resumen-semanal/", None),
            ("get", "/api/gastos/resumen/", None),
        ):
            with self.subTest(metodo=metodo, url=url):
                r = getattr(self.client, metodo)(url, datos, format="json") if datos else getattr(self.client, metodo)(url)
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Gasto.objects.count(), 1)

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



class InventarioPorPesoTests(BaseAPITest):
    """
    Reglas del inventario por peso (responsabilidad: inventario e ingredientes).
    Cubren pedidos web sin stock, aceptación solo del Administrador, merma o
    devolución al anular, productos congelados y la preparación Apanado Furay.
    """

    def setUp(self):
        super().setUp()
        from pos.webpay import WebpayCommitResult, WebpayCreateResult, WebpayRefundResult

        parches = {
            "create": patch("pos.webpay.create_transaction"),
            "commit": patch("pos.webpay.commit_transaction"),
            "refund": patch("pos.webpay.refund_transaction"),
            "throttle": patch("pos.views.PedidoViewSet.get_throttles", return_value=[]),
            "horario": patch("pos.views.pedidos_web_abiertos", return_value=True),
        }
        mocks = {nombre: parche.start() for nombre, parche in parches.items()}
        for parche in parches.values():
            self.addCleanup(parche.stop)
        self.mock_refund = mocks["refund"]
        mocks["create"].return_value = WebpayCreateResult(token="tok-inv", url="https://webpay.example/init")
        mocks["commit"].return_value = WebpayCommitResult(
            status="AUTHORIZED", authorization_code="AUTH1", amount=Decimal("5000"),
            buy_order="Ptest", response_code=0,
        )
        self.mock_refund.return_value = WebpayRefundResult(
            type="REVERSED", response_code=0, authorization_code="R1",
        )
        self.salmon = Inventario.objects.create(nombre="Salmón", es_insumo=True, peso_kg="0.100")
        IngredienteReceta.objects.create(producto=self.producto, insumo=self.salmon, peso_kg="0.080")

    def _pedido(self, metodo_pago="tienda", cantidad=2):
        self.client.force_authenticate(user=None)
        r = self.client.post("/api/pedidos/", {
            "nombre_cliente": "Ana Cliente", "telefono": "+56912345678",
            "tipo_entrega": "retiro", "metodo_pago": metodo_pago,
            "detalles": [{"producto": self.producto.pk, "cantidad": cantidad}],
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        if metodo_pago == "webpay":
            self.client.get("/api/pedidos/retorno/", {"token_ws": "tok-inv"})
        return r.data

    def _venta(self, cantidad=1, producto=None):
        self.auth(self.cajero)
        r = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro",
            "detalles": [{"producto": (producto or self.producto).pk, "cantidad": cantidad}],
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        return r.data["id"]

    # --- 1. Pedidos web sin stock -------------------------------------------------

    def test_pedido_sin_stock_avisa_y_solo_admin_acepta_dejando_negativo(self):
        from pos.models import MovimientoInventario, Pedido

        creado = self._pedido(cantidad=2)  # necesita 160 g, hay 100 g
        self.auth(self.cajero)
        fila = next(p for p in self.client.get("/api/pedidos/").data["results"]
                    if p["id"] == creado["pedido_id"])
        self.assertEqual(fila["estado"], Pedido.Estado.EN_TIENDA)
        self.assertEqual(len(fila["faltantes"]), 1)
        self.assertEqual(fila["faltantes"][0]["nombre"], "Salmón")
        self.assertEqual(Decimal(fila["faltantes"][0]["falta"]), Decimal("0.060"))
        self.assertEqual(self.client.post(f"/api/pedidos/{creado['pedido_id']}/aceptar/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/pedidos/{creado['pedido_id']}/cancelar/").status_code, 403)

        self.auth(self.admin)
        r = self.client.post(f"/api/pedidos/{creado['pedido_id']}/aceptar/")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data["estado"], Pedido.Estado.ACEPTADO)
        self.salmon.refresh_from_db()
        self.assertEqual(self.salmon.peso_kg, Decimal("-0.060"))
        movimiento = MovimientoInventario.objects.get(pedido_id=creado["pedido_id"])
        self.assertEqual(movimiento.tipo, MovimientoInventario.Tipo.CONSUMO)
        self.assertEqual(movimiento.peso_kg, Decimal("-0.160"))

    def test_pedido_cancelado_por_stock_avisa_al_cliente_y_devuelve_webpay(self):
        creado = self._pedido(metodo_pago="webpay")
        from pos.models import Pedido

        pedido = Pedido.objects.get(pk=creado["pedido_id"])
        url_estado = f"/api/pedidos/{pedido.pk}/estado/"
        self.assertEqual(self.client.get(url_estado, {"codigo": "otro"}).status_code, 404)
        estado = self.client.get(url_estado, {"codigo": pedido.codigo_seguimiento})
        self.assertEqual(estado.data["estado"], "por_aceptar")

        self.auth(self.admin)
        r = self.client.post(f"/api/pedidos/{pedido.pk}/cancelar/", {"motivo": "sin_stock"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.mock_refund.assert_called_once()
        self.salmon.refresh_from_db()
        self.assertEqual(self.salmon.peso_kg, Decimal("0.100"))
        self.client.force_authenticate(user=None)
        estado = self.client.get(url_estado, {"codigo": pedido.codigo_seguimiento})
        self.assertEqual(estado.data["estado"], "cancelado")
        self.assertEqual(estado.data["titulo"], "Pedido cancelado por insuficiencia de stock")
        self.assertIn("contáctate con el local", estado.data["mensaje"])

    def test_cancelar_falla_si_webpay_no_devuelve(self):
        from pos.models import Pedido
        from pos.webpay import WebpayRefundResult

        self.mock_refund.return_value = WebpayRefundResult(type="FAILED", response_code=99, authorization_code="")
        creado = self._pedido(metodo_pago="webpay")
        self.auth(self.admin)
        r = self.client.post(f"/api/pedidos/{creado['pedido_id']}/cancelar/", format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Pedido.objects.get(pk=creado["pedido_id"]).estado, Pedido.Estado.PAGADO)

    # --- 3. Anulación: merma o devolución -----------------------------------------

    def test_pedido_aceptado_cancelado_sin_preparar_devuelve_inventario(self):
        creado = self._pedido(cantidad=1)
        self.auth(self.admin)
        self.client.post(f"/api/pedidos/{creado['pedido_id']}/aceptar/")
        url = f"/api/pedidos/{creado['pedido_id']}/cancelar/"
        self.assertEqual(self.client.post(url, {"motivo": "otro"}, format="json").status_code, 400)
        r = self.client.post(url, {"motivo": "otro", "destino": "devolucion"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.salmon.refresh_from_db()
        self.assertEqual(self.salmon.peso_kg, Decimal("0.100"))

    def test_anular_venta_exige_destino_y_devuelve_lo_descontado_aunque_cambie_la_receta(self):
        venta_id = self._venta(cantidad=1)
        self.salmon.refresh_from_db()
        self.assertEqual(self.salmon.peso_kg, Decimal("0.020"))
        IngredienteReceta.objects.filter(producto=self.producto).update(peso_kg="0.500")
        self.auth(self.admin)
        url = f"/api/ventas/{venta_id}/"
        self.assertEqual(self.client.patch(url, {"estado": "anulada"}, format="json").status_code, 400)
        r = self.client.patch(url, {"estado": "anulada", "destino": "devolucion"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data["anulacion_inventario"], "devolucion")
        self.salmon.refresh_from_db()
        self.assertEqual(self.salmon.peso_kg, Decimal("0.100"))
        self.assertEqual(self.client.patch(url, {"estado": "anulada", "destino": "devolucion"}, format="json").status_code, 400)
        self.salmon.refresh_from_db()
        self.assertEqual(self.salmon.peso_kg, Decimal("0.100"))

    def test_anular_venta_preparada_registra_merma_en_historial(self):
        venta_id = self._venta(cantidad=1)
        self.auth(self.admin)
        r = self.client.patch(f"/api/ventas/{venta_id}/", {"estado": "anulada", "destino": "merma"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.salmon.refresh_from_db()
        self.assertEqual(self.salmon.peso_kg, Decimal("0.020"))
        historial = self.client.get("/api/inventario/mermas/")
        self.assertEqual(historial.status_code, status.HTTP_200_OK)
        self.assertEqual(len(historial.data), 1)
        merma = historial.data[0]
        self.assertEqual(merma["insumo_nombre"], "Salmón")
        self.assertEqual(merma["producto_nombre"], "Roll Test")
        self.assertEqual(Decimal(merma["peso_kg"]), Decimal("0.080"))
        self.assertEqual(merma["venta"], venta_id)
        self.assertEqual(merma["usuario_nombre"], "admin_test")

    # --- 2. Tablas ------------------------------------------------------------------

    def test_tabla_no_permite_quitar_ingredientes_en_pedido_web(self):
        tabla = Producto.objects.create(nombre="Tabla 27 Bocados", precio=16000, categoria="tablas")
        r = self.client.post("/api/pedidos/", {
            "nombre_cliente": "Ana Cliente", "telefono": "+56912345678",
            "tipo_entrega": "retiro", "metodo_pago": "tienda",
            "detalles": [{"producto": tabla.pk, "cantidad": 1,
                          "seleccion_receta": {"omitidos": ["tabla:0:1"]}}],
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    # --- 4. Papas y aros congelados -----------------------------------------------

    def test_papas_congeladas_descuentan_porcion_fija_y_sus_agregados(self):
        papas = Inventario.objects.create(nombre="Papas fritas congeladas", categoria="congelados",
                                          es_insumo=True, peso_kg="5.000")
        palta = Inventario.objects.create(nombre="Palta", es_insumo=True, peso_kg="1.000")
        self.auth(self.admin)
        alta = self.client.post("/api/productos/", {
            "nombre": "Papas Fritas con Guacamole", "precio": 7000, "categoria": "papas",
            "extra_insumo": papas.pk, "extra_peso_kg": "0.350",
        }, format="json")
        self.assertEqual(alta.status_code, status.HTTP_201_CREATED, alta.data)
        # Lleva agregados: queda inactiva hasta tener su receta.
        self.assertEqual(alta.data["estado"], "inactivo")
        receta = self.client.put(f"/api/productos/{alta.data['id']}/receta/",
                                 [{"insumo": palta.pk, "peso_kg": "0.060"}], format="json")
        self.assertEqual(receta.status_code, status.HTTP_200_OK, receta.data)
        activar = self.client.patch(f"/api/productos/{alta.data['id']}/", {"estado": "activo"}, format="json")
        self.assertEqual(activar.status_code, status.HTTP_200_OK, activar.data)
        aros = self.client.post("/api/productos/", {
            "nombre": "Aros de Cebolla (10u)", "precio": 5000, "categoria": "picoteo",
            "extra_insumo": papas.pk, "extra_peso_kg": "0.200",
        }, format="json")
        self.assertEqual(aros.status_code, status.HTTP_201_CREATED, aros.data)
        otro = self.client.post("/api/productos/", {
            "nombre": "Ceviche", "precio": 5000, "categoria": "ceviches",
            "extra_insumo": papas.pk, "extra_peso_kg": "0.200",
        }, format="json")
        self.assertEqual(otro.status_code, status.HTTP_400_BAD_REQUEST)

        self._venta(cantidad=2, producto=Producto.objects.get(pk=alta.data["id"]))
        papas.refresh_from_db()
        palta.refresh_from_db()
        self.assertEqual(papas.peso_kg, Decimal("4.300"))
        self.assertEqual(palta.peso_kg, Decimal("0.880"))

    # --- 5. Apanado Furay: preparación propia ---------------------------------------

    def test_apanado_furay_descuenta_sus_ingredientes_al_vender(self):
        panko = Inventario.objects.create(nombre="Panko", es_insumo=True, peso_kg="2.000")
        huevo = Inventario.objects.create(nombre="Huevo", es_insumo=True, peso_kg="1.000")
        pollo = Inventario.objects.create(nombre="Pollo", es_insumo=True, peso_kg="3.000")
        self.auth(self.admin)
        alta = self.client.post("/api/inventario/", {
            "nombre": "Apanado Furay", "categoria": "preparaciones", "es_preparacion": True,
            "peso_kg": "9.000",
        }, format="json")
        self.assertEqual(alta.status_code, status.HTTP_201_CREATED, alta.data)
        self.assertIsNone(alta.data["peso_kg"])
        apanado = alta.data["id"]
        url = f"/api/inventario/{apanado}/preparacion/"
        receta = [{"insumo": panko.pk, "peso_kg": "0.600"}, {"insumo": huevo.pk, "peso_kg": "0.400"}]
        r = self.client.put(url, receta, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        ciclo = self.client.put(url, receta + [{"insumo": apanado, "peso_kg": "0.100"}], format="json")
        self.assertEqual(ciclo.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.get(url).data[0]["insumo_nombre"], "Panko")

        bastones = Producto.objects.create(nombre="Bastones de Pollo Furay (5u)", precio=6300, categoria="picoteo")
        self.client.put(f"/api/productos/{bastones.pk}/receta/", [
            {"insumo": pollo.pk, "peso_kg": "0.150"},
            {"insumo": apanado, "peso_kg": "0.050"},
        ], format="json")
        self._venta(cantidad=2, producto=bastones)
        for insumo, esperado in ((panko, "1.940"), (huevo, "0.960"), (pollo, "2.700")):
            insumo.refresh_from_db()
            self.assertEqual(insumo.peso_kg, Decimal(esperado), insumo.nombre)
        self.assertIsNone(Inventario.objects.get(pk=apanado).peso_kg)

        # El aviso de stock mira los ingredientes reales, no la preparación.
        Inventario.objects.filter(pk=panko.pk).update(peso_kg="0.010")
        self.client.force_authenticate(user=None)
        pedido = self.client.post("/api/pedidos/", {
            "nombre_cliente": "Ana Cliente", "telefono": "+56912345678",
            "tipo_entrega": "retiro", "metodo_pago": "tienda",
            "detalles": [{"producto": bastones.pk, "cantidad": 1}],
        }, format="json")
        self.auth(self.cajero)
        fila = next(p for p in self.client.get("/api/pedidos/").data["results"]
                    if p["id"] == pedido.data["pedido_id"])
        self.assertEqual([f["nombre"] for f in fila["faltantes"]], ["Panko"])

    # --- Existencias y ajustes ----------------------------------------------------

    def test_existencia_negativa_se_conserva_al_editar_y_ajuste_queda_registrado(self):
        from pos.models import MovimientoInventario

        self._venta(cantidad=2)  # 0.100 - 0.160 = -0.060
        self.auth(self.admin)
        url = f"/api/inventario/{self.salmon.pk}/"
        datos = self.client.get(url).data
        self.assertEqual(Decimal(datos["peso_kg"]), Decimal("-0.060"))
        r = self.client.patch(url, {"peso_kg": datos["peso_kg"], "notas": "Revisar proveedor"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(self.client.patch(url, {"peso_kg": "-0.500"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"peso_kg": "2.000"}, format="json").status_code, 200)
        ajuste = MovimientoInventario.objects.get(insumo=self.salmon, tipo=MovimientoInventario.Tipo.AJUSTE)
        self.assertEqual(ajuste.peso_kg, Decimal("2.060"))
        self.assertEqual(ajuste.usuario, self.admin)

    def test_preparacion_se_define_solo_por_categoria_y_salsas_no_repiten_nombre(self):
        self.auth(self.admin)
        alta = self.client.post("/api/inventario/", {
            "nombre": "Pollo Furay", "categoria": "carnes", "peso_kg": "1.000",
        }, format="json")
        self.assertFalse(alta.data["es_preparacion"])
        url = f"/api/inventario/{alta.data['id']}/"
        movido = self.client.patch(url, {"categoria": "preparaciones"}, format="json")
        self.assertEqual(movido.status_code, status.HTTP_200_OK, movido.data)
        self.assertTrue(movido.data["es_preparacion"])
        self.assertIsNone(movido.data["peso_kg"])
        # La casilla ya no existe: enviar el dato no cambia nada.
        otra = self.client.post("/api/inventario/", {
            "nombre": "Arroz", "categoria": "secos", "es_preparacion": True,
        }, format="json")
        self.assertFalse(otra.data["es_preparacion"])

        salsa = Producto.objects.create(nombre="Ciboulette", precio=500, categoria="salsas_shawarma")
        r = self.client.post("/api/inventario/", {
            "nombre": "Ciboulette", "categoria": "salsas_liquidas", "producto_stock": salsa.pk,
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["nombre"], "Salsa Ciboulette")

    # --- Compras, mermas manuales y aviso de stock bajo ---------------------------

    def test_compra_suma_a_lo_que_habia_y_parte_de_cero_si_no_habia_registro(self):
        from pos.models import MovimientoInventario

        self.auth(self.admin)
        r = self.client.post(f"/api/inventario/{self.salmon.pk}/compra/", {"peso_kg": "2.500"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(Decimal(r.data["peso_kg"]), Decimal("2.600"))
        nuevo = Inventario.objects.create(nombre="Tocino", es_insumo=True)
        r = self.client.post(f"/api/inventario/{nuevo.pk}/compra/", {"peso_kg": "1.000"}, format="json")
        self.assertEqual(Decimal(r.data["peso_kg"]), Decimal("1.000"))
        bebida = Producto.objects.create(nombre="Sprite", precio=1500, categoria="bebestibles")
        lata = Inventario.objects.create(nombre="Sprite", categoria="bebestibles", producto_stock=bebida, cantidad=None)
        r = self.client.post(f"/api/inventario/{lata.pk}/compra/", {"cantidad": 24}, format="json")
        self.assertEqual(r.data["cantidad"], 24)
        self.assertEqual(self.client.post(f"/api/inventario/{lata.pk}/compra/", {"peso_kg": "1"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(f"/api/inventario/{self.salmon.pk}/compra/", {"peso_kg": "0"}, format="json").status_code, 400)
        self.assertEqual(MovimientoInventario.objects.filter(tipo="compra").count(), 3)
        self.auth(self.cajero)
        self.assertEqual(self.client.post(f"/api/inventario/{self.salmon.pk}/compra/", {"peso_kg": "1"}, format="json").status_code, 403)

    def test_merma_por_echarse_a_perder_resta_y_aparece_en_historial(self):
        self.auth(self.admin)
        r = self.client.post(f"/api/inventario/{self.salmon.pk}/merma/", {
            "peso_kg": "0.030", "motivo": "vencido", "nota": "Olor raro",
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(Decimal(r.data["peso_kg"]), Decimal("0.070"))
        self.assertEqual(self.client.post(f"/api/inventario/{self.salmon.pk}/merma/", {
            "peso_kg": "0.010", "motivo": "anulacion",
        }, format="json").status_code, 400)
        venta_id = self._venta(cantidad=1)
        self.auth(self.admin)
        self.client.patch(f"/api/ventas/{venta_id}/", {"estado": "anulada", "destino": "merma"}, format="json")
        historial = self.client.get("/api/inventario/mermas/").data
        motivos = sorted(m["motivo_display"] for m in historial)
        self.assertEqual(motivos, ["Pedido o venta anulada ya preparada", "Se echó a perder"])

    def test_aviso_cuando_un_insumo_se_esta_acabando(self):
        self.auth(self.admin)
        url = f"/api/inventario/{self.salmon.pk}/"
        r = self.client.patch(url, {"minimo_kg": "0.500"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data["estado_stock"], "bajo")
        alertas = self.client.get("/api/inventario/alertas/").data
        self.assertEqual([(a["nombre"], a["estado"]) for a in alertas], [("Salmón", "bajo")])
        self.client.post(f"/api/inventario/{self.salmon.pk}/compra/", {"peso_kg": "1.000"}, format="json")
        self.assertEqual(self.client.get(url).data["estado_stock"], "ok")
        self.assertEqual(self.client.get("/api/inventario/alertas/").data, [])
        self._venta(cantidad=14)  # 1.100 - 1.120 = -0.020
        self.auth(self.cajero)
        alertas = self.client.get("/api/inventario/alertas/").data
        self.assertEqual([(a["nombre"], a["estado"]) for a in alertas], [("Salmón", "agotado")])
        # Sin existencia cargada no se avisa (aún no se ha contado).
        Inventario.objects.create(nombre="Zanahoria", es_insumo=True, minimo_kg="1.000")
        self.assertEqual(len(self.client.get("/api/inventario/alertas/").data), 1)

    def test_merma_por_unidades_exige_conteo_y_unidad_correcta(self):
        bebida = Producto.objects.create(nombre="Fanta", precio=1500, categoria="bebestibles")
        lata = Inventario.objects.create(nombre="Fanta", categoria="bebestibles", producto_stock=bebida, cantidad=None)
        self.auth(self.admin)
        url = f"/api/inventario/{lata.pk}/merma/"
        self.assertEqual(self.client.post(url, {"cantidad": 1, "motivo": "otro"}, format="json").status_code, 400)
        self.client.post(f"/api/inventario/{lata.pk}/compra/", {"cantidad": 6}, format="json")
        r = self.client.post(url, {"cantidad": 1, "motivo": "otro"}, format="json")
        self.assertEqual(r.data["cantidad"], 5)
        self.assertEqual(self.client.post(f"/api/inventario/{self.salmon.pk}/compra/", {"cantidad": 3}, format="json").status_code, 400)

    def test_merma_por_peso_exige_existencia_registrada(self):
        sin_contar = Inventario.objects.create(nombre="Cebolla", es_insumo=True)
        self.auth(self.admin)
        r = self.client.post(f"/api/inventario/{sin_contar.pk}/merma/", {"peso_kg": "0.100", "motivo": "vencido"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIsNone(Inventario.objects.get(pk=sin_contar.pk).peso_kg)

    def test_preparacion_acepta_insumos_antiguos_por_peso(self):
        pollo = Inventario.objects.create(nombre="Pollo", peso_kg="1.000", es_insumo=False)
        self.auth(self.admin)
        prep = self.client.post("/api/inventario/", {"nombre": "Pollo Furay", "categoria": "preparaciones"}, format="json")
        r = self.client.put(f"/api/inventario/{prep.data['id']}/preparacion/",
                            [{"insumo": pollo.pk, "peso_kg": "0.850"}], format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)

    def test_aji_verde_extra_descuenta_por_porcion_como_vegetal(self):
        aji = Inventario.objects.create(nombre="Ají verde", categoria="vegetales", es_insumo=True, peso_kg="1.000")
        self.auth(self.admin)
        alta = self.client.post("/api/productos/", {
            "nombre": "Ají verde", "precio": 600, "categoria": "extras_shawarma",
            "extra_insumo": aji.pk, "extra_peso_kg": "0.020",
        }, format="json")
        self.assertEqual(alta.status_code, status.HTTP_201_CREATED, alta.data)
        self._venta(cantidad=3, producto=Producto.objects.get(pk=alta.data["id"]))
        aji.refresh_from_db()
        self.assertEqual(aji.peso_kg, Decimal("0.940"))


class PorcionesArmablesTests(BaseAPITest):
    """Arma tu Roll / Gohan y toppings: sin receta, descuentan la porción de cada opción elegida."""

    def setUp(self):
        super().setUp()
        kilo = lambda nombre, **extra: Inventario.objects.create(nombre=nombre, peso_kg="1.000", es_insumo=True, **extra)
        self.arroz = kilo("Arroz sushi")
        self.nori = kilo("Nori")
        self.panko = kilo("Panko")
        self.salmon = kilo("Salmón")
        self.queso = kilo("Queso crema")
        self.palta = kilo("Palta")
        self.pollo = kilo("Pollo")
        self.cebollin = kilo("Cebollín")
        self.merken = kilo("Merkén")
        self.harina = kilo("Harina")
        self.apanado = Inventario.objects.create(nombre="Apanado Furay", categoria="preparaciones", es_insumo=True, es_preparacion=True)
        from pos.models import IngredientePreparacion
        IngredientePreparacion.objects.create(preparacion=self.apanado, insumo=self.harina, peso_kg="0.500")
        porciones = [
            ("roll:base", self.arroz, "0.100"), ("roll:base", self.nori, "0.005"),
            ("roll:envoltura:Panko", self.panko, "0.020"),
            ("roll:relleno:Salmón", self.salmon, "0.060"),
            ("roll:acompanamiento:Queso crema", self.queso, "0.030"),
            ("roll:acompanamiento:Palta", self.palta, "0.040"),
            ("roll:topping:Ceviche", self.salmon, "0.050"),
            ("gohan:base", self.arroz, "0.200"), ("gohan:base", self.queso, "0.040"),
            ("gohan:proteina:Pollo", self.pollo, "0.100"),
            ("gohan:furay", self.apanado, "0.040"),
            ("gohan:vegetal:Palta", self.palta, "0.030"),
            ("gohan:vegetal:Cebollín", self.cebollin, "0.010"),
            ("gohan:espolvoreado:Merkén", self.merken, "0.002"),
        ]
        for componente, insumo, peso in porciones:
            PorcionArmable.objects.create(componente=componente, insumo=insumo, peso_kg=peso)
        self.roll = Producto.objects.create(nombre="Arma tu Roll · Panko", precio=6300, categoria="rolls")
        self.gohan = Producto.objects.create(nombre="Gohan", precio=7000, categoria="gohan")
        self.furay = Producto.objects.create(nombre="Proteína Furay", precio=500, categoria="agregados")
        self.ceviche = Producto.objects.create(nombre="Topping ceviche", precio=1500, categoria="agregados")
        self.teriyaki = Producto.objects.create(nombre="Topping teriyaki", precio=500, categoria="agregados")
        # La migración 0036 ya crea las salsas por sabor.
        self.salsa_teriyaki, _ = Inventario.objects.get_or_create(
            sabor_extra="Teriyaki", defaults={"nombre": "Salsa Teriyaki", "categoria": "salsas_liquidas"})
        self.salsa_teriyaki.cantidad = 10
        self.salsa_teriyaki.save()

    def vender(self, detalles):
        self.auth(self.cajero)
        return self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro", "detalles": detalles,
        }, format="json")

    def peso(self, insumo):
        insumo.refresh_from_db()
        return insumo.peso_kg

    def test_roll_descuenta_base_envoltura_relleno_queso_y_toppings(self):
        r = self.vender([
            {"producto": self.roll.pk, "cantidad": 2, "seleccion_receta": {"elegidos": [
                "roll:relleno:Salmón", "roll:acompanamiento:Queso crema"]}},
            {"producto": self.ceviche.pk, "cantidad": 2},
            {"producto": self.teriyaki.pk, "cantidad": 2},
        ])
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.peso(self.arroz), Decimal("0.800"))
        self.assertEqual(self.peso(self.nori), Decimal("0.990"))
        self.assertEqual(self.peso(self.panko), Decimal("0.960"))
        self.assertEqual(self.peso(self.salmon), Decimal("0.780"))  # 2×60 g relleno + 2×50 g ceviche
        self.assertEqual(self.peso(self.queso), Decimal("0.940"))
        self.assertEqual(self.peso(self.palta), Decimal("1.000"))  # no se eligió
        self.salsa_teriyaki.refresh_from_db()
        self.assertEqual(self.salsa_teriyaki.cantidad, 8)

    def test_gohan_descuenta_base_proteina_vegetales_espolvoreado_y_furay(self):
        r = self.vender([
            {"producto": self.gohan.pk, "cantidad": 1, "seleccion_receta": {"elegidos": [
                "gohan:proteina:Pollo", "gohan:espolvoreado:Merkén",
                "gohan:vegetal:Palta", "gohan:vegetal:Cebollín"]}},
            {"producto": self.furay.pk, "cantidad": 1},
        ])
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.peso(self.arroz), Decimal("0.800"))
        self.assertEqual(self.peso(self.queso), Decimal("0.960"))
        self.assertEqual(self.peso(self.pollo), Decimal("0.900"))
        self.assertEqual(self.peso(self.palta), Decimal("0.970"))
        self.assertEqual(self.peso(self.cebollin), Decimal("0.990"))
        self.assertEqual(self.peso(self.merken), Decimal("0.998"))
        self.assertEqual(self.peso(self.harina), Decimal("0.980"))  # 40 g de apanado × 0,5

    def test_anular_roll_devuelve_lo_descontado(self):
        r = self.vender([{"producto": self.roll.pk, "cantidad": 1, "seleccion_receta": {"elegidos": [
            "roll:relleno:Salmón", "roll:acompanamiento:Palta"]}}])
        self.assertEqual(self.peso(self.salmon), Decimal("0.940"))
        self.auth(self.admin)
        a = self.client.patch(f"/api/ventas/{r.data['id']}/", {"estado": "anulada", "destino": "devolucion"}, format="json")
        self.assertEqual(a.status_code, 200, a.data)
        for insumo in (self.salmon, self.palta, self.arroz, self.panko):
            self.assertEqual(self.peso(insumo), Decimal("1.000"))

    def test_elecciones_fuera_de_carta_se_rechazan(self):
        invalidas = [
            (self.roll, ["roll:relleno:Salmón", "roll:relleno:Camarón"]),
            (self.roll, ["gohan:proteina:Pollo"]),
            (self.roll, ["roll:envoltura:Salmón"]),
            (self.gohan, ["gohan:vegetal:Palta", "gohan:vegetal:Cebollín", "gohan:vegetal:Mango"]),
            (self.gohan, ["gohan:proteina:Langosta"]),
            (self.ceviche, ["roll:relleno:Salmón"]),
        ]
        for producto, elegidos in invalidas:
            r = self.vender([{"producto": producto.pk, "cantidad": 1, "seleccion_receta": {"elegidos": elegidos}}])
            self.assertEqual(r.status_code, 400, (producto.nombre, elegidos))
        self.assertEqual(self.peso(self.salmon), Decimal("1.000"))

    def test_shawarma_con_masa_y_proteina_se_sigue_vendiendo(self):
        shawarma = Producto.objects.create(nombre="Shawarma Italiano", precio=7500, categoria="shawarmas",
                                           descripcion="Carne o Pollo - Tomate - Palta")
        IngredienteReceta.objects.create(producto=shawarma, insumo=self.pollo, peso_kg="0.120",
                                         componente="shawarma:proteina:Pollo")
        r = self.vender([{"producto": shawarma.pk, "cantidad": 1, "seleccion_receta": {
            "elegidos": ["shawarma:masa:tradicional", "shawarma:proteina:Pollo"]}}])
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.peso(self.pollo), Decimal("0.880"))

    def test_salsa_extra_solo_de_la_carta(self):
        salsa = Producto.objects.create(nombre="Salsa extra", precio=800, categoria="agregados")
        ok = self.vender([{"producto": salsa.pk, "cantidad": 1, "seleccion_receta": {"sabor_extra": "Unagui"}}])
        self.assertEqual(ok.status_code, 201, ok.data)
        no = self.vender([{"producto": salsa.pk, "cantidad": 1, "seleccion_receta": {"sabor_extra": "Teriyaki"}}])
        self.assertEqual(no.status_code, 400)

    def test_armables_y_toppings_no_llevan_receta(self):
        self.auth(self.admin)
        for producto in (self.roll, self.gohan, self.furay, self.ceviche, self.teriyaki):
            r = self.client.put(f"/api/productos/{producto.pk}/receta/", [], format="json")
            self.assertEqual(r.status_code, 400, producto.nombre)

    def test_porciones_api_admin_y_cajero(self):
        self.auth(self.cajero)
        self.assertEqual(self.client.put("/api/inventario/porciones/", {
            "componente": "roll:base", "ingredientes": []}, format="json").status_code, 403)
        self.auth(self.admin)
        r = self.client.get("/api/inventario/porciones/")
        self.assertEqual(r.status_code, 200)
        relleno = next(c for g in r.data for c in g["componentes"] if c["componente"] == "roll:relleno:Salmón")
        self.assertEqual(relleno["ingredientes"][0]["peso_kg"], "0.060")
        r = self.client.put("/api/inventario/porciones/", {
            "componente": "roll:relleno:Salmón",
            "ingredientes": [{"insumo": self.salmon.pk, "peso_kg": "0.070"}, {"insumo": self.queso.pk, "peso_kg": "0.010"}],
        }, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(PorcionArmable.objects.filter(componente="roll:relleno:Salmón").count(), 2)
        malos = [
            {"componente": "roll:relleno:Langosta", "ingredientes": []},
            {"componente": "roll:base", "ingredientes": [{"insumo": self.salsa_teriyaki.pk, "peso_kg": "0.010"}]},
            {"componente": "roll:base", "ingredientes": [{"insumo": self.arroz.pk, "peso_kg": "0"}]},
            {"componente": "roll:base", "ingredientes": [
                {"insumo": self.arroz.pk, "peso_kg": "0.1"}, {"insumo": self.arroz.pk, "peso_kg": "0.1"}]},
        ]
        for cuerpo in malos:
            self.assertEqual(self.client.put("/api/inventario/porciones/", cuerpo, format="json").status_code, 400, cuerpo)

    def test_insumo_usado_en_porcion_no_se_elimina(self):
        self.auth(self.admin)
        r = self.client.delete(f"/api/inventario/{self.panko.pk}/")
        self.assertEqual(r.status_code, 400)

    def test_papas_porcion_congelada_y_receta_de_agregados(self):
        papas = Inventario.objects.create(nombre="Papas fritas congeladas", categoria="congelados", peso_kg="5.000", es_insumo=True)
        carne = Inventario.objects.create(nombre="Carne", peso_kg="1.000", es_insumo=True)
        normales = Producto.objects.create(nombre="Papas Fritas Normales", precio=6000, categoria="papas",
                                           extra_insumo=papas, extra_peso_kg="0.300")
        carne_queso = Producto.objects.create(nombre="Papas Fritas Carne Queso", precio=7500, categoria="papas",
                                              extra_insumo=papas, extra_peso_kg="0.300")
        self.auth(self.admin)
        self.assertEqual(self.client.put(f"/api/productos/{normales.pk}/receta/", [], format="json").status_code, 400)
        r = self.client.put(f"/api/productos/{carne_queso.pk}/receta/", [
            {"insumo": carne.pk, "peso_kg": "0.100"}, {"insumo": self.queso.pk, "peso_kg": "0.050"}], format="json")
        self.assertEqual(r.status_code, 200, r.data)
        v = self.vender([{"producto": normales.pk, "cantidad": 1}, {"producto": carne_queso.pk, "cantidad": 2}])
        self.assertEqual(v.status_code, 201, v.data)
        self.assertEqual(self.peso(papas), Decimal("4.100"))
        self.assertEqual(self.peso(carne), Decimal("0.800"))
        self.assertEqual(self.peso(self.queso), Decimal("0.900"))


class ProductosNuevosTests(BaseAPITest):
    """Johanna puede agregar productos sin tocar código: con su receta descuentan inventario."""

    def setUp(self):
        super().setUp()
        self.arroz = Inventario.objects.create(nombre="Arroz", peso_kg="1.000", es_insumo=True)
        self.salmon = Inventario.objects.create(nombre="Salmón", peso_kg="1.000", es_insumo=True)
        self.auth(self.admin)

    def crear(self, **datos):
        return self.client.post("/api/productos/", {"precio": 10000, **datos}, format="json")

    def test_producto_nuevo_queda_inactivo_hasta_tener_receta_y_luego_descuenta(self):
        alta = self.crear(nombre="Sushi Burger Salmón", categoria="gohan")
        self.assertEqual(alta.status_code, 201, alta.data)
        self.assertEqual(alta.data["estado"], "inactivo")
        self.assertFalse(alta.data["inventario"]["descuenta"])
        url = f"/api/productos/{alta.data['id']}/"
        self.assertEqual(self.client.patch(url, {"estado": "activo"}, format="json").status_code, 400)
        r = self.client.put(url + "receta/", [
            {"insumo": self.arroz.pk, "peso_kg": "0.150"}, {"insumo": self.salmon.pk, "peso_kg": "0.080"}], format="json")
        self.assertEqual(r.status_code, 200, r.data)
        activo = self.client.patch(url, {"estado": "activo"}, format="json")
        self.assertEqual(activo.status_code, 200, activo.data)
        self.assertTrue(activo.data["inventario"]["descuenta"])
        self.auth(self.cajero)
        v = self.client.post("/api/ventas/", {"metodo_pago": "efectivo", "tipo_entrega": "retiro",
                                              "detalles": [{"producto": alta.data["id"], "cantidad": 2}]}, format="json")
        self.assertEqual(v.status_code, 201, v.data)
        self.arroz.refresh_from_db()
        self.salmon.refresh_from_db()
        self.assertEqual(self.arroz.peso_kg, Decimal("0.700"))
        self.assertEqual(self.salmon.peso_kg, Decimal("0.840"))

    def test_roll_fijo_nuevo_en_categoria_rolls_usa_receta(self):
        alta = self.crear(nombre="Roll Furay Especial", categoria="rolls")
        r = self.client.put(f"/api/productos/{alta.data['id']}/receta/", [
            {"insumo": self.salmon.pk, "peso_kg": "0.050"}], format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.client.patch(f"/api/productos/{alta.data['id']}/", {"estado": "activo"}, format="json")
        self.auth(self.cajero)
        v = self.client.post("/api/ventas/", {"metodo_pago": "efectivo", "tipo_entrega": "retiro",
                                              "detalles": [{"producto": alta.data["id"], "cantidad": 1}]}, format="json")
        self.assertEqual(v.status_code, 201, v.data)
        self.salmon.refresh_from_db()
        self.assertEqual(self.salmon.peso_kg, Decimal("0.950"))

    def test_productos_que_no_llevan_receta_se_crean_activos(self):
        for datos in ({"nombre": "Kombucha", "categoria": "bebestibles"},
                      {"nombre": "Promo nueva", "categoria": "promociones",
                       "promo_grupos": [{"cantidad": 1, "productos": [self.producto.pk]}]}):
            r = self.crear(**datos)
            self.assertEqual(r.status_code, 201, r.data)
            self.assertEqual(r.data["estado"], "activo")

    def test_productos_del_sistema_no_se_renombran_pero_si_cambian_precio(self):
        for nombre, categoria in (("Gohan", "gohan"), ("Arma tu Roll · Panko", "rolls"), ("Topping teriyaki", "agregados"),
                                  ("Salsa extra", "agregados"), ("Papas Fritas Normales", "papas")):
            producto = Producto.objects.create(nombre=nombre, precio=1000, categoria=categoria)
            url = f"/api/productos/{producto.pk}/"
            r = self.client.patch(url, {"nombre": nombre + " nuevo"}, format="json")
            self.assertEqual(r.status_code, 400, nombre)
            self.assertIn("nombre", r.data)
            self.assertEqual(self.client.patch(url, {"categoria": "picoteo"}, format="json").status_code, 400, nombre)
            ok = self.client.patch(url, {"precio": 1500, "descripcion": "Nueva", "estado": "inactivo"}, format="json")
            self.assertEqual(ok.status_code, 200, ok.data)
            self.assertTrue(ok.data["nombre_fijo"])
        libre = Producto.objects.create(nombre="Gyozas (5u)", precio=6600, categoria="picoteo")
        r = self.client.patch(f"/api/productos/{libre.pk}/", {"nombre": "Gyozas (6u)"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertFalse(r.data["nombre_fijo"])

    def test_avisos_de_inventario_en_productos(self):
        sin_receta = Producto.objects.create(nombre="Ceviche Nuevo", precio=7000, categoria="ceviches")
        bebida = Producto.objects.create(nombre="Limonada", precio=2000, categoria="bebestibles")
        lechuga = Inventario.objects.create(nombre="Lechuga", peso_kg="1.000", es_insumo=True)
        shawarma = Producto.objects.create(nombre="Shawarma Pollo", precio=6700, categoria="shawarmas",
                                           descripcion="Lechuga - Tomate - Pollo Mechado")
        IngredienteReceta.objects.create(producto=shawarma, insumo=lechuga, peso_kg="0.020",
                                         componente="shawarma:ingrediente:Lechuga")
        datos = {p["id"]: p["inventario"] for p in self.client.get("/api/productos/?page_size=500").data["results"]}
        self.assertEqual(datos[sin_receta.pk], {"descuenta": False, "aviso": "Sin receta: no descuenta"})
        self.assertEqual(datos[bebida.pk], {"descuenta": False, "aviso": "Sin vincular en Inventario"})
        self.assertEqual(datos[shawarma.pk], {"descuenta": True, "aviso": ""})
        r = self.client.patch(f"/api/productos/{shawarma.pk}/", {"descripcion": "Lechuga fresca - Tomate - Pollo"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["inventario"]["descuenta"])
        self.assertIn("Lechuga ya no está en la descripción", r.data["inventario"]["aviso"])


class DescuentoEInventarioTests(BaseAPITest):
    """El descuento rebaja el precio, no los ingredientes: el inventario se descuenta completo."""

    def test_venta_con_descuento_descuenta_insumos_completos(self):
        arroz = Inventario.objects.create(nombre="Arroz", peso_kg="1.000", es_insumo=True)
        IngredienteReceta.objects.create(producto=self.producto, insumo=arroz, peso_kg="0.150")
        self.auth(self.admin)
        r = self.client.post("/api/ventas/", {
            "metodo_pago": "efectivo", "tipo_entrega": "retiro", "cobro_delivery": "0", "descuento": "1500",
            "detalles": [{"producto": self.producto.pk, "cantidad": 2}],
            "pagos": [{"metodo": "efectivo", "monto": "8500"}],
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Decimal(r.data["total"]), Decimal("8500.00"))
        arroz.refresh_from_db()
        self.assertEqual(arroz.peso_kg, Decimal("0.700"))
