/** Utilidades de formato compartidas entre el POS y la carta web. */

export function money(n) {
  return new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(Math.round(Number(n) || 0));
}

/** Entero CLP para inputs (evita 5000,00 del Decimal de la API). */
export function precioInputClp(n) {
  if (n === "" || n == null) return "";
  const v = Math.round(Number(n));
  return Number.isFinite(v) ? String(v) : "";
}

/** Precio arriba del modal: solo unidad; el total va en el botón. */
export function precioModalHeader(unit, extra = "") {
  return `${money(unit)}${extra}`;
}

export function formatFecha(fecha) {
  if (!fecha) return "—";
  const partes = String(fecha).split("-");
  if (partes.length !== 3) return fecha;
  const [anio, mes, dia] = partes;
  return `${dia}-${mes}-${anio.slice(-2)}`;
}

/** Fecha YYYY-MM-DD en zona del local (Punta Arenas). */
export function fechaLocalHoy() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Punta_Arenas",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}
