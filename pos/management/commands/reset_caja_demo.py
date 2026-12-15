"""
Deja la caja en cero para una demostración en vivo.

Borra turnos, ventas, egresos, gastos, cajas diarias y pedidos web.
No toca productos, inventario (existencias), usuarios ni recetas.

Uso (Render Shell o local):
  python manage.py reset_caja_demo --confirmar
  python manage.py reset_caja_demo --confirmar --solo-hoy
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from pos.models import (
    CajaDiaria,
    DetallePedido,
    DetalleVenta,
    Egreso,
    Gasto,
    PagoVenta,
    Pedido,
    TurnoCaja,
    Venta,
)


class Command(BaseCommand):
    help = "Borra datos de caja/ventas/pedidos para dejar la demo en cero."

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirmar",
            action="store_true",
            help="Obligatorio: confirma que quieres borrar los datos de caja.",
        )
        parser.add_argument(
            "--solo-hoy",
            action="store_true",
            help="Solo borra lo de la fecha local de hoy (Punta Arenas).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if not options["confirmar"]:
            self.stderr.write(
                self.style.ERROR(
                    "Abortado. Vuelve a ejecutar con --confirmar "
                    "(ej. python manage.py reset_caja_demo --confirmar)."
                )
            )
            return

        hoy = timezone.localdate()
        solo_hoy = options["solo_hoy"]

        ventas = Venta.objects.all()
        egresos = Egreso.objects.all()
        gastos = Gasto.objects.all()
        turnos = TurnoCaja.objects.all()
        cajas = CajaDiaria.objects.all()
        pedidos = Pedido.objects.all()

        if solo_hoy:
            ventas = ventas.filter(fecha_hora__date=hoy)
            egresos = egresos.filter(fecha_hora__date=hoy)
            gastos = gastos.filter(fecha=hoy)
            turnos = turnos.filter(fecha=hoy)
            cajas = cajas.filter(fecha=hoy)
            pedidos = pedidos.filter(creado_en__date=hoy)
            self.stdout.write(f"Alcance: solo {hoy}")
        else:
            self.stdout.write("Alcance: todo el historial de caja/ventas/pedidos")

        ids_venta = list(ventas.values_list("id", flat=True))
        ids_pedido = list(pedidos.values_list("id", flat=True))

        n_pagos = PagoVenta.objects.filter(venta_id__in=ids_venta).count()
        n_det_v = DetalleVenta.objects.filter(venta_id__in=ids_venta).count()
        n_det_p = DetallePedido.objects.filter(pedido_id__in=ids_pedido).count()
        n_ventas = len(ids_venta)
        n_egresos = egresos.count()
        n_gastos = gastos.count()
        n_turnos = turnos.count()
        n_cajas = cajas.count()
        n_pedidos = len(ids_pedido)

        PagoVenta.objects.filter(venta_id__in=ids_venta).delete()
        DetalleVenta.objects.filter(venta_id__in=ids_venta).delete()
        DetallePedido.objects.filter(pedido_id__in=ids_pedido).delete()
        pedidos.delete()
        ventas.delete()
        egresos.delete()
        gastos.delete()
        turnos.delete()
        cajas.delete()

        self.stdout.write(self.style.SUCCESS("Caja dejada en cero para la demo."))
        self.stdout.write(
            f"  Ventas: {n_ventas} (detalles {n_det_v}, pagos {n_pagos})\n"
            f"  Pedidos web: {n_pedidos} (detalles {n_det_p})\n"
            f"  Egresos: {n_egresos}\n"
            f"  Costos/gastos: {n_gastos}\n"
            f"  Turnos: {n_turnos}\n"
            f"  Cajas diarias: {n_cajas}"
        )
        self.stdout.write(
            self.style.WARNING(
                "Nota: el inventario (existencias) no se revirtió. "
                "Solo se limpió lo de caja/ventas/pedidos."
            )
        )
