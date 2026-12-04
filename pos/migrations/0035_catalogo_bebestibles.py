import re
from decimal import Decimal

from django.db import migrations


def vincular_bebestibles(apps, schema_editor):
    alias = schema_editor.connection.alias
    productos = apps.get_model("pos", "Producto").objects.using(alias)
    inventario = apps.get_model("pos", "Inventario").objects.using(alias)
    for producto in productos.filter(categoria="bebestibles", estado="activo", eliminado=False):
        if inventario.filter(producto_stock_id=producto.pk).exists():
            continue
        anterior = inventario.filter(
            categoria="bebestibles", nombre__iexact=producto.nombre,
            producto_stock_id__isnull=True,
        ).order_by("pk").first()
        if anterior:
            anterior.producto_stock_id = producto.pk
            anterior.save(update_fields=["producto_stock"], using=alias)
            continue
        volumen = re.search(r"\b([0-9]{1,5})\s*ml\b", producto.nombre, re.IGNORECASE)
        inventario.create(
            nombre=producto.nombre, categoria="bebestibles",
            producto_stock_id=producto.pk, cantidad=None,
            volumen_litros=Decimal(volumen[1]) / 1000 if volumen else None,
        )


class Migration(migrations.Migration):
    dependencies = [("pos", "0034_bebestibles_sin_conteo")]
    operations = [migrations.RunPython(vincular_bebestibles, migrations.RunPython.noop)]
