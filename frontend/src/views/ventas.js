/** Vistas de historial de ventas, detalle de venta y modal post-cobro. */

import { escapeHtml } from "../dom.js";
import { money } from "../shared/format.js";
import { state } from "../state.js";

function cantidadAviso(valor, unidad) {
  const n = Number(valor) || 0;
  if (unidad === "u") return `${n} u`;
  if (Math.abs(n) < 1) return `${Math.round(n * 1000)} g`;
  return `${n.toLocaleString("es-CL", { maximumFractionDigits: 3 })} kg`;
}

/** Texto de un aviso de inventario guardado en la venta o el pedido. */
export function textoAvisoInventario(aviso) {
  if (aviso.tipo === "sin_descuento") {
    return `${aviso.producto}: ${aviso.motivo || "no se descontó del inventario"}.`;
  }
  const falta = cantidadAviso(aviso.falta, aviso.unidad);
  return aviso.sin_registro
    ? `${aviso.insumo}: sin existencia registrada; se descontó igual y faltaron ${falta}.`
    : `${aviso.insumo}: no alcanzaba el stock; faltaron ${falta}.`;
}

/** Bloque de advertencia con la lista de avisos (vacío si no hay). */
export function renderAvisosInventario(avisos = [], titulo = "Venta guardada, pero revisa el inventario:") {
  if (!avisos?.length) return "";
  return `
    <div class="aviso-inventario" role="status">
      <p><strong>⚠️ ${escapeHtml(titulo)}</strong></p>
      <ul>${avisos.map((a) => `<li>${escapeHtml(textoAvisoInventario(a))}</li>`).join("")}</ul>
    </div>`;
}

export function renderPostCobroModal() {
  const pc = state.postCobro;
  if (!pc) return "";
  return `
    <div class="pedido-overlay" id="postcobro-overlay" role="dialog" aria-modal="true">
      <div class="pedido-modal" style="max-width:420px">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Pedido listo</p>
            <h2>Impresión enviada</h2>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-postcobro" aria-label="Cerrar">&times;</button>
        </header>
        <div class="pedido-modal-body">
          <p class="sub" style="margin:0">Pedido #${escapeHtml(pc.id)} · ${money(pc.total)}</p>
          <p class="muted" style="margin-top:8px">Se abrieron ticket (cliente) y comanda (cocina). Si no salió, usa los botones para reimprimir.</p>
          ${renderAvisosInventario(pc.avisos_inventario)}
          ${pc.avisos_inventario?.length ? `<p class="muted" style="margin-top:6px">Avisa a administración: queda en Inventario → «Ventas sin stock».</p>` : ""}
        </div>
        <footer class="pedido-modal-foot row-actions" style="margin:0">
          <button type="button" class="btn btn-primary" id="btn-print-ticket" style="width:auto">Reimprimir ticket</button>
          <button type="button" class="btn btn-mint" id="btn-print-cocina" style="width:auto">Reimprimir cocina</button>
        </footer>
      </div>
    </div>
  `;
}

export function renderVentaDetalleModal() {
  const v = state.ventaDetalle;
  if (!v) return "";
  const dets = (v.detalles || [])
    .map(
      (d) => `
      <tr>
        <td>${escapeHtml(d.cantidad)}× ${escapeHtml(d.producto_nombre || d.nombre || "")}</td>
        <td>${money(d.subtotal)}</td>
      </tr>
      ${
        d.notas
          ? `<tr><td colspan="2" class="muted" style="padding-top:0">${escapeHtml(d.notas)}</td></tr>`
          : ""
      }`
    )
    .join("");

  const canAnular =
    ["administrador", "copropietario"].includes(state.user?.rol) &&
    v.estado === "completada";

  return `
    <div class="pedido-overlay" id="detalle-overlay" role="dialog" aria-modal="true">
      <div class="pedido-modal">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Venta #${escapeHtml(v.id)}</p>
            <h2>Detalle del pedido</h2>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-detalle" aria-label="Cerrar">×</button>
        </header>
        <div class="pedido-modal-body">
          <p class="sub" style="margin-top:0">
            ${escapeHtml(new Date(v.fecha_hora).toLocaleString("es-CL"))}<br />
            ${escapeHtml(v.metodo_pago)} · ${escapeHtml(v.tipo_entrega)} · ${escapeHtml(v.estado)}
            ${v.cajero?.username ? `<br />Cajero: ${escapeHtml(v.cajero.username)}` : ""}
            ${v.notas ? `<br /><strong>Nota:</strong> ${escapeHtml(v.notas)}` : ""}
          </p>
          <table class="table">
            <thead><tr><th>Ítem</th><th>Subtotal</th></tr></thead>
            <tbody>${dets || `<tr><td colspan="2" class="muted">Sin detalle</td></tr>`}</tbody>
          </table>
          ${Number(v.cobro_delivery) > 0 ? `<p class="sub">Delivery: ${money(v.cobro_delivery)}</p>` : ""}
          ${Number(v.descuento) > 0 ? `<p class="sub">Descuento: − ${money(v.descuento)}</p>` : ""}
          <p class="cart-total" style="margin-top:12px"><span>Total</span><span class="price-tag">${money(v.total)}</span></p>
        </div>
        <footer class="pedido-modal-foot row-actions" style="margin:0">
          <button type="button" class="btn btn-primary" id="btn-detalle-ticket" style="width:auto">Ticket</button>
          <button type="button" class="btn btn-mint" id="btn-detalle-cocina" style="width:auto">Cocina</button>
          ${
            canAnular
              ? `<button type="button" class="btn btn-danger" id="btn-detalle-anular" style="width:auto">Anular</button>`
              : ""
          }
        </footer>
      </div>
    </div>
  `;
}

export function renderVentas() {
  const rows = state.ventas
    .map(
      (v) => `
      <tr>
        <td>#${v.id}</td>
        <td>${escapeHtml(new Date(v.fecha_hora).toLocaleString("es-CL"))}</td>
        <td>${money(v.total)}</td>
        <td>${escapeHtml(v.metodo_pago)}</td>
        <td>${escapeHtml(v.estado)}</td>
        <td>
          <button class="btn btn-ghost btn-tiny" data-detalle="${v.id}" type="button">Ver</button>
        </td>
      </tr>
    `
    )
    .join("");

  return `
    <section class="panel">
      <h2>Historial de ventas</h2>
      <p class="sub">${state.user?.rol === "administrador" ? "Todas las ventas del local." : "Tus ventas del turno."}</p>
      <div class="row-actions">
        <button class="btn btn-mint" id="btn-reload-ventas" type="button">Actualizar</button>
      </div>
      <div style="overflow:auto;margin-top:12px">
        <table class="table">
          <thead><tr><th>ID</th><th>Fecha</th><th>Total</th><th>Pago</th><th>Estado</th><th></th></tr></thead>
          <tbody>${rows || `<tr><td colspan="6" class="muted">Sin ventas aún.</td></tr>`}</tbody>
        </table>
      </div>
      ${renderVentaDetalleModal()}
    </section>
  `;
}
