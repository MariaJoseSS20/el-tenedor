/** Estado global y helpers de UI transversales del POS. */

import { getCachedUser } from "./api.js";
import { escapeHtml } from "./dom.js";
import { fechaLocalHoy } from "./shared/format.js";

export function emptyZonaForm() {
  return { id: null, nombre: "", descripcion: "", precio: "" };
}

export function emptyProductoForm() {
  return {
    id: null,
    nombre: "",
    descripcion: "",
    precio: "",
    categoria: "picoteo",
    estado: "activo",
  };
}

export const state = {
  user: getCachedUser(),
  online: navigator.onLine,
  pending: 0,
  view: "pos",
  /** Subvista de Inventario: existencias | porciones | mermas | sin-stock */
  inventarioTab: "existencias",
  /** Pantalla de acceso: "login" | "register" */
  authScreen: "login",
  productos: [],
  categoria: "todas",
  cart: [],
  cartOpen: false,
  /** Configurador de tabla: { producto, rolls, nota } */
  tablaConfig: null,
  /** Configurador shawarma: { producto, ings, eligeProteina, proteina, salsas, cantidad } */
  shawarmaConfig: null,
  /** Configurador Arma tu Roll */
  rollConfig: null,
  /** Configurador Arma tu Gohan */
  gohanConfig: null,
  /** Modal agregar ítem simple: { producto, cantidad, nota } */
  addModal: null,
  metodo_pago: "efectivo",
  pago_mixto: {
    efectivo: 0,
    debito: 0,
    credito: 0,
    transferencia: 0,
  },
  tipo_entrega: "retiro",
  cobro_delivery: 0,
  /** Descuento en pesos (monto exacto) sobre los productos de la venta. */
  descuento: 0,
  /** Tarifas que define el administrador. */
  zonas: [],
  zonasError: "",
  zona_delivery_id: null,
  /** Formulario del modal de Delivery. */
  zonaForm: emptyZonaForm(),
  zonaModalOpen: false,
  usuarios: [],
  usuarioModal: null,
  /** Formulario modal de productos de la carta (admin). */
  productoForm: emptyProductoForm(),
  productoModalOpen: false,
  cartaFiltro: "todas",
  cartaBusqueda: "",
  /** Configuración de horario de pedidos web (admin). */
  horarioForm: null,
  horarioError: "",
  horarioLoaded: false,
  horarioSaving: false,
  /** Dirección obligatoria si la entrega es delivery. */
  direccion_delivery: "",
  /** Nota general del pedido (cliente / cocina). */
  nota_pedido: "",
  ventas: [],
  /** Venta seleccionada en historial para ver detalle */
  ventaDetalle: null,
  /** Tras cobrar: muestra acciones de ticket/comanda */
  postCobro: null,
  /** Pedidos web pagados pendientes de recepción */
  pedidos: [],
  pedidosKnownIds: new Set(),
  /** Pedidos por aceptar que ya mostraron la ventana de aviso. */
  pedidosAvisados: new Set(),
  mermas: [],
  mermasFiltro: { desde: "", hasta: "" },
  /** Ventas y pedidos con avisos de inventario (sin receta o sin stock). */
  sinStock: [],
  sinStockFiltro: { desde: "", hasta: "" },
  /** Porciones del Arma tu Roll / Gohan: [{titulo, componentes: [{componente, nombre, ingredientes}]}] */
  porciones: [],
  /** Insumos agotados o en su mínimo (aviso de stock bajo). */
  alertasStock: [],
  alertasStockAvisadas: new Set(),
  pedidosPollTimer: null,
  inventario: [],
  cajaPreview: null,
  cajaCerrada: null,
  /** Turno de caja abierto (null si no hay). Sin turno no se puede cobrar en línea. */
  turnoActual: null,
  /** Salidas de efectivo del día y efectivo disponible en caja. */
  egresos: [],
  efectivoCaja: null,
  /** Costos y gastos (no afectan la caja), vista semanal. */
  gastos: [],
  gastosResumen: null,
  /** Período: "dia" | "semana" | "mes" | "rango". */
  gastosPeriodo: "semana",
  /** Fecha de referencia YYYY-MM-DD para día / semana / mes. */
  gastosRef: null,
  gastosDesde: null,
  gastosHasta: null,
  gastosFiltro: { tipo: "", categoria: "", medio_pago: "" },
  reporteFecha: fechaLocalHoy(),
  reporte: null,
  /** Confirmación salsa extra: { salsa } */
  toast: null,
  cliente_nombre: "",
  paga_con: "",
};

let toastTimer = null;

export function brandLockup(compact = false) {
  if (compact) {
    return `
      <div class="topbar-brand">
        <span class="brush">el Tenedor</span>
        <span class="script">General del Canto</span>
      </div>
    `;
  }
  return `
    <div class="brand-lockup">
      <h1 class="brand-brush">el Tenedor</h1>
      <p class="brand-script">General del Canto</p>
      <hr class="brand-rule" />
      <p class="brand-tag">Restaurante para llevar</p>
    </div>
  `;
}

export function toast(msg, isError = false) {
  state.toast = { msg, isError };
  const existing = document.getElementById("pos-toast");
  existing?.remove();

  const el = document.createElement("div");
  el.id = "pos-toast";
  el.className = `toast ${isError ? "error" : "success"}`;
  el.setAttribute("role", isError ? "alert" : "status");
  el.setAttribute("aria-live", isError ? "assertive" : "polite");

  const icon = document.createElement("span");
  icon.className = "toast-icon";
  icon.setAttribute("aria-hidden", "true");
  icon.innerHTML = isError
    ? `<svg viewBox="0 0 20 20" width="16" height="16" fill="none"><path d="M10 6v4.5M10 13.8h.01" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>`
    : `<svg viewBox="0 0 20 20" width="16" height="16" fill="none"><path d="M5 10.4l3.2 3.2L15 6.8" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

  const text = document.createElement("span");
  text.className = "toast-msg";
  text.textContent = msg;

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "toast-close";
  closeBtn.setAttribute("aria-label", "Cerrar aviso");
  closeBtn.textContent = "×";

  const bar = document.createElement("span");
  bar.className = "toast-progress";
  bar.setAttribute("aria-hidden", "true");

  const dismiss = () => {
    clearTimeout(toastTimer);
    if (!el.isConnected || el.classList.contains("is-leaving")) return;
    el.classList.add("is-leaving");
    setTimeout(() => {
      el.remove();
      if (state.toast?.msg === msg) state.toast = null;
    }, 200);
  };
  closeBtn.addEventListener("click", dismiss);

  el.append(icon, text, closeBtn, bar);
  document.body.appendChild(el);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(dismiss, 3400);
}

export function elegirOpcion({ titulo, mensaje = "", opciones }) {
  return new Promise((resolve) => {
    const dialog = document.createElement("dialog");
    dialog.className = "panel receta-dialog decision-dialog";
    dialog.setAttribute("aria-label", titulo);
    dialog.innerHTML = `
      <h2>${escapeHtml(titulo)}</h2>
      ${mensaje ? `<p class="sub">${escapeHtml(mensaje)}</p>` : ""}
      <div class="decision-opciones">
        ${opciones
          .map(
            (o, i) => `
          <button type="button" class="btn ${o.clase || ""}" data-opcion="${i}">
            <strong>${escapeHtml(o.texto)}</strong>
            ${o.detalle ? `<small>${escapeHtml(o.detalle)}</small>` : ""}
          </button>`
          )
          .join("")}
      </div>
      <button type="button" class="btn btn-ghost" data-volver>Volver</button>`;
    let elegido = null;
    dialog.addEventListener(
      "close",
      () => {
        dialog.remove();
        resolve(elegido);
      },
      { once: true }
    );
    dialog.querySelectorAll("[data-opcion]").forEach((boton) => {
      boton.onclick = () => {
        elegido = opciones[Number(boton.dataset.opcion)].valor;
        dialog.close();
      };
    });
    dialog.querySelector("[data-volver]").onclick = () => dialog.close();
    document.body.append(dialog);
    dialog.showModal();
  });
}

/** Al anular algo que ya descontó inventario: ¿se preparó (merma) o no (devolver)? */
export function elegirDestinoAnulacion(titulo) {
  return elegirOpcion({
    titulo,
    mensaje: "¿Qué pasa con los ingredientes que se descontaron del inventario?",
    opciones: [
      {
        valor: "merma",
        clase: "btn-danger",
        texto: "Se preparó → registrar como merma",
        detalle: "Lo usado queda descontado y aparece en el Historial de mermas.",
      },
      {
        valor: "devolucion",
        clase: "btn-primary",
        texto: "No se preparó → devolver al inventario",
        detalle: "Se devuelve exactamente lo que se había descontado.",
      },
    ],
  });
}

export function beepNuevoPedido() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.connect(g);
    g.connect(ctx.destination);
    o.frequency.value = 880;
    g.gain.value = 0.08;
    o.start();
    setTimeout(() => {
      o.stop();
      ctx.close();
    }, 220);
  } catch {
    /* ignore */
  }
}
