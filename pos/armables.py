"""
Opciones de la carta para los productos que arma el cliente (Arma tu Roll y
Arma tu Gohan) y los toppings. Debe coincidir con frontend/src/rolls.js y
frontend/src/gohan.js.

Estos productos no llevan receta: cada opción tiene su porción
(PorcionArmable) y al vender se descuenta solo lo que el cliente eligió.
"""

PREFIJO_ENVOLTURA = "Arma tu Roll · "

ENVOLTURAS_ROLL = [
    "Panko", "Tempura", "Handroll", "Palta", "Ciboulette", "Sésamo", "Merkén",
    "Queso", "Salmón", "Jamón serrano", "Tenedor (doble envoltura)", "Luco",
    "Hosomaki", "Futomaki", "Futomaki frito",
]
RELLENOS_ROLL = ["Carne mechada", "Pollo teriyaki", "Kanikama", "Salmón", "Camarón", "Ciboulette"]
QUESO_ROLL = "Queso crema"
VEGETALES_ROLL = ["Palta", "Palmito", "Pimentón", "Pepino", "Champiñón", "Choclo", "Cebollín", "Ají verde"]

PROTEINAS_GOHAN = ["Pollo", "Carne", "Camarón", "Salmón", "Kanikama"]
VEGETALES_GOHAN = [
    "Cebollín", "Palmito", "Pimentón", "Palta", "Mango", "Ají verde", "Champiñón",
    "Choclo", "Zanahoria", "Encurtido de repollo", "Cebolla morada",
    "Cebolla caramelizada", "Berenjena crispy", "Pepino", "Encurtido de jengibre",
    "Maíz cancha",
]
ESPOLVOREADOS_GOHAN = ["Merkén", "Ciboulette", "Sésamo"]

# Salsas extra de la carta para sushi ($800 c/u).
SABORES_SALSA_EXTRA = ["Unagui", "Soya", "Ajo", "Picante"]

NOMBRE_GOHAN = "Gohan"
NOMBRE_FURAY = "Proteína Furay"

# Toppings de salsa: descuentan 1 unidad de la salsa (inventario por unidades).
TOPPINGS_SALSA = {
    "topping acevichada": "Acevichada",
    "topping teriyaki": "Teriyaki",
    "topping sriracha mayo": "Sriracha mayo",
}
# Toppings con ingredientes por peso: se configuran en las porciones.
TOPPINGS_PORCION = {"topping ceviche": "roll:topping:Ceviche"}


def _grupo(titulo, prefijo, opciones):
    return {"titulo": titulo, "componentes": [[f"{prefijo}{op}", op] for op in opciones]}


def catalogo_porciones():
    """Grupos de opciones, en el orden en que se muestran a Johanna."""
    return [
        {"titulo": "Arma tu Roll · Todos los rolls", "componentes": [["roll:base", "Base de todos los rolls (arroz, nori…)"]]},
        _grupo("Arma tu Roll · Envoltura", "roll:envoltura:", ENVOLTURAS_ROLL),
        _grupo("Arma tu Roll · Relleno", "roll:relleno:", RELLENOS_ROLL),
        _grupo("Arma tu Roll · Queso o vegetal", "roll:acompanamiento:", [QUESO_ROLL, *VEGETALES_ROLL]),
        {"titulo": "Arma tu Roll · Toppings", "componentes": [["roll:topping:Ceviche", "Topping ceviche"]]},
        {"titulo": "Arma tu Gohan · Base", "componentes": [["gohan:base", "Base de todos los gohan (arroz, queso phila…)"]]},
        _grupo("Arma tu Gohan · Proteína", "gohan:proteina:", PROTEINAS_GOHAN),
        {"titulo": "Arma tu Gohan · Furay (+$500)", "componentes": [["gohan:furay", "Apanado Furay de la proteína"]]},
        _grupo("Arma tu Gohan · Vegetales", "gohan:vegetal:", VEGETALES_GOHAN),
        _grupo("Arma tu Gohan · Espolvoreado", "gohan:espolvoreado:", ESPOLVOREADOS_GOHAN),
    ]


COMPONENTES_VALIDOS = {
    clave for grupo in catalogo_porciones() for clave, _ in grupo["componentes"]
}

# Cuántas opciones de cada tipo puede elegir el cliente.
MAXIMO_ELEGIDOS = {
    "roll:relleno:": 1,
    "roll:acompanamiento:": 1,
    "gohan:proteina:": 1,
    "gohan:vegetal:": 2,
    "gohan:espolvoreado:": 1,
}


def envoltura_de(producto):
    if producto.categoria != "rolls" or not producto.nombre.startswith(PREFIJO_ENVOLTURA):
        return None
    envoltura = producto.nombre[len(PREFIJO_ENVOLTURA):]
    return envoltura if envoltura in ENVOLTURAS_ROLL else None


def es_gohan(producto):
    """Solo el «Gohan» de la carta es armable; otro producto de la categoría usa receta."""
    return producto.categoria == "gohan" and producto.nombre.strip().casefold() == NOMBRE_GOHAN.casefold()


def es_armable(producto):
    """Arma tu Gohan y las envolturas del Arma tu Roll. Cualquier otro producto
    (por ejemplo una Sushi Burger o un roll fijo nuevo) se descuenta con su receta."""
    return es_gohan(producto) or envoltura_de(producto) is not None


# Productos que el sistema reconoce por su nombre: no se pueden renombrar
# ni cambiar de categoría (sí cambiar precio, foto, descripción o desactivarlos).
NOMBRES_DEL_SISTEMA = {
    "salsa extra", "palta extra", "papas fritas normales", NOMBRE_FURAY.casefold(),
    *TOPPINGS_SALSA, *TOPPINGS_PORCION,
}


def es_producto_del_sistema(producto):
    return es_armable(producto) or producto.nombre.strip().casefold() in NOMBRES_DEL_SISTEMA


def ingredientes_de_descripcion(descripcion):
    """Ingredientes que el cajero puede quitar, leídos de la descripción del shawarma
    (igual que parseIngredientesShawarma en frontend/src/shawarmas.js)."""
    partes = [parte.strip() for parte in (descripcion or "").split("-") if parte.strip()]
    return [p for p in partes if p.casefold() not in {"carne o pollo", "pollo o carne"}]


def componentes_de_venta(producto, seleccion):
    """Claves de porción que consume una unidad del producto, o None si el
    producto no se descuenta por porciones."""
    nombre = producto.nombre.strip().casefold()
    if nombre in TOPPINGS_SALSA:
        return []  # descuenta 1 unidad de su salsa, sin porciones ni receta
    if nombre in TOPPINGS_PORCION:
        return [TOPPINGS_PORCION[nombre]]
    if nombre == NOMBRE_FURAY.casefold():
        return ["gohan:furay"]
    if not es_armable(producto):
        return None
    elegidos = list(dict.fromkeys(seleccion.get("elegidos", [])))
    if es_gohan(producto):
        return ["gohan:base", *[c for c in elegidos if c.startswith("gohan:")]]
    envoltura = envoltura_de(producto)
    base = ["roll:base"] + ([f"roll:envoltura:{envoltura}"] if envoltura else [])
    return [*base, *[c for c in elegidos if c.startswith(("roll:relleno:", "roll:acompanamiento:"))]]


def validar_elegidos(producto, seleccion):
    """Devuelve un mensaje de error si la elección no corresponde a la carta."""
    elegidos = seleccion.get("elegidos", [])
    if not elegidos:
        return None
    if not es_armable(producto):
        # Otros productos (ej. shawarmas: masa y proteína) validan sus propias opciones;
        # aquí solo se impide usar opciones del roll o del gohan.
        if any(clave.startswith(("roll:", "gohan:")) for clave in elegidos):
            return f"«{producto.nombre}» no tiene esas opciones."
        return None
    prefijo_ok = "gohan:" if es_gohan(producto) else "roll:"
    if len(set(elegidos)) != len(elegidos):
        return "Hay opciones repetidas."
    for clave in elegidos:
        if not clave.startswith(prefijo_ok) or clave not in COMPONENTES_VALIDOS or clave.startswith(
            ("roll:base", "roll:envoltura:", "roll:topping:", "gohan:base", "gohan:furay")
        ):
            return f"La opción «{clave}» no corresponde a «{producto.nombre}»."
    for prefijo, maximo in MAXIMO_ELEGIDOS.items():
        if sum(clave.startswith(prefijo) for clave in elegidos) > maximo:
            return f"Se eligieron demasiadas opciones en «{producto.nombre}»."
    return None
