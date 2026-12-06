"""Vistas de caja diaria, egresos y gastos."""

from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from ..domain import dia_ya_cerrado
from ..models import Bitacora, CajaDiaria, Egreso, Gasto, TurnoCaja
from ..permissions import EsAdministrador, PermisoEgresos, PermisoGastos
from ..serializers import (
    CajaDiariaCierreSerializer,
    CajaDiariaSerializer,
    EgresoSerializer,
    GastoSerializer,
)
from ..services_caja import (
    rango_dia_local,
    recalcular_caja_si_existe,
    recalcular_gastos_caja_si_existe,
    resumen_gastos,
    semana_de,
    totales_caja_para_fecha,
)
from ..turnos import resumen_dia, resumen_gastos_dia, resumen_turno
from .comun import direccion_ip, parse_fecha_query


class CajaDiariaViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """
    Cierre de caja diario — solo Administrador.
    Al crear, calcula totales desde ventas Completadas de la fecha.
    """

    queryset = CajaDiaria.objects.select_related("usuario_cierre").all()
    permission_classes = [EsAdministrador]

    def permission_denied(self, request, message=None, code=None):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            Bitacora.objects.create(
                usuario=user,
                direccion_ip=direccion_ip(request),
                accion="acceso_denegado",
                detalle="cierre de caja",
            )
        super().permission_denied(request, message, code)

    def get_serializer_class(self):
        if self.action == "create":
            return CajaDiariaCierreSerializer
        return CajaDiariaSerializer

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = CajaDiariaCierreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fecha = serializer.validated_data["fecha"]

        if CajaDiaria.objects.select_for_update().filter(fecha=fecha).exists():
            return Response(
                {"detail": f"Ya existe un cierre de caja para {fecha}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if TurnoCaja.objects.select_for_update().filter(fecha=fecha, estado=TurnoCaja.Estado.ABIERTO).exists():
            return Response(
                {"detail": "Hay un turno abierto. Ciérrelo antes de cerrar el día."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        totales = totales_caja_para_fecha(fecha)
        try:
            caja = CajaDiaria.objects.create(
                fecha=fecha,
                total_efectivo=totales["total_efectivo"],
                total_tarjetas=totales["total_tarjetas"],
                total_debito=totales["total_debito"],
                total_credito=totales["total_credito"],
                total_transferencias=totales["total_transferencias"],
                total_webpay=totales["total_webpay"],
                total_egresos=totales["total_egresos"],
                total_gastos=resumen_gastos_dia(fecha)["total"],
                usuario_cierre=request.user,
            )
        except IntegrityError:
            return Response(
                {"detail": f"Ya existe un cierre de caja para {fecha}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(CajaDiariaSerializer(caja).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="preview")
    def preview(self, request):
        """
        Vista previa del cierre sin persistir.
        Incluye totales por medio de pago y detalle del flujo de caja.
        También informa si la caja de esa fecha ya fue cerrada.
        """
        fecha_str = request.query_params.get("fecha")
        if fecha_str:
            try:
                fecha = date.fromisoformat(fecha_str)
            except ValueError:
                return Response(
                    {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            fecha = timezone.localdate()

        totales = totales_caja_para_fecha(fecha)
        caja_cerrada = CajaDiaria.objects.filter(fecha=fecha).first()

        data = {
            "fecha": fecha,
            "total_efectivo": totales["total_efectivo"],
            "total_tarjetas": totales["total_tarjetas"],
            "total_debito": totales["total_debito"],
            "total_credito": totales["total_credito"],
            "total_transferencias": totales["total_transferencias"],
            "total_webpay": totales["total_webpay"],
            "total_egresos": totales["total_egresos"],
            "efectivo_en_caja": totales["efectivo_en_caja"],
            "egresos": totales["egresos"],
            "cantidad_ventas": totales["cantidad_ventas"],
            "movimientos": totales["movimientos"],
            "cerrada": caja_cerrada is not None,
            "cerrado_en": caja_cerrada.cerrado_en if caja_cerrada is not None else None,
            "usuario_cierre": (
                caja_cerrada.usuario_cierre.username
                if caja_cerrada is not None and caja_cerrada.usuario_cierre
                else None
            ),
        }
        data.update(resumen_dia(fecha, totales))
        data["total_general"] = (
            data["total_efectivo"]
            + data["total_tarjetas"]
            + data["total_debito"]
            + data["total_credito"]
            + data["total_transferencias"]
            + data["total_webpay"]
        )
        return Response(data)


class EgresoViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Salidas de efectivo de la caja.

    - POST: cajero y administrador. Se registra con la hora actual y se
      descuenta del efectivo en caja del día.
    - GET: cajero ve los propios; administrador ve todos. Filtro ?fecha=YYYY-MM-DD.
    - PATCH {"estado": "anulado"}: solo administrador. No se borran.
    - GET efectivo-disponible/: efectivo de ventas, egresos y efectivo en caja.
    """

    serializer_class = EgresoSerializer
    permission_classes = [PermisoEgresos]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    queryset = Egreso.objects.select_related("usuario")

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not getattr(user, "es_administrador", False):
            qs = qs.filter(usuario=user)
        fecha_str = self.request.query_params.get("fecha")
        if fecha_str and self.action == "list":
            try:
                inicio_f, fin_f = rango_dia_local(date.fromisoformat(fecha_str))
                qs = qs.filter(fecha_hora__gte=inicio_f, fecha_hora__lt=fin_f)
            except ValueError as exc:
                raise serializers.ValidationError(
                    {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."}
                ) from exc
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ahora = timezone.now()
        if dia_ya_cerrado(ahora):
            return Response(
                {"detail": "La caja de hoy ya está cerrada. No se pueden registrar egresos."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        monto = serializer.validated_data["monto"]
        hoy = timezone.localtime(ahora).date()
        with transaction.atomic():
            # Bloquea el turno abierto del día (si existe) para serializar egresos concurrentes
            # y calcular el efectivo físicamente disponible en el turno vigente.
            turno_abierto = (
                TurnoCaja.objects.select_for_update()
                .filter(fecha=hoy, estado=TurnoCaja.Estado.ABIERTO)
                .first()
            )
            if turno_abierto is not None:
                disponible = resumen_turno(turno_abierto)["efectivo_esperado"]
            else:
                disponible = totales_caja_para_fecha(hoy)["efectivo_en_caja"]
            if monto > disponible:
                return Response(
                    {
                        "detail": (
                            "No hay suficiente efectivo en caja. "
                            f"Disponible: ${disponible:,.0f}".replace(",", ".")
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            egreso = serializer.save(usuario=request.user, fecha_hora=ahora)

        return Response(self.get_serializer(egreso).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        """Anulación (solo Administrador). Body: {"estado": "anulado"}."""
        egreso = self.get_object()
        if request.data.get("estado") != Egreso.Estado.ANULADO:
            return Response(
                {"detail": "Solo se permite cambiar el estado a 'anulado'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if egreso.estado == Egreso.Estado.ANULADO:
            return Response(
                {"detail": "El egreso ya está anulado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        egreso.estado = Egreso.Estado.ANULADO
        egreso.save(update_fields=["estado"])
        recalcular_caja_si_existe(egreso.fecha_hora)
        return Response(self.get_serializer(egreso).data)

    def update(self, request, *args, **kwargs):
        if kwargs.get("partial"):
            return self.partial_update(request, *args, **kwargs)
        return Response(
            {"detail": 'Use PATCH con {"estado": "anulado"} para anular.'},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    @action(detail=False, methods=["get"], url_path="efectivo-disponible")
    def efectivo_disponible(self, request):
        """Efectivo de ventas del día menos egresos activos."""
        try:
            fecha = parse_fecha_query(request)
        except serializers.ValidationError as exc:
            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)
        totales = totales_caja_para_fecha(fecha)
        return Response(
            {
                "fecha": fecha,
                "total_efectivo": totales["total_efectivo"],
                "total_egresos": totales["total_egresos"],
                "efectivo_en_caja": totales["efectivo_en_caja"],
                "cerrada": CajaDiaria.objects.filter(fecha=fecha).exists(),
            }
        )


class GastoViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Costos y gastos del negocio. NO afectan la caja.

    - POST: cajero y administrador.
    - GET: cajero ve los propios; administrador ve todos.
      Filtros: ?desde=YYYY-MM-DD&hasta=YYYY-MM-DD
    - PATCH {"estado": "anulado"}: solo administrador. No se borran.
    - GET resumen/?desde=&hasta=: solo administrador (día, semana, mes o rango).
    - GET resumen-semanal/?fecha=YYYY-MM-DD: atajo de la semana (lunes a domingo).
    - Filtros de listado: ?tipo=&categoria=&medio_pago=&estado=
    """

    serializer_class = GastoSerializer
    permission_classes = [PermisoGastos]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    queryset = Gasto.objects.select_related("usuario")

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not getattr(user, "es_administrador", False):
            qs = qs.filter(usuario=user)
        if self.action == "list":
            params = self.request.query_params
            for param, lookup in (("desde", "fecha__gte"), ("hasta", "fecha__lte")):
                valor = params.get(param)
                if not valor:
                    continue
                try:
                    qs = qs.filter(**{lookup: date.fromisoformat(valor)})
                except ValueError as exc:
                    raise serializers.ValidationError(
                        {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."}
                    ) from exc
            for campo in ("tipo", "categoria", "medio_pago", "estado"):
                valor = params.get(campo)
                if valor:
                    qs = qs.filter(**{campo: valor})
        return qs

    def perform_create(self, serializer):
        gasto = serializer.save(usuario=self.request.user)
        recalcular_gastos_caja_si_existe(gasto.fecha)

    def partial_update(self, request, *args, **kwargs):
        """Anulación (solo Administrador). Body: {"estado": "anulado"}."""
        gasto = self.get_object()
        if request.data.get("estado") != Gasto.Estado.ANULADO:
            return Response(
                {"detail": "Solo se permite cambiar el estado a 'anulado'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if gasto.estado == Gasto.Estado.ANULADO:
            return Response(
                {"detail": "El registro ya está anulado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        gasto.estado = Gasto.Estado.ANULADO
        gasto.save(update_fields=["estado"])
        recalcular_gastos_caja_si_existe(gasto.fecha)
        return Response(self.get_serializer(gasto).data)

    def update(self, request, *args, **kwargs):
        if kwargs.get("partial"):
            return self.partial_update(request, *args, **kwargs)
        return Response(
            {"detail": 'Use PATCH con {"estado": "anulado"} para anular.'},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    @action(detail=False, methods=["get"], url_path="resumen")
    def resumen(self, request):
        """
        Resumen de un período cualquiera (solo Administrador).
        ?desde=YYYY-MM-DD&hasta=YYYY-MM-DD (por defecto, hoy).
        """
        hoy = timezone.localdate()
        try:
            desde = date.fromisoformat(request.query_params.get("desde") or str(hoy))
            hasta = date.fromisoformat(request.query_params.get("hasta") or str(desde))
        except ValueError:
            return Response(
                {"detail": "Formato de fecha inválido. Use YYYY-MM-DD."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if desde > hasta:
            return Response(
                {"detail": "La fecha 'desde' no puede ser posterior a 'hasta'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(resumen_gastos(desde, hasta))

    @action(detail=False, methods=["get"], url_path="resumen-semanal")
    def resumen_semanal(self, request):
        """Atajo: semana de lunes a domingo que contiene ?fecha=."""
        try:
            fecha = parse_fecha_query(request)
        except serializers.ValidationError as exc:
            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)
        desde, hasta = semana_de(fecha)
        return Response(resumen_gastos(desde, hasta))
