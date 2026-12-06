/** Vistas y helpers de Costos y gastos + Egresos de caja. */

import { api } from "../api.js";
import { escapeHtml } from "../dom.js";
import { fechaLocalHoy, formatFecha, money } from "../shared/format.js";
import { state } from "../state.js";

const GASTO_TIPOS = [
  ["costo", "Costo"],
  ["gasto", "Gasto"],
];

const GASTO_CATEGORIAS = [
  ["insumos", "Insumos / materia prima"],
  ["empaques", "Empaques"],
  ["sueldos", "Sueldos"],
  ["arriendo", "Arriendo"],
  ["servicios", "Servicios básicos"],
  ["mantencion", "Mantención"],
  ["transporte", "Transporte / delivery"],
  ["marketing", "Publicidad"],
  ["impuestos", "Impuestos y comisiones"],
  ["otros", "Otros"],
];

const GASTO_MEDIOS = [
  ["duena", "Pagado por la dueña"],
  ["transferencia", "Transferencia"],
  ["tarjeta", "Tarjeta"],
  ["efectivo", "Efectivo (fuera de caja)"],
  ["otro", "Otro"],
];

const MESES = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];

/** Suma días a una fecha YYYY-MM-DD sin problemas de zona horaria. */
function sumarDias(ymd, dias) {
  const [a, m, d] = ymd.split("-").map(Number);
  const f = new Date(Date.UTC(a, m - 1, d + dias));
  return f.toISOString().slice(0, 10);
}

/** Lunes de la semana que contiene la fecha YYYY-MM-DD. */
export function lunesDe(ymd) {
  const [a, m, d] = ymd.split("-").map(Number);
  const dow = new Date(Date.UTC(a, m - 1, d)).getUTCDay(); // 0 = domingo
  return sumarDias(ymd, dow === 0 ? -6 : 1 - dow);
}

/** Rango { desde, hasta } según el período elegido en Costos y gastos. */
export function rangoGastos() {
  const ref = state.gastosRef || fechaLocalHoy();
  const p = state.gastosPeriodo;
  if (p === "dia") return { desde: ref, hasta: ref };
  if (p === "mes") {
    const [a, m] = ref.split("-").map(Number);
    const desde = `${a}-${String(m).padStart(2, "0")}-01`;
    const hasta = new Date(Date.UTC(a, m, 0)).toISOString().slice(0, 10);
    return { desde, hasta };
  }
  if (p === "rango") {
    const desde = state.gastosDesde || lunesDe(fechaLocalHoy());
    const hasta = state.gastosHasta || fechaLocalHoy();
    return { desde, hasta };
  }
  const desde = lunesDe(ref);
  return { desde, hasta: sumarDias(desde, 6) };
}

function etiquetaPeriodoGastos() {
  const { desde, hasta } = rangoGastos();
  if (state.gastosPeriodo === "dia") return formatFecha(desde);
  if (state.gastosPeriodo === "mes") {
    const [a, m] = desde.split("-").map(Number);
    const nombre = MESES[m - 1];
    return `${nombre.charAt(0).toUpperCase()}${nombre.slice(1)} ${a}`;
  }
  return `${formatFecha(desde)} al ${formatFecha(hasta)}`;
}

/** Avanza o retrocede un día, semana o mes. */
export function moverPeriodoGastos(dir) {
  const ref = state.gastosRef || fechaLocalHoy();
  if (state.gastosPeriodo === "dia") state.gastosRef = sumarDias(ref, dir);
  else if (state.gastosPeriodo === "semana") state.gastosRef = sumarDias(ref, 7 * dir);
  else if (state.gastosPeriodo === "mes") {
    const [a, m] = ref.split("-").map(Number);
    state.gastosRef = new Date(Date.UTC(a, m - 1 + dir, 1)).toISOString().slice(0, 10);
  }
}

export async function loadGastos() {
  const { desde, hasta } = rangoGastos();
  const isAdmin = state.user?.rol === "administrador";
  const [gastos, resumen] = await Promise.all([
    api.gastos({ desde, hasta, ...state.gastosFiltro }),
    isAdmin ? api.resumenGastos(desde, hasta) : Promise.resolve(null),
  ]);
  state.gastos = gastos;
  state.gastosResumen = resumen;
}

export function renderGastos() {
  const isAdmin = state.user?.rol === "administrador";
  const { desde, hasta } = rangoGastos();
  const periodo = state.gastosPeriodo;
  const hoy = fechaLocalHoy();
  const enPeriodoActual = periodo !== "rango" && hasta >= hoy;
  const filtro = state.gastosFiltro;
  const hayFiltro = Boolean(filtro.tipo || filtro.categoria || filtro.medio_pago);
  const totalLista = state.gastos
    .filter((g) => g.estado !== "anulado")
    .reduce((acc, g) => acc + Number(g.monto || 0), 0);
  const r = state.gastosResumen;
  const opciones = (lista, seleccion) =>
    lista
      .map(
        ([v, t]) =>
          `<option value="${v}" ${v === seleccion ? "selected" : ""}>${escapeHtml(t)}</option>`
      )
      .join("");

  const filas = state.gastos
    .map((g) => {
      const anulado = g.estado === "anulado";
      return `
        <tr style="${anulado ? "opacity:.55" : ""}">
          <td>${escapeHtml(formatFecha(g.fecha))}</td>
          <td>${escapeHtml(g.tipo_display || g.tipo)}</td>
          <td>${escapeHtml(g.categoria_display || g.categoria)}</td>
          <td>
            ${escapeHtml(g.descripcion)}
            ${
              g.proveedor || g.documento
                ? `<div class="muted" style="font-size:.85rem">${escapeHtml(
                    [g.proveedor, g.documento].filter(Boolean).join(" · ")
                  )}</div>`
                : ""
            }
          </td>
          <td>${escapeHtml(g.medio_pago_display || g.medio_pago)}</td>
          ${isAdmin ? `<td>${escapeHtml(g.usuario || "—")}</td>` : ""}
          <td style="text-align:right">
            <strong style="${anulado ? "text-decoration:line-through" : ""}">${money(g.monto)}</strong>
            ${anulado ? `<div class="muted" style="font-size:.8rem">Anulado</div>` : ""}
          </td>
          ${
            isAdmin
              ? `<td>${
                  anulado
                    ? "—"
                    : `<button class="btn btn-danger" data-anular-gasto="${g.id}" type="button" style="width:auto">Anular</button>`
                }</td>`
              : ""
          }
        </tr>
      `;
    })
    .join("");

  const filasCategoria = (r?.por_categoria || [])
    .map(
      (c) => `
        <tr>
          <td>${escapeHtml(c.nombre)}</td>
          <td>${c.tipo === "costo" ? "Costo" : "Gasto"}</td>
          <td style="text-align:center">${c.cantidad}</td>
          <td style="text-align:right"><strong>${money(c.monto)}</strong></td>
        </tr>`
    )
    .join("");

  const columnas = isAdmin ? 8 : 6;

  return `
    <section class="panel">
      <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap">
        <div>
          <h2 style="margin-bottom:4px">Costos y gastos</h2>
          <p class="sub" style="margin:0">
            Registro del negocio que <strong>no afecta la caja</strong>
            (pagos de la dueña, transferencias, tarjeta…). Las salidas de efectivo de la caja van en Egresos.
          </p>
        </div>
      </div>

      <div class="row-actions" style="align-items:end;flex-wrap:wrap;margin-top:16px">
        <div class="row-actions" style="margin:0;gap:6px">
          ${[
            ["dia", "Día"],
            ["semana", "Semana"],
            ["mes", "Mes"],
            ["rango", "Rango de fechas"],
          ]
            .map(
              ([v, t]) =>
                `<button class="btn ${periodo === v ? "btn-primary" : "btn-ghost"}" data-gastos-periodo="${v}" type="button" style="width:auto">${t}</button>`
            )
            .join("")}
        </div>
        ${
          periodo === "rango"
            ? `
              <div class="field" style="margin:0">
                <label for="gastos-desde">Desde</label>
                <input id="gastos-desde" type="date" value="${escapeHtml(desde)}" />
              </div>
              <div class="field" style="margin:0">
                <label for="gastos-hasta">Hasta</label>
                <input id="gastos-hasta" type="date" value="${escapeHtml(hasta)}" />
              </div>
              <button class="btn btn-mint" id="btn-gastos-aplicar-rango" type="button" style="width:auto">Ver</button>
            `
            : `
              <div class="row-actions" style="align-items:center;margin:0">
                <button class="btn btn-ghost" id="btn-gastos-ant" type="button" style="width:auto" aria-label="Período anterior">‹</button>
                <strong style="min-width:150px;text-align:center">${escapeHtml(etiquetaPeriodoGastos())}</strong>
                <button class="btn btn-ghost" id="btn-gastos-sig" type="button" style="width:auto" aria-label="Período siguiente" ${
                  enPeriodoActual ? "disabled" : ""
                }>›</button>
                ${
                  enPeriodoActual
                    ? ""
                    : `<button class="btn btn-ghost" id="btn-gastos-hoy" type="button" style="width:auto">Hoy</button>`
                }
              </div>
            `
        }
      </div>

      ${
        isAdmin && r
          ? `
            <div class="stats" style="margin-top:16px">
              <div class="stat"><div class="label">Ventas del período</div><div class="value">${money(r.total_ventas)}</div></div>
              <div class="stat"><div class="label">Costos</div><div class="value">− ${money(r.total_costos)}</div></div>
              <div class="stat"><div class="label">Gastos</div><div class="value">− ${money(r.total_gastos)}</div></div>
              <div class="stat">
                <div class="label">Resultado</div>
                <div class="value" style="${Number(r.resultado) < 0 ? "color:var(--red, #c0392b)" : ""}">${money(r.resultado)}</div>
              </div>
            </div>
          `
          : ""
      }

      <h3 class="section-title" style="margin-top:24px">Registrar costo o gasto</h3>
      <form id="form-gasto" class="row-actions" style="align-items:end;flex-wrap:wrap">
        <div class="field" style="margin:0;min-width:140px">
          <label for="gasto-fecha">Fecha</label>
          <input id="gasto-fecha" type="date" value="${escapeHtml(fechaLocalHoy())}" max="${escapeHtml(fechaLocalHoy())}" required />
        </div>
        <div class="field" style="margin:0;min-width:110px">
          <label for="gasto-tipo">Tipo</label>
          <select id="gasto-tipo">${opciones(GASTO_TIPOS, "costo")}</select>
        </div>
        <div class="field" style="margin:0;min-width:180px">
          <label for="gasto-categoria">Categoría</label>
          <select id="gasto-categoria">${opciones(GASTO_CATEGORIAS, "insumos")}</select>
        </div>
        <div class="field" style="margin:0;flex:1;min-width:200px">
          <label for="gasto-descripcion">Descripción</label>
          <input id="gasto-descripcion" type="text" maxlength="255" placeholder="Ej. salmón, cuenta de luz…" required />
        </div>
        <div class="field" style="margin:0;min-width:120px">
          <label for="gasto-monto">Monto</label>
          <input id="gasto-monto" type="number" min="1" step="1" placeholder="Ej. 25000" required />
        </div>
        <div class="field" style="margin:0;min-width:190px">
          <label for="gasto-medio">Cómo se pagó</label>
          <select id="gasto-medio">${opciones(GASTO_MEDIOS, "duena")}</select>
        </div>
        <div class="field" style="margin:0;min-width:150px">
          <label for="gasto-proveedor">Proveedor (opcional)</label>
          <input id="gasto-proveedor" type="text" maxlength="120" />
        </div>
        <div class="field" style="margin:0;min-width:130px">
          <label for="gasto-documento">N° boleta/factura</label>
          <input id="gasto-documento" type="text" maxlength="60" />
        </div>
        <button class="btn btn-primary" type="submit" style="width:auto">Registrar</button>
      </form>

      ${
        isAdmin && filasCategoria
          ? `
            <h3 class="section-title" style="margin-top:28px">Por categoría</h3>
            <div style="overflow:auto">
              <table class="table">
                <thead>
                  <tr>
                    <th>Categoría</th>
                    <th>Tipo</th>
                    <th style="text-align:center">Registros</th>
                    <th style="text-align:right">Total</th>
                  </tr>
                </thead>
                <tbody>${filasCategoria}</tbody>
              </table>
            </div>
          `
          : ""
      }

      <h3 class="section-title" style="margin-top:28px">
        ${isAdmin ? "Detalle del período" : "Mis registros del período"}
      </h3>
      <div class="row-actions" style="align-items:end;flex-wrap:wrap;margin-bottom:12px">
        <div class="field" style="margin:0;min-width:120px">
          <label for="filtro-gasto-tipo">Tipo</label>
          <select id="filtro-gasto-tipo" data-filtro-gasto="tipo">
            <option value="">Todos</option>${opciones(GASTO_TIPOS, filtro.tipo)}
          </select>
        </div>
        <div class="field" style="margin:0;min-width:180px">
          <label for="filtro-gasto-categoria">Categoría</label>
          <select id="filtro-gasto-categoria" data-filtro-gasto="categoria">
            <option value="">Todas</option>${opciones(GASTO_CATEGORIAS, filtro.categoria)}
          </select>
        </div>
        <div class="field" style="margin:0;min-width:180px">
          <label for="filtro-gasto-medio">Cómo se pagó</label>
          <select id="filtro-gasto-medio" data-filtro-gasto="medio_pago">
            <option value="">Todos</option>${opciones(GASTO_MEDIOS, filtro.medio_pago)}
          </select>
        </div>
        ${
          hayFiltro
            ? `<button class="btn btn-ghost" id="btn-gastos-limpiar-filtros" type="button" style="width:auto">Quitar filtros</button>`
            : ""
        }
      </div>
      <div style="overflow:auto">
        <table class="table">
          <thead>
            <tr>
              <th>Fecha</th>
              <th>Tipo</th>
              <th>Categoría</th>
              <th>Descripción</th>
              <th>Pago</th>
              ${isAdmin ? "<th>Usuario</th>" : ""}
              <th style="text-align:right">Monto</th>
              ${isAdmin ? "<th>Acciones</th>" : ""}
            </tr>
          </thead>
          <tbody>
            ${filas || `<tr><td colspan="${columnas}" class="muted">No hay registros en este período${hayFiltro ? " con esos filtros" : ""}.</td></tr>`}
          </tbody>
          ${
            filas
              ? `<tfoot>
                  <tr>
                    <td colspan="${isAdmin ? 6 : 5}"><strong>Total${hayFiltro ? " filtrado" : ""}</strong></td>
                    <td style="text-align:right"><strong>${money(totalLista)}</strong></td>
                    ${isAdmin ? "<td></td>" : ""}
                  </tr>
                </tfoot>`
              : ""
          }
        </table>
      </div>
    </section>
  `;
}

export async function loadEgresos() {
  const fecha = fechaLocalHoy();
  const [egresos, efectivo] = await Promise.all([
    api.egresos(fecha),
    api.efectivoDisponible(fecha),
  ]);
  state.egresos = egresos;
  state.efectivoCaja = efectivo;
}

export function renderEgresos() {
  const isAdmin = state.user?.rol === "administrador";
  const e = state.efectivoCaja;
  const cerrada = Boolean(e?.cerrada);

  const rows = state.egresos
    .map((eg) => {
      const anulado = eg.estado === "anulado";
      const hora = eg.fecha_hora
        ? new Date(eg.fecha_hora).toLocaleTimeString("es-CL", {
            hour: "2-digit",
            minute: "2-digit",
          })
        : "—";
      return `
        <tr style="${anulado ? "opacity:.55" : ""}">
          <td>${escapeHtml(hora)}</td>
          <td>${escapeHtml(eg.descripcion)}</td>
          <td>${escapeHtml(eg.usuario || "—")}</td>
          <td>${anulado ? "Anulado" : "Activo"}</td>
          <td style="text-align:right">
            <strong style="${anulado ? "text-decoration:line-through" : ""}">${money(eg.monto)}</strong>
          </td>
          ${
            isAdmin
              ? `<td>${
                  anulado
                    ? "—"
                    : `<button class="btn btn-danger" data-anular-egreso="${eg.id}" type="button" style="width:auto">Anular</button>`
                }</td>`
              : ""
          }
        </tr>
      `;
    })
    .join("");

  return `
    <section class="panel">
      <h2>Egresos de caja</h2>
      <p class="sub">
        Registra las salidas de efectivo (pagos a proveedores, compras, etc.).
        Se descuentan del efectivo que queda en caja.
      </p>

      ${
        e
          ? `
            <div class="stats">
              <div class="stat"><div class="label">Ventas en efectivo</div><div class="value">${money(e.total_efectivo)}</div></div>
              <div class="stat"><div class="label">Egresos</div><div class="value">− ${money(e.total_egresos)}</div></div>
              <div class="stat"><div class="label">Efectivo final</div><div class="value">${money(e.efectivo_en_caja)}</div></div>
            </div>
          `
          : `<p class="muted">Cargando…</p>`
      }

      ${
        cerrada
          ? `<p class="muted" style="margin-top:16px">La caja de hoy ya está cerrada. No se pueden registrar más egresos.</p>`
          : `
            <form id="form-egreso" class="row-actions" style="align-items:end;margin-top:16px">
              <div class="field" style="margin:0;min-width:150px">
                <label for="egreso-monto">Monto</label>
                <input id="egreso-monto" type="number" min="1" step="1" placeholder="Ej. 5000" required />
              </div>
              <div class="field" style="margin:0;flex:1;min-width:220px">
                <label for="egreso-descripcion">Motivo</label>
                <input id="egreso-descripcion" type="text" maxlength="255" placeholder="Ej. compra de hielo, pago proveedor…" required />
              </div>
              <button class="btn btn-primary" type="submit" style="width:auto">Registrar egreso</button>
            </form>
          `
      }

      <h3 class="section-title" style="margin-top:28px">
        ${isAdmin ? "Egresos de hoy" : "Mis egresos de hoy"}
      </h3>
      <div style="overflow:auto">
        <table class="table">
          <thead>
            <tr>
              <th>Hora</th>
              <th>Motivo</th>
              <th>Usuario</th>
              <th>Estado</th>
              <th style="text-align:right">Monto</th>
              ${isAdmin ? "<th>Acciones</th>" : ""}
            </tr>
          </thead>
          <tbody>
            ${
              rows ||
              `<tr><td colspan="${isAdmin ? 6 : 5}" class="muted">No hay egresos registrados hoy.</td></tr>`
            }
          </tbody>
        </table>
      </div>
    </section>
  `;
}
