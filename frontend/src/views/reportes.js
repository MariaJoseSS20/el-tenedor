/** Vista e impresión de Reporte diario. */

import { escapeHtml } from "../dom.js";
import { formatFecha, money } from "../shared/format.js";
import { state, toast } from "../state.js";

export function renderReportes() {
  const r = state.reporte;

  const productos = (r?.por_producto || [])
    .map(
      (p) => `
        <tr>
          <td>${escapeHtml(p.nombre)}</td>
          <td style="text-align:center">${p.cantidad}</td>
          <td style="text-align:right"><strong>${money(p.monto)}</strong></td>
        </tr>`
    )
    .join("");

  return `
    <section class="panel">

      <!-- ENCABEZADO -->
      <div style="
        display:flex;
        justify-content:space-between;
        align-items:flex-end;
        gap:16px;
        flex-wrap:wrap;
        margin-bottom:18px;
      ">
        <div>
          <h2 style="margin-bottom:4px">Reporte diario</h2>
          <p class="sub" style="margin:0">
            Resumen de ventas y movimientos de la jornada.
          </p>
        </div>

        <div class="row-actions" style="align-items:end;margin:0">
          <div class="field" style="margin:0">
            <label for="reporte-fecha">Fecha</label>
            <input
              id="reporte-fecha"
              type="date"
              value="${escapeHtml(state.reporteFecha)}"
            />
          </div>

          <button
            class="btn btn-ghost"
            id="btn-print-reporte"
            type="button"
            style="width:auto"
            ${r ? "" : "disabled"}
          >
            Imprimir
          </button>
        </div>
      </div>

      ${
        r
          ? `
            <!-- FECHA DEL REPORTE -->
            <div style="
              display:flex;
              align-items:center;
              justify-content:space-between;
              margin-bottom:10px;
            ">
              <h3 class="section-title" style="margin:0">
                Resumen del día
              </h3>

              <span class="muted" style="font-size:.9rem">
                ${escapeHtml(formatFecha(r.fecha))}
              </span>
            </div>

            <!-- RESUMEN PRINCIPAL -->
            <div
              class="stats"
              style="
                grid-template-columns:repeat(3, minmax(130px, 1fr));
                margin-bottom:18px;
              "
            >
              <div class="stat">
                <div class="label">Ventas</div>
                <div class="value">${r.cantidad_ventas}</div>
              </div>

              <div class="stat">
                <div class="label">Anuladas</div>
                <div class="value">${r.cantidad_anuladas}</div>
              </div>

              <div class="stat">
                <div class="label">Total del día</div>
                <div class="value">${money(r.total_general)}</div>
              </div>
            </div>

            <!-- MEDIOS DE PAGO -->
            <h3 class="section-title" style="margin:0 0 8px">
              Medios de pago
            </h3>

            <div
              style="
                display:grid;
                grid-template-columns:repeat(5, minmax(100px, 1fr));
                gap:8px;
                margin-bottom:18px;
              "
            >
              <div class="stat" style="padding:10px 12px">
                <div class="label">Efectivo</div>
                <div class="value" style="font-size:1.05rem">
                  ${money(r.total_efectivo)}
                </div>
              </div>

              <div class="stat" style="padding:10px 12px">
                <div class="label">Débito</div>
                <div class="value" style="font-size:1.05rem">
                  ${money(r.total_debito)}
                </div>
              </div>

              <div class="stat" style="padding:10px 12px">
                <div class="label">Crédito</div>
                <div class="value" style="font-size:1.05rem">
                  ${money(r.total_credito)}
                </div>
              </div>

              <div class="stat" style="padding:10px 12px">
                <div class="label">Transferencia</div>
                <div class="value" style="font-size:1.05rem">
                  ${money(r.total_transferencias)}
                </div>
              </div>

              <div class="stat" style="padding:10px 12px">
                <div class="label">Webpay</div>
                <div class="value" style="font-size:1.05rem">
                  ${money(r.total_webpay)}
                </div>
              </div>
            </div>

            <!-- ENTREGAS -->
            <div
              style="
                display:flex;
                align-items:center;
                gap:22px;
                flex-wrap:wrap;
                padding:10px 14px;
                margin-bottom:20px;
                border:1px solid var(--border);
                border-radius:10px;
              "
            >
              <strong style="font-size:.9rem">Entregas</strong>

              <span class="muted">
                Retiro:
                <strong style="color:var(--text)">
                  ${r.por_entrega?.retiro ?? 0}
                </strong>
              </span>

              <span class="muted">
                Delivery:
                <strong style="color:var(--text)">
                  ${r.por_entrega?.delivery ?? 0}
                </strong>
              </span>
            </div>

            <!-- PRODUCTOS -->
            <h3 class="section-title" style="margin:0 0 8px">
              Detalle de productos vendidos
            </h3>

            <div style="overflow:auto">
              <table class="table">
                <thead>
                  <tr>
                    <th>Producto</th>
                    <th style="text-align:center">Cantidad</th>
                    <th style="text-align:right">Monto</th>
                  </tr>
                </thead>

                <tbody>
                  ${
                    productos ||
                    `
                      <tr>
                        <td colspan="3" class="muted">
                          Sin ventas ese día.
                        </td>
                      </tr>
                    `
                  }
                </tbody>
              </table>
            </div>
          `
          : `
            <p class="muted" style="margin-top:16px">
              Elige una fecha y toca Ver reporte.
            </p>
          `
      }
    </section>
  `;
}

export function imprimirReporteDiario(r) {
  if (!r) {
    toast("Primero carga un reporte", true);
    return;
  }

  const rows = (r.por_producto || [])
    .map(
      (p) => `
        <tr>
          <td>${escapeHtml(p.nombre)}</td>
          <td class="center">${p.cantidad}</td>
          <td class="right">${money(p.monto)}</td>
        </tr>
      `
    )
    .join("");

  const fecha = formatFecha(r.fecha);

  const html = `
    <!DOCTYPE html>
    <html lang="es-CL">
    <head>
      <meta charset="utf-8" />
      <title>Reporte diario ${escapeHtml(fecha)}</title>

      <style>
        * { box-sizing: border-box; }
        body {
          font-family: Arial, Helvetica, sans-serif;
          color: #222;
          margin: 0;
          padding: 28px;
          background: #fff;
        }
        .reporte { max-width: 760px; margin: 0 auto; }
        .header { border-bottom: 2px solid #222; padding-bottom: 14px; margin-bottom: 20px; }
        .marca { font-size: 24px; font-weight: 800; margin: 0; }
        .subtitulo { margin: 4px 0 0; color: #666; font-size: 13px; }
        .fecha { margin-top: 10px; font-size: 14px; }
        h2 { font-size: 15px; margin: 22px 0 10px; text-transform: uppercase; letter-spacing: .5px; }
        .resumen { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
        .dato { border: 1px solid #ddd; border-radius: 8px; padding: 10px 12px; }
        .dato-label { color: #666; font-size: 11px; text-transform: uppercase; margin-bottom: 4px; }
        .dato-valor { font-size: 17px; font-weight: 700; }
        .pagos { display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; }
        .pago { border: 1px solid #ddd; border-radius: 7px; padding: 9px; font-size: 12px; }
        .pago strong { display: block; margin-top: 4px; font-size: 14px; }
        .entregas { display: flex; gap: 30px; border: 1px solid #ddd; border-radius: 8px; padding: 10px 12px; font-size: 13px; }
        table { width: 100%; border-collapse: collapse; margin-top: 8px; }
        th { background: #f4f4f4; font-size: 12px; text-transform: uppercase; text-align: left; padding: 9px 8px; border-bottom: 1px solid #ccc; }
        td { font-size: 13px; padding: 9px 8px; border-bottom: 1px solid #e5e5e5; }
        .center { text-align: center; }
        .right { text-align: right; }
        .footer { margin-top: 28px; padding-top: 12px; border-top: 1px solid #ddd; text-align: center; color: #777; font-size: 11px; }
        @media print {
          body { padding: 0; }
          .reporte { max-width: none; }
        }
      </style>
    </head>

    <body>
      <main class="reporte">
        <header class="header">
          <p class="marca">el Tenedor</p>
          <p class="subtitulo">Reporte diario de ventas</p>
          <div class="fecha"><strong>Fecha:</strong> ${escapeHtml(fecha)}</div>
        </header>

        <h2>Resumen del día</h2>
        <div class="resumen">
          <div class="dato"><div class="dato-label">Ventas</div><div class="dato-valor">${r.cantidad_ventas}</div></div>
          <div class="dato"><div class="dato-label">Anuladas</div><div class="dato-valor">${r.cantidad_anuladas}</div></div>
          <div class="dato"><div class="dato-label">Total del día</div><div class="dato-valor">${money(r.total_general)}</div></div>
        </div>

        <h2>Medios de pago</h2>
        <div class="pagos">
          <div class="pago">Efectivo<strong>${money(r.total_efectivo)}</strong></div>
          <div class="pago">Débito<strong>${money(r.total_debito)}</strong></div>
          <div class="pago">Crédito<strong>${money(r.total_credito)}</strong></div>
          <div class="pago">Transferencia<strong>${money(r.total_transferencias)}</strong></div>
          <div class="pago">Webpay<strong>${money(r.total_webpay)}</strong></div>
        </div>

        <h2>Entregas</h2>
        <div class="entregas">
          <span>Retiro: <strong>${r.por_entrega?.retiro ?? 0}</strong></span>
          <span>Delivery: <strong>${r.por_entrega?.delivery ?? 0}</strong></span>
        </div>

        <h2>Detalle de productos vendidos</h2>
        <table>
          <thead>
            <tr>
              <th>Producto</th>
              <th class="center">Cantidad</th>
              <th class="right">Monto</th>
            </tr>
          </thead>
          <tbody>
            ${rows || `<tr><td colspan="3">Sin ventas registradas ese día.</td></tr>`}
          </tbody>
        </table>

        <div class="footer">Reporte generado por el sistema de gestión de el Tenedor.</div>
      </main>

      <script>
        window.addEventListener("load", () => {
          setTimeout(() => window.print(), 250);
        });
      </script>
    </body>
    </html>
  `;

  const w = window.open("", "_blank", "width=820,height=900");
  if (!w) {
    toast("Permite ventanas emergentes para imprimir", true);
    return;
  }

  w.document.open();
  w.document.write(html);
  w.document.close();
}
