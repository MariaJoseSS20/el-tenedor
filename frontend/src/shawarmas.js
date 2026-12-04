/** Opciones configurables desde la administración de Carta. */
export function esOpcionShawarma(producto) {
  return ["salsas_shawarma", "extras_shawarma"].includes(producto.categoria);
}

export function opcionesShawarma(productos, categoria) {
  return productos.filter((p) => p.categoria === categoria && p.estado !== "inactivo");
}

export function toggleOpcionShawarma(seleccion, opciones, id) {
  const opcion = opciones.find((p) => String(p.id) === id);
  if (!opcion) return seleccion;
  return seleccion.includes(opcion)
    ? seleccion.filter((p) => p !== opcion)
    : [...seleccion, opcion];
}

export function adicionalesShawarma(config) {
  return [...config.salsas.slice(1), ...config.extras];
}

export function detallesAdicionalesShawarma(linea) {
  return (linea.adicionalesShawarma || []).map((opcion) => ({
    producto: opcion.id,
    cantidad: linea.cantidad,
    nombre: opcion.nombre,
    precio: Number(opcion.precio),
    notas: `Extra de ${linea.nombre}`,
  }));
}

/** Elección de masa (mismo precio). */
export const MASAS_SHAWARMA = [
  { id: "tradicional", label: "Masa Tradicional" },
  {
    id: "multigrano",
    label: "Masa Multigrano",
    detalle: "con maravilla, chía, linaza y avena",
  },
];
export const MASA_DEFAULT = "tradicional";

/** Shawarmas cuyo relleno incluye elección Carne o Pollo. */
const PROTEINA_OPCIONES = ["Carne", "Pollo"];

export function labelMasaShawarma(masaId) {
  const m = MASAS_SHAWARMA.find((x) => x.id === masaId);
  return m?.label || MASAS_SHAWARMA[0].label;
}

export function esShawarma(producto) {
  return producto?.categoria === "shawarmas";
}

/**
 * Parsea la descripción de carta ("Lechuga - Tomate - Palta")
 * y separa la elección "Carne o Pollo" si aparece.
 */
export function parseIngredientesShawarma(producto) {
  const raw = String(producto?.descripcion || "")
    .split("-")
    .map((s) => s.trim())
    .filter(Boolean);

  const fijos = [];
  let eligeProteina = false;

  for (const part of raw) {
    const lower = part.toLowerCase();
    if (lower === "carne o pollo" || lower === "pollo o carne") {
      eligeProteina = true;
      continue;
    }
    fijos.push(part);
  }

  return { fijos, eligeProteina, proteinaOpciones: PROTEINA_OPCIONES };
}

export function componentesRecetaShawarma(producto) {
  const { fijos, eligeProteina, proteinaOpciones } = parseIngredientesShawarma(producto);
  return [
    ...[...new Set(fijos)].map((nombre) => [`shawarma:ingrediente:${nombre}`, nombre]),
    ...(eligeProteina ? proteinaOpciones.map((nombre) => [`shawarma:proteina:${nombre}`, nombre]) : []),
    ...MASAS_SHAWARMA.map(({ id, label }) => [`shawarma:masa:${id}`, label]),
  ];
}

export function seleccionRecetaShawarma(cfg) {
  return {
    ...(cfg.salsas[0] ? { salsa_incluida: cfg.salsas[0].id } : {}),
    omitidos: cfg.ings.filter((ing) => !ing.incluido).map((ing) => `shawarma:ingrediente:${ing.nombre}`),
    elegidos: [
      `shawarma:masa:${cfg.masa || MASA_DEFAULT}`,
      ...(cfg.proteina ? [`shawarma:proteina:${cfg.proteina}`] : []),
    ],
  };
}

export function precioUnitarioShawarma(config) {
  return adicionalesShawarma(config).reduce(
    (total, opcion) => total + Number(opcion.precio),
    Number(config.producto.precio)
  );
}

export function labelShawarmaLinea({ ingredientes, proteina, salsas, extras, masa }) {
  const parts = [];
  if (proteina) parts.push(proteina);
  parts.push(...(ingredientes || []));
  const ings = parts.join(" - ");
  const masaTxt = labelMasaShawarma(masa || MASA_DEFAULT);
  const salsaTxt = (salsas || []).join(", ") || "sin salsa";
  const extraTxt =
    extras > 0 ? ` (+${extras} salsa${extras > 1 ? "s" : ""} extra)` : "";
  return `${masaTxt} · ${ings} · Salsa: ${salsaTxt}${extraTxt}`;
}
