"""Cuentas de clientes de la página de pedidos web (separadas del personal)."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("pos", "0046_indices_rendimiento"),
    ]

    operations = [
        migrations.CreateModel(
            name="Cliente",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email", models.EmailField(max_length=254, unique=True)),
                ("password", models.CharField(max_length=128)),
                ("nombre", models.CharField(max_length=60)),
                ("apellidos", models.CharField(max_length=80)),
                ("telefono", models.CharField(max_length=30)),
                ("direccion", models.CharField(blank=True, default="", max_length=255)),
                ("rut", models.CharField(blank=True, default="", help_text="Opcional, solo para quien necesita factura. Formato 12345678-9.", max_length=12)),
                ("acepta_privacidad_en", models.DateTimeField(help_text="Cuándo aceptó la política de privacidad al crear la cuenta.")),
                ("version_privacidad", models.CharField(default="2026-12", max_length=20)),
                ("version_sesion", models.PositiveIntegerField(default=1, help_text="Sube al cambiar la contraseña: cierra las sesiones abiertas.")),
                ("ultimo_ingreso", models.DateTimeField(blank=True, null=True)),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "cliente web",
                "verbose_name_plural": "clientes web",
                "ordering": ["-creado_en"],
            },
        ),
        migrations.CreateModel(
            name="RecuperacionClaveCliente",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("token_hash", models.CharField(max_length=64, unique=True)),
                ("expira_en", models.DateTimeField()),
                ("usado_en", models.DateTimeField(blank=True, null=True)),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("cliente", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="recuperaciones", to="pos.cliente")),
            ],
            options={
                "verbose_name": "recuperación de contraseña de cliente",
                "verbose_name_plural": "recuperaciones de contraseña de clientes",
                "ordering": ["-creado_en"],
            },
        ),
        migrations.AddField(
            model_name="pedido",
            name="cliente",
            field=models.ForeignKey(blank=True, help_text="Cuenta del cliente que hizo el pedido desde la página web (si inició sesión).", null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="pedidos", to="pos.cliente"),
        ),
    ]
