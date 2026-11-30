from django.db import migrations


def incorporar_salsas(apps, schema_editor):
    Producto = apps.get_model("pos", "Producto")
    productos = Producto.objects.using(schema_editor.connection.alias)
    for nombre in ("Picante", "Mostaza miel"):
        if not productos.filter(categoria="salsas_shawarma", nombre=nombre).exists():
            productos.create(categoria="salsas_shawarma", nombre=nombre, precio=500)


class Migration(migrations.Migration):
    dependencies = [
        ("pos", "0019_horarios_promociones"),
        ("pos", "0020_merge_20261130_0731"),
    ]

    operations = [
        migrations.RunPython(incorporar_salsas, migrations.RunPython.noop),
    ]
