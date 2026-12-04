"""
Inventario más simple de usar:
- Una preparación propia se define solo por la categoría «Preparaciones propias».
- Pollo Furay pasa a ser preparación propia (pollo + Apanado Furay).
- Las salsas líquidas se llaman «Salsa …» para no repetir nombres
  (había dos «Ciboulette» y dos «Merkén»).
"""
from django.db import migrations, models


def ordenar_inventario(apps, schema_editor):
    Inventario = apps.get_model("pos", "Inventario")
    inventario = Inventario.objects.using(schema_editor.connection.alias)
    inventario.filter(nombre__iexact="Pollo Furay", es_insumo=True).update(
        categoria="preparaciones", peso_kg=None,
    )
    inventario.filter(categoria="preparaciones").update(es_preparacion=True, es_insumo=True, peso_kg=None)
    inventario.exclude(categoria="preparaciones").update(es_preparacion=False)
    for salsa in inventario.filter(categoria="salsas_liquidas"):
        nombre = salsa.nombre.strip()
        if nombre and not nombre.casefold().startswith("salsa"):
            salsa.nombre = f"Salsa {nombre}"
            salsa.save(update_fields=["nombre"])


class Migration(migrations.Migration):

    dependencies = [
        ("pos", "0037_inventario_movimientos_y_pedidos_por_aceptar"),
    ]

    operations = [
        migrations.AlterField(
            model_name="inventario",
            name="es_preparacion",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "Se marca solo cuando la categoría es «Preparaciones propias» (ej. Apanado Furay). "
                    "No guarda existencia: al venderse se descuentan los ingredientes de su receta."
                ),
            ),
        ),
        migrations.RunPython(ordenar_inventario, migrations.RunPython.noop),
    ]
