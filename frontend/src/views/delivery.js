/** Vistas y helpers de Delivery (zonas) y Horario de pedidos web. */

import { api } from "../api.js";
import { escapeHtml } from "../dom.js";
import { money, precioInputClp } from "../shared/format.js";
import { emptyZonaForm, state } from "../state.js";

export function cerrarZonaModal() {
  state.zonaModalOpen = false;
  state.zonaForm = emptyZonaForm();
}

export function renderZonaModal() {
  if (!state.zonaModalOpen) return "";
  const f = state.zonaForm || emptyZonaForm();
  const editando = Boolean(f.id);
  return `
    <div class="pedido-overlay zona-overlay" id="zona-overlay" role="dialog" aria-modal="true" aria-labelledby="zona-modal-title">
      <div class="pedido-modal" style="max-width:440px">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Delivery</p>
            <h2 id="zona-modal-title">${editando ? "Editar zona" : "Agregar zona"}</h2>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-zona" aria-label="Cerrar">×</button>
        </header>
        <form id="form-zona">
          <div class="pedido-modal-body">
            <div class="field">
              <label for="zona-nombre">Nombre</label>
              <input id="zona-nombre" required maxlength="80" value="${escapeHtml(f.nombre)}" placeholder="Ciudad" />
            </div>
            <div class="field">
              <label for="zona-descripcion">Cobertura</label>
              <input id="zona-descripcion" maxlength="200" value="${escapeHtml(f.descripcion)}" placeholder="Desde Tres Puentes a Barranco Amarillo" />
            </div>
            <div class="field">
              <label for="zona-precio">Precio (CLP)</label>
              <input id="zona-precio" type="number" min="0" step="1" inputmode="numeric" required value="${escapeHtml(
                precioInputClp(f.precio)
              )}" placeholder="3500" />
            </div>
          </div>
          <footer class="pedido-modal-foot row-actions" style="margin:0">
            <button class="btn btn-primary" type="submit" style="width:auto">${editando ? "Guardar cambios" : "Agregar"}</button>
            <button class="btn btn-ghost" type="button" id="btn-cancelar-zona" style="width:auto">Cancelar</button>
          </footer>
        </form>
      </div>
    </div>
  `;
}

function hhmm(t) {
  if (!t) return "";
  const s = String(t);
  return s.length >= 5 ? s.slice(0, 5) : s;
}

export function emptyHorarioForm() {
  return {
    habilitado: true,
    lunes: true,
    martes: true,
    miercoles: true,
    jueves: true,
    viernes: true,
    sabado: true,
    domingo: false,
    turno1_activo: true,
    turno1_inicio: "12:00",
    turno1_fin: "15:45",
    turno2_activo: true,
    turno2_inicio: "18:00",
    turno2_fin: "22:45",
    texto_horario: "Lunes a sábado: 12:00–15:45 y 18:00–22:45",
    mensaje_cerrado:
      "Ahora no recibimos pedidos online. Horario: lunes a sábado de 12:00 a 15:45 y de 18:00 a 22:45.",
    tiempo_estimado_delivery:
      "Tiempo aproximado de entrega: 30 a 40 min (puede variar en horario punta).",
    tiempo_estimado_retiro: "Tiempo aproximado de retiro: 15 a 25 min.",
  };
}

export function horarioFormFromApi(data) {
  const base = emptyHorarioForm();
  if (!data) return base;
  return {
    ...base,
    ...data,
    turno1_inicio: hhmm(data.turno1_inicio) || base.turno1_inicio,
    turno1_fin: hhmm(data.turno1_fin) || base.turno1_fin,
    turno2_inicio: hhmm(data.turno2_inicio) || base.turno2_inicio,
    turno2_fin: hhmm(data.turno2_fin) || base.turno2_fin,
  };
}

export async function loadHorario() {
  state.horarioError = "";
  state.horarioLoaded = false;
  try {
    state.horarioForm = horarioFormFromApi(await api.horarioPedidosConfig());
    state.horarioLoaded = true;
  } catch (e) {
    state.horarioForm = null;
    state.horarioLoaded = false;
    state.horarioError = e.message || "No se pudo cargar el horario";
  }
}

export function renderHorario() {
  const f = state.horarioForm || emptyHorarioForm();
  const puedeEditar = Boolean(state.horarioLoaded && state.horarioForm);
  const dias = [
    ["lunes", "Lun"],
    ["martes", "Mar"],
    ["miercoles", "Mié"],
    ["jueves", "Jue"],
    ["viernes", "Vie"],
    ["sabado", "Sáb"],
    ["domingo", "Dom"],
  ];
  const dis = puedeEditar ? "" : "disabled";
  return `
    <section class="panel">
      <h2>Horario pedidos web</h2>
      <p class="sub">Define cuándo la carta online acepta pedidos. La caja del local no se ve afectada.</p>
      ${
        state.horarioError
          ? `<p class="cart-error" role="alert">${escapeHtml(state.horarioError)}</p>
             <div class="row-actions" style="margin:0 0 12px">
               <button class="btn btn-mint" type="button" id="btn-reintentar-horario" style="width:auto">Reintentar carga</button>
             </div>`
          : ""
      }
      <form id="form-horario" class="horario-form">
        <label class="check-row">
          <input type="checkbox" name="habilitado" ${f.habilitado ? "checked" : ""} ${dis} />
          <span>Recibir pedidos online</span>
        </label>
        <p class="tabla-hint">Días abiertos</p>
        <div class="horario-dias" role="group" aria-label="Días abiertos">
          ${dias
            .map(
              ([key, label]) => `
            <div class="horario-dia-wrap">
              <button
                type="button"
                class="horario-dia ${f[key] ? "is-on" : ""}"
                data-dia="${key}"
                aria-pressed="${f[key] ? "true" : "false"}"
                ${dis}
              >${label}</button>
              <input type="checkbox" name="${key}" class="sr-only" tabindex="-1" ${
                f[key] ? "checked" : ""
              } ${dis} />
            </div>`
            )
            .join("")}
        </div>
        <div class="horario-turnos">
          <fieldset>
            <legend>
              <label class="check-row" style="margin:0">
                <input type="checkbox" name="turno1_activo" ${f.turno1_activo !== false ? "checked" : ""} ${dis} />
                <span>Turno 1</span>
              </label>
            </legend>
            <div class="horario-times">
              <label>Desde <input type="time" name="turno1_inicio" value="${escapeHtml(
                f.turno1_inicio
              )}" ${f.turno1_activo !== false && puedeEditar ? "required" : "disabled"} /></label>
              <label>Hasta <input type="time" name="turno1_fin" value="${escapeHtml(
                f.turno1_fin
              )}" ${f.turno1_activo !== false && puedeEditar ? "required" : "disabled"} /></label>
            </div>
          </fieldset>
          <fieldset>
            <legend>
              <label class="check-row" style="margin:0">
                <input type="checkbox" name="turno2_activo" ${f.turno2_activo ? "checked" : ""} ${dis} />
                <span>Turno 2</span>
              </label>
            </legend>
            <div class="horario-times">
              <label>Desde <input type="time" name="turno2_inicio" value="${escapeHtml(
                f.turno2_inicio
              )}" ${f.turno2_activo && puedeEditar ? "required" : "disabled"} /></label>
              <label>Hasta <input type="time" name="turno2_fin" value="${escapeHtml(
                f.turno2_fin
              )}" ${f.turno2_activo && puedeEditar ? "required" : "disabled"} /></label>
            </div>
          </fieldset>
        </div>
        <label class="field">
          <span>Texto de horario (carta)</span>
          <input type="text" name="texto_horario" maxlength="200" value="${escapeHtml(
            f.texto_horario
          )}" required ${dis} />
        </label>
        <label class="field">
          <span>Mensaje cuando está cerrado</span>
          <textarea name="mensaje_cerrado" rows="3" required ${dis}>${escapeHtml(
            f.mensaje_cerrado
          )}</textarea>
        </label>
        <div class="horario-estimados">
          <label class="field">
            <span>Tiempo estimado — Delivery</span>
            <input
              type="text"
              name="tiempo_estimado_delivery"
              maxlength="200"
              placeholder="Ej. Tiempo aproximado de entrega: 30 a 40 min"
              value="${escapeHtml(f.tiempo_estimado_delivery ?? "")}"
              required
              ${dis}
            />
          </label>
          <label class="field">
            <span>Tiempo estimado — Retiro en tienda</span>
            <input
              type="text"
              name="tiempo_estimado_retiro"
              maxlength="200"
              placeholder="Ej. Tiempo aproximado de retiro: 15 a 25 min"
              value="${escapeHtml(f.tiempo_estimado_retiro ?? "")}"
              required
              ${dis}
            />
          </label>
        </div>
        <div class="row-actions">
          <button class="btn btn-primary" type="submit" id="btn-guardar-horario" ${
            state.horarioSaving || !puedeEditar ? "disabled" : ""
          } style="width:auto">
            ${
              state.horarioSaving
                ? "Guardando…"
                : !puedeEditar
                  ? "Carga el horario para editar"
                  : "Guardar horario"
            }
          </button>
        </div>
      </form>
    </section>
  `;
}

export function renderDelivery() {
  const rows = (state.zonas || [])
    .map(
      (z) => `
      <tr>
        <td>${escapeHtml(z.nombre)}</td>
        <td>${escapeHtml(z.descripcion || "—")}</td>
        <td>${money(z.precio)}</td>
        <td class="zona-actions">
          <div class="kebab">
            <button class="kebab-btn" type="button" data-zona-menu aria-label="Opciones de ${escapeHtml(z.nombre)}" aria-expanded="false" aria-haspopup="menu">
              <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg>
            </button>
            <div class="kebab-menu" role="menu" hidden>
              <button type="button" role="menuitem" data-editar-zona="${z.id}">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4 11.5-11.5z"/></svg>
                Editar
              </button>
              <button type="button" role="menuitem" class="is-danger" data-eliminar-zona="${z.id}">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16"/><path d="M9 7V5h6v2"/><path d="M8 7l1 13h6l1-13"/></svg>
                Eliminar
              </button>
            </div>
          </div>
        </td>
      </tr>`
    )
    .join("");

  return `
    <section class="panel">
      <h2>Delivery</h2>
      <p class="sub">Tarifas que se cobran en el POS y en los pedidos web. Ciudad y rural se pueden cambiar cuando quieras.</p>
      ${
        state.zonasError
          ? `<p class="cart-error" role="alert">${escapeHtml(state.zonasError)}</p>`
          : ""
      }
      <div class="row-actions" style="margin-top:0">
        <button class="btn btn-primary" type="button" id="btn-agregar-zona" style="width:auto">Agregar</button>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Zona</th><th>Cobertura</th><th>Precio</th><th></th></tr></thead>
          <tbody>${rows || `<tr><td colspan="4" class="muted">${state.zonasError ? "No se pudieron mostrar las zonas." : "Todavía no hay zonas. Agrega la primera."}</td></tr>`}</tbody>
        </table>
      </div>
    </section>
    ${renderZonaModal()}
  `;
}
