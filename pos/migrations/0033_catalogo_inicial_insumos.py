from unicodedata import normalize

from django.db import migrations


CATALOGO = {
    "pescados": ("Salmón", "Camarón", "Kanikama"),
    "carnes": ("Pollo", "Carne", "Pollo Furay", "Tocino", "Jamón serrano"),
    "vegetales": (
        "Lechuga", "Tomate", "Palta", "Palmito", "Cebollín", "Ciboulette",
        "Repollo morado encurtido", "Cebolla", "Cebolla caramelizada",
        "Cebolla frita", "Aros de cebolla", "Pepinillo", "Pepino", "Choclo",
        "Porotos verdes", "Pimentón", "Champiñón", "Mango", "Zanahoria",
        "Encurtido de repollo", "Cebolla morada", "Berenjena crispy",
        "Encurtido de jengibre", "Maíz cancha",
    ),
    "lacteos": ("Queso crema", "Queso fundido", "Queso cheddar"),
    "secos": ("Arroz", "Panko", "Tempura", "Sésamo"),
    "salsas": ("Merkén",),
    "algas": ("Alga nori",),
    "otros": ("Masa tradicional", "Masa multigrano", "Falafel"),
}


def clave(nombre):
    return "".join(caracter for caracter in normalize("NFD", nombre.strip().casefold())
                   if not "\\u0300" <= caracter <= "\\u036f")


def cargar_insumos(apps, schema_editor):
    inventario = apps.get_model("pos", "Inventario")
    registros = inventario.objects.using(schema_editor.connection.alias)
    existentes = {clave(nombre) for nombre in registros.filter(peso_kg__isnull=False)
                  .values_list("nombre", flat=True)}
    existentes.update(clave(nombre) for nombre in registros.filter(es_insumo=True)
                      .values_list("nombre", flat=True))
    for categoria, nombres in CATALOGO.items():
        for nombre in nombres:
            if clave(nombre) in existentes:
                continue
            registros.create(nombre=nombre, categoria=categoria, es_insumo=True, peso_kg=None)
            existentes.add(clave(nombre))


class Migration(migrations.Migration):
    dependencies = [("pos", "0032_insumos_sin_peso")]
    operations = [migrations.RunPython(cargar_insumos, migrations.RunPython.noop)]
