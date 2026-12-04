"""
Pollo, Carne, Lechuga y Palta venían del inventario antiguo sin la marca de
insumo. Si alguien borraba su existencia, desaparecían de la pantalla y de las
recetas. Se marcan como insumos por peso, igual que el resto.
"""
from django.db import migrations


def marcar_insumos(apps, schema_editor):
    Inventario = apps.get_model("pos", "Inventario")
    Inventario.objects.using(schema_editor.connection.alias).filter(
        es_insumo=False, peso_kg__isnull=False,
    ).exclude(categoria__in=["bebestibles", "salsas_liquidas"]).update(es_insumo=True)


class Migration(migrations.Migration):

    dependencies = [
        ("pos", "0039_compras_mermas_y_minimos"),
    ]

    operations = [
        migrations.RunPython(marcar_insumos, migrations.RunPython.noop),
    ]
