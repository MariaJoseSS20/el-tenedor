"""Avisos de inventario en ventas y pedidos (ventas sin stock o sin descuento)."""

from django.db import migrations, models

AYUDA = (
    "Lo que no se pudo descontar bien del inventario: productos que no "
    "descuentan (sin receta u otra configuración) e insumos sin stock suficiente."
)


class Migration(migrations.Migration):

    dependencies = [
        ("pos", "0047_clientes_web"),
    ]

    operations = [
        migrations.AddField(
            model_name="venta",
            name="avisos_inventario",
            field=models.JSONField(blank=True, default=list, help_text=AYUDA),
        ),
        migrations.AddField(
            model_name="pedido",
            name="avisos_inventario",
            field=models.JSONField(blank=True, default=list, help_text=AYUDA),
        ),
    ]
