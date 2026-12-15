"""Medición PR-01 (no se incluye sola en `manage.py test pos`)."""
import statistics
import time
import uuid

from .tests import BaseAPITest


class MedicionPR01(BaseAPITest):
    def test_medir_tiempo_guardado_venta(self):
        self.auth(self.admin)
        try:
            self.client.post("/api/turnos/abrir/", {"fondo_inicial": "10000"}, format="json")
        except Exception:
            pass
        self.auth(self.cajero)
        times = []
        for _ in range(30):
            payload = {
                "client_uuid": str(uuid.uuid4()),
                "metodo_pago": "efectivo",
                "tipo_entrega": "retiro",
                "cobro_delivery": "0",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            }
            t0 = time.perf_counter()
            r = self.client.post("/api/sync-ventas/", [payload], format="json")
            dt = (time.perf_counter() - t0) * 1000
            self.assertEqual(r.status_code, 201, r.content)
            times.append(dt)
        times_sorted = sorted(times)
        p95 = times_sorted[int(0.95 * (len(times_sorted) - 1))]
        print(
            f"PR-01: n={len(times)}; promedio {statistics.mean(times):.1f} ms; "
            f"máx {max(times):.1f} ms; p95 {p95:.1f} ms; "
            f"cumple <10000ms: {max(times) < 10000}"
        )
