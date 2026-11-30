const relojLocal = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Punta_Arenas",
  weekday: "short",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

const dias = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function promocionVigente(producto, momento = new Date()) {
  if (producto.categoria !== "promociones") return true;
  const tieneDias = producto.promo_dias?.length;
  if (!tieneDias && !producto.promo_desde && !producto.promo_fin) return true;
  const partes = Object.fromEntries(
    relojLocal.formatToParts(momento).map(({ type, value }) => [type, value])
  );
  const fecha = `${partes.year}-${partes.month}-${partes.day}`;
  const hora = `${partes.hour}:${partes.minute}`;
  return (!producto.promo_fin || fecha <= producto.promo_fin) &&
    (!tieneDias || producto.promo_dias.includes(dias.indexOf(partes.weekday))) &&
    (!producto.promo_desde || (hora >= producto.promo_desde && hora < producto.promo_hasta));
}

export function promocionesVencidas(carrito, productos) {
  return carrito.filter((linea) => {
    if (linea.categoria !== "promociones") return false;
    const producto = productos.find((p) => p.id === linea.producto);
    return !producto || producto.estado === "inactivo" || !promocionVigente(producto);
  });
}
