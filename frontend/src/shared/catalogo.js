/** Constantes y helpers de catálogo, zonas y carrito compartidos. */

export const PRECIO_PALTA_EXTRA = 1000;

export const CATEGORIAS_CARTA = [
  ["ceviches", "Ceviches"],
  ["picoteo", "Para picar"],
  ["papas", "Papas"],
  ["shawarmas", "Shawarmas"],
  ["promociones", "Promociones"],
  ["tablas", "Tablas"],
  ["rolls", "Arma tu Roll"],
  ["gohan", "Arma tu Gohan"],
  ["bebestibles", "Bebestibles"],
];

export const CATEGORIAS_POS = [["todas", "Todas"], ...CATEGORIAS_CARTA];

/** Incluye agregados solo para editar extras internos (salsa, toppings…), no como sección de venta. */
export const CATEGORIAS_PRODUCTO = [
  ...CATEGORIAS_CARTA,
  ["agregados", "Agregados"],
  ["salsas_shawarma", "Salsas de shawarma"],
  ["extras_shawarma", "Extras de shawarma"],
];

export function labelCategoria(id) {
  return (
    CATEGORIAS_POS.find(([cid]) => cid === id)?.[1] ||
    CATEGORIAS_PRODUCTO.find(([cid]) => cid === id)?.[1] ||
    id ||
    "—"
  );
}

export function idSalsaExtra(productos) {
  return productos.find((p) => p.nombre === "Salsa extra")?.id || null;
}

export function idPaltaExtra(productos) {
  return productos.find((p) => p.nombre === "Palta extra")?.id || null;
}

export function zonaPorId(zonas, id) {
  return (zonas || []).find((z) => String(z.id) === String(id)) || null;
}

export function cartSubtotal(cart) {
  return cart.reduce((a, l) => a + Number(l.precio) * Number(l.cantidad), 0);
}

export function cartItemsCount(cart) {
  return cart.reduce((a, l) => a + Number(l.cantidad), 0);
}
