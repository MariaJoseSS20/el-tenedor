/** Vistas e impresión de Cierre de caja y turnos del día. */

import { escapeHtml } from "../dom.js";
import { formatFecha, money } from "../shared/format.js";
import { state } from "../state.js";

function nombreMetodo(metodo) {
  const nombres = {
    efectivo: "Efectivo",
    debito: "Débito",
    credito: "Crédito",
    transferencia: "Transferencia",
    webpay: "Webpay",
    tarjeta: "Tarjeta",
  };
  return nombres[metodo] || metodo;
}

export function filasEgresosCaja(egresos) {
  return (egresos || [])
    .map((eg) => {
      const hora = eg.fecha_hora
        ? new Date(eg.fecha_hora).toLocaleTimeString("es-CL", {
            hour: "2-digit",
            minute: "2-digit",
          })
        : "—";
      return `
        <tr>
          <td>${escapeHtml(hora)}</td>
          <td>${escapeHtml(eg.descripcion)}</td>
          <td>${escapeHtml(eg.usuario || "—")}</td>
          <td class="numero" style="text-align:right">${money(eg.monto)}</td>
        </tr>
      `;
    })
    .join("");
}

/** Panel superior de Caja: turno abierto (con cierre) o formulario para abrir. */
export function renderTurnoActualCaja(p, cierre) {
  if (cierre) return "";
  const t = state.turnoActual;

  if (t) {
    const r = t.resumen || {};
    const desde = t.abierto_en
      ? new Date(t.abierto_en).toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" })
      : "—";
    return `
      <div class="panel" style="margin:16px 0;border:2px solid var(--navy)">
        <h3 class="section-title" style="margin-top:0">
          Turno ${escapeHtml(t.numero)} abierto · desde las ${escapeHtml(desde)} · abrió ${escapeHtml(t.usuario_apertura || "—")}
        </h3>
        <div class="stats">
          <div class="stat"><div class="label">Fondo inicial</div><div class="value">${money(r.fondo_inicial)}</div></div>
          <div class="stat"><div class="label">Ventas en efectivo</div><div class="value">${money(r.total_efectivo)}</div></div>
          <div class="stat"><div class="label">Egresos</div><div class="value">− ${money(r.total_egresos)}</div></div>
          <div class="stat"><div class="label">Efectivo esperado</div><div class="value">${money(r.efectivo_esperado)}</div></div>
          <div class="stat"><div class="label">Total vendido</div><div class="value">${money(r.total_ventas)}</div></div>
          <div class="stat"><div class="label">Ventas</div><div class="value">${r.cantidad_ventas ?? 0}</div></div>
        </div>
        <form id="form-cerrar-turno" class="row-actions" style="align-items:end;flex-wrap:wrap">
          <div class="field" style="margin:0;min-width:180px">
            <label for="turno-contado">Efectivo contado</label>
            <input id="turno-contado" type="number" min="0" step="1" placeholder="Ej. ${Math.round(Number(r.efectivo_esperado) || 0)} (sin puntos)" required />
          </div>
          <div class="field" style="margin:0;flex:1;min-width:200px">
            <label for="turno-cierre-obs">Observación (opcional)</label>
            <input id="turno-cierre-obs" type="text" maxlength="255" />
          </div>
          <button class="btn btn-primary" type="submit" style="width:auto">Cerrar turno ${escapeHtml(t.numero)}</button>
        </form>
        <p class="muted" style="margin-bottom:0">Efectivo esperado = fondo inicial + ventas en efectivo − egresos. Al cerrar se registra la diferencia con lo contado.</p>
      </div>
    `;
  }

  const usados = (p?.turnos || []).length;
  if (usados >= 2) {
    return `
      <div class="panel" style="margin:16px 0">
        <p style="margin:0"><strong>Los dos turnos de hoy están cerrados.</strong> Revisa el resumen y cierra la caja del día.</p>
      </div>
    `;
  }
  return `
    <div class="panel" style="margin:16px 0;border:2px dashed var(--navy)">
      <h3 class="section-title" style="margin-top:0">No hay turno abierto: la cajera no puede cobrar</h3>
      <form id="form-abrir-turno" class="row-actions" style="align-items:end;flex-wrap:wrap">
        <div class="field" style="margin:0;min-width:180px">
          <label for="turno-fondo">Fondo inicial (sencillo)</label>
            <input id="turno-fondo" type="number" min="0" step="1" placeholder="Ej. 20000 (sin puntos)" required />
        </div>
        <div class="field" style="margin:0;flex:1;min-width:200px">
          <label for="turno-apertura-obs">Observación (opcional)</label>
          <input id="turno-apertura-obs" type="text" maxlength="255" />
        </div>
        <button class="btn btn-primary" type="submit" style="width:auto">Abrir turno ${usados + 1}</button>
      </form>
    </div>
  `;
}

/** Tabla con cada turno del día y la suma de ambos. */
export function renderTurnosDelDia(p) {
  const turnos = p?.turnos || [];
  const s = p?.suma_turnos;
  const fuera = p?.fuera_de_turno;
  const hora = (iso) =>
    iso ? new Date(iso).toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" }) : "—";
  const dif = (v) =>
    v === null || v === undefined
      ? "—"
      : `<strong style="${Number(v) < 0 ? "color:var(--red, #c0392b)" : ""}">${money(v)}</strong>`;

  const filas = turnos
    .map(
      (t) => `
        <tr>
          <td><strong>Turno ${escapeHtml(t.numero)}</strong>${t.estado === "abierto" ? ` <span class="muted">(abierto)</span>` : ""}</td>
          <td>${escapeHtml(hora(t.abierto_en))} – ${escapeHtml(hora(t.cerrado_en))}</td>
          <td style="text-align:right">${money(t.fondo_inicial)}</td>
          <td style="text-align:right">${money(t.total_efectivo)}</td>
          <td style="text-align:right">${money(t.total_ventas - t.total_efectivo)}</td>
          <td style="text-align:right">− ${money(t.total_egresos)}</td>
          <td style="text-align:right">${money(t.efectivo_esperado)}</td>
          <td style="text-align:right">${t.efectivo_contado === null || t.efectivo_contado === undefined ? "—" : money(t.efectivo_contado)}</td>
          <td style="text-align:right">${dif(t.diferencia)}</td>
          <td style="text-align:right"><strong>${money(t.total_ventas)}</strong></td>
        </tr>`
    )
    .join("");

  const filaSuma = s && turnos.length
    ? `
        <tr style="border-top:2px solid var(--navy)">
          <td colspan="2"><strong>Total del día (suma de turnos)</strong></td>
          <td style="text-align:right"><strong>${money(s.fondo_inicial)}</strong></td>
          <td style="text-align:right"><strong>${money(s.total_efectivo)}</strong></td>
          <td style="text-align:right"><strong>${money(s.total_ventas - s.total_efectivo)}</strong></td>
          <td style="text-align:right"><strong>− ${money(s.total_egresos)}</strong></td>
          <td style="text-align:right"><strong>${money(s.efectivo_esperado)}</strong></td>
          <td style="text-align:right"><strong>${money(s.efectivo_contado)}</strong></td>
          <td style="text-align:right">${dif(s.diferencia)}</td>
          <td style="text-align:right"><strong>${money(s.total_ventas)}</strong></td>
        </tr>`
    : "";

  const avisoFuera =
    fuera && Number(fuera.cantidad_ventas) > 0
      ? `<p class="cart-error" role="alert">${fuera.cantidad_ventas} venta(s) por ${money(fuera.total_ventas)} quedaron fuera de turno (por ejemplo, ventas sin conexión o pedidos web). Se suman en los totales del día.</p>`
      : "";

  return `
    <h3 class="section-title" style="margin-top:28px">Turnos del día</h3>
    <div style="overflow:auto">
      <table class="table">
        <thead>
          <tr>
            <th>Turno</th>
            <th>Horario</th>
            <th style="text-align:right">Fondo</th>
            <th style="text-align:right">Ventas efectivo</th>
            <th style="text-align:right">Otros medios</th>
            <th style="text-align:right">Egresos</th>
            <th style="text-align:right">Efectivo esperado</th>
            <th style="text-align:right">Contado</th>
            <th style="text-align:right">Diferencia</th>
            <th style="text-align:right">Total ventas</th>
          </tr>
        </thead>
        <tbody>
          ${filas || `<tr><td colspan="10" class="muted">Aún no se abren turnos hoy.</td></tr>`}
          ${filaSuma}
        </tbody>
      </table>
    </div>
    ${avisoFuera}
  `;
}

/** Costos y gastos del día: se informan, pero no cambian el efectivo. */
export function renderGastosDelDia(p) {
  const g = p?.gastos_no_efectivo;
  if (!g) return "";
  const filas = (g.por_medio_pago || [])
    .map(
      (m) => `
        <tr>
          <td>${escapeHtml(m.nombre)}</td>
          <td style="text-align:center">${m.cantidad}</td>
          <td style="text-align:right"><strong>${money(m.monto)}</strong></td>
        </tr>`
    )
    .join("");
  return `
    <h3 class="section-title" style="margin-top:28px">Costos y gastos del día (no afectan el efectivo)</h3>
    <div style="overflow:auto">
      <table class="table">
        <thead>
          <tr>
            <th>Cómo se pagó</th>
            <th style="text-align:center">Registros</th>
            <th style="text-align:right">Monto</th>
          </tr>
        </thead>
        <tbody>
          ${filas || `<tr><td colspan="3" class="muted">No hay costos ni gastos registrados hoy.</td></tr>`}
          ${
            filas
              ? `<tr style="border-top:2px solid var(--navy)">
                  <td><strong>Total</strong> <span class="muted">(costos ${money(g.total_costos)} · gastos ${money(g.total_gastos)})</span></td>
                  <td style="text-align:center"><strong>${g.cantidad}</strong></td>
                  <td style="text-align:right"><strong>${money(g.total)}</strong></td>
                </tr>`
              : ""
          }
        </tbody>
      </table>
    </div>
  `;
}

export function renderCaja() {
  const p = state.cajaPreview;
  const cierre = state.cajaCerrada;
  const movimientos = cierre?.movimientos || [];

  const detalleMovimientos = movimientos
    .map((mov) => {
      const pagos = (mov.pagos || [])
        .map((pago) => `${nombreMetodo(pago.metodo)} ${money(pago.monto)}`)
        .join(" + ");

      const hora = mov.fecha_hora
        ? new Date(mov.fecha_hora).toLocaleTimeString("es-CL", {
            hour: "2-digit",
            minute: "2-digit",
          })
        : "—";

      return `
        <tr>
          <td><strong>#${escapeHtml(mov.venta_id)}</strong></td>
          <td>${escapeHtml(hora)}</td>
          <td>${escapeHtml(mov.cajero || "—")}</td>
          <td>${escapeHtml(pagos || "—")}</td>
          <td style="text-align:right"><strong>${money(mov.total)}</strong></td>
        </tr>
      `;
    })
    .join("");

  return `
    <section class="panel">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap">
        <div>
          <h2>Cierre de caja</h2>
          <p class="sub">
            ${
              cierre
                ? `Resumen final correspondiente al ${escapeHtml(formatFecha(cierre.fecha))}.`
                : "Totales calculados desde ventas completadas del día."
            }
          </p>
        </div>

        ${
          cierre
            ? `
              <div style="
                padding:8px 16px;
                border:2px solid var(--navy);
                border-radius:999px;
                font-weight:800;
              ">
                CAJA CERRADA
              </div>
            `
            : ""
        }
      </div>

      ${renderTurnoActualCaja(p, cierre)}

      ${
        p
          ? `
            <div class="stats">
              <div class="stat">
                <div class="label">Fecha</div>
                <div class="value" style="font-size:1rem;color:var(--text)">${escapeHtml(formatFecha(p.fecha))}</div>
              </div>
              <div class="stat"><div class="label">Ventas en efectivo</div><div class="value">${money(p.total_efectivo)}</div></div>
              <div class="stat"><div class="label">Egresos</div><div class="value">− ${money(p.total_egresos || 0)}</div></div>
              <div class="stat"><div class="label">Efectivo final</div><div class="value">${money(p.efectivo_en_caja ?? p.total_efectivo)}</div></div>
              <div class="stat"><div class="label">Débito</div><div class="value">${money(p.total_debito)}</div></div>
              <div class="stat"><div class="label">Crédito</div><div class="value">${money(p.total_credito)}</div></div>
              <div class="stat"><div class="label">Transferencias</div><div class="value">${money(p.total_transferencias)}</div></div>
              <div class="stat"><div class="label">Webpay</div><div class="value">${money(p.total_webpay)}</div></div>
              <div class="stat"><div class="label">Total</div><div class="value">${money(p.total_general)}</div></div>
              <div class="stat"><div class="label">Ventas</div><div class="value">${p.cantidad_ventas}</div></div>
              <div class="stat"><div class="label">Costos y gastos</div><div class="value">− ${money(p.gastos_no_efectivo?.total || 0)}</div></div>
              <div class="stat">
                <div class="label">Resultado del día</div>
                <div class="value" style="${Number(p.resultado_dia) < 0 ? "color:var(--red, #c0392b)" : ""}">${money(p.resultado_dia ?? 0)}</div>
              </div>
            </div>

            ${renderTurnosDelDia(p)}
            ${renderGastosDelDia(p)}
          `
          : `<p class="muted">Cargando preview…</p>`
      }

      ${
        cierre
          ? `
            <div style="margin-top:28px">
              <h3 class="section-title">Detalle de movimientos</h3>
              <div style="overflow:auto">
                <table class="table">
                  <thead>
                    <tr>
                      <th>Venta</th>
                      <th>Hora</th>
                      <th>Cajero</th>
                      <th>Forma de pago</th>
                      <th style="text-align:right">Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${detalleMovimientos || `<tr><td colspan="5" class="muted">No hubo movimientos durante el día.</td></tr>`}
                  </tbody>
                </table>
              </div>

              <h3 class="section-title" style="margin-top:24px">Egresos de efectivo</h3>
              <div style="overflow:auto">
                <table class="table">
                  <thead>
                    <tr>
                      <th>Hora</th>
                      <th>Motivo</th>
                      <th>Usuario</th>
                      <th style="text-align:right">Monto</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${filasEgresosCaja(cierre.egresos) || `<tr><td colspan="4" class="muted">No hubo egresos durante el día.</td></tr>`}
                  </tbody>
                </table>
              </div>

              <div class="row-actions">
                <button class="btn btn-primary" id="btn-imprimir-cierre" type="button" style="width:auto">
                  Imprimir cierre
                </button>
              </div>
            </div>
          `
          : `
            <div class="row-actions">
              <button class="btn btn-mint" id="btn-preview-caja" type="button">Actualizar </button>
              <button
                class="btn btn-primary"
                id="btn-cerrar-caja"
                type="button"
                style="width:auto"
                ${p?.turno_abierto ? 'disabled title="Cierra el turno abierto antes de cerrar el día"' : ""}
              >
                Cerrar caja de hoy
              </button>
            </div>
          `
      }
    </section>
  `;
}

export function imprimirCierreCaja(cierre) {
  if (!cierre) return false;

  const movimientos = (cierre.movimientos || [])
    .map((mov) => {
      const pagos = (mov.pagos || [])
        .map((pago) => `${nombreMetodo(pago.metodo)} ${money(pago.monto)}`)
        .join(" + ");

      const hora = mov.fecha_hora
        ? new Date(mov.fecha_hora).toLocaleTimeString("es-CL", {
            hour: "2-digit",
            minute: "2-digit",
          })
        : "—";

      return `
        <tr>
          <td>#${escapeHtml(mov.venta_id)}</td>
          <td>${escapeHtml(hora)}</td>
          <td>${escapeHtml(mov.cajero || "—")}</td>
          <td>${escapeHtml(pagos || "—")}</td>
          <td class="numero">${money(mov.total)}</td>
        </tr>
      `;
    })
    .join("");

  const html = `
    <!DOCTYPE html>
    <html lang="es-CL">
      <head>
        <meta charset="utf-8" />
        <title>Cierre de caja ${escapeHtml(cierre.fecha)}</title>
        <style>
          body { font-family: system-ui, sans-serif; padding: 32px; color: #111; }
          h1 { margin-bottom: 4px; }
          .subtitulo { margin-top: 0; color: #555; }
          .estado { display: inline-block; margin: 12px 0 20px; padding: 6px 12px; border: 2px solid #111; border-radius: 20px; font-weight: 700; }
          .resumen { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 24px; margin: 16px 0 28px; }
          .total { font-size: 18px; font-weight: 800; }
          table { width: 100%; border-collapse: collapse; margin-top: 12px; }
          th, td { padding: 8px 6px; border-bottom: 1px solid #ccc; text-align: left; font-size: 13px; }
          th { font-weight: 700; }
          .numero { text-align: right; font-weight: 700; }
          @media print { body { padding: 0; } }
        </style>
      </head>
      <body>
        <h1>El Tenedor — Cierre de caja</h1>
        <p class="subtitulo">Fecha: <strong>${escapeHtml(formatFecha(cierre.fecha))}</strong></p>
        <div class="estado">CAJA CERRADA</div>

        <div class="resumen">
          <div>Ventas en efectivo: <strong>${money(cierre.total_efectivo)}</strong></div>
          <div>Egresos: <strong>− ${money(cierre.total_egresos || 0)}</strong></div>
          <div>Efectivo final: <strong>${money(cierre.efectivo_en_caja ?? cierre.total_efectivo)}</strong></div>
          <div>Débito: <strong>${money(cierre.total_debito)}</strong></div>
          <div>Crédito: <strong>${money(cierre.total_credito)}</strong></div>
          <div>Transferencias: <strong>${money(cierre.total_transferencias)}</strong></div>
          <div>Webpay: <strong>${money(cierre.total_webpay)}</strong></div>
          <div>Ventas: <strong>${cierre.cantidad_ventas ?? 0}</strong></div>
          <div class="total">Total: ${money(cierre.total_general)}</div>
          <div>Costos y gastos (no afectan el efectivo): <strong>− ${money(cierre.gastos_no_efectivo?.total || 0)}</strong></div>
          <div>Resultado del día: <strong>${money(cierre.resultado_dia ?? 0)}</strong></div>
        </div>

        <h2>Turnos</h2>
        <table>
          <thead>
            <tr>
              <th>Turno</th>
              <th style="text-align:right">Fondo</th>
              <th style="text-align:right">Ventas efectivo</th>
              <th style="text-align:right">Egresos</th>
              <th style="text-align:right">Esperado</th>
              <th style="text-align:right">Contado</th>
              <th style="text-align:right">Diferencia</th>
              <th style="text-align:right">Total ventas</th>
            </tr>
          </thead>
          <tbody>
            ${
              (cierre.turnos || [])
                .map(
                  (t) => `
                    <tr>
                      <td>Turno ${escapeHtml(t.numero)}</td>
                      <td style="text-align:right">${money(t.fondo_inicial)}</td>
                      <td style="text-align:right">${money(t.total_efectivo)}</td>
                      <td style="text-align:right">− ${money(t.total_egresos)}</td>
                      <td style="text-align:right">${money(t.efectivo_esperado)}</td>
                      <td style="text-align:right">${t.efectivo_contado == null ? "—" : money(t.efectivo_contado)}</td>
                      <td style="text-align:right">${t.diferencia == null ? "—" : money(t.diferencia)}</td>
                      <td style="text-align:right">${money(t.total_ventas)}</td>
                    </tr>`
                )
                .join("") || `<tr><td colspan="8">Sin turnos registrados.</td></tr>`
            }
          </tbody>
        </table>

        <h2>Detalle de movimientos</h2>
        <table>
          <thead>
            <tr>
              <th>Venta</th>
              <th>Hora</th>
              <th>Cajero</th>
              <th>Forma de pago</th>
              <th style="text-align:right">Total</th>
            </tr>
          </thead>
          <tbody>
            ${movimientos || `<tr><td colspan="5">No hubo movimientos durante el día.</td></tr>`}
          </tbody>
        </table>

        <h2>Egresos de efectivo</h2>
        <table>
          <thead>
            <tr>
              <th>Hora</th>
              <th>Motivo</th>
              <th>Usuario</th>
              <th style="text-align:right">Monto</th>
            </tr>
          </thead>
          <tbody>
            ${filasEgresosCaja(cierre.egresos) || `<tr><td colspan="4">No hubo egresos durante el día.</td></tr>`}
          </tbody>
        </table>
      </body>
    </html>
  `;

  const ventana = window.open("", "_blank");
  if (!ventana) return false;

  ventana.document.open();
  ventana.document.write(html);
  ventana.document.close();

  ventana.onload = () => {
    ventana.focus();
    ventana.print();
  };

  return true;
}
