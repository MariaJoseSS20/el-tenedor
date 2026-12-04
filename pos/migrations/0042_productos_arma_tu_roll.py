"""
Carga los productos del «Arma tu Roll» según la carta de la dueña.
El configurador ya existía en el frontend, pero la base no tenía estos
productos, por lo que el Arma tu Roll no aparecía.
- 15 envolturas (categoría «rolls», nombre «Arma tu Roll · <envoltura>»).
- 4 toppings (categoría «agregados»).
Solo crea los que faltan: si un producto ya existe no cambia su precio.
"""
from decimal import Decimal

from django.db import migrations

ENVOLTURAS = [
    ("Panko", 6300), ("Tempura", 6300), ("Handroll", 6300), ("Palta", 6300),
    ("Ciboulette", 6300), ("Sésamo", 6300), ("Merkén", 6300), ("Queso", 6300),
    ("Salmón", 6700), ("Jamón serrano", 6700), ("Tenedor (doble envoltura)", 7000),
    ("Luco", 6800), ("Hosomaki", 4600), ("Futomaki", 6300), ("Futomaki frito", 6500),
]

TOPPINGS = [
    ("Topping ceviche", 1500), ("Topping acevichada", 500),
    ("Topping teriyaki", 500), ("Topping sriracha mayo", 500),
]


def crear_productos(apps, schema_editor):
    Producto = apps.get_model("pos", "Producto")
    productos = Producto.objects.using(schema_editor.connection.alias)
    nuevos = [
        (f"Arma tu Roll · {env}", f"Envoltura {env}", precio, "rolls")
        for env, precio in ENVOLTURAS
    ] + [
        (nombre, "Topping para Arma tu Roll", precio, "agregados")
        for nombre, precio in TOPPINGS
    ]
    for nombre, descripcion, precio, categoria in nuevos:
        if productos.filter(nombre=nombre).exists():
            continue
        productos.create(
            nombre=nombre, descripcion=descripcion, precio=Decimal(precio),
            categoria=categoria, estado="activo",
        )


class Migration(migrations.Migration):

    dependencies = [
        ("pos", "0041_aji_verde_como_vegetal"),
    ]

    operations = [
        migrations.RunPython(crear_productos, migrations.RunPython.noop),
    ]
