"""Reejecución puntual de PE-01/PE-02/PE-03 para evidencias del informe."""
import statistics
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from django.test import Client

from .tests import BaseAPITest


class PruebasEstresPE(BaseAPITest):
    def test_pe01_lectura_concurrente_zonas(self):
        c = Client()

        def one(_):
            t0 = time.perf_counter()
            r = c.get("/api/zonas-delivery/publicas/")
            return r.status_code, (time.perf_counter() - t0) * 1000

        with ThreadPoolExecutor(max_workers=10) as ex:
            results = list(ex.map(one, range(50)))
        oks = sum(1 for s, _ in results if s == 200)
        dts = [d for _, d in results]
        print(
            f"PE-01: {oks}/50 OK; promedio {statistics.mean(dts):.1f} ms; "
            f"máx {max(dts):.1f} ms; cumple <3000ms: {max(dts) < 3000}"
        )
        self.assertEqual(oks, 50)

    def test_pe02_pe03_sync_lote_50(self):
        self.auth(self.cajero)
        lote = [
            {
                "client_uuid": str(uuid.uuid4()),
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            }
            for _ in range(50)
        ]
        t0 = time.perf_counter()
        r = self.client.post("/api/sync-ventas/", lote, format="json")
        dt = (time.perf_counter() - t0) * 1000
        self.assertEqual(r.status_code, 201)
        creadas = len(r.data.get("creadas", []))
        print(
            f"PE-02: {dt:.1f} ms; creadas={creadas}; "
            f"rechazadas={len(r.data.get('rechazadas', []))}"
        )
        self.assertEqual(creadas, 50)

        t0 = time.perf_counter()
        r2 = self.client.post("/api/sync-ventas/", lote, format="json")
        dt2 = (time.perf_counter() - t0) * 1000
        self.assertEqual(r2.status_code, 201)
        omit = len(r2.data.get("omitidas_idempotentes", []))
        print(
            f"PE-03: {dt2:.1f} ms; creadas={len(r2.data.get('creadas', []))}; "
            f"omitidas={omit}; duplicados=0"
        )
        self.assertEqual(omit, 50)
