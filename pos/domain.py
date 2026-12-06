"""
Reglas y constantes transversales de dominio — El Tenedor.

Vive fuera de serializers y vistas para que la capa de servicios no dependa
de DRF ni genere dependencias invertidas.
"""

from django.utils import timezone

from .models import CajaDiaria

USUARIO_PEDIDOS_WEB = "pedidos-web"


def dia_ya_cerrado(fecha_hora):
    """True si existe CajaDiaria para la fecha local de fecha_hora."""
    fecha = timezone.localtime(fecha_hora).date()
    return CajaDiaria.objects.filter(fecha=fecha).exists()
