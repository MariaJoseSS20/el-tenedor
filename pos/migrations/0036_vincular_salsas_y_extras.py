from django.db import migrations
from django.db.models import Q


SABORES = ("Ajo", "Unagui", "Soya", "Picante", "Teriyaki", "Acevichada")
INSUMOS = {
    "Carne extra": "Carne", "Pollo extra": "Pollo",
    "Pollo furay extra": "Pollo Furay", "Palta extra": "Palta",
}


def vincular(apps, schema_editor):
    alias = schema_editor.connection.alias
    productos = apps.get_model("pos", "Producto").objects.using(alias)
    inventario = apps.get_model("pos", "Inventario").objects.using(alias)
    activos = productos.filter(estado="activo", eliminado=False)
    salsas = inventario.filter(categoria="salsas_liquidas")
    aji = ["Ají verde", "Aji verde"]
    for producto in activos.filter(Q(categoria="salsas_shawarma") | Q(categoria="extras_shawarma", nombre__in=aji)):
        sabor = next((s for s in SABORES if s.casefold() == producto.nombre.casefold()), None)
        vinculado = inventario.filter(producto_stock_id=producto.pk).first()
        por_sabor = salsas.filter(sabor_extra=sabor).first() if sabor else None
        if vinculado:
            if sabor and not por_sabor and not vinculado.sabor_extra:
                vinculado.sabor_extra = sabor
                vinculado.save(update_fields=["sabor_extra"], using=alias)
            continue
        existente = por_sabor or salsas.filter(
            nombre__iexact=producto.nombre, producto_stock_id__isnull=True,
        ).first()
        if existente:
            if existente.producto_stock_id is None:
                existente.producto_stock_id = producto.pk
                if not existente.sabor_extra:
                    existente.sabor_extra = sabor
                existente.save(update_fields=["producto_stock", "sabor_extra"], using=alias)
        else:
            salsas.create(nombre=producto.nombre, categoria="salsas_liquidas",
                          cantidad=None, producto_stock_id=producto.pk, sabor_extra=sabor)

    for sabor in SABORES:
        if not salsas.filter(sabor_extra=sabor).exists():
            existente = salsas.filter(nombre__iexact=sabor, sabor_extra__isnull=True).first()
            if existente:
                existente.sabor_extra = sabor
                existente.save(update_fields=["sabor_extra"], using=alias)
            else:
                salsas.create(nombre=sabor, categoria="salsas_liquidas", cantidad=None, sabor_extra=sabor)

    extras = activos.filter(Q(categoria="extras_shawarma") | Q(categoria="agregados", nombre="Palta extra"),
                           extra_insumo_id__isnull=True).exclude(nombre__in=aji)
    por_peso = inventario.filter(Q(es_insumo=True) | Q(peso_kg__isnull=False)).order_by("pk")
    for extra in extras:
        insumo = por_peso.filter(nombre__iexact=INSUMOS.get(extra.nombre, extra.nombre)).first()
        if insumo:
            extra.extra_insumo_id = insumo.pk
            extra.save(update_fields=["extra_insumo"], using=alias)


class Migration(migrations.Migration):
    dependencies = [("pos", "0035_catalogo_bebestibles")]
    operations = [migrations.RunPython(vincular, migrations.RunPython.noop)]

