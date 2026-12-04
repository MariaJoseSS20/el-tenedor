"""
El ají verde es un vegetal: no existe salsa de ají verde (carta de la dueña).
- Se crea el insumo «Ají verde» en Verduras, por peso.
- El extra de shawarma «Ají verde» descuenta una porción de ese insumo,
  como los demás extras (los gramos los define el local).
- El registro por unidades «Salsa Ají verde» se quita (o, si ya tiene
  movimientos, se desvincula para conservar el historial).
"""
from django.db import migrations


def aji_verde_vegetal(apps, schema_editor):
    alias = schema_editor.connection.alias
    Inventario = apps.get_model("pos", "Inventario")
    Producto = apps.get_model("pos", "Producto")
    Movimiento = apps.get_model("pos", "MovimientoInventario")
    inventario = Inventario.objects.using(alias)

    insumo = inventario.filter(nombre__iexact="Ají verde").exclude(
        categoria__in=["bebestibles", "salsas_liquidas"],
    ).first()
    if insumo is None:
        insumo = inventario.create(nombre="Ají verde", categoria="vegetales", es_insumo=True, peso_kg=None)

    for salsa in inventario.filter(categoria="salsas_liquidas", nombre__iregex=r"^(salsa )?aj[ií] verde$"):
        if Movimiento.objects.using(alias).filter(insumo_id=salsa.pk).exists():
            salsa.producto_stock_id = None
            salsa.notas = "Ya no se usa: el ají verde es un vegetal."
            salsa.save(update_fields=["producto_stock", "notas"])
        else:
            salsa.delete()

    Producto.objects.using(alias).filter(
        categoria="extras_shawarma", nombre__iregex=r"^aj[ií] verde$", extra_insumo__isnull=True,
    ).update(extra_insumo=insumo)


class Migration(migrations.Migration):

    dependencies = [
        ("pos", "0040_insumos_antiguos_por_peso"),
    ]

    operations = [
        migrations.RunPython(aji_verde_vegetal, migrations.RunPython.noop),
    ]
