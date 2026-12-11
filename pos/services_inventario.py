"""
Inventario por peso: un único cálculo de consumo para revisar stock y descontar.

- calcular_consumo(): qué insumos usa cada línea de una venta o pedido.
- faltantes(): qué insumos no alcanzan (sirve para avisar en los pedidos web).
- descontar_inventario() / descontar_inventario_pedido(): aplican el consumo y
  lo registran en MovimientoInventario. El stock puede quedar en negativo para
  que el local nunca deje de vender.
- resolver_anulacion(): al anular, devuelve exactamente lo descontado o lo
  registra como merma.
- avisos_de_consumo(): guarda en la venta o pedido lo que no se pudo descontar
  bien (sin receta o sin stock), para avisar y para el historial «Ventas sin stock».

Reglas:
- Un insumo por peso sin existencia cargada cuenta como 0 (queda en negativo).
- Un insumo por unidades sin conteo (cantidad vacía) no se controla.
- Una preparación propia (por ejemplo, Apanado Furay) no guarda existencia:
  se descuentan los ingredientes de su receta, proporcionalmente.
"""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import DecimalField, F, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from rest_framework.exceptions import ValidationError

from .armables import SABORES_SALSA_EXTRA, TOPPINGS_SALSA, componentes_de_venta, validar_elegidos
from .models import (
    IngredientePreparacion,
    IngredienteReceta,
    Inventario,
    MovimientoInventario,
    PorcionArmable,
    Producto,
)

CERO = Decimal("0")
CATEGORIAS_POR_UNIDAD = ("bebestibles", "salsas_liquidas")
PROFUNDIDAD_MAXIMA_PREPARACION = 5


def seleccion_para_venta(producto, seleccion):
    unidades = seleccion.get("unidades_promo", [])
    grupos = producto.promo_grupos if producto.categoria == Producto.Categoria.PROMOCIONES else []
    error = {"detalles": f"Revisa los productos incluidos en «{producto.nombre}»."}
    if seleccion.get("sabor_extra") and producto.nombre.strip().casefold() != "salsa extra":
        raise ValidationError({"detalles": "El sabor corresponde a una salsa extra."})
    if seleccion.get("sabor_extra") and seleccion["sabor_extra"] not in SABORES_SALSA_EXTRA:
        raise ValidationError({"detalles": "Esa salsa extra no está en la carta."})
    if not grupos:
        error_eleccion = validar_elegidos(producto, seleccion)
        if error_eleccion:
            raise ValidationError({"detalles": error_eleccion})
        if seleccion.get("salsa_incluida") and producto.categoria != Producto.Categoria.SHAWARMAS:
            raise ValidationError({"detalles": "La salsa incluida corresponde a un shawarma."})
        if unidades:
            raise ValidationError(error)
        validar_tabla_sin_cambios(producto, seleccion)
        return seleccion

    opciones_por_unidad = [
        grupo["productos"] for grupo in grupos for _ in range(grupo["cantidad"])
    ]
    if len(unidades) != len(opciones_por_unidad) or any(
        item["producto"] not in opciones
        for item, opciones in zip(unidades, opciones_por_unidad)
    ):
        raise ValidationError(error)

    ids = {item["producto"] for item in unidades}
    activos = {
        p.pk: p
        for p in Producto.objects.filter(pk__in=ids, estado="activo")
        .exclude(categoria="promociones")
    }
    if activos.keys() != ids or any(
        item.get("salsa_incluida") and activos[item["producto"]].categoria != Producto.Categoria.SHAWARMAS
        for item in unidades
    ):
        raise ValidationError(error)
    for item in unidades:
        producto_unidad = activos[item["producto"]]
        if producto_unidad.categoria == Producto.Categoria.TABLAS and item.get("omitidos"):
            raise ValidationError({"detalles": "Los ingredientes de las tablas no se pueden quitar ni cambiar."})
        error_eleccion = validar_elegidos(producto_unidad, item)
        if error_eleccion:
            raise ValidationError({"detalles": error_eleccion})
    return {"unidades_promo": unidades}


def validar_tabla_sin_cambios(producto, seleccion):
    """Las tablas vienen definidas: no se quitan ni se cambian ingredientes."""
    if producto.categoria == Producto.Categoria.TABLAS and (
        seleccion.get("omitidos") or seleccion.get("elegidos")
    ):
        raise ValidationError({"detalles": "Los ingredientes de las tablas no se pueden quitar ni cambiar."})


def detalles_para_inventario(origen):
    """Líneas de una Venta o un Pedido, con las promociones abiertas por unidad."""
    for detalle in origen.detalles.values("producto_id", "cantidad", "seleccion_receta"):
        seleccion = detalle["seleccion_receta"] or {}
        unidades = seleccion.get("unidades_promo", [])
        if not unidades:
            yield {**detalle, "seleccion_receta": seleccion}
        for item in unidades:
            yield {
                "producto_id": item["producto"],
                "cantidad": detalle["cantidad"],
                "seleccion_receta": item,
            }


@dataclass
class Linea:
    """Consumo de un insumo para un producto vendido."""
    producto_nombre: str
    insumo_id: int
    peso_kg: Decimal | None = None
    unidades: int | None = None


def calcular_consumo(detalles):
    """Devuelve la lista de Linea que consume un conjunto de detalles."""
    detalles = list(detalles)
    productos_ids = {detalle["producto_id"] for detalle in detalles}
    for detalle in detalles:
        salsa = (detalle["seleccion_receta"] or {}).get("salsa_incluida")
        if salsa:
            productos_ids.add(salsa)
    productos = {
        p.pk: p for p in Producto.objects.filter(pk__in=productos_ids)
    }
    recetas = defaultdict(list)
    for ingrediente in IngredienteReceta.objects.filter(producto_id__in=productos_ids).order_by("id"):
        recetas[ingrediente.producto_id].append(ingrediente)
    inventario_sabores = dict(Inventario.objects.filter(
        categoria="salsas_liquidas", sabor_extra__isnull=False,
    ).values_list("sabor_extra", "pk"))
    stock_por_producto = dict(Inventario.objects.filter(
        producto_stock_id__in=productos_ids, categoria__in=CATEGORIAS_POR_UNIDAD,
    ).values_list("producto_stock_id", "pk"))
    componentes_por_detalle = [
        componentes_de_venta(productos[d["producto_id"]], d["seleccion_receta"] or {})
        if d["producto_id"] in productos else None
        for d in detalles
    ]
    porciones = defaultdict(list)
    for porcion in PorcionArmable.objects.filter(componente__in={
        clave for claves in componentes_por_detalle if claves for clave in claves
    }).order_by("id"):
        porciones[porcion.componente].append(porcion)

    lineas = []
    for detalle, componentes in zip(detalles, componentes_por_detalle):
        producto = productos.get(detalle["producto_id"])
        if producto is None:
            continue
        nombre = producto.nombre
        cantidad = detalle["cantidad"]
        seleccion = detalle["seleccion_receta"] or {}

        sabor = seleccion.get("sabor_extra") or TOPPINGS_SALSA.get(nombre.strip().casefold())
        insumo_sabor = inventario_sabores.get(sabor)
        if insumo_sabor is not None:
            lineas.append(Linea(nombre, insumo_sabor, unidades=cantidad))
        elif producto.pk in stock_por_producto:
            lineas.append(Linea(nombre, stock_por_producto[producto.pk], unidades=cantidad))

        salsa = seleccion.get("salsa_incluida")
        if salsa in stock_por_producto:
            nombre_salsa = productos[salsa].nombre if salsa in productos else nombre
            lineas.append(Linea(f"{nombre} · {nombre_salsa}", stock_por_producto[salsa], unidades=cantidad))

        # Producto comprado listo o extra: peso fijo por porción.
        if producto.extra_insumo_id and producto.extra_peso_kg:
            lineas.append(Linea(nombre, producto.extra_insumo_id, peso_kg=producto.extra_peso_kg * cantidad))

        if componentes is not None:
            # Arma tu Roll / Gohan / toppings: sin receta, se descuenta la
            # porción de cada opción elegida.
            for clave in componentes:
                for porcion in porciones[clave]:
                    lineas.append(Linea(nombre, porcion.insumo_id, peso_kg=porcion.peso_kg * cantidad))
            continue

        omitidos = set(seleccion.get("omitidos", []))
        elegidos = set(seleccion.get("elegidos", []))
        for ingrediente in recetas[producto.pk]:
            componente = ingrediente.componente
            clave = f"insumo:{ingrediente.insumo_id}" if componente == "opcional" else componente
            depende_de_eleccion = componente.startswith(
                ("roll:", "gohan:", "shawarma:proteina:", "shawarma:masa:")
            )
            if clave in omitidos or (depende_de_eleccion and componente not in elegidos):
                continue
            lineas.append(Linea(nombre, ingrediente.insumo_id, peso_kg=ingrediente.peso_kg * cantidad))
    return expandir_preparaciones(lineas)


def expandir_preparaciones(lineas):
    """Reemplaza cada preparación propia por los ingredientes de su receta."""
    resultado = list(lineas)
    for _ in range(PROFUNDIDAD_MAXIMA_PREPARACION):
        ids = {linea.insumo_id for linea in resultado if linea.peso_kg is not None}
        preparaciones = set(Inventario.objects.filter(pk__in=ids, es_preparacion=True).values_list("pk", flat=True))
        if not preparaciones:
            return resultado
        componentes = defaultdict(list)
        for item in IngredientePreparacion.objects.filter(preparacion_id__in=preparaciones).order_by("id"):
            componentes[item.preparacion_id].append(item)
        siguiente = []
        for linea in resultado:
            if linea.insumo_id not in preparaciones:
                siguiente.append(linea)
                continue
            for item in componentes[linea.insumo_id]:
                siguiente.append(Linea(
                    linea.producto_nombre, item.insumo_id,
                    peso_kg=(linea.peso_kg * item.peso_kg).quantize(Decimal("0.001")),
                ))
        resultado = siguiente
    raise ValidationError({"detail": "Una preparación se incluye a sí misma en su receta."})


def _insumos(ids):
    return {item.pk: item for item in Inventario.objects.filter(pk__in=ids)}


def _controla_unidades(insumo):
    return insumo.categoria in CATEGORIAS_POR_UNIDAD and insumo.cantidad is not None


def _controla_peso(insumo):
    return insumo.categoria not in CATEGORIAS_POR_UNIDAD and not insumo.es_preparacion


def faltantes(lineas):
    """Insumos cuyo consumo supera la existencia registrada (sin conteo = no se revisa)."""
    peso = defaultdict(lambda: CERO)
    unidades = defaultdict(int)
    for linea in lineas:
        if linea.peso_kg is not None:
            peso[linea.insumo_id] += linea.peso_kg
        if linea.unidades is not None:
            unidades[linea.insumo_id] += linea.unidades
    insumos = _insumos(set(peso) | set(unidades))
    resultado = []
    for insumo_id, requerido in peso.items():
        insumo = insumos.get(insumo_id)
        if insumo is None or not _controla_peso(insumo):
            continue
        disponible = insumo.peso_kg if insumo.peso_kg is not None else CERO
        if requerido > disponible:
            resultado.append({
                "insumo": insumo.pk, "nombre": insumo.nombre, "unidad": "kg",
                "disponible": str(disponible), "requerido": str(requerido),
                "falta": str(requerido - max(disponible, CERO)),
                "sin_registro": insumo.peso_kg is None,
            })
    for insumo_id, requerido in unidades.items():
        insumo = insumos.get(insumo_id)
        if insumo is None or not _controla_unidades(insumo):
            continue
        if requerido > insumo.cantidad:
            resultado.append({
                "insumo": insumo.pk, "nombre": insumo.nombre, "unidad": "u",
                "disponible": str(insumo.cantidad), "requerido": str(requerido),
                "falta": str(requerido - max(insumo.cantidad, 0)),
                "sin_registro": False,
            })
    return sorted(resultado, key=lambda item: item["nombre"].casefold())


def faltantes_de(origen):
    """Faltantes de una Venta o un Pedido según la existencia actual."""
    return faltantes(calcular_consumo(detalles_para_inventario(origen)))


def faltantes_por_pedidos(pedidos):
    """
    Calcula faltantes para un lote de pedidos en consultas acotadas (evita N+1
    al listar la bandeja de pedidos web).
    """
    por_aceptar = [p for p in pedidos if p.estado in p.POR_ACEPTAR]
    if not por_aceptar:
        return {}

    detalles_por_pedido = {}
    todos_detalles = []
    for pedido in por_aceptar:
        items = []
        for det in pedido.detalles.all():
            seleccion = det.seleccion_receta or {}
            unidades = seleccion.get("unidades_promo", [])
            if not unidades:
                items.append({
                    "producto_id": det.producto_id,
                    "cantidad": det.cantidad,
                    "seleccion_receta": seleccion,
                })
            for u in unidades:
                items.append({
                    "producto_id": u["producto"],
                    "cantidad": det.cantidad,
                    "seleccion_receta": u,
                })
        detalles_por_pedido[pedido.pk] = items
        todos_detalles.extend(items)

    if not todos_detalles:
        return {p.pk: [] for p in por_aceptar}

    productos_ids = {d["producto_id"] for d in todos_detalles}
    for d in todos_detalles:
        salsa = (d["seleccion_receta"] or {}).get("salsa_incluida")
        if salsa:
            productos_ids.add(salsa)

    productos = {p.pk: p for p in Producto.objects.filter(pk__in=productos_ids)}
    recetas = defaultdict(list)
    for ing in IngredienteReceta.objects.filter(producto_id__in=productos_ids).order_by("id"):
        recetas[ing.producto_id].append(ing)
    inventario_sabores = dict(Inventario.objects.filter(
        categoria="salsas_liquidas", sabor_extra__isnull=False,
    ).values_list("sabor_extra", "pk"))
    stock_por_producto = dict(Inventario.objects.filter(
        producto_stock_id__in=productos_ids, categoria__in=CATEGORIAS_POR_UNIDAD,
    ).values_list("producto_stock_id", "pk"))

    componentes_cache = {}
    claves_porcion = set()
    for pedido_id, items in detalles_por_pedido.items():
        lista_comp = []
        for d in items:
            prod = productos.get(d["producto_id"])
            comp = componentes_de_venta(prod, d["seleccion_receta"] or {}) if prod else None
            lista_comp.append(comp)
            if comp:
                claves_porcion.update(comp)
        componentes_cache[pedido_id] = lista_comp

    porciones = defaultdict(list)
    if claves_porcion:
        for porcion in PorcionArmable.objects.filter(componente__in=claves_porcion).order_by("id"):
            porciones[porcion.componente].append(porcion)

    lineas_por_pedido = {}
    insumos_ids = set()
    for pedido_id, items in detalles_por_pedido.items():
        lineas = []
        for d, componentes in zip(items, componentes_cache[pedido_id]):
            producto = productos.get(d["producto_id"])
            if producto is None:
                continue
            nombre = producto.nombre
            cantidad = d["cantidad"]
            seleccion = d["seleccion_receta"] or {}

            sabor = seleccion.get("sabor_extra") or TOPPINGS_SALSA.get(nombre.strip().casefold())
            insumo_sabor = inventario_sabores.get(sabor)
            if insumo_sabor is not None:
                lineas.append(Linea(nombre, insumo_sabor, unidades=cantidad))
            elif producto.pk in stock_por_producto:
                lineas.append(Linea(nombre, stock_por_producto[producto.pk], unidades=cantidad))

            salsa = seleccion.get("salsa_incluida")
            if salsa in stock_por_producto:
                nombre_salsa = productos[salsa].nombre if salsa in productos else nombre
                lineas.append(Linea(f"{nombre} · {nombre_salsa}", stock_por_producto[salsa], unidades=cantidad))

            if producto.extra_insumo_id and producto.extra_peso_kg:
                lineas.append(Linea(nombre, producto.extra_insumo_id, peso_kg=producto.extra_peso_kg * cantidad))

            if componentes is not None:
                for clave in componentes:
                    for porcion in porciones[clave]:
                        lineas.append(Linea(nombre, porcion.insumo_id, peso_kg=porcion.peso_kg * cantidad))
                continue

            omitidos = set(seleccion.get("omitidos", []))
            elegidos = set(seleccion.get("elegidos", []))
            for ingrediente in recetas[producto.pk]:
                componente = ingrediente.componente
                clave = f"insumo:{ingrediente.insumo_id}" if componente == "opcional" else componente
                depende_de_eleccion = componente.startswith(
                    ("roll:", "gohan:", "shawarma:proteina:", "shawarma:masa:")
                )
                if clave in omitidos or (depende_de_eleccion and componente not in elegidos):
                    continue
                lineas.append(Linea(nombre, ingrediente.insumo_id, peso_kg=ingrediente.peso_kg * cantidad))
        lineas_por_pedido[pedido_id] = lineas
        for l in lineas:
            insumos_ids.add(l.insumo_id)

    # Expandir preparaciones propias en bloque.
    for _ in range(PROFUNDIDAD_MAXIMA_PREPARACION):
        preparaciones = set(
            Inventario.objects.filter(pk__in=insumos_ids, es_preparacion=True).values_list("pk", flat=True)
        )
        if not preparaciones:
            break
        comp_prep = defaultdict(list)
        for item in IngredientePreparacion.objects.filter(preparacion_id__in=preparaciones).order_by("id"):
            comp_prep[item.preparacion_id].append(item)
        nuevos_ids = set()
        for pedido_id, lineas in lineas_por_pedido.items():
            siguiente = []
            for linea in lineas:
                if linea.peso_kg is None or linea.insumo_id not in preparaciones:
                    siguiente.append(linea)
                    nuevos_ids.add(linea.insumo_id)
                    continue
                for item in comp_prep[linea.insumo_id]:
                    siguiente.append(Linea(
                        linea.producto_nombre, item.insumo_id,
                        peso_kg=(linea.peso_kg * item.peso_kg).quantize(Decimal("0.001")),
                    ))
                    nuevos_ids.add(item.insumo_id)
            lineas_por_pedido[pedido_id] = siguiente
        insumos_ids = nuevos_ids

    insumos = _insumos(insumos_ids)
    resultado_final = {}
    for pedido_id, lineas in lineas_por_pedido.items():
        peso = defaultdict(lambda: CERO)
        unidades = defaultdict(int)
        for linea in lineas:
            if linea.peso_kg is not None:
                peso[linea.insumo_id] += linea.peso_kg
            if linea.unidades is not None:
                unidades[linea.insumo_id] += linea.unidades
        falt = []
        for insumo_id, requerido in peso.items():
            insumo = insumos.get(insumo_id)
            if insumo is None or not _controla_peso(insumo):
                continue
            disponible = insumo.peso_kg if insumo.peso_kg is not None else CERO
            if requerido > disponible:
                falt.append({
                    "insumo": insumo.pk, "nombre": insumo.nombre, "unidad": "kg",
                    "disponible": str(disponible), "requerido": str(requerido),
                    "falta": str(requerido - max(disponible, CERO)),
                    "sin_registro": insumo.peso_kg is None,
                })
        for insumo_id, requerido in unidades.items():
            insumo = insumos.get(insumo_id)
            if insumo is None or not _controla_unidades(insumo):
                continue
            if requerido > insumo.cantidad:
                falt.append({
                    "insumo": insumo.pk, "nombre": insumo.nombre, "unidad": "u",
                    "disponible": str(insumo.cantidad), "requerido": str(requerido),
                    "falta": str(requerido - max(insumo.cantidad, 0)),
                    "sin_registro": False,
                })
        resultado_final[pedido_id] = sorted(falt, key=lambda item: item["nombre"].casefold())
    return resultado_final


def _peso(expresion):
    return Coalesce(
        expresion, Value(CERO),
        output_field=DecimalField(max_digits=10, decimal_places=3),
    )


def aplicar_consumo(lineas, *, venta=None, pedido=None, usuario=None, momento=None):
    """Descuenta del inventario y deja un movimiento por cada línea aplicada."""
    momento = momento or timezone.now()
    insumos = _insumos({linea.insumo_id for linea in lineas})
    movimientos = []
    for linea in lineas:
        insumo = insumos.get(linea.insumo_id)
        if insumo is None:
            continue
        if linea.peso_kg is not None and _controla_peso(insumo):
            movimientos.append(MovimientoInventario(
                insumo=insumo, tipo=MovimientoInventario.Tipo.CONSUMO,
                peso_kg=-linea.peso_kg, producto_nombre=linea.producto_nombre[:150],
                venta=venta, pedido=pedido, usuario=usuario, creado_en=momento,
            ))
        elif linea.unidades is not None and _controla_unidades(insumo):
            movimientos.append(MovimientoInventario(
                insumo=insumo, tipo=MovimientoInventario.Tipo.CONSUMO,
                cantidad=-linea.unidades, producto_nombre=linea.producto_nombre[:150],
                venta=venta, pedido=pedido, usuario=usuario, creado_en=momento,
            ))
    _mover_stock(movimientos, signo=1, momento=momento)
    MovimientoInventario.objects.bulk_create(movimientos)
    return movimientos


def _mover_stock(movimientos, *, signo, momento):
    """Suma (o resta) a la existencia lo indicado por los movimientos, por insumo."""
    peso = defaultdict(lambda: CERO)
    unidades = defaultdict(int)
    for movimiento in movimientos:
        if movimiento.peso_kg is not None:
            peso[movimiento.insumo_id] += movimiento.peso_kg * signo
        if movimiento.cantidad is not None:
            unidades[movimiento.insumo_id] += movimiento.cantidad * signo
    for insumo_id, delta in sorted(peso.items()):
        Inventario.objects.filter(pk=insumo_id).update(
            peso_kg=_peso(F("peso_kg")) + delta, ultima_actualizacion=momento,
        )
    for insumo_id, delta in sorted(unidades.items()):
        Inventario.objects.filter(pk=insumo_id, cantidad__isnull=False).update(
            cantidad=F("cantidad") + delta, ultima_actualizacion=momento,
        )


def _motivo_sin_descuento(producto):
    """Por qué un producto vendido no descontó nada del inventario."""
    from .serializers.inventario import estado_inventario_producto

    aviso = estado_inventario_producto(producto).get("aviso") or ""
    if aviso:
        return aviso
    if producto.categoria in CATEGORIAS_POR_UNIDAD:
        return "Sin cantidad contada en Inventario: no se descontó"
    return "No se descontó del inventario"


def avisos_de_consumo(detalles, sin_stock, movimientos):
    """
    Arma los avisos de una venta o pedido:
    - sin_descuento: el producto no restó nada (sin receta, sin porción, sin cantidad contada).
    - sin_stock: el insumo no tenía existencia suficiente (o no estaba contado) y quedó en negativo.
    """
    nombres_con_movimiento = {m.producto_nombre for m in movimientos}
    productos = {
        p.pk: p for p in Producto.objects.filter(pk__in={d["producto_id"] for d in detalles})
    }
    avisos = []
    vistos = set()
    for detalle in detalles:
        producto = productos.get(detalle["producto_id"])
        if producto is None or producto.pk in vistos:
            continue
        nombre = producto.nombre[:150]
        if any(n == nombre or n.startswith(f"{nombre} · ") for n in nombres_con_movimiento):
            continue
        vistos.add(producto.pk)
        avisos.append({
            "tipo": "sin_descuento",
            "producto": producto.nombre,
            "motivo": _motivo_sin_descuento(producto),
        })
    for faltante in sin_stock:
        avisos.append({
            "tipo": "sin_stock",
            "insumo": faltante["nombre"],
            "unidad": faltante["unidad"],
            "disponible": faltante["disponible"],
            "falta": faltante["falta"],
            "sin_registro": faltante["sin_registro"],
        })
    return avisos


def _descontar_con_avisos(origen, *, venta=None, pedido=None, usuario=None, momento=None):
    """Descuenta, y guarda en la venta o pedido lo que no se pudo descontar bien."""
    detalles = list(detalles_para_inventario(origen))
    lineas = calcular_consumo(detalles)
    sin_stock = faltantes(lineas)  # antes de descontar: con la existencia previa
    movimientos = aplicar_consumo(
        lineas, venta=venta, pedido=pedido, usuario=usuario, momento=momento,
    )
    avisos = avisos_de_consumo(detalles, sin_stock, movimientos)
    if avisos or origen.avisos_inventario:
        origen.avisos_inventario = avisos
        origen.save(update_fields=["avisos_inventario"])
    return movimientos


def descontar_inventario(venta, usuario=None):
    """Aplica el consumo de una venta registrada en caja (o sincronizada)."""
    return _descontar_con_avisos(
        venta, venta=venta, usuario=usuario or venta.cajero, momento=venta.fecha_hora,
    )


def descontar_inventario_pedido(pedido, usuario):
    """Aplica el consumo de un pedido web cuando el Administrador lo acepta."""
    return _descontar_con_avisos(pedido, pedido=pedido, usuario=usuario)


def resolver_anulacion(movimientos, destino, usuario, nota=""):
    """
    Cierra los consumos de una venta o pedido anulado.
    - devolucion: vuelve a sumar exactamente lo descontado.
    - merma: el stock queda descontado y se registra la pérdida.
    """
    from .models import Venta

    momento = timezone.now()
    consumos = list(
        movimientos.select_for_update().filter(
            tipo=MovimientoInventario.Tipo.CONSUMO, resuelto=False,
        )
    )
    if not consumos:
        return []
    if destino not in Venta.DestinoAnulacion.values:
        raise ValidationError(
            {"destino": "Indica si el producto se preparó (merma) o si se devuelve al inventario."}
        )
    nuevo_tipo = (
        MovimientoInventario.Tipo.DEVOLUCION
        if destino == Venta.DestinoAnulacion.DEVOLUCION
        else MovimientoInventario.Tipo.MERMA
    )
    motivo = MovimientoInventario.MotivoMerma.ANULACION if nuevo_tipo == MovimientoInventario.Tipo.MERMA else ""
    nuevos = [
        MovimientoInventario(
            insumo_id=consumo.insumo_id, tipo=nuevo_tipo,
            peso_kg=None if consumo.peso_kg is None else -consumo.peso_kg,
            cantidad=None if consumo.cantidad is None else -consumo.cantidad,
            producto_nombre=consumo.producto_nombre, venta=consumo.venta,
            pedido=consumo.pedido, usuario=usuario, nota=nota[:255], creado_en=momento,
            motivo_merma=motivo,
        )
        for consumo in consumos
    ]
    if nuevo_tipo == MovimientoInventario.Tipo.DEVOLUCION:
        _mover_stock(nuevos, signo=1, momento=momento)
    MovimientoInventario.objects.bulk_create(nuevos)
    MovimientoInventario.objects.filter(pk__in=[c.pk for c in consumos]).update(resuelto=True)
    return nuevos


def _cantidad_movimiento(insumo, peso_kg, cantidad):
    """Valida que el movimiento use la unidad del insumo (kg o unidades) y sea positivo."""
    if insumo.es_preparacion:
        raise ValidationError({"detail": "Una preparación propia no lleva existencia: registra sus ingredientes."})
    if insumo.categoria in CATEGORIAS_POR_UNIDAD:
        if cantidad is None or cantidad <= 0:
            raise ValidationError({"cantidad": "Indica cuántas unidades (más de 0)."})
        return None, cantidad
    if cantidad is not None:
        raise ValidationError({"peso_kg": "Este insumo se controla por peso: indica kilos o gramos."})
    if peso_kg is None or peso_kg <= 0:
        raise ValidationError({"peso_kg": "Indica el peso (más de 0)."})
    return peso_kg, None


def registrar_compra(insumo, usuario, *, peso_kg=None, cantidad=None, nota=""):
    """Suma lo que llegó a lo que ya había (si no había nada registrado, parte de 0)."""
    peso, unidades = _cantidad_movimiento(insumo, peso_kg, cantidad)
    momento = timezone.now()
    movimiento = MovimientoInventario(
        insumo=insumo, tipo=MovimientoInventario.Tipo.COMPRA, peso_kg=peso, cantidad=unidades,
        usuario=usuario, nota=(nota or "")[:255], creado_en=momento,
    )
    if unidades is not None:
        # Un insumo por unidades sin conteo empieza a contarse desde esta compra.
        Inventario.objects.filter(pk=insumo.pk, cantidad__isnull=True).update(cantidad=0)
    _mover_stock([movimiento], signo=1, momento=momento)
    movimiento.save()
    return movimiento


def registrar_merma_manual(insumo, usuario, *, motivo, peso_kg=None, cantidad=None, nota=""):
    """Resta lo que se perdió (se echó a perder u otro motivo) y lo deja en el historial de mermas."""
    if motivo not in (MovimientoInventario.MotivoMerma.VENCIDO, MovimientoInventario.MotivoMerma.OTRO):
        raise ValidationError({"motivo": "Elige si se echó a perder u otro motivo."})
    peso, unidades = _cantidad_movimiento(insumo, peso_kg, cantidad)
    if (unidades is not None and insumo.cantidad is None) or (peso is not None and insumo.peso_kg is None):
        # Sin conteo no hay de dónde restar: primero hay que contar o registrar una compra.
        raise ValidationError({"detail": "Este insumo aún no tiene existencia registrada. Cuéntalo o registra una compra primero."})
    momento = timezone.now()
    movimiento = MovimientoInventario(
        insumo=insumo, tipo=MovimientoInventario.Tipo.MERMA, motivo_merma=motivo,
        peso_kg=peso, cantidad=unidades, usuario=usuario,
        nota=(nota or "")[:255], creado_en=momento,
    )
    _mover_stock([movimiento], signo=-1, momento=momento)
    movimiento.save()
    return movimiento


def estado_stock(insumo):
    """
    "agotado": existencia registrada en 0 o menos.
    "bajo": existencia en el mínimo o por debajo.
    "sin_registro": aún no se carga la existencia.
    "ok": todo bien (o sin mínimo definido).
    Las preparaciones propias no llevan existencia: siempre "ok".
    """
    if insumo.es_preparacion:
        return "ok"
    if insumo.categoria in CATEGORIAS_POR_UNIDAD:
        existencia, minimo = insumo.cantidad, insumo.minimo_cantidad
    else:
        existencia, minimo = insumo.peso_kg, insumo.minimo_kg
    if existencia is None:
        return "sin_registro"
    if existencia <= 0:
        return "agotado"
    if minimo is not None and existencia <= minimo:
        return "bajo"
    return "ok"


def registrar_ajuste(insumo, antes, usuario, momento=None):
    """Deja constancia de una corrección manual de existencia."""
    momento = momento or timezone.now()
    peso = None
    cantidad = None
    if antes.peso_kg != insumo.peso_kg and insumo.peso_kg is not None:
        peso = insumo.peso_kg - (antes.peso_kg or CERO)
    if antes.cantidad != insumo.cantidad and insumo.cantidad is not None:
        cantidad = insumo.cantidad - (antes.cantidad or 0)
    if peso is None and cantidad is None:
        return None
    return MovimientoInventario.objects.create(
        insumo=insumo, tipo=MovimientoInventario.Tipo.AJUSTE,
        peso_kg=peso, cantidad=cantidad, usuario=usuario, creado_en=momento,
        nota="Corrección manual de existencia",
    )
