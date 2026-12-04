"""
Inventario con movimientos (consumo, devolución, merma, ajuste), preparaciones
propias (Apanado Furay), productos congelados (papas y aros de cebolla) y
pedidos web que el Administrador debe aceptar.
"""
import secrets

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import pos.models


def preparar_datos(apps, schema_editor):
    alias = schema_editor.connection.alias
    Pedido = apps.get_model("pos", "Pedido")
    Inventario = apps.get_model("pos", "Inventario")

    # Cada pedido existente recibe su propia clave de seguimiento.
    for pedido in Pedido.objects.using(alias).only("pk"):
        Pedido.objects.using(alias).filter(pk=pedido.pk).update(
            codigo_seguimiento=secrets.token_urlsafe(16)
        )
    # Con el flujo anterior, un pedido pagado con venta ya estaba aceptado
    # (su inventario ya se había descontado).
    Pedido.objects.using(alias).filter(estado="pagado", venta__isnull=False).update(estado="aceptado")

    inventario = Inventario.objects.using(alias)
    aros = inventario.filter(nombre__iexact="Aros de cebolla", es_insumo=True).first()
    if aros:
        aros.categoria = "congelados"
        aros.notas = (aros.notas + "\n" if aros.notas else "") + "Se compran congelados."
        aros.save(update_fields=["categoria", "notas"])
    else:
        inventario.create(nombre="Aros de cebolla", categoria="congelados", es_insumo=True,
                          peso_kg=None, notas="Se compran congelados.")
    if not inventario.filter(nombre__iexact="Papas fritas congeladas").exists():
        inventario.create(nombre="Papas fritas congeladas", categoria="congelados",
                          es_insumo=True, peso_kg=None, notas="Se compran congeladas.")
    if not inventario.filter(nombre__iexact="Apanado Furay").exists():
        inventario.create(
            nombre="Apanado Furay", categoria="preparaciones", es_insumo=True,
            es_preparacion=True, peso_kg=None,
            notas="Preparación propia. Completa su receta por cada 1 kg preparado.",
        )


class Migration(migrations.Migration):

    dependencies = [
        ("pos", "0036_vincular_salsas_y_extras"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="inventario",
            name="categoria",
            field=models.CharField(
                choices=[
                    ("pescados", "Pescados y mariscos"), ("carnes", "Carnes y aves"),
                    ("vegetales", "Verduras y frutas"), ("secos", "Arroz, harinas y secos"),
                    ("lacteos", "Lácteos"), ("salsas", "Condimentos por peso"),
                    ("salsas_liquidas", "Salsas líquidas"), ("algas", "Algas y envolturas"),
                    ("congelados", "Congelados (comprados listos)"),
                    ("preparaciones", "Preparaciones propias"),
                    ("bebestibles", "Bebestibles"), ("otros", "Otros"),
                ],
                default="otros",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="inventario",
            name="es_preparacion",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "Preparación propia (por ejemplo, Apanado Furay). No guarda existencia: "
                    "al venderse se descuentan los ingredientes de su receta."
                ),
            ),
        ),
        migrations.CreateModel(
            name="IngredientePreparacion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("peso_kg", models.DecimalField(decimal_places=3, help_text="Kilos del insumo por cada 1 kg de preparación.", max_digits=10)),
                ("insumo", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="usado_en_preparaciones", to="pos.inventario")),
                ("preparacion", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="componentes_preparacion", to="pos.inventario")),
            ],
            options={
                "verbose_name": "ingrediente de preparación",
                "verbose_name_plural": "ingredientes de preparación",
                "constraints": [
                    models.UniqueConstraint(fields=("preparacion", "insumo"), name="preparacion_insumo_unico"),
                    models.CheckConstraint(condition=models.Q(("peso_kg__gt", 0)), name="preparacion_peso_positivo"),
                ],
            },
        ),
        migrations.AddField(
            model_name="venta",
            name="anulacion_inventario",
            field=models.CharField(
                blank=True,
                choices=[("merma", "Se preparó: merma"), ("devolucion", "No se preparó: devuelto al inventario")],
                default="",
                help_text="Qué se hizo con el inventario al anular: merma o devolución.",
                max_length=12,
            ),
        ),
        migrations.AlterField(
            model_name="pedido",
            name="estado",
            field=models.CharField(
                choices=[
                    ("esperando_pago", "Esperando pago"),
                    ("pagado", "Pagado · por aceptar"),
                    ("en_tienda", "Pagar en tienda · por aceptar"),
                    ("aceptado", "Aceptado"),
                    ("recibido", "Recibido"),
                    ("rechazado", "Pago rechazado"),
                    ("cancelado", "Cancelado por el local"),
                ],
                default="esperando_pago",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="pedido",
            name="codigo_seguimiento",
            field=models.CharField(
                db_index=True,
                default=pos.models.generar_codigo_seguimiento,
                help_text="Clave que permite al cliente consultar el estado de su pedido.",
                max_length=32,
            ),
        ),
        migrations.AddField(
            model_name="pedido",
            name="aceptado_por",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="pedidos_aceptados", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="pedido",
            name="aceptado_en",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="pedido",
            name="motivo_cancelacion",
            field=models.CharField(
                blank=True,
                choices=[("sin_stock", "Insuficiencia de stock"), ("otro", "Otro motivo")],
                default="",
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="pedido",
            name="cancelado_por",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="pedidos_cancelados", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="pedido",
            name="cancelado_en",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="MovimientoInventario",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tipo", models.CharField(choices=[("consumo", "Consumo por venta"), ("devolucion", "Devolución por anulación"), ("merma", "Merma"), ("ajuste", "Ajuste manual")], max_length=12)),
                ("peso_kg", models.DecimalField(blank=True, decimal_places=3, help_text="Kilos: negativo descuenta, positivo suma. En mermas, lo perdido.", max_digits=12, null=True)),
                ("cantidad", models.IntegerField(blank=True, help_text="Unidades: negativo descuenta, positivo suma. En mermas, lo perdido.", null=True)),
                ("producto_nombre", models.CharField(blank=True, default="", max_length=150)),
                ("resuelto", models.BooleanField(default=False, help_text="Consumo ya devuelto o pasado a merma (no se puede volver a anular).")),
                ("nota", models.CharField(blank=True, default="", max_length=255)),
                ("creado_en", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("insumo", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="movimientos", to="pos.inventario")),
                ("pedido", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="movimientos_inventario", to="pos.pedido")),
                ("usuario", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="movimientos_inventario", to=settings.AUTH_USER_MODEL)),
                ("venta", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="movimientos_inventario", to="pos.venta")),
            ],
            options={
                "verbose_name": "movimiento de inventario",
                "verbose_name_plural": "movimientos de inventario",
                "ordering": ["-creado_en", "-id"],
            },
        ),
        migrations.RunPython(preparar_datos, migrations.RunPython.noop),
    ]
