/** Escapa texto para interpolar en HTML (evita XSS). */
export function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function renderIngredientesOpcionales(config) {
  const opciones = config.producto.ingredientes_opcionales || [];
  if (!opciones.length) return "";
  return `<fieldset class="pedir-opt">
    <legend>Ingredientes que puedes quitar</legend>
    ${opciones.map(({ clave, nombre }) => `<label class="pedir-check">
      <input type="checkbox" data-omitir-insumo="${escapeHtml(clave)}"
        ${config.insumosOmitidos?.includes(clave) ? "checked" : ""}>
      Quitar ${escapeHtml(nombre)}
    </label>`).join("")}
  </fieldset>`;
}

export function vincularIngredientesOpcionales(config) {
  document.querySelectorAll("[data-omitir-insumo]").forEach((control) => {
    control.addEventListener("change", () => {
      config.insumosOmitidos = Array.from(
        document.querySelectorAll("[data-omitir-insumo]:checked"),
        (item) => item.dataset.omitirInsumo,
      );
    });
  });
}

export function notaIngredientesOmitidos(config) {
  return (config.producto.ingredientes_opcionales || [])
    .filter(({ clave }) => config.insumosOmitidos?.includes(clave))
    .map(({ nombre }) => `Sin ${nombre}`);
}
