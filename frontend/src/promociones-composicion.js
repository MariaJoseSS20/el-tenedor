import { escapeHtml } from "./dom.js";
import { componentesRecetaGohan, esGohan } from "./gohan.js";
import { esProductoEnvolturaRoll, opcionesRecetaRoll } from "./rolls.js";
import { componentesRecetaShawarma, esShawarma } from "./shawarmas.js";


export function filaGrupoPromocion(productos, grupo = { cantidad: 1, productos: [] }) {
  const disponibles = productos.filter((p) => p.estado === "activo" && p.categoria !== "promociones");
  const [principal] = grupo.productos;
  return `<fieldset class="promo-grupo promo-grupo-edicion">
    <div class="promo-fila">
      <label>Producto
        <select data-promo-producto-principal>
          <option value="">Seleccionar producto</option>
          ${disponibles.map((p) => `<option value="${Number(p.id)}" ${p.id === principal ? "selected" : ""}>${escapeHtml(p.nombre)}</option>`).join("")}
        </select>
      </label>
      <label>Unidades
        <input data-promo-cantidad type="number" min="1" max="40" value="${Number(grupo.cantidad)}">
      </label>
      <button type="button" class="btn btn-danger" data-quitar-grupo>Quitar</button>
    </div>
  </fieldset>`;
}

function controles(producto, catalogo) {
  let salsa = "";
  const omitibles = (producto.ingredientes_opcionales || []).map(({ clave, nombre }) => [clave, nombre]);
  let opciones = [];
  // Las tablas vienen armadas: en una promoción tampoco se quitan ni cambian sus ingredientes.
  if (esShawarma(producto)) {
    opciones = componentesRecetaShawarma(producto);
    const salsas = [...catalogo.values()].filter((p) => p.categoria === "salsas_shawarma");
    if (salsas.length) salsa = `<label>Salsa incluida
      <select data-promo-salsa required>
        <option value="">Seleccionar</option>
        ${salsas.map((p) => `<option value="${p.id}">${escapeHtml(p.nombre)}</option>`).join("")}
      </select></label>`;
    omitibles.push(...opciones.filter(([clave]) => clave.startsWith("shawarma:ingrediente:")));
    opciones = opciones.filter(([clave]) => !clave.startsWith("shawarma:ingrediente:"));
  }
  if (esProductoEnvolturaRoll(producto)) opciones = opcionesRecetaRoll();
  if (esGohan(producto)) opciones = componentesRecetaGohan();
  const grupos = new Map();
  for (const [clave, nombre] of opciones) {
    const tipo = clave.split(":")[1];
    if (!grupos.has(tipo)) grupos.set(tipo, []);
    grupos.get(tipo).push([clave, nombre]);
  }
  const titulos = {
    masa: "Masa", proteina: "Proteína", relleno: "Relleno",
    acompanamiento: "Acompañamiento", espolvoreado: "Espolvoreado",
    vegetal: "Vegetales (elige dos)",
  };
  return salsa + Array.from(grupos, ([tipo, items]) => `<label>${titulos[tipo]}
    <select data-promo-elegido ${tipo === "vegetal" ? 'multiple size="4"' : 'required'}>
      ${tipo === "vegetal" ? "" : '<option value="">Seleccionar</option>'}
      ${items.map(([clave, nombre]) => `<option value="${escapeHtml(clave)}">${escapeHtml(nombre)}</option>`).join("")}
    </select></label>`).join("") + (omitibles.length ? `<details class="promo-omisiones">
    <summary>Quitar ingredientes</summary>
    ${omitibles.map(([clave, nombre]) => `<label><input type="checkbox" data-promo-omitir value="${escapeHtml(clave)}"> ${escapeHtml(nombre)}</label>`).join("")}
  </details>` : "");
}

export function abrirComposicionPromocion(promo, productos, guardar) {
  const activos = new Map(productos.filter((p) => p.estado !== "inactivo").map((p) => [p.id, p]));
  const dialog = document.createElement("dialog");
  dialog.className = "panel receta-dialog";
  dialog.setAttribute("aria-label", promo.nombre);
  dialog.innerHTML = `<form>
    <h2>${escapeHtml(promo.nombre)}</h2>
    ${promo.descripcion ? `<p>${escapeHtml(promo.descripcion)}</p>` : ""}
    <div data-promo-unidades></div>
    <p role="alert" class="receta-error"></p>
    <div class="row-actions">
      <button type="submit" class="btn btn-primary">Agregar promoción</button>
      <button type="button" class="btn" data-promo-cancelar>Cancelar</button>
    </div>
  </form>`;
  const lista = dialog.querySelector("[data-promo-unidades]");
  for (const grupo of promo.promo_grupos) {
    const opciones = grupo.productos.map((id) => activos.get(id)).filter(Boolean);
    for (let i = 0; i < grupo.cantidad; i++) {
      const unidad = document.createElement("fieldset");
      unidad.className = "promo-grupo";
      unidad.innerHTML = `<legend>Producto ${lista.children.length + 1}</legend><label>Producto
        <select data-promo-producto required>
          <option value="">${opciones.length ? "Seleccionar producto" : "Sin productos disponibles"}</option>
          ${opciones.map((p) => `<option value="${p.id}" ${opciones.length === 1 ? "selected" : ""}>${escapeHtml(p.nombre)}</option>`).join("")}
        </select></label><div data-promo-personalizacion></div>`;
      const selector = unidad.querySelector("[data-promo-producto]");
      const cambiar = () => {
        const item = activos.get(Number(selector.value));
        unidad.querySelector("[data-promo-personalizacion]").innerHTML = item ? controles(item, activos) : "";
      };
      selector.addEventListener("change", cambiar);
      cambiar();
      lista.append(unidad);
    }
  }
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.querySelector("[data-promo-cancelar]").onclick = () => dialog.close();
  dialog.querySelector("form").onsubmit = (event) => {
    event.preventDefault();
    const unidades_promo = [];
    const notas = [];
    for (const unidad of lista.children) {
      const articulo = activos.get(Number(unidad.querySelector("[data-promo-producto]").value));
      const omitidos = Array.from(unidad.querySelectorAll("[data-promo-omitir]:checked"));
      const seleccion = Array.from(unidad.querySelectorAll("[data-promo-elegido]"));
      if (seleccion.some((control) => control.multiple && control.selectedOptions.length !== 2)) {
        dialog.querySelector("[role=alert]").textContent = "Elige dos vegetales para cada Gohan.";
        return;
      }
      const elegidos = seleccion.flatMap((control) => Array.from(control.selectedOptions));
      const salsa = unidad.querySelector("[data-promo-salsa]");
      unidades_promo.push({
        producto: articulo.id,
        ...(salsa ? { salsa_incluida: Number(salsa.value) } : {}),
        omitidos: omitidos.map((control) => control.value),
        elegidos: elegidos.map((option) => option.value),
      });
      notas.push([articulo.nombre, salsa && `Salsa: ${salsa.selectedOptions[0].textContent}`, ...elegidos.map((option) => option.textContent),
        ...omitidos.map((control) => `Sin ${control.parentElement.textContent.trim()}`)].filter(Boolean).join(" · "));
    }
    guardar({
      producto: promo.id, nombre: promo.nombre, categoria: promo.categoria,
      descripcion: promo.descripcion, cantidad: 1, precio: Number(promo.precio),
      nota: notas.join(" / "), seleccion_receta: { unidades_promo },
    });
    dialog.close();
  };
  document.body.append(dialog);
  dialog.showModal();
}
