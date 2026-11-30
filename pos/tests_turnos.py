"""
Tests de turnos de caja y del cierre del día que suma ambos turnos.
Se ejecutan junto con el resto: python manage.py test pos
"""

from decimal import Decimal

from django.utils import timezone
from rest_framework import status

from pos.models import CajaDiaria, TurnoCaja
from pos.tests import BaseAPITest


class TurnoCajaTests(BaseAPITest):
    def venta(self, metodo="efectivo", cantidad=1):
        """Venta del producto de prueba ($5.000 c/u) registrada por el cajero."""
        self.auth(self.cajero)
        r = self.client.post(
            "/api/ventas/",
            {
                "metodo_pago": metodo,
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": cantidad}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        return r.data

    def abrir(self, fondo="10000", user=None):
        self.auth(user or self.admin)
        return self.client.post(
            "/api/turnos/abrir/", {"fondo_inicial": fondo}, format="json"
        )

    def cerrar(self, turno_id, contado, user=None):
        self.auth(user or self.admin)
        return self.client.post(
            f"/api/turnos/{turno_id}/cerrar/",
            {"efectivo_contado": contado},
            format="json",
        )

    def test_admin_abre_turno_con_fondo(self):
        r = self.abrir("20000")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["numero"], 1)
        self.assertEqual(r.data["estado"], "abierto")
        self.assertEqual(Decimal(r.data["fondo_inicial"]), Decimal("20000.00"))
        self.assertEqual(r.data["usuario_apertura"], self.admin.username)

        # La cajera ve el turno abierto (para saber que puede vender)
        self.auth(self.cajero)
        actual = self.client.get("/api/turnos/actual/")
        self.assertEqual(actual.data["turno"]["id"], r.data["id"])

    def test_cajero_no_abre_turno(self):
        r = self.abrir("20000", user=self.cajero)
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(TurnoCaja.objects.count(), 0)

    def test_fondo_obligatorio_y_no_negativo(self):
        self.auth(self.admin)
        r = self.client.post("/api/turnos/abrir/", {}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self.client.post("/api/turnos/abrir/", {"fondo_inicial": "-1"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(TurnoCaja.objects.count(), 0)

    def test_no_hay_dos_turnos_abiertos(self):
        self.assertEqual(self.abrir().status_code, status.HTTP_201_CREATED)
        r = self.abrir()
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(TurnoCaja.objects.count(), 1)

    def test_cajero_no_cierra_turno(self):
        turno = self.abrir().data
        r = self.cerrar(turno["id"], "10000", user=self.cajero)
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            TurnoCaja.objects.get(pk=turno["id"]).estado, TurnoCaja.Estado.ABIERTO
        )

    def test_admin_cierra_turno_y_calcula_efectivo_esperado(self):
        turno = self.abrir("10000").data
        self.venta("efectivo")  # 5.000 en efectivo
        self.venta("tarjeta")  # 5.000 en tarjeta
        self.auth(self.cajero)
        r = self.client.post(
            "/api/egresos/",
            {"monto": "2000", "descripcion": "Compra de hielo"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)

        r = self.cerrar(turno["id"], "12500")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        resumen = r.data["resumen"]
        self.assertEqual(r.data["estado"], "cerrado")
        self.assertEqual(r.data["usuario_cierre"], self.admin.username)
        self.assertEqual(resumen["cantidad_ventas"], 2)
        self.assertEqual(resumen["total_efectivo"], Decimal("5000.00"))
        self.assertEqual(resumen["total_tarjetas"], Decimal("5000.00"))
        self.assertEqual(resumen["total_ventas"], Decimal("10000.00"))
        self.assertEqual(resumen["total_egresos"], Decimal("2000.00"))
        # 10.000 fondo + 5.000 efectivo − 2.000 egreso
        self.assertEqual(resumen["efectivo_esperado"], Decimal("13000.00"))
        self.assertEqual(resumen["diferencia"], Decimal("-500.00"))

        r = self.cerrar(turno["id"], "13000")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_dos_turnos_por_dia_como_maximo(self):
        t1 = self.abrir().data
        self.cerrar(t1["id"], "10000")
        t2 = self.abrir().data
        self.assertEqual(t2["numero"], 2)
        self.cerrar(t2["id"], "10000")
        r = self.abrir()
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_venta_se_asigna_al_turno_por_hora(self):
        t1 = self.abrir("0").data
        self.venta("efectivo", cantidad=2)  # 10.000 en turno 1
        self.cerrar(t1["id"], "10000")
        t2 = self.abrir("0").data
        self.venta("efectivo")  # 5.000 en turno 2
        r = self.cerrar(t2["id"], "5000")
        self.assertEqual(r.data["resumen"]["total_ventas"], Decimal("5000.00"))
        self.assertEqual(
            TurnoCaja.objects.get(pk=t1["id"]).total_efectivo, Decimal("10000.00")
        )

    def test_anular_venta_recalcula_turno_cerrado(self):
        t1 = self.abrir("0").data
        venta = self.venta("efectivo")
        self.cerrar(t1["id"], "5000")
        self.auth(self.admin)
        r = self.client.patch(
            f"/api/ventas/{venta['id']}/", {"estado": "anulada"}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        turno = TurnoCaja.objects.get(pk=t1["id"])
        self.assertEqual(turno.total_efectivo, Decimal("0.00"))
        self.assertEqual(turno.efectivo_esperado, Decimal("0.00"))
        self.assertEqual(turno.diferencia, Decimal("5000.00"))

    def test_cierre_del_dia_exige_turnos_cerrados(self):
        turno = self.abrir().data
        self.auth(self.admin)
        fecha = str(timezone.localdate())
        r = self.client.post("/api/caja-diaria/", {"fecha": fecha}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(CajaDiaria.objects.filter(fecha=fecha).exists())

        self.cerrar(turno["id"], "10000")
        self.auth(self.admin)
        r = self.client.post("/api/caja-diaria/", {"fecha": fecha}, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)

        r = self.abrir()
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cierre_del_dia_suma_turnos_y_muestra_gastos(self):
        t1 = self.abrir("10000").data
        self.venta("efectivo", cantidad=2)  # 10.000
        self.cerrar(t1["id"], "20000")
        t2 = self.abrir("10000").data
        self.venta("tarjeta")  # 5.000
        self.cerrar(t2["id"], "10000")

        self.auth(self.admin)
        r = self.client.post(
            "/api/gastos/",
            {
                "fecha": str(timezone.localdate()),
                "tipo": "gasto",
                "categoria": "servicios",
                "descripcion": "Cuenta de luz",
                "monto": "3000",
                "medio_pago": "transferencia",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)

        r = self.client.get("/api/caja-diaria/preview/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        suma = r.data["suma_turnos"]
        self.assertEqual(len(r.data["turnos"]), 2)
        self.assertEqual(suma["total_ventas"], Decimal("15000.00"))
        self.assertEqual(suma["total_efectivo"], Decimal("10000.00"))
        self.assertEqual(suma["total_tarjetas"], Decimal("5000.00"))
        self.assertEqual(suma["fondo_inicial"], Decimal("20000.00"))
        self.assertEqual(r.data["fuera_de_turno"]["cantidad_ventas"], 0)
        # El gasto se informa, pero no cambia el efectivo
        self.assertEqual(r.data["gastos_no_efectivo"]["total"], Decimal("3000.00"))
        self.assertEqual(r.data["efectivo_en_caja"], Decimal("10000.00"))
        self.assertEqual(r.data["resultado_dia"], Decimal("12000.00"))

        r = self.client.post(
            "/api/caja-diaria/", {"fecha": str(timezone.localdate())}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(Decimal(r.data["total_gastos"]), Decimal("3000.00"))

    def test_venta_sin_turno_queda_fuera_de_turno(self):
        self.venta("efectivo")
        self.auth(self.admin)
        r = self.client.get("/api/caja-diaria/preview/")
        self.assertEqual(r.data["fuera_de_turno"]["cantidad_ventas"], 1)
        self.assertEqual(r.data["fuera_de_turno"]["total_ventas"], Decimal("5000.00"))
