"""
Tests de integridad financiera, sync offline con pagos/zonas y concurrencia.
"""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.utils import timezone
from rest_framework import status

from .models import CajaDiaria, Gasto, PagoVenta, Producto, TurnoCaja, Venta, ZonaDelivery
from .tests import BaseAPITest


class IntegridadCajaYSyncTests(BaseAPITest):
    def test_gasto_creado_y_anulado_actualiza_total_gastos_en_caja_cerrada(self):
        hoy = timezone.localdate()
        self.auth(self.admin)
        cierre = self.client.post("/api/caja-diaria/", {"fecha": str(hoy)}, format="json")
        self.assertEqual(cierre.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(cierre.data["total_gastos"]), Decimal("0.00"))

        gasto_res = self.client.post(
            "/api/gastos/",
            {
                "fecha": str(hoy),
                "tipo": "gasto",
                "categoria": "insumos",
                "descripcion": "Gas cocina",
                "monto": "18500.00",
                "medio_pago": "transferencia",
            },
            format="json",
        )
        self.assertEqual(gasto_res.status_code, status.HTTP_201_CREATED)
        caja = CajaDiaria.objects.get(fecha=hoy)
        self.assertEqual(caja.total_gastos, Decimal("18500.00"))

        anular = self.client.patch(
            f"/api/gastos/{gasto_res.data['id']}/",
            {"estado": "anulado"},
            format="json",
        )
        self.assertEqual(anular.status_code, status.HTTP_200_OK)
        caja.refresh_from_db()
        self.assertEqual(caja.total_gastos, Decimal("0.00"))

    def test_sync_offline_soporta_pagos_mixtos_y_zona_delivery(self):
        zona = ZonaDelivery.objects.create(nombre="Centro", precio=Decimal("2000.00"))
        self.auth(self.cajero)

        # Producto vale 5000 + zona 2000 = 7000; enviamos cobro_delivery falso (100)
        # para confirmar que prevalece el precio real de la zona en el servidor.
        uid_ok = str(uuid.uuid4())
        uid_bad = str(uuid.uuid4())
        r = self.client.post(
            "/api/sync-ventas/",
            [
                {
                    "client_uuid": uid_ok,
                    "tipo_entrega": "delivery",
                    "zona_delivery": zona.id,
                    "cobro_delivery": "100.00",
                    "pagos": [
                        {"metodo": "debito", "monto": "5000.00"},
                        {"metodo": "efectivo", "monto": "2000.00"},
                    ],
                    "detalles": [{"producto": self.producto.id, "cantidad": 1}],
                },
                {
                    "client_uuid": uid_bad,
                    "tipo_entrega": "retiro",
                    "pagos": [{"metodo": "credito", "monto": "1000.00"}],
                    "detalles": [{"producto": self.producto.id, "cantidad": 1}],
                },
            ],
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 1)
        self.assertEqual(len(r.data["rechazadas"]), 1)
        self.assertEqual(r.data["rechazadas"][0]["client_uuid"], uid_bad)

        venta = Venta.objects.get(client_uuid=uid_ok)
        self.assertEqual(venta.total, Decimal("7000.00"))
        self.assertEqual(venta.cobro_delivery, Decimal("2000.00"))
        pagos = dict(venta.pagos.values_list("metodo", "monto"))
        self.assertEqual(
            pagos,
            {
                PagoVenta.MetodoPago.DEBITO: Decimal("5000.00"),
                PagoVenta.MetodoPago.EFECTIVO: Decimal("2000.00"),
            },
        )

    def test_sync_offline_retroactivo_recalcula_turno_cerrado(self):
        ahora = timezone.now()
        inicio_dia = timezone.localtime(ahora).replace(hour=0, minute=0, second=0, microsecond=0)
        apertura = max(inicio_dia, ahora - timedelta(minutes=10))
        cierre_en = max(apertura + timedelta(seconds=2), ahora - timedelta(minutes=2))
        hora_venta = apertura + (cierre_en - apertura) / 2

        turno = TurnoCaja.objects.create(
            fecha=timezone.localdate(),
            numero=1,
            estado=TurnoCaja.Estado.CERRADO,
            fondo_inicial=Decimal("10000.00"),
            abierto_en=apertura,
            cerrado_en=cierre_en,
            usuario_apertura=self.admin,
            usuario_cierre=self.admin,
            efectivo_contado=Decimal("15000.00"),
            efectivo_esperado=Decimal("10000.00"),
            diferencia=Decimal("5000.00"),
        )

        self.auth(self.cajero)
        r = self.client.post(
            "/api/sync-ventas/",
            [
                {
                    "client_uuid": str(uuid.uuid4()),
                    "fecha_hora": hora_venta.isoformat(),
                    "tipo_entrega": "retiro",
                    "pagos": [{"metodo": "efectivo", "monto": "5000.00"}],
                    "detalles": [{"producto": self.producto.id, "cantidad": 1}],
                }
            ],
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(r.data["creadas"]), 1)

        turno.refresh_from_db()
        self.assertEqual(turno.total_efectivo, Decimal("5000.00"))
        self.assertEqual(turno.cantidad_ventas, 1)
        self.assertEqual(turno.efectivo_esperado, Decimal("15000.00"))
        self.assertEqual(turno.diferencia, Decimal("0.00"))

    def test_egreso_considera_fondo_inicial_del_turno_abierto(self):
        self.auth(self.admin)
        abrir = self.client.post(
            "/api/turnos/abrir/",
            {"fondo_inicial": "20000.00"},
            format="json",
        )
        self.assertEqual(abrir.status_code, status.HTTP_201_CREATED)

        self.auth(self.cajero)
        ok = self.client.post(
            "/api/egresos/",
            {"monto": "15000.00", "descripcion": "Compra hielo"},
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_201_CREATED)

        exceso = self.client.post(
            "/api/egresos/",
            {"monto": "6000.00", "descripcion": "Excede fondo"},
            format="json",
        )
        self.assertEqual(exceso.status_code, status.HTTP_400_BAD_REQUEST)

    def test_seed_menu_if_empty_no_sobrescribe_cambios_de_la_duena(self):
        self.producto.precio = Decimal("9990.00")
        self.producto.save(update_fields=["precio"])
        nuevo = Producto.objects.create(
            nombre="Promo Especial Dueña",
            precio=Decimal("12990.00"),
            categoria=Producto.Categoria.PROMOCIONES,
            estado=Producto.Estado.ACTIVO,
        )

        call_command("seed_menu", if_empty=True)

        self.producto.refresh_from_db()
        nuevo.refresh_from_db()
        self.assertEqual(self.producto.precio, Decimal("9990.00"))
        self.assertEqual(nuevo.estado, Producto.Estado.ACTIVO)

    def test_promocion_con_productos_personalizables_acepta_elegidos(self):
        from pos.models import IngredienteReceta, Inventario, PorcionArmable

        roll = Producto.objects.create(
            nombre="Arma tu Roll · Panko",
            precio=Decimal("6300.00"),
            categoria=Producto.Categoria.ROLLS,
        )
        salmon = Inventario.objects.create(nombre="Salmón", peso_kg=Decimal("1.000"))
        PorcionArmable.objects.create(
            componente="roll:relleno:Salmón",
            insumo=salmon,
            peso_kg=Decimal("0.060"),
        )
        self.auth(self.admin)
        promo = self.client.post(
            "/api/productos/",
            {
                "nombre": "Promo Roll Panko",
                "categoria": "promociones",
                "precio": "5990",
                "promo_grupos": [{"cantidad": 1, "productos": [roll.pk]}],
            },
            format="json",
        )
        self.assertEqual(promo.status_code, status.HTTP_201_CREATED, promo.data)

        self.auth(self.cajero)
        venta = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "detalles": [
                    {
                        "producto": promo.data["id"],
                        "cantidad": 1,
                        "seleccion_receta": {
                            "unidades_promo": [
                                {
                                    "producto": roll.pk,
                                    "elegidos": ["roll:relleno:Salmón"],
                                }
                            ]
                        },
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(venta.status_code, status.HTTP_201_CREATED, venta.data)
        salmon.refresh_from_db()
        self.assertEqual(salmon.peso_kg, Decimal("0.940"))

    def test_egreso_en_turno_2_solo_considera_efectivo_del_turno_2(self):
        # Turno 1: fondo 20.000 + venta efectivo 5.000 -> se cierra
        self.auth(self.admin)
        t1 = self.client.post("/api/turnos/abrir/", {"fondo_inicial": "20000.00"}, format="json").data
        self.auth(self.cajero)
        self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        )
        self.auth(self.admin)
        self.client.post(f"/api/turnos/{t1['id']}/cerrar/", {"efectivo_contado": "25000.00"}, format="json")

        # Turno 2: fondo 10.000 sin ventas -> no debe poder sacar 15.000
        self.client.post("/api/turnos/abrir/", {"fondo_inicial": "10000.00"}, format="json")
        self.auth(self.cajero)
        exceso = self.client.post(
            "/api/egresos/",
            {"monto": "15000.00", "descripcion": "Excede turno 2"},
            format="json",
        )
        self.assertEqual(exceso.status_code, status.HTTP_400_BAD_REQUEST)

    def test_comanda_delivery_acepta_zona_delivery(self):
        from pos.models import ZonaDelivery

        zona = ZonaDelivery.objects.create(nombre="Centro Comanda", precio=Decimal("3000.00"))
        self.auth(self.cajero)
        r = self.client.post(
            "/api/comandas/",
            {
                "modalidad": "delivery",
                "zona_delivery": zona.id,
                "lineas": [{"producto": self.producto.id, "cantidad": 1, "observacion": "sin mayo"}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)

