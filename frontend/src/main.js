import { abrirComposicionPromocion, filaGrupoPromocion } from "./promociones-composicion.js";
import { notaIngredientesOmitidos, renderIngredientesOpcionales, vincularIngredientesOpcionales } from "./dom.js";
import "./style.css";
import {
  api,
  clearSession,
  getCachedUser,
  getTokens,
  login,
  logout,
  register,
  setCachedUser,
} from "./api.js";
import { countPendingSales, savePendingSale } from "./db.js";
import { escapeHtml } from "./dom.js";
import { syncPendingSales, watchConnectivity } from "./sync.js";
import { promocionVigente, promocionesVencidas } from "./promociones.js";
import { claveIngredienteTabla, esTabla, labelRoll, rollsDeTabla } from "./tablas.js";
import {
  MASAS_SHAWARMA,
  MASA_DEFAULT,
  adicionalesShawarma,
  detallesAdicionalesShawarma,
  esOpcionShawarma,
  opcionesShawarma,
  toggleOpcionShawarma,
  esShawarma,
  labelShawarmaLinea,
  seleccionRecetaShawarma,
  componentesRecetaShawarma,
  parseIngredientesShawarma,
  precioUnitarioShawarma,
} from "./shawarmas.js";
import {
  ACOMP_QUESO,
  PRECIO_SALSA_EXTRA_ROLL,
  RELLENOS_ROLL,
  SALSAS_ROLL,
  SABORES_SALSA_INVENTARIO,
  VEGETALES_ROLL,
  emptySalsasRollState,
  emptyToppingsState,
  envolturasDisponibles,
  esProductoOcultoRoll,
  esProductoEnvolturaRoll,
  labelRollArmado,
  seleccionRecetaRoll,
  opcionesRecetaRoll,
  precioUnitarioRoll,
  rollConfigCompleta,
  salsasSeleccionadasRoll,
  tarjetaArmaTuRoll,
  toppingsDisponibles,
  toppingsSeleccionados,
} from "./rolls.js";
import {
  ESPOLVOREADOS_GOHAN,
  NOMBRE_FURAY,
  PROTEINAS_GOHAN,
  VEGETALES_GOHAN,
  emptyGohanConfig,
  esGohan,
  esProductoOcultoGohan,
  gohanConfigCompleta,
  labelGohanArmado,
  seleccionRecetaGohan,
  componentesRecetaGohan,
  precioUnitarioGohan,
  productoFuray,
  productoGohan,
} from "./gohan.js";
import {
  cerrarVentana,
  cerrarVentanasImpresion,
  imprimirComandaCocina,
  imprimirTicketCliente,
  imprimirTicketYCocina,
  normalizarVentaParaTicket,
  prepararVentanaComanda,
  prepararVentanasImpresion,
} from "./ticket.js";

const app = document.getElementById("app");

const state = {
  user: getCachedUser(),
  online: navigator.onLine,
  pending: 0,
  view: "pos",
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
  cliente_nombre:"",
  paga_con: "",
};

function emptyZonaForm() {
  return { id: null, nombre: "", descripcion: "", precio: "" };
}

function emptyProductoForm() {
  return {
    id: null,
    nombre: "",
    descripcion: "",
    precio: "",
    categoria: "picoteo",
    estado: "activo",
  };
}

function zonasActivas() {
  return state.zonas || [];
}

function zonaSeleccionada() {
  return (
    zonasActivas().find((z) => String(z.id) === String(state.zona_delivery_id)) || null
  );
}

function aplicarZona(id) {
  const zona = zonasActivas().find((z) => String(z.id) === String(id));
  if (!zona) {
    state.zona_delivery_id = null;
    state.cobro_delivery = 0;
    return null;
  }
  state.zona_delivery_id = zona.id;
  state.cobro_delivery = Number(zona.precio) || 0;
  return zona;
}

/** Fecha YYYY-MM-DD en zona del local (Punta Arenas). */
function fechaLocalHoy() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Punta_Arenas",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

const CATEGORIAS = [
  ["todas", "Todas"],
  ["ceviches", "Ceviches"],
  ["picoteo", "Para picar"],
  ["papas", "Papas"],
  ["shawarmas", "Shawarmas"],
  ["promociones", "Promociones"],
  ["tablas", "Tablas"],
  ["rolls", "Arma tu Roll"],
  ["gohan", "Arma tu Gohan"],
  ["bebestibles", "Bebestibles"],
];

/** Incluye agregados solo para editar extras internos (salsa, toppings…), no como sección de venta. */
const CATEGORIAS_PRODUCTO = [
  ...CATEGORIAS.filter(([id]) => id !== "todas"),
  ["agregados", "Agregados"],
  ["salsas_shawarma", "Salsas de shawarma"],
  ["extras_shawarma", "Extras de shawarma"],
];

function labelCategoria(id) {
  return (
    CATEGORIAS.find(([cid]) => cid === id)?.[1] ||
    CATEGORIAS_PRODUCTO.find(([cid]) => cid === id)?.[1] ||
    id ||
    "—"
  );
}

function productosParaCarta() {
  const base = state.productos.filter(
    (p) =>
      p.estado === "activo" &&
      p.categoria !== "agregados" &&
      !esOpcionShawarma(p) &&
      !esProductoOcultoRoll(p) &&
      !esProductoOcultoGohan(p)
  );
  const card = tarjetaArmaTuRoll(state.productos);
  if (!card) return base;
  const idxTablas = base.findIndex((p) => p.categoria === "tablas");
  const insertAt =
    idxTablas === -1
      ? base.length
      : base.findIndex((p, i) => i > idxTablas && p.categoria !== "tablas");
  const at = insertAt === -1 ? base.length : insertAt;
  return [...base.slice(0, at), card, ...base.slice(at)];
}

function brandLockup(compact = false) {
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

function money(n) {
  return new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(Math.round(Number(n) || 0));
}

/** Entero CLP para inputs (evita 5000,00 del Decimal de la API). */
function precioInputClp(n) {
  if (n === "" || n == null) return "";
  const v = Math.round(Number(n));
  return Number.isFinite(v) ? String(v) : "";
}

let toastTimer = null;

/** Precio arriba del modal: solo unidad; el total va en el botón. */
function precioModalHeader(unit, extra = "") {
  return `${money(unit)}${extra}`;
}

function formatFecha(fecha) {
  if (!fecha) return "—";

  const partes = String(fecha).split("-");
  if (partes.length !== 3) return fecha;

  const [anio, mes, dia] = partes;

  return `${dia}-${mes}-${anio.slice(-2)}`;
}

function toast(msg, isError = false) {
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

/** Valor de los productos del carrito, sin delivery ni descuento. */
function cartSubtotal() {
  return state.cart.reduce((a, l) => a + Number(l.precio) * Number(l.cantidad), 0);
}

/** Descuento vigente en pesos (0 si no hay o si no es válido). */
function cartDescuento() {
  const d = Math.round(Number(state.descuento) || 0);
  return d > 0 ? d : 0;
}

function cartTotal() {
  const delivery =
    state.tipo_entrega === "delivery" ? Number(state.cobro_delivery) || 0 : 0;
  return Math.max(0, cartSubtotal() + delivery - cartDescuento());
}

function idSalsaExtra() {
  return state.productos.find((p) => p.nombre === "Salsa extra")?.id || null;
}

function idPaltaExtra() {
  return state.productos.find((p) => p.nombre === "Palta extra")?.id || null;
}

const PRECIO_PALTA_EXTRA = 1000;

async function refreshPending() {
  state.pending = await countPendingSales(state.user?.id);
}

async function trySync(showToast = true) {
  if (!state.online) return;
  try {
    const result = await syncPendingSales();
    await refreshPending();
    if (showToast && result && !result.skipped) {
      const n = result.creadas?.length || 0;
      const rechazadas = result.rechazadas || [];
      if (n || result.omitidas_idempotentes?.length) {
        toast(result.mensaje || `Sincronizadas ${n} venta(s).`);
      }
      if (rechazadas.length) {
        const motivo =
          rechazadas[0].motivo || rechazadas[0].detail || "rechazada";
        toast(
          rechazadas.length === 1
            ? `Venta pendiente rechazada: ${motivo}`
            : `${rechazadas.length} ventas pendientes rechazadas (no se reintentan)`,
          true
        );
      }
    }
    render();
  } catch (e) {
    if (showToast) toast(e.message || "Error al sincronizar", true);
  }
}

async function bootstrap() {
  watchConnectivity(async (online) => {
    state.online = online;
    render();
    if (online && getTokens()) await trySync(true);
  });

  if (getTokens() && state.user) {
    try {
      state.user = await api.me();
      setCachedUser(state.user);
      await loadProductos();
      await loadZonas();
      await refreshPending();
      await trySync(false);
      startPedidosPolling();
    } catch {
      clearSession();
      state.user = null;
    }
  }
  render();
}

async function loadProductos() {
  state.productos = await api.productos();
}

async function loadZonas() {
  try {
    state.zonas = await api.zonasDelivery();
    state.zonasError = "";
  } catch (e) {
    state.zonasError = e.message || "No se pudieron cargar las zonas de delivery";
  }
}

function renderLogin() {
  app.innerHTML = `
    <section class="login-screen">
      <form class="login-panel" id="login-form">
        ${brandLockup(false)}
        <div class="field">
          <label for="username">Usuario</label>
          <input id="username" name="username" autocomplete="username" required />
        </div>
        <div class="field">
          <label for="password">Contraseña</label>
          <input id="password" name="password" type="password" autocomplete="current-password" required />
        </div>
        <button class="btn btn-primary" type="submit">Entrar</button>
        <p class="error" id="login-error" hidden></p>
      </form>
    </section>
  `;
  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = document.getElementById("login-error");
    err.hidden = true;
    const fd = new FormData(e.target);
    try {
      state.user = await login(fd.get("username"), fd.get("password"));
      await enterAfterAuth();
    } catch (ex) {
      err.textContent = ex.message || "No se pudo iniciar sesión";
      err.hidden = false;
    }
  });
}

function renderRegister() {
  app.innerHTML = `
    <section class="login-screen">
      <form class="login-panel" id="register-form">
        ${brandLockup(false)}
        <div class="field">
          <label for="reg-username">Usuario</label>
          <input id="reg-username" name="username" autocomplete="username" required />
        </div>
        <div class="field">
          <label for="reg-password">Contraseña</label>
          <input id="reg-password" name="password" type="password" autocomplete="new-password" required minlength="8" />
        </div>
        <div class="field">
          <label for="reg-password-confirm">Confirmar contraseña</label>
          <input id="reg-password-confirm" name="password_confirm" type="password" autocomplete="new-password" required minlength="8" />
        </div>
        <button class="btn btn-primary" type="submit">Registrarse</button>
        <p class="error" id="register-error" hidden></p>
        <p class="auth-switch">
          ¿Ya tienes cuenta?
          <button type="button" class="linkish" id="go-login">Entrar</button>
        </p>
      </form>
    </section>
  `;
  document.getElementById("go-login").addEventListener("click", () => {
    state.authScreen = "login";
    render();
  });
  document.getElementById("register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = document.getElementById("register-error");
    err.hidden = true;
    const fd = new FormData(e.target);
    const password = String(fd.get("password") || "");
    const password_confirm = String(fd.get("password_confirm") || "");
    if (password !== password_confirm) {
      err.textContent = "Las contraseñas no coinciden.";
      err.hidden = false;
      return;
    }
    try {
      state.user = await register({
        username: String(fd.get("username") || "").trim(),
        password,
        password_confirm,
      });
      state.authScreen = "login";
      await enterAfterAuth();
    } catch (ex) {
      err.textContent = ex.message || "No se pudo crear la cuenta";
      err.hidden = false;
    }
  });
}

async function enterAfterAuth() {
  await loadProductos();
  await loadZonas();
  await refreshPending();
  await trySync(false);
  startPedidosPolling();
  state.view = "pos";
  render();
}

function puedeAjustarInventario() {
  return ["administrador", "copropietario"].includes(state.user?.rol);
}

function shell(content) {
  const isAdmin = state.user?.rol === "administrador";
  return `
    <div class="shell">
      <header class="topbar">
        ${brandLockup(true)}
        <div class="topbar-meta">
          <span class="pill ${state.online ? "online" : "offline"}">
            ${state.online ? "En línea" : "Sin conexión"}
          </span>
          <span class="pill">Cola: ${state.pending}</span>
          <span class="pill">${escapeHtml(state.user?.username)} · ${escapeHtml(state.user?.rol)}</span>
          ${isAdmin ? `<button type="button" data-view="usuarios" class="pill pill-btn ${state.view === "usuarios" ? "active" : ""}" title="Crear, editar y desactivar usuarios">Usuarios</button>` : ""}
          <button class="btn btn-mint" id="btn-sync" type="button" ${state.online ? "" : "disabled"}>Sincronizar</button>
          <button class="btn btn-ghost" id="btn-logout" type="button">Salir</button>
        </div>
      </header>
      <nav class="nav">
        <button data-view="pos" class="${state.view === "pos" ? "active" : ""}">Ventas</button>
        <button data-view="pedidos" class="${state.view === "pedidos" ? "active" : ""}">
          Pedidos${
            state.pedidos.length
              ? `<span class="nav-badge">${state.pedidos.length}</span>`
              : ""
          }
        </button>
        <button data-view="ventas" class="${state.view === "ventas" ? "active" : ""}">Historial</button>
        <button data-view="egresos" class="${state.view === "egresos" ? "active" : ""}">Egresos</button>
        <button data-view="gastos" class="${state.view === "gastos" ? "active" : ""}">Costos y gastos</button>
        ${puedeAjustarInventario() ? `
          <button data-view="inventario" class="${state.view === "inventario" ? "active" : ""}">
            Inventario${state.alertasStock.length ? `<span class="nav-badge nav-badge-alerta" title="Insumos por acabarse">${state.alertasStock.length}</span>` : ""}
          </button>
        ` : ""}
        ${
          isAdmin
            ? `
          <button data-view="carta" class="${state.view === "carta" ? "active" : ""}">Carta</button>
          <button data-view="delivery" class="${state.view === "delivery" ? "active" : ""}">Delivery</button>
          <button data-view="horario" class="${state.view === "horario" ? "active" : ""}">Horario</button>
          <button data-view="caja" class="${state.view === "caja" ? "active" : ""}">Caja</button>
          <button data-view="reportes" class="${state.view === "reportes" ? "active" : ""}">Reportes</button>
        `
            : ""
        }
      </nav>
      ${renderAvisoStock()}
      <main class="main">${content}</main>
    </div>
  `;
}

function cartItemsCount() {
  return state.cart.reduce((a, l) => a + l.cantidad, 0);
}

function renderCartLines() {
  if (!state.cart.length) {
    return `<div class="cart-empty">Aún no hay productos. Toca la carta para agregarlos.</div>`;
  }
  return `
    <div class="cart-detail">
      <p class="cart-detail-title">Detalle del pedido · ${cartItemsCount()} producto(s)</p>
      ${state.cart
        .map(
          (l, i) => `
      <article class="cart-line">
        <div class="cart-line-main">
          <div class="cart-line-cat">${escapeHtml(l.categoria || "")}</div>
          <strong>${escapeHtml(l.nombre)}</strong>
          ${
            l.descripcion && (l.categoria === "promociones" || (!l.rolls?.length && !l.nota))
              ? `<p class="cart-line-desc ${l.categoria === "promociones" ? "promo-descripcion" : ""}">${escapeHtml(l.descripcion)}</p>`
              : ""
          }
          ${
            l.nota
              ? `<p class="cart-line-desc"><em>Nota:</em> ${escapeHtml(l.nota)}</p>`
              : ""
          }
          ${
            l.shawarma
              ? `<p class="cart-line-desc">${escapeHtml(l.shawarma)}</p>`
              : ""
          }
          ${
            l.rollArmado
              ? `<p class="cart-line-desc">${escapeHtml(l.rollArmado)}</p>`
              : ""
          }
          ${
            l.gohanArmado
              ? `<p class="cart-line-desc">${escapeHtml(l.gohanArmado)}</p>`
              : ""
          }
          ${
            l.rolls?.length
              ? `<ul class="cart-rolls">
                  ${l.rolls
                    .map((r) => {
                      const sin = r.quitados?.length
                        ? ` <em class="sin-ing">sin ${escapeHtml(r.quitados.join(", "))}</em>`
                        : "";
                      return `<li class="roll-pill">${escapeHtml(r.label)}${sin}</li>`;
                    })
                    .join("")}
                </ul>`
              : ""
          }
          ${
            l.rolls_quitados?.length
              ? `<p class="cart-line-desc quitados">Sin: ${escapeHtml(l.rolls_quitados.join(" · "))}</p>`
              : ""
          }
          ${
            l.salsas?.length && (l.rolls?.length || l.categoria === "tablas")
              ? `<p class="cart-line-desc">Salsas: ${escapeHtml(l.salsas.join(", "))}</p>`
              : ""
          }
          <div class="cart-line-meta">${money(l.precio)} ${l.categoria === "promociones" ? "por promoción" : "c/u"}</div>
          <div class="qty" role="group" aria-label="${l.categoria === "promociones" ? "Cantidad de promociones" : "Cantidad"}">
            <button type="button" data-dec="${i}" aria-label="Menos">−</button>
            <span>${l.cantidad}${l.categoria === "promociones" ? (l.cantidad === 1 ? " promoción" : " promociones") : ""}</span>
            <button type="button" data-inc="${i}" aria-label="Más">+</button>
          </div>
        </div>
        <div class="cart-line-side">
          <span class="price-tag">${money(l.precio * l.cantidad)}</span>
          <button type="button" data-del="${i}" class="btn btn-ghost btn-tiny">Quitar</button>
        </div>
      </article>
    `
        )
        .join("")}
    </div>
  `;
}

function renderCartCheckoutFields() {
  return `
    <div class="cart-checkout">
      <p class="cart-checkout-title">Cobro</p>
      <div class="cart-checkout-row">
        <div class="field">
          <label>Método de pago</label>
          <select id="metodo_pago">
          <option value="efectivo" ${state.metodo_pago === "efectivo" ? "selected" : ""}>Efectivo</option>
          <option value="debito" ${state.metodo_pago === "debito" ? "selected" : ""}>Tarjeta débito</option>
          <option value="credito" ${state.metodo_pago === "credito" ? "selected" : ""}>Tarjeta crédito</option>
          <option value="transferencia" ${state.metodo_pago === "transferencia" ? "selected" : ""}>Transferencia</option>
          <option value="mixto" ${state.metodo_pago === "mixto" ? "selected" : ""}>Pago mixto</option>
           
          </select>
        </div>

        
        <div class="field">
          <label>Entrega</label>
          <select id="tipo_entrega">
            <option value="retiro" ${state.tipo_entrega === "retiro" ? "selected" : ""}>Retiro</option>
            <option value="delivery" ${state.tipo_entrega === "delivery" ? "selected" : ""}>Delivery</option>
          </select>
        </div>
        ${
          state.tipo_entrega === "delivery"
            ? `<div class="field">
          <label for="zona_delivery">Zona delivery</label>
          <select id="zona_delivery">
            ${
              zonasActivas().length
                ? zonasActivas()
                    .map(
                      (z) =>
                        `<option value="${z.id}" ${String(state.zona_delivery_id) === String(z.id) ? "selected" : ""}>${escapeHtml(z.nombre)}${z.descripcion ? ` — ${escapeHtml(z.descripcion)}` : ""} · ${money(z.precio)}</option>`
                    )
                    .join("")
                : `<option value="">${state.zonasError ? "No se pudieron cargar" : "Sin zonas configuradas"}</option>`
            }
          </select>
        </div>`
            : ""
        }
      </div>
      ${state.metodo_pago === "Efectivo" || state.metodo_pago === "efectivo" ? `
        <div style="display: flex; gap: 12px; align-items: center; background: #f8f9fa; padding: 10px; border-radius: 8px; margin: 8px 0; border: 1px solid #e2e8f0;">
          <div style="flex: 1.2;">
            <label for="paga_con" style="font-size: 11px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 2px;">Paga con ($)</label>
            <input
              type="number"
              id="paga_con"
              placeholder="Ej: 100000"
              value="${state.paga_con || ''}"
              style="width: 100%; padding: 6px 8px; border-radius: 6px; border: 1px solid #ccc; font-size: 15px; font-weight: 600;"
            />
          </div>
          <div style="flex: 1; text-align: right;">
            <label style="font-size: 11px; font-weight: bold; text-transform: uppercase; color: #5c6b73; display: block;">Vuelto</label>
            <div id="vuelto-display" style="font-size: 17px; font-weight: bold; margin-top: 2px; color: ${ (Number(state.paga_con) || 0) < cartTotal() ? '#d9534f' : '#2e7d32' };">
              ${money(Math.max(0, (Number(state.paga_con) || 0) - cartTotal()))}
            </div>
          </div>
        </div>
      ` : ""}
            ${
        state.metodo_pago === "mixto"
          ? `
      <div class="field" style="margin-top:12px">
        <label>Distribución del pago mixto</label>

        <div class="cart-checkout-row">
          <div class="field">
            <label for="pago-mixto-efectivo">Efectivo</label>
            <input
              id="pago-mixto-efectivo"
              data-pago-mixto="efectivo"
              type="number"
              min="0"
              step="100"
              value="${state.pago_mixto.efectivo || 0}"
            />
          </div>

          <div class="field">
            <label for="pago-mixto-debito">Débito</label>
            <input
              id="pago-mixto-debito"
              data-pago-mixto="debito"
              type="number"
              min="0"
              step="100"
              value="${state.pago_mixto.debito || 0}"
            />
          </div>

          <div class="field">
            <label for="pago-mixto-credito">Crédito</label>
            <input
              id="pago-mixto-credito"
              data-pago-mixto="credito"
              type="number"
              min="0"
              step="100"
              value="${state.pago_mixto.credito || 0}"
            />
          </div>

          <div class="field">
            <label for="pago-mixto-transferencia">Transferencia</label>
            <input
              id="pago-mixto-transferencia"
              data-pago-mixto="transferencia"
              type="number"
              min="0"
              step="100"
              value="${state.pago_mixto.transferencia || 0}"
            />
          </div>
        </div>

        <p id="resumen-pago-mixto" class="sub" style="margin-top:8px">
          Ingresado:
          ${money(
            Object.values(state.pago_mixto).reduce(
              (total, monto) => total + (Number(monto) || 0),
              0
            )
          )}
          · Total venta: ${money(cartTotal())}
        </p>
      </div>`
          : ""
      }
      ${
        state.tipo_entrega === "delivery"
          ? `
      <div class="field">
        <label for="direccion_delivery">Dirección <span class="req">*</span></label>
        <input id="direccion_delivery" type="text" required autocomplete="street-address" placeholder="Calle, número, depto / referencia" value="${escapeHtml(state.direccion_delivery)}" />
      </div>`
          : ""
      }
      
      <div class="field">
        <label for="cliente_nombre">Nombre del cliente</label>
        <input 
          type="text" 
          id="cliente_nombre" 
          placeholder="Ej: Juan Pérez / Mesa 3" 
          value="${escapeHtml(state.cliente_nombre || '')}" 
        />
      </div>
      <div class="field">
        <label for="nota_pedido">Nota del pedido</label>
        <textarea id="nota_pedido" rows="2" placeholder="Ej. sin cubiertos, tocar timbre, alergia…">${escapeHtml(state.nota_pedido)}</textarea>
      </div>
      <div class="field">
        <label for="descuento">Descuento ($)</label>
        <input
          id="descuento"
          type="number"
          min="0"
          step="1"
          inputmode="numeric"
          placeholder="0"
          value="${cartDescuento() || ""}"
        />
      </div>
      ${
        cartDescuento() > 0
          ? `
        <div class="cart-total" style="font-weight:600"><span>Subtotal</span><span>${money(cartSubtotal() + (state.tipo_entrega === "delivery" ? Number(state.cobro_delivery) || 0 : 0))}</span></div>
        <div class="cart-total" style="font-weight:600"><span>Descuento</span><span>− ${money(cartDescuento())}</span></div>`
          : ""
      }
      ${
        cartDescuento() > 0 && cartDescuento() >= cartSubtotal()
          ? `<p class="cart-error" role="alert">El descuento debe ser menor que el total de los productos (${money(cartSubtotal())}).</p>`
          : ""
      }
      <div class="cart-total"><span>Total</span><span class="price-tag">${money(cartTotal())}</span></div>${
        !state.cart.length
          ? `<p class="cart-error" role="alert">Agrega al menos un producto para enviar el pedido.</p>`
          : ""
      }

      ${
        state.online && !state.turnoActual
          ? `<p class="cart-error" role="alert">No hay turno abierto. La administradora debe abrir el turno en Caja para poder cobrar.</p>`
          : ""
      }

      <div class="cart-actions">
        <button class="btn btn-primary" id="btn-cobrar" type="button" ${
          state.online && !state.turnoActual ? "disabled" : ""
        }>
          ${state.online ? "Cobrar y enviar" : "Cobrar offline"}
        </button>
        <button class="btn btn-ghost" id="btn-limpiar" type="button">Vaciar pedido</button>
      </div>
    </div>
  `;
}

function syncIngToggleEl(btn, incluido, nombre) {
  const wrap = btn.closest(".ing-plain");
  if (wrap) wrap.classList.toggle("is-off", !incluido);
  btn.classList.toggle("is-remove", incluido);
  btn.classList.toggle("is-add", !incluido);
  btn.textContent = incluido ? "×" : "+";
  if (nombre) {
    btn.setAttribute("aria-label", incluido ? `Quitar ${nombre}` : `Agregar ${nombre}`);
  }
}

function syncChoiceBox(btn, on) {
  btn.classList.toggle("is-on", on);
  btn.setAttribute("aria-checked", on ? "true" : "false");
  const box = btn.querySelector(".opt-box");
  if (box) box.textContent = on ? "✓" : "";
}

function syncShawarmaPrecio() {
  const cfg = state.shawarmaConfig;
  if (!cfg) return;
  const salsasSel = cfg.salsas.map((opcion) => opcion.nombre);
  const extras = Math.max(0, salsasSel.length - 1);
  const unit = precioUnitarioShawarma(cfg);
  const cant = cfg.cantidad || 1;
  const el = document.getElementById("shawarma-precio");
  if (el) {
    el.textContent = precioModalHeader(
      unit,
      extras ? ` · incluye ${extras} salsa(s) extra` : ""
    );
  }
  const input = document.getElementById("shawarma-cantidad");
  if (input && Number(input.value) !== cant) input.value = String(cant);
}

function syncProteinaUI() {
  const cfg = state.shawarmaConfig;
  if (!cfg) return;
  document.querySelectorAll("[data-proteina]").forEach((btn) => {
    syncChoiceBox(btn, cfg.proteina === btn.dataset.proteina);
  });
}

function syncSalsaUI() {
  const cfg = state.shawarmaConfig;
  if (!cfg) return;
  document.querySelectorAll("[data-salsa-btn], [data-extra-shawarma]").forEach((btn) => {
    const seleccion = btn.dataset.salsaBtn ? cfg.salsas : cfg.extras;
    const id = btn.dataset.salsaBtn || btn.dataset.extraShawarma;
    const opcion = (btn.dataset.salsaBtn ? cfg.opcionesSalsa : cfg.opcionesExtras)
      .find((p) => String(p.id) === id);
    syncChoiceBox(btn, seleccion.includes(opcion));
    btn.querySelector(".shawarma-opcion-label").textContent = `${opcion.nombre} · ${cfg.salsas[0] === opcion ? "Incluida" : money(opcion.precio)}`;
  });
  syncShawarmaPrecio();
}

function syncShawarmaIngsUI() {
  const cfg = state.shawarmaConfig;
  if (!cfg) return;
  document.querySelectorAll("[data-toggle-shawarma-ing]").forEach((btn) => {
    const iIdx = Number(btn.dataset.toggleShawarmaIng);
    const ing = cfg.ings[iIdx];
    if (!ing) return;
    syncIngToggleEl(btn, ing.incluido, ing.nombre);
  });
}

function syncTablaIngsUI() {
  const cfg = state.tablaConfig;
  if (!cfg) return;
  document.querySelectorAll("[data-toggle-ing]").forEach((btn) => {
    const [rIdx, iIdx] = btn.dataset.toggleIng.split(":").map(Number);
    const ing = cfg.rolls?.[rIdx]?.ingredientes?.[iIdx];
    if (!ing) return;
    syncIngToggleEl(btn, ing.incluido, ing.nombre);
  });
}

function cerrarTablaModal() {
  state.tablaConfig = null;
  render();
}

function resetShawarmaConfigDefaults(cfg) {
  if (!cfg) return;
  cfg.ings.forEach((ing) => {
    ing.incluido = true;
  });
  cfg.proteina = null;
  cfg.masa = MASA_DEFAULT;
  cfg.salsas = cfg.opcionesSalsa.slice(0, 1);
  cfg.extras = [];
  cfg.cantidad = 1;
}

function syncMasaUI() {
  const cfg = state.shawarmaConfig;
  if (!cfg) return;
  document.querySelectorAll("[data-masa]").forEach((btn) => {
    syncChoiceBox(btn, cfg.masa === btn.dataset.masa);
  });
}

function cerrarShawarmaModal() {
  state.shawarmaConfig = null;
  render();
}

function abrirRollModal() {
  const envOpts = envolturasDisponibles(state.productos);
  if (!envOpts.length) {
    toast("Falta cargar Arma tu Roll. Ejecuta seed_menu.", true);
    return;
  }
  state.rollConfig = {
    envoltura: null,
    relleno: null,
    acompanamientoTipo: null,
    vegetal: null,
    toppings: emptyToppingsState(),
    salsas: emptySalsasRollState(),
    cantidad: 1,
  };
  state.tablaConfig = null;
  state.shawarmaConfig = null;
  state.addModal = null;
  state.cartOpen = false;
  render();
}

function cerrarRollModal() {
  state.rollConfig = null;
  render();
}

function rollModalSnapshot(cfg) {
  const envOpts = envolturasDisponibles(state.productos);
  const topOpts = toppingsDisponibles(state.productos);
  const envSel = envOpts.find((e) => e.env === cfg.envoltura) || null;
  const tops = toppingsSeleccionados(cfg.toppings, topOpts);
  const salsas = salsasSeleccionadasRoll(cfg.salsas);
  const unit = precioUnitarioRoll({
    precioEnvoltura: envSel?.precio || 0,
    toppings: tops,
    salsas,
  });
  return { envOpts, topOpts, envSel, tops, salsas, unit, cant: cfg.cantidad || 1 };
}

function syncRollModalUI() {
  const cfg = state.rollConfig;
  if (!cfg) return;
  const { unit, cant, salsas } = rollModalSnapshot(cfg);
  const precioEl = document.getElementById("roll-precio");
  if (precioEl) {
    precioEl.textContent = precioModalHeader(
      unit,
      salsas.length ? ` · ${salsas.length} salsa(s)` : ""
    );
  }
  const input = document.getElementById("roll-cantidad");
  if (input) input.value = String(cant);
  document.querySelectorAll("[data-roll-env]").forEach((btn) => {
    const on = btn.dataset.rollEnv === cfg.envoltura;
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  document.querySelectorAll("[data-roll-relleno]").forEach((btn) => {
    const on = btn.dataset.rollRelleno === cfg.relleno;
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  document.querySelectorAll("[data-roll-acomp]").forEach((btn) => {
    const tipo = btn.dataset.rollAcomp;
    const on =
      (tipo === "queso" && cfg.acompanamientoTipo === "queso") ||
      (tipo === "vegetal" &&
        cfg.acompanamientoTipo === "vegetal" &&
        cfg.vegetal === btn.dataset.rollVegetal);
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  document.querySelectorAll("[data-roll-topping]").forEach((btn) => {
    const on = Boolean(cfg.toppings[btn.dataset.rollTopping]);
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  document.querySelectorAll("[data-roll-salsa]").forEach((btn) => {
    const on = Boolean(cfg.salsas[btn.dataset.rollSalsa]);
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  const confirm = document.getElementById("btn-roll-confirmar");
  if (confirm) confirm.disabled = !rollConfigCompleta(cfg);
}

function renderRollModal() {
  const cfg = state.rollConfig;
  if (!cfg) return "";
  const { envOpts, topOpts, unit, cant, salsas } = rollModalSnapshot(cfg);
  const completa = rollConfigCompleta(cfg);
  return `
    <div class="pedido-overlay" id="roll-overlay" role="dialog" aria-modal="true">
      <div class="pedido-modal tabla-modal">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Arma tu Roll</p>
            <h2>Personalizar roll</h2>
            <p class="tabla-precio" id="roll-precio">${precioModalHeader(
              unit,
              salsas.length ? ` · ${salsas.length} salsa(s)` : ""
            )}</p>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-roll" aria-label="Cerrar">×</button>
        </header>
        <div class="pedido-modal-body">
          <div class="opt-block">
            <p class="tabla-hint">Elige tu envoltura</p>
            <div class="shawarma-ings">
              ${envOpts
                .map(
                  (e) => `
                <button type="button" class="salsa-chip ${
                  cfg.envoltura === e.env ? "is-on" : ""
                }" data-roll-env="${escapeHtml(e.env)}" aria-pressed="${
                  cfg.envoltura === e.env
                }">${escapeHtml(e.env)} · ${money(e.precio)}</button>`
                )
                .join("")}
            </div>
          </div>
          <div class="opt-block">
            <p class="tabla-hint">Elige carne o vegetal</p>
            <div class="shawarma-ings">
              ${RELLENOS_ROLL.map(
                (r) => `
                <button type="button" class="salsa-chip ${
                  cfg.relleno === r ? "is-on" : ""
                }" data-roll-relleno="${escapeHtml(r)}" aria-pressed="${
                  cfg.relleno === r
                }">${escapeHtml(r)}</button>`
              ).join("")}
            </div>
          </div>
          <div class="opt-block">
            <p class="tabla-hint">Elige acompañamiento</p>
            <div class="shawarma-ings">
              <button type="button" class="salsa-chip ${
                cfg.acompanamientoTipo === "queso" ? "is-on" : ""
              }" data-roll-acomp="queso" aria-pressed="${
                cfg.acompanamientoTipo === "queso"
              }">${escapeHtml(ACOMP_QUESO)}</button>
              ${VEGETALES_ROLL.map(
                (v) => `
                <button type="button" class="salsa-chip ${
                  cfg.acompanamientoTipo === "vegetal" && cfg.vegetal === v
                    ? "is-on"
                    : ""
                }" data-roll-acomp="vegetal" data-roll-vegetal="${escapeHtml(
                  v
                )}" aria-pressed="${
                  cfg.acompanamientoTipo === "vegetal" && cfg.vegetal === v
                }">${escapeHtml(v)}</button>`
              ).join("")}
            </div>
          </div>
          ${
            topOpts.length
              ? `<div class="opt-block">
            <p class="tabla-hint">Agrega en topping</p>
            <div class="shawarma-ings">
              ${topOpts
                .map(
                  (t) => `
                <button type="button" class="salsa-chip ${
                  cfg.toppings[t.key] ? "is-on" : ""
                }" data-roll-topping="${escapeHtml(t.key)}" aria-pressed="${Boolean(
                  cfg.toppings[t.key]
                )}">${escapeHtml(t.label)} · +${money(t.precio)}</button>`
                )
                .join("")}
            </div>
          </div>`
              : ""
          }
          <div class="opt-block">
            <p class="tabla-hint">Salsas extras · ${money(PRECIO_SALSA_EXTRA_ROLL)} c/u</p>
            <div class="shawarma-ings">
              ${SALSAS_ROLL.map(
                (s) => `
                <button type="button" class="salsa-chip ${
                  cfg.salsas[s] ? "is-on" : ""
                }" data-roll-salsa="${escapeHtml(s)}" aria-pressed="${Boolean(
                  cfg.salsas[s]
                )}">${escapeHtml(s)}</button>`
              ).join("")}
            </div>
          </div>
          <label class="add-qty-label" for="roll-cantidad">Cantidad</label>
          <div class="add-qty-row">
            <div class="add-qty">
              <button type="button" id="btn-roll-dec" aria-label="Menos">−</button>
              <input id="roll-cantidad" type="number" min="1" step="1" value="${cant}" />
              <button type="button" id="btn-roll-inc" aria-label="Más">+</button>
            </div>
            <button type="button" class="btn btn-add" id="btn-roll-confirmar" ${
              completa ? "" : "disabled"
            }>Agregar</button>
          </div>
        </div>
      </div>
    </div>
  `;
}

function abrirGohanModal() {
  const p = productoGohan(state.productos);
  if (!p) {
    toast("Falta el producto Gohan. Ejecuta seed_menu.", true);
    return;
  }
  state.gohanConfig = { ...emptyGohanConfig(), producto: p };
  state.tablaConfig = null;
  state.shawarmaConfig = null;
  state.rollConfig = null;
  state.addModal = null;
  state.cartOpen = false;
  render();
}

function cerrarGohanModal() {
  state.gohanConfig = null;
  render();
}

function gohanModalSnapshot(cfg) {
  const p = cfg.producto || productoGohan(state.productos);
  const furay = productoFuray(state.productos);
  const precioFuray = furay ? Number(furay.precio) || 0 : 0;
  const unit = precioUnitarioGohan(p?.precio, cfg.furay, precioFuray);
  return { p, furay, precioFuray, unit, cant: cfg.cantidad || 1 };
}

function syncGohanModalUI() {
  const cfg = state.gohanConfig;
  if (!cfg) return;
  const { unit, cant, precioFuray } = gohanModalSnapshot(cfg);
  const precioEl = document.getElementById("gohan-precio");
  if (precioEl) {
    precioEl.textContent = precioModalHeader(
      unit,
      cfg.furay ? ` · incluye furay ${money(precioFuray)}` : ""
    );
  }
  const input = document.getElementById("gohan-cantidad");
  if (input) input.value = String(cant);
  document.querySelectorAll("[data-gohan-espol]").forEach((btn) => {
    const on = btn.dataset.gohanEspol === cfg.espolvoreado;
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  document.querySelectorAll("[data-gohan-proteina]").forEach((btn) => {
    const on = btn.dataset.gohanProteina === cfg.proteina;
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  const furayBtn = document.getElementById("btn-gohan-furay");
  if (furayBtn) {
    furayBtn.classList.toggle("is-on", Boolean(cfg.furay));
    furayBtn.setAttribute("aria-pressed", String(Boolean(cfg.furay)));
  }
  document.querySelectorAll("[data-gohan-veg]").forEach((btn) => {
    const on = (cfg.vegetales || []).includes(btn.dataset.gohanVeg);
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  const vegCount = (cfg.vegetales || []).length;
  const vegHint = document.getElementById("gohan-veg-hint");
  if (vegHint) vegHint.textContent = vegCount ? ` · ${vegCount}/2` : "";
  if (!cfg.vegError) clearGohanVegError();
  const confirm = document.getElementById("btn-gohan-confirmar");
  if (confirm) confirm.disabled = !gohanConfigCompleta(cfg);
}

function showGohanVegError(msg) {
  if (state.gohanConfig) state.gohanConfig.vegError = msg;
  const err = document.getElementById("gohan-veg-error");
  if (err) {
    err.hidden = false;
    err.textContent = msg;
  }
}

function clearGohanVegError() {
  if (state.gohanConfig) state.gohanConfig.vegError = null;
  const err = document.getElementById("gohan-veg-error");
  if (err) {
    err.hidden = true;
    err.textContent = "";
  }
}

function renderGohanModal() {
  const cfg = state.gohanConfig;
  if (!cfg) return "";
  const { unit, cant, precioFuray, furay } = gohanModalSnapshot(cfg);
  const completa = gohanConfigCompleta(cfg);
  const vegCount = (cfg.vegetales || []).length;
  return `
    <div class="pedido-overlay" id="gohan-overlay" role="dialog" aria-modal="true">
      <div class="pedido-modal tabla-modal">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Arma tu Gohan</p>
            <h2>Personalizar gohan</h2>
            <p class="tabla-precio" id="gohan-precio">${precioModalHeader(
              unit,
              cfg.furay ? ` · incluye furay ${money(precioFuray)}` : ""
            )}</p>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-gohan" aria-label="Cerrar">×</button>
        </header>
        <div class="pedido-modal-body">
          <p class="tabla-hint">Incluye arroz, queso phila, salsa y espolvoreado</p>
          <div class="opt-block">
            <p class="tabla-hint">Elige tu espolvoreado</p>
            <div class="shawarma-ings">
              ${ESPOLVOREADOS_GOHAN.map(
                (e) => `
                <button type="button" class="salsa-chip ${
                  cfg.espolvoreado === e ? "is-on" : ""
                }" data-gohan-espol="${escapeHtml(e)}" aria-pressed="${
                  cfg.espolvoreado === e
                }">${escapeHtml(e)}</button>`
              ).join("")}
            </div>
          </div>
          <div class="opt-block">
            <p class="tabla-hint">Elige proteína o vegetal</p>
            <div class="shawarma-ings">
              ${PROTEINAS_GOHAN.map(
                (r) => `
                <button type="button" class="salsa-chip ${
                  cfg.proteina === r ? "is-on" : ""
                }" data-gohan-proteina="${escapeHtml(r)}" aria-pressed="${
                  cfg.proteina === r
                }">${escapeHtml(r)}</button>`
              ).join("")}
            </div>
            ${
              furay
                ? `<div class="shawarma-ings" style="margin-top:8px">
                <button type="button" class="salsa-chip ${
                  cfg.furay ? "is-on" : ""
                }" id="btn-gohan-furay" aria-pressed="${Boolean(cfg.furay)}">
                  Furay · +${money(precioFuray)}
                </button>
              </div>`
                : ""
            }
          </div>
          <div class="opt-block">
            <p class="tabla-hint" id="gohan-veg-label">Elige 2 vegetales<span id="gohan-veg-hint">${
              vegCount ? ` · ${vegCount}/2` : ""
            }</span></p>
            <p class="tabla-hint is-error" id="gohan-veg-error" ${
              cfg.vegError ? "" : "hidden"
            }>${cfg.vegError ? escapeHtml(cfg.vegError) : ""}</p>
            <div class="shawarma-ings">
              ${VEGETALES_GOHAN.map(
                (v) => `
                <button type="button" class="salsa-chip ${
                  (cfg.vegetales || []).includes(v) ? "is-on" : ""
                }" data-gohan-veg="${escapeHtml(v)}" aria-pressed="${
                  (cfg.vegetales || []).includes(v)
                }">${escapeHtml(v)}</button>`
              ).join("")}
            </div>
          </div>
          <label class="add-qty-label" for="gohan-cantidad">Cantidad</label>
          <div class="add-qty-row">
            <div class="add-qty">
              <button type="button" id="btn-gohan-dec" aria-label="Menos">−</button>
              <input id="gohan-cantidad" type="number" min="1" step="1" value="${cant}" />
              <button type="button" id="btn-gohan-inc" aria-label="Más">+</button>
            </div>
            <button type="button" class="btn btn-add" id="btn-gohan-confirmar" ${
              completa ? "" : "disabled"
            }>Agregar</button>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderShawarmaModal() {
  const cfg = state.shawarmaConfig;
  if (!cfg) return "";
  const p = cfg.producto;
  const salsasSel = cfg.salsas.map((opcion) => opcion.nombre);
  const extras = Math.max(0, salsasSel.length - 1);
  const unit = precioUnitarioShawarma(cfg);
  const cant = cfg.cantidad || 1;

  return `
    <div class="pedido-overlay" id="shawarma-overlay" role="dialog" aria-modal="true">
      <div class="pedido-modal tabla-modal">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Personalizar shawarma</p>
            <h2>${escapeHtml(p.nombre)}</h2>
            <p class="tabla-precio" id="shawarma-precio">${precioModalHeader(
              unit,
              extras ? ` · incluye ${extras} salsa(s) extra` : ""
            )}</p>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-shawarma" aria-label="Cerrar">×</button>
        </header>
        <div class="pedido-modal-body">
          <div class="opt-block">
            <p class="tabla-hint"><strong>Masa</strong> (elige una)</p>
            <div class="opt-row-plain">
              ${MASAS_SHAWARMA.map(
                (m, i) => `
                ${i ? `<span class="opt-sep" aria-hidden="true">·</span>` : ""}
                <button type="button" class="opt-plain opt-choice ${
                  (cfg.masa || MASA_DEFAULT) === m.id ? "is-on" : ""
                }" data-masa="${escapeHtml(m.id)}" role="checkbox" aria-checked="${
                  (cfg.masa || MASA_DEFAULT) === m.id ? "true" : "false"
                }">
                  <span class="opt-box" aria-hidden="true">${
                    (cfg.masa || MASA_DEFAULT) === m.id ? "✓" : ""
                  }</span>
                  ${escapeHtml(m.label)}${
                    m.detalle
                      ? ` <span class="tabla-hint" style="display:inline;margin:0">(${escapeHtml(
                          m.detalle
                        )})</span>`
                      : ""
                  }
                </button>`
              ).join("")}
            </div>
          </div>
          ${
            cfg.eligeProteina
              ? `
            <div class="opt-block">
              <p class="tabla-hint"><strong>Proteína</strong> (elige una)</p>
              <div class="opt-row-plain">
                ${cfg.proteinaOpciones
                  .map(
                    (op, i) => `
                  ${i ? `<span class="opt-sep" aria-hidden="true">·</span>` : ""}
                  <button type="button" class="opt-plain opt-choice ${cfg.proteina === op ? "is-on" : ""}" data-proteina="${escapeHtml(op)}" role="checkbox" aria-checked="${cfg.proteina === op ? "true" : "false"}">
                    <span class="opt-box" aria-hidden="true">${cfg.proteina === op ? "✓" : ""}</span>
                    ${escapeHtml(op)}
                  </button>`
                  )
                  .join("")}
              </div>
            </div>`
              : ""
          }
          <div class="opt-block">
            <p class="tabla-hint">Ingredientes</p>
            <div class="opt-row-plain">
              ${cfg.ings
                .map(
                  (ing, iIdx) => `
                ${iIdx ? `<span class="opt-sep" aria-hidden="true">·</span>` : ""}
                <span class="ing-plain ${ing.incluido ? "" : "is-off"}">
                  <span class="ing-name">${escapeHtml(ing.nombre)}</span>
                  <button type="button" class="ing-toggle ${ing.incluido ? "is-remove" : "is-add"}" data-toggle-shawarma-ing="${iIdx}" aria-label="${ing.incluido ? `Quitar ${escapeHtml(ing.nombre)}` : `Agregar ${escapeHtml(ing.nombre)}`}">${ing.incluido ? "×" : "+"}</button>
                </span>`
                )
                .join("")}
            </div>
          </div>
          <div class="opt-block">
            <p class="tabla-hint">
              <strong>Salsas</strong> · La primera selección está incluida
            </p>
            <div class="opt-row-plain">
              ${cfg.opcionesSalsa.map((p) => `
                <button type="button" class="opt-plain opt-choice ${cfg.salsas.includes(p) ? "is-on" : ""}" data-salsa-btn="${p.id}" role="checkbox" aria-checked="${cfg.salsas.includes(p)}">
                  <span class="opt-box" aria-hidden="true">${cfg.salsas.includes(p) ? "✓" : ""}</span>
                  <span class="shawarma-opcion-label">${escapeHtml(p.nombre)} · ${cfg.salsas[0] === p ? "Incluida" : money(p.precio)}</span>
                </button>
              `).join("")}
            </div>
          </div>
          <div class="opt-block">
            <p class="tabla-hint"><strong>Extras</strong></p>
            <div class="opt-row-plain">
              ${cfg.opcionesExtras.map((p) => `
                <button type="button" class="opt-plain opt-choice ${cfg.extras.includes(p) ? "is-on" : ""}" data-extra-shawarma="${p.id}" role="checkbox" aria-checked="${cfg.extras.includes(p)}">
                  <span class="opt-box" aria-hidden="true">${cfg.extras.includes(p) ? "✓" : ""}</span>
                  <span class="shawarma-opcion-label">${escapeHtml(p.nombre)} · ${money(p.precio)}</span>
                </button>
              `).join("")}
            </div>
          </div>
          <div class="field add-qty-field" style="margin-top:14px">
            <label class="add-qty-label" for="shawarma-cantidad">Cantidad</label>
            <div class="add-qty">
              <button type="button" id="btn-shawarma-dec" aria-label="Menos">−</button>
              <input id="shawarma-cantidad" type="number" min="1" step="1" value="${cant}" />
              <button type="button" id="btn-shawarma-inc" aria-label="Más">+</button>
            </div>
          </div>
        </div>
        <footer class="pedido-modal-foot">
          <button type="button" class="btn btn-ghost" id="btn-shawarma-reset">Restablecer</button>
          <button type="button" class="btn btn-add" id="btn-shawarma-confirmar">Agregar</button>
        </footer>
      </div>
    </div>
  `;
}

function renderTablaRollLine(roll, rIdx, { showEnv = true } = {}) {
  return `
    <div class="tabla-roll-line">
      ${showEnv ? `<span class="tabla-roll-env">${escapeHtml(roll.env)}</span>` : ""}
      <div class="opt-row-plain">
        ${roll.ingredientes
          .map(
            (ing, iIdx) => `
          ${iIdx ? `<span class="opt-sep" aria-hidden="true">·</span>` : ""}
          <span class="ing-plain">
            <span class="ing-name">${escapeHtml(ing.nombre)}</span>
          </span>`
          )
          .join("")}
      </div>
    </div>
  `;
}

function renderTablaRollsList(rolls) {
  return rolls
    .map(
      (roll, rIdx) => `
        <li class="tabla-roll-card">
          ${renderTablaRollLine(roll, rIdx, { showEnv: true })}
        </li>
      `
    )
    .join("");
}

function renderTablaModal() {
  const cfg = state.tablaConfig;
  if (!cfg) return "";
  const p = cfg.producto;
  const salsas = salsasSeleccionadasRoll(cfg.salsas);
  const unit =
    Number(p.precio) + salsas.length * PRECIO_SALSA_EXTRA_ROLL;

  return `
    <div class="pedido-overlay" id="tabla-overlay" role="dialog" aria-modal="true">
      <div class="pedido-modal tabla-modal">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Tabla</p>
            <h2>${escapeHtml(p.nombre)}</h2>
            <p class="tabla-precio" id="tabla-precio">${precioModalHeader(
              unit,
              salsas.length ? ` · ${salsas.length} salsa(s)` : ""
            )}</p>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-tabla" aria-label="Cerrar">×</button>
        </header>
        <div class="pedido-modal-body">
          <p class="tabla-hint">Ingredientes definidos · no se pueden quitar ni cambiar</p>
          <ul class="tabla-rolls-list">
            ${renderTablaRollsList(cfg.rolls)}
          </ul>
          <div class="opt-block" style="margin-top:16px">
            <p class="tabla-hint">Salsas · ${money(PRECIO_SALSA_EXTRA_ROLL)} c/u</p>
            <div class="shawarma-ings">
              ${SALSAS_ROLL.map(
                (s) => `
                <button type="button" class="salsa-chip ${
                  cfg.salsas?.[s] ? "is-on" : ""
                }" data-tabla-salsa="${escapeHtml(s)}" aria-pressed="${Boolean(
                  cfg.salsas?.[s]
                )}">${escapeHtml(s)}</button>`
              ).join("")}
            </div>
          </div>
        </div>
        <footer class="pedido-modal-foot">

          <button type="button" class="btn btn-add" id="btn-tabla-confirmar">
            Agregar · ${money(unit)}
          </button>
        </footer>
      </div>
    </div>
  `;
}

function syncTablaSalsaUI() {
  const cfg = state.tablaConfig;
  if (!cfg) return;
  const salsas = salsasSeleccionadasRoll(cfg.salsas);
  const unit = Number(cfg.producto.precio) + salsas.length * PRECIO_SALSA_EXTRA_ROLL;
  const precioEl = document.getElementById("tabla-precio");
  if (precioEl) {
    precioEl.textContent = precioModalHeader(
      unit,
      salsas.length ? ` · ${salsas.length} salsa(s)` : ""
    );
  }
  document.querySelectorAll("[data-tabla-salsa]").forEach((btn) => {
    const on = Boolean(cfg.salsas?.[btn.dataset.tablaSalsa]);
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  const confirm = document.getElementById("btn-tabla-confirmar");
  if (confirm) confirm.textContent = `Agregar · ${money(unit)}`;
}

function renderPedidoModal() {
  if (!state.cartOpen) return "";
  return `
    <div class="pedido-overlay" id="pedido-overlay" role="dialog" aria-modal="true" aria-labelledby="pedido-title">
      <div class="pedido-modal">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">${cartItemsCount()} ítem(s)</p>
            <h2 id="pedido-title">Pedido actual</h2>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-pedido" aria-label="Cerrar">×</button>
        </header>
        <div class="pedido-modal-body pedido-scroll" tabindex="0" aria-label="Detalle y cobro del pedido">
          ${renderCartLines()}
          ${renderCartCheckoutFields()}
        </div>
      </div>
    </div>
  `;
}

function renderAddModal() {
  const cfg = state.addModal;
  if (!cfg) return "";
  const p = cfg.producto;
  const esCeviche = p.categoria === "ceviches";
  const conPalta = Boolean(cfg.conPalta);
  const unit = Number(p.precio) + (esCeviche && conPalta ? PRECIO_PALTA_EXTRA : 0);
  return `
    <div class="pedido-overlay" id="add-overlay" role="dialog" aria-modal="true">
      <div class="pedido-modal add-modal">
        <header class="pedido-modal-head add-modal-head">
          <div class="add-modal-title">
            <span class="add-modal-name">${escapeHtml(p.nombre)}</span>
            <span class="add-modal-price">${money(unit)}${p.categoria === "promociones" ? " por promoción" : ""}</span>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-add" aria-label="Cerrar">×</button>
        </header>
        <div class="pedido-modal-body add-modal-body">
          ${renderIngredientesOpcionales(cfg)}
          ${p.categoria === "promociones" && p.descripcion ? `<p class="promo-descripcion">${escapeHtml(p.descripcion)}</p>` : ""}
          ${
            esCeviche
              ? `<label class="opt-plain ${conPalta ? "is-on" : ""}" style="display:inline-flex;align-items:center;gap:6px;margin-bottom:12px;cursor:pointer">
                  <input type="checkbox" id="add-palta" ${conPalta ? "checked" : ""} style="accent-color:var(--ok)" />
                  Palta extra · ${money(PRECIO_PALTA_EXTRA)}
                </label>`
              : ""
          }
          <label class="add-qty-label" for="add-cantidad">${p.categoria === "promociones" ? "Cantidad de promociones" : "Cantidad"}</label>
          <div class="add-qty-row">
            <div class="add-qty">
              <button type="button" id="btn-add-dec" aria-label="Menos">−</button>
              <input id="add-cantidad" type="number" min="1" step="1" value="${cfg.cantidad || 1}" />
              <button type="button" id="btn-add-inc" aria-label="Más">+</button>
            </div>
            <button type="button" class="btn btn-add" id="btn-add-confirmar">Agregar</button>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderPos() {
  const activos = productosParaCarta();
  const filtered =
    state.categoria === "todas"
      ? activos
      : activos.filter((p) => p.categoria === state.categoria);

  return `
    <div class="pos-layout">
      <section>
        <h2 class="section-title">Nuestra carta</h2>
        <div class="filters">
          ${CATEGORIAS.map(
            ([id, label]) =>
              `<button type="button" data-cat="${id}" class="${state.categoria === id ? "active" : ""}">${label}</button>`
          ).join("")}
        </div>
        <div class="product-grid">
          ${filtered
            .map(
              (p) => `
            <article class="product" ${p.categoria === "promociones" ? `data-promocion="${p.id}" ${promocionVigente(p) ? "" : "hidden"}` : ""}>
              <div>
                ${imagenProducto(p)}
                <div class="cat">${escapeHtml(esGohan(p) ? "Arma tu Gohan" : p.categoria)}</div>
                <h3>${escapeHtml(esGohan(p) ? "Arma tu Gohan" : p.nombre)}</h3>
                ${p.descripcion ? `<p class="desc ${p.categoria === "promociones" ? "promo-descripcion" : ""}">${escapeHtml(p.descripcion)}</p>` : ""}
              </div>
              <div class="product-foot">
                <span class="price-tag">${p._virtualRoll ? `Desde ${money(p.precio)}` : money(p.precio)}</span>
                ${p.categoria === "promociones" ?
                  `<button type="button" class="btn btn-ghost btn-tiny" data-add="${p.id}">Aplicar promoción</button>` :
                  `<button type="button" class="btn-cart-add" data-add="${p.id}" aria-label="Agregar al pedido" title="Agregar al pedido">
                  <svg class="icon-cart" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <circle cx="9" cy="20" r="1.4" fill="currentColor" stroke="none"/>
                    <circle cx="18" cy="20" r="1.4" fill="currentColor" stroke="none"/>
                    <path d="M3 4h2l2.4 11.2a1.5 1.5 0 0 0 1.5 1.2h8.3a1.5 1.5 0 0 0 1.5-1.2L20 8H7"/>
                  </svg>
                  <span class="cart-plus" aria-hidden="true">+</span>
                </button>`}
              </div>
            </article>
          `
            )
            .join("")}
        </div>
      </section>
      <aside class="cart cart-side">
        <div class="cart-side-head">
          <h2>Pedido actual</h2>
          <button type="button" class="btn btn-ghost btn-tiny" id="btn-ampliar-pedido">Ampliar</button>
        </div>
        <div class="cart-side-scroll">
          ${renderCartLines()}
        </div>
        ${state.cartOpen ? "" : renderCartCheckoutFields()}
      </aside>
    </div>
    <button type="button" class="pedido-fab" id="btn-abrir-pedido">
      <span>Ver pedido (${cartItemsCount()})</span>
      <span class="price-tag">${money(cartTotal())}</span>
    </button>
    ${renderPedidoModal()}
    ${renderTablaModal()}
    ${renderShawarmaModal()}
    ${renderRollModal()}
    ${renderGohanModal()}
    ${renderAddModal()}
    ${renderPostCobroModal()}
  `;
}

function renderPostCobroModal() {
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
          <button type="button" class="modal-x" id="btn-cerrar-postcobro" aria-label="Cerrar" onclick="state.postCobro = null; document.getElementById('postcobro-overlay').remove();">&times;</button>
        </header>
        <div class="pedido-modal-body">
          <p class="sub" style="margin:0">Pedido #${escapeHtml(pc.id)} · ${money(pc.total)}</p>
          <p class="muted" style="margin-top:8px">Se abrieron ticket (cliente) y comanda (cocina). Si no salió, usa los botones para reimprimir.</p>
        </div>
        <footer class="pedido-modal-foot row-actions" style="margin:0">
          <button type="button" class="btn btn-primary" id="btn-print-ticket" style="width:auto">Reimprimir ticket</button>
          <button type="button" class="btn btn-mint" id="btn-print-cocina" style="width:auto">Reimprimir cocina</button>
        </footer>
      </div>
    </div>
  `;
}

function renderVentaDetalleModal() {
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
    state.user?.rol === "administrador" && v.estado === "completada";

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
          ${
            Number(v.cobro_delivery) > 0
              ? `<p class="sub">Delivery: ${money(v.cobro_delivery)}</p>`
              : ""
          }
          ${
            Number(v.descuento) > 0
              ? `<p class="sub">Descuento: − ${money(v.descuento)}</p>`
              : ""
          }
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

function renderVentas() {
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

/** Cantidad legible de un insumo: gramos bajo 1 kg, kilos sobre eso, unidades. */
function cantidadInsumo(valor, unidad) {
  const n = Number(valor) || 0;
  if (unidad === "u") return `${n} u`;
  if (Math.abs(n) < 1) return `${Math.round(n * 1000)} g`;
  return `${n.toLocaleString("es-CL", { maximumFractionDigits: 3 })} kg`;
}

function renderFaltantes(faltantes = []) {
  if (!faltantes.length) return "";
  return `
    <div class="pedido-sin-stock" role="alert">
      <strong>Sin stock suficiente</strong>
      <ul>
        ${faltantes.map((f) => `<li>${escapeHtml(f.nombre)}: faltan ${cantidadInsumo(f.falta, f.unidad)}
          (hay ${cantidadInsumo(f.disponible, f.unidad)}${f.sin_registro ? ", sin existencia registrada" : ""})</li>`).join("")}
      </ul>
      <p>Solo el Administrador puede aceptarlo. Si lo acepta, el inventario quedará en negativo.</p>
    </div>`;
}

function renderPedidos() {
  const esAdmin = state.user?.rol === "administrador";
  const cards = state.pedidos
    .map((p) => {
      const items = (p.detalles || [])
        .map(
          (d) =>
            `<li><strong>${d.cantidad}×</strong> ${escapeHtml(
              d.producto_nombre || String(d.producto)
            )}${d.notas ? ` <em>(${escapeHtml(d.notas)})</em>` : ""}</li>`
        )
        .join("");
      const estado = p.por_aceptar
        ? `<span class="pedido-estado is-pendiente">Por aceptar</span>`
        : `<span class="pedido-estado is-aceptado">Aceptado${p.aceptado_por_nombre ? ` por ${escapeHtml(p.aceptado_por_nombre)}` : ""}</span>`;
      let acciones;
      if (p.por_aceptar) {
        acciones = esAdmin
          ? `<button type="button" class="btn btn-primary" data-aceptar-pedido="${p.id}" style="width:auto">Aceptar</button>
             <button type="button" class="btn btn-danger" data-rechazar-pedido="${p.id}" style="width:auto">Rechazar</button>`
          : `<p class="sub">Esperando que el Administrador lo acepte.</p>`;
      } else {
        acciones = `<button type="button" class="btn btn-mint" data-comanda-pedido="${p.id}" style="width:auto">Comanda</button>
          <button type="button" class="btn btn-primary" data-recibir-pedido="${p.id}" style="width:auto">Recibido</button>
          ${esAdmin ? `<button type="button" class="btn btn-danger" data-anular-pedido="${p.id}" style="width:auto">Anular</button>` : ""}`;
      }
      return `
      <article class="pedido-card ${p.faltantes?.length ? "is-sin-stock" : ""}">
        <h3>Pedido #${p.id} · ${money(p.total)} ${estado}</h3>
        <p><strong>${escapeHtml(p.nombre_cliente)}</strong> · ${escapeHtml(p.telefono)}</p>
        <p class="sub">
          ${escapeHtml(p.tipo_entrega)}${
            p.zona_nombre
              ? ` · ${escapeHtml(p.zona_nombre)}${Number(p.cobro_delivery) ? ` ${money(p.cobro_delivery)}` : ""}`
              : ""
          }${
            p.direccion ? ` · ${escapeHtml(p.direccion)}` : ""
          } · ${p.metodo_pago === "tienda" ? "Pagar en tienda" : "Pagado Webpay"}
        </p>
        ${p.notas ? `<p class="sub">Nota: ${escapeHtml(p.notas)}</p>` : ""}
        <ul class="pedido-items">${items || "<li>Sin ítems</li>"}</ul>
        ${renderFaltantes(p.faltantes)}
        <div class="pedido-actions">${acciones}</div>
      </article>`;
    })
    .join("");

  return `
    <section class="panel">
      <h2>Pedidos web</h2>
      <p class="sub">Ningún pedido web se acepta solo: el Administrador lo acepta o lo rechaza. Luego se imprime la comanda y se marca recibido.</p>
      <div class="row-actions">
        <button class="btn btn-mint" id="btn-reload-pedidos" type="button">Actualizar</button>
      </div>
      ${
        cards ||
        `<p class="muted" style="margin-top:12px">No hay pedidos pendientes. Se actualiza sola cada 10 s.</p>`
      }
    </section>
  `;
}

/** Ventana emergente con los pedidos web por aceptar (y lo que falta de stock). */
function mostrarAvisoPedidos(pedidos) {
  const esAdmin = state.user?.rol === "administrador";
  document.getElementById("aviso-pedidos")?.remove();
  const dialog = document.createElement("dialog");
  dialog.id = "aviso-pedidos";
  dialog.className = "panel receta-dialog aviso-pedidos";
  dialog.setAttribute("aria-label", "Nuevos pedidos web");
  const sinStock = pedidos.some((p) => p.faltantes?.length);
  dialog.innerHTML = `
    <h2>${pedidos.length === 1 ? "Nuevo pedido web" : `${pedidos.length} pedidos web nuevos`}</h2>
    ${pedidos.map((p) => `
      <article class="aviso-pedido ${p.faltantes?.length ? "is-sin-stock" : ""}">
        <h3>Pedido #${p.id} · ${money(p.total)}</h3>
        <p>${escapeHtml(p.nombre_cliente)} · ${p.metodo_pago === "tienda" ? "Paga en tienda" : "Pagado con Webpay"}</p>
        ${p.faltantes?.length
          ? `<p class="receta-error"><strong>No hay stock para:</strong> ${p.faltantes.map((f) =>
              `${escapeHtml(f.nombre)} (faltan ${cantidadInsumo(f.falta, f.unidad)})`).join(", ")}</p>`
          : `<p class="sub">Hay stock para todo el pedido.</p>`}
      </article>`).join("")}
    <p class="sub">${esAdmin
      ? (sinStock ? "Puedes aceptarlo igual (el inventario quedará en negativo) o rechazarlo." : "Revisa el pedido y acéptalo.")
      : "Solo el Administrador puede aceptar o rechazar pedidos web."}</p>
    <div class="row-actions">
      <button type="button" class="btn btn-primary" data-ver-pedidos>${esAdmin ? "Ver y aceptar" : "Ver pedidos"}</button>
      <button type="button" class="btn" data-cerrar>Cerrar</button>
    </div>`;
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.querySelector("[data-cerrar]").onclick = () => dialog.close();
  dialog.querySelector("[data-ver-pedidos]").onclick = () => {
    dialog.close();
    document.querySelector('[data-view="pedidos"]')?.click();
  };
  document.body.append(dialog);
  dialog.showModal();
}

/** Ventana con botones. Devuelve el valor de la opción elegida, o null si se cierra. */
function elegirOpcion({ titulo, mensaje = "", opciones }) {
  return new Promise((resolve) => {
    const dialog = document.createElement("dialog");
    dialog.className = "panel receta-dialog decision-dialog";
    dialog.setAttribute("aria-label", titulo);
    dialog.innerHTML = `
      <h2>${escapeHtml(titulo)}</h2>
      ${mensaje ? `<p class="sub">${escapeHtml(mensaje)}</p>` : ""}
      <div class="decision-opciones">
        ${opciones.map((o, i) => `
          <button type="button" class="btn ${o.clase || ""}" data-opcion="${i}">
            <strong>${escapeHtml(o.texto)}</strong>
            ${o.detalle ? `<small>${escapeHtml(o.detalle)}</small>` : ""}
          </button>`).join("")}
      </div>
      <button type="button" class="btn btn-ghost" data-volver>Volver</button>`;
    let elegido = null;
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(elegido);
    }, { once: true });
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
function elegirDestinoAnulacion(titulo) {
  return elegirOpcion({
    titulo,
    mensaje: "¿Qué pasa con los ingredientes que se descontaron del inventario?",
    opciones: [
      {
        valor: "merma", clase: "btn-danger",
        texto: "Se preparó → registrar como merma",
        detalle: "Lo usado queda descontado y aparece en el Historial de mermas.",
      },
      {
        valor: "devolucion", clase: "btn-primary",
        texto: "No se preparó → devolver al inventario",
        detalle: "Se devuelve exactamente lo que se había descontado.",
      },
    ],
  });
}

function beepNuevoPedido() {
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

function pedidoAVentaNorm(p) {
  const notaParts = [
    `Cliente: ${p.nombre_cliente || p.cliente_nombre}`,
    `Tel: ${p.telefono}`,
  ];
  if (p.tipo_entrega === "delivery" && p.zona_nombre) {
    const cobertura = p.zona_descripcion ? ` (${p.zona_descripcion})` : "";
    notaParts.push(`Zona: ${p.zona_nombre}${cobertura}`);
  }
  if (p.tipo_entrega === "delivery" && p.direccion) {
    notaParts.push(`Dirección: ${p.direccion}`);
  }
  if (p.notas) notaParts.push(p.notas);
  return {
    id: p.id,
    fecha_hora: p.creado_en || new Date().toISOString(),
    metodo_pago: "webpay",
    tipo_entrega: p.tipo_entrega,
    cobro_delivery: Number(p.cobro_delivery) || 0,
    total: Number(p.total) || 0,
    estado: "pagado",
    notas: notaParts.join(" || "),
    cajero: "web",
    detalles: (p.detalles || []).map((d) => ({
      nombre: d.producto_nombre || `Producto #${d.producto}`,
      cantidad: d.cantidad,
      subtotal: Number(d.subtotal) || 0,
      notas: d.notas || "",
    })),
  };
}

async function refreshPedidos({ silent = true } = {}) {
  if (!state.user || !getTokens() || !state.online) return;
  try {
    const lista = await api.pedidos();
    const ids = new Set(lista.map((p) => p.id));
    const nuevos = lista.filter((p) => !state.pedidosKnownIds.has(p.id));
    // Ventana de aviso (Administrador y Cajero) para cada pedido por aceptar aún no avisado.
    const porAvisar = lista.filter((p) => p.por_aceptar && !state.pedidosAvisados.has(p.id));
    if (porAvisar.length) {
      porAvisar.forEach((p) => state.pedidosAvisados.add(p.id));
      beepNuevoPedido();
      mostrarAvisoPedidos(porAvisar);
    } else if (state.pedidosKnownIds.size && nuevos.length && silent) {
      toast(`${nuevos.length} pedido(s) web nuevo(s)`);
    }
    state.pedidos = lista;
    state.pedidosKnownIds = ids;
    if (state.view === "pedidos" || nuevos.length) render();
  } catch (e) {
    if (!silent) toast(e.message, true);
  }
}

function startPedidosPolling() {
  stopPedidosPolling();
  refreshPedidos({ silent: true });
  refreshTurno({ rerender: true });
  refreshAlertasStock();
  let vueltas = 0;
  state.pedidosPollTimer = setInterval(() => {
    refreshPedidos({ silent: true });
    refreshTurno({ rerender: true });
    vueltas += 1;
    if (vueltas % 6 === 0) refreshAlertasStock(); // cada minuto
  }, 10000);
}

/** Consulta qué insumos se están acabando y avisa los que aparecen por primera vez. */
async function refreshAlertasStock() {
  // Administrador, copropietario y cajero reciben el aviso; solo los dos primeros pueden ir a Inventario.
  if (!state.user || !getTokens() || !state.online) return;
  try {
    const alertas = await api.alertasInventario();
    const nuevas = alertas.filter((a) => !state.alertasStockAvisadas.has(`${a.id}:${a.estado}`));
    const cambio = JSON.stringify(alertas) !== JSON.stringify(state.alertasStock);
    state.alertasStock = alertas;
    nuevas.forEach((a) => state.alertasStockAvisadas.add(`${a.id}:${a.estado}`));
    if (nuevas.length) {
      const agotados = nuevas.filter((a) => a.estado === "agotado");
      toast(agotados.length
        ? `Sin stock: ${agotados.map((a) => a.nombre).join(", ")}`
        : `Se está acabando: ${nuevas.map((a) => a.nombre).join(", ")}`, true);
    }
    if (cambio) pintarAvisoStock();
  } catch {
    /* sin conexión: se reintenta en el próximo ciclo */
  }
}

/**
 * Actualiza solo la franja y el contador del menú, sin redibujar la pantalla:
 * así no se interrumpe a quien está escribiendo (por ejemplo, la cajera en una venta).
 */
function pintarAvisoStock() {
  const html = renderAvisoStock();
  const actual = document.querySelector(".aviso-stock");
  if (actual) {
    if (html) actual.outerHTML = html;
    else actual.remove();
  } else if (html) {
    document.querySelector("nav.nav")?.insertAdjacentHTML("afterend", html);
  }
  const boton = document.querySelector('[data-view="inventario"]');
  if (boton) {
    boton.querySelector(".nav-badge-alerta")?.remove();
    if (state.alertasStock.length) {
      boton.insertAdjacentHTML("beforeend",
        `<span class="nav-badge nav-badge-alerta" title="Insumos por acabarse">${state.alertasStock.length}</span>`);
    }
  }
  document.querySelector("[data-view-inventario]")?.addEventListener("click", () => {
    document.querySelector('[data-view="inventario"]')?.click();
  });
}

function renderAvisoStock() {
  if (!state.user || !state.alertasStock.length) return "";
  const agotados = state.alertasStock.filter((a) => a.estado === "agotado");
  const bajos = state.alertasStock.filter((a) => a.estado === "bajo");
  const partes = [];
  if (agotados.length) partes.push(`<strong>Sin stock:</strong> ${agotados.map((a) => escapeHtml(a.nombre)).join(", ")}`);
  if (bajos.length) partes.push(`<strong>Se está acabando:</strong> ${bajos.map((a) =>
    `${escapeHtml(a.nombre)} (quedan ${cantidadInsumo(a.existencia, a.unidad)})`).join(", ")}`);
  return `
    <div class="aviso-stock" role="status">
      <span>${partes.join(" · ")}</span>
      ${state.view === "inventario" || !puedeAjustarInventario()
        ? (puedeAjustarInventario() ? "" : `<span class="sub">Avísale al administrador.</span>`)
        : `<button type="button" class="btn btn-mint" data-view-inventario style="width:auto">Ver inventario</button>`}
    </div>`;
}

/**
 * Consulta el turno abierto. Solo vuelve a dibujar si el turno cambió
 * (se abrió o se cerró), para no interrumpir a la cajera mientras escribe.
 */
async function refreshTurno({ rerender = false } = {}) {
  if (!state.online || !state.user) return state.turnoActual;
  try {
    const r = await api.turnoActual();
    const antes = state.turnoActual?.id ?? null;
    state.turnoActual = r?.turno || null;
    const ahora = state.turnoActual?.id ?? null;
    if (rerender && antes !== ahora && (state.view === "pos" || state.view === "caja")) {
      render();
    }
  } catch {
    /* sin conexión o sin permiso: se mantiene el último estado conocido */
  }
  return state.turnoActual;
}

function stopPedidosPolling() {
  state.alertasStock = [];
  state.alertasStockAvisadas = new Set();
  if (state.pedidosPollTimer) {
    clearInterval(state.pedidosPollTimer);
    state.pedidosPollTimer = null;
  }
}

function imagenProducto(producto) {
  return producto.imagen
    ? `<img class="foto-producto" src="${escapeHtml(producto.imagen)}" alt="" loading="lazy" />`
    : "";
}

const categoriasInventario = [["pescados", "Pescados y mariscos"], ["carnes", "Carnes y aves"], ["vegetales", "Verduras y frutas"], ["secos", "Arroz, harinas y secos"], ["lacteos", "Lácteos"], ["salsas", "Condimentos por peso"], ["salsas_liquidas", "Salsas líquidas"], ["algas", "Algas y envolturas"], ["congelados", "Congelados (comprados listos)"], ["preparaciones", "Preparaciones propias"], ["bebestibles", "Bebestibles"], ["otros", "Otros"]];

function opcionesProductoStock(categoria, seleccionado) {
  if (categoria !== "bebestibles") return "";
  return state.productos.filter((producto) => producto.categoria === "bebestibles")
    .map((producto) => `<option value="${producto.id}" ${producto.id === seleccionado ? "selected" : ""}>${escapeHtml(producto.nombre)}</option>`).join("");
}

function opcionesSalsaInventario(item) {
  const clave = (nombre) => nombre.trim().normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const opciones = new Map(SABORES_SALSA_INVENTARIO.map((sabor) => [
    clave(sabor), { nombre: sabor, sabor, producto: null },
  ]));
  for (const producto of state.productos) {
    const nombre = clave(producto.nombre);
    if (producto.categoria !== "salsas_shawarma" && nombre !== "salsa extra") continue;
    const anterior = opciones.get(nombre);
    if (anterior?.producto && anterior.producto !== item.producto_stock) continue;
    opciones.set(nombre, {
      nombre: producto.nombre, sabor: anterior?.sabor || "", producto: producto.id,
    });
  }

  const valores = [...opciones.values()];
  const sabor = item.sabor_extra || "";
  const producto = item.producto_stock || null;
  const exacta = valores.find((op) => op.producto === producto && op.sabor === sabor);
  const elegida = exacta
    || valores.find((op) => !sabor && producto && op.producto === producto)
    || valores.find((op) => !producto && sabor && op.sabor === sabor);
  if (!elegida && (producto || sabor)) {
    valores.push({ nombre: item.nombre, producto, sabor });
  }
  const actual = elegida || ((producto || sabor) ? valores.at(-1) : null);
  return valores.sort((a, b) => a.nombre.localeCompare(b.nombre, "es"))
    .map((op) => `<option value="${escapeHtml(op.nombre)}" data-sabor="${escapeHtml(op.sabor)}"
      data-producto="${op.producto || ""}" ${op === actual ? "selected" : ""}>${escapeHtml(op.nombre)}</option>`).join("");
}

function camposInventario(item = {}) {
  const suffix = item.id ? '-' + item.id : '';
  const salsa = item.categoria === "salsas_liquidas";
  const porVolumen = salsa || item.categoria === "bebestibles";
  // Una sola regla: la categoría «Preparaciones propias» es una preparación (ej. Apanado Furay).
  const preparacion = item.categoria === "preparaciones";
  const peso = (campo, valor, unidad, label, placeholder = "Por registrar") => {
    const cantidad = valor == null ? "" : String(unidad === "g" ? Math.round(Number(valor) * 1000) : Number(valor)).replace(".", ",");
    return `<div class="inv-peso">
      <input id="${campo}${suffix}" aria-label="${label}" inputmode="decimal" placeholder="${placeholder}" value="${cantidad}">
      <select id="${campo}-unidad${suffix}" aria-label="Unidad de ${label}">
        <option value="g" ${unidad === "g" ? "selected" : ""}>g</option>
        <option value="kg" ${unidad === "kg" ? "selected" : ""}>kg</option>
      </select>
    </div>`;
  };
  return [
    ["Insumo", `<input id="nombre-inv${suffix}" aria-label="Insumo" maxlength="150" ${salsa ? "readonly" : "required"} value="${escapeHtml(item.nombre || "")}">`],
    ["Categoría", `<select id="categoria-inv${suffix}" aria-label="Categoría">
      ${categoriasInventario.filter(([id]) => !item.id || (porVolumen ? id === item.categoria : !["bebestibles", "salsas_liquidas"].includes(id))).map(([id, label]) => `<option value="${id}" ${(item.categoria || "otros") === id ? "selected" : ""}>${label}</option>`).join("")}
    </select>`],
    ["Existencia", `
      ${insigniaStock(item)}
      ${!porVolumen ? `<div data-inv-peso ${preparacion ? "hidden" : ""}>${peso("cantidad-inv", item.peso_kg, item.unidad_peso || "kg", "Peso disponible")}</div>
        <div class="inv-preparacion" data-inv-preparacion ${preparacion ? "" : "hidden"}>
          <span class="inv-prep-etiqueta">Se prepara en el local</span>
          <p class="inv-prep-texto">No lleva existencia: al vender se descuentan los ingredientes de su receta.</p>
          ${item.es_preparacion ? `
            <button type="button" class="btn btn-mint inv-prep-boton" data-preparacion-inv="${item.id}">
              ${(item.componentes_preparacion || []).length ? `Ver receta · ${(item.componentes_preparacion || []).length} ingredientes` : "Escribir receta"}
            </button>
            ${(item.componentes_preparacion || []).length ? "" : '<span class="inv-prep-alerta">Falta la receta: por ahora no descuenta nada.</span>'}`
          : '<span class="inv-prep-texto">Guárdalo para poder escribir su receta.</span>'}
        </div>` : ""}
      ${!item.id || porVolumen ? `<div class="inv-bebida" data-inv-bebida ${porVolumen ? "" : "hidden"}>
        <label data-inv-litros ${salsa ? "hidden" : ""}>Litros por unidad (opcional) <input id="litros-inv${suffix}" inputmode="decimal" placeholder="0,5" value="${item.volumen_litros == null ? "" : String(Number(item.volumen_litros)).replace(".", ",")}"></label>
        <label><span data-inv-unidad-label>${salsa ? "Porciones disponibles" : "Unidades"}</span> <input id="unidades-inv${suffix}" type="number" min="0" step="1" placeholder="Por registrar" value="${item.cantidad ?? ""}"></label>
        <label class="inv-producto-stock" data-inv-sabor ${salsa ? "" : "hidden"}>Salsa
          <select id="sabor-extra-inv${suffix}">
            <option value="">Seleccionar salsa</option>
            ${opcionesSalsaInventario(item)}
          </select>
        </label>
        <label class="inv-producto-stock" data-inv-producto ${salsa ? "hidden" : ""}>Producto en carta
          <select id="producto-stock-inv${suffix}" data-producto-stock="${item.producto_stock || ""}">
            <option value="">Seleccionar producto</option>
            ${opcionesProductoStock(item.categoria, item.producto_stock)}
          </select>
        </label>
        ${Number(item.cantidad) < 0 ? '<small class="receta-error">Ventas superiores al stock registrado</small>' : ""}
      </div>` : ""}`],
    ["Mínimo", preparacion ? `<span class="sub">—</span>` : porVolumen
      ? `<input id="minimo-unidades-inv${suffix}" aria-label="Mínimo de unidades" type="number" min="0" step="1"
           placeholder="Sin aviso" value="${item.minimo_cantidad ?? ""}">`
      : `<div data-inv-minimo>${peso("minimo-inv", item.minimo_kg, item.unidad_minimo || "kg", "Mínimo", "Sin aviso")}</div>`],
    ["Notas", `<input id="notas-inv${suffix}" aria-label="Notas" value="${escapeHtml(item.notas || "")}">`],
  ];
}

const ETIQUETA_STOCK = {
  agotado: ["is-agotado", "Sin stock"],
  bajo: ["is-bajo", "Se está acabando"],
  sin_registro: ["is-sin-registro", "Falta contar"],
};

function insigniaStock(item) {
  const etiqueta = item.id ? ETIQUETA_STOCK[item.estado_stock] : null;
  return etiqueta ? `<span class="insignia-stock ${etiqueta[0]}">${etiqueta[1]}</span>` : "";
}

/** Las salsas líquidas se llaman «Salsa …» (igual que en el servidor) para no repetir nombres. */
function nombreSalsaLiquida(nombre) {
  const limpio = (nombre || "").trim();
  if (!limpio || limpio.toLowerCase().startsWith("salsa")) return limpio;
  return `Salsa ${limpio}`;
}

function datosInventario(id = "") {
  const suffix = id ? "-" + id : "";
  const valor = (campo) => document.getElementById(campo + suffix).value.trim();
  const peso = (campo, unidad) => {
    const texto = valor(campo).replace(",", ".");
    if (!texto) return null;
    // Se acepta el signo "-" solo para conservar una existencia que quedó negativa por ventas;
    // el servidor rechaza escribir un valor negativo nuevo.
    const precision = unidad === "g" ? /^-?\d+$/ : /^-?\d+(?:\.\d{1,3})?$/;
    if (!precision.test(texto)) throw new Error("Ingresa gramos enteros o kilos con hasta tres decimales.");
    const kg = Number(texto) / (unidad === "g" ? 1000 : 1);
    if (kg > 9999999.999) throw new Error("El peso supera el máximo permitido.");
    return kg.toFixed(3);
  };
  const categoria = valor("categoria-inv");
  const salsa = categoria === "salsas_liquidas";
  const opcionSalsa = salsa ? document.getElementById("sabor-extra-inv" + suffix).selectedOptions[0] : null;
  const nombre = salsa ? nombreSalsaLiquida(opcionSalsa?.value) : valor("nombre-inv");
  if (!nombre) throw new Error(salsa ? "Selecciona una salsa." : "Ingresa el nombre del insumo.");
  if (["bebestibles", "salsas_liquidas"].includes(categoria)) {
    const litros = valor("litros-inv").replace(",", ".");
    const unidades = valor("unidades-inv");
    const producto_stock = Number(salsa ? opcionSalsa.dataset.producto : valor("producto-stock-inv")) || null;
    const sabor_extra = opcionSalsa?.dataset.sabor || null;
    if (!salsa && litros && (!/^\d+(?:\.\d{1,3})?$/.test(litros) || Number(litros) <= 0)) {
      throw new Error("Ingresa un volumen por unidad mayor a cero o deja el campo en blanco.");
    }
    if (unidades && !/^-?\d+$/.test(unidades)) {
      throw new Error("Ingresa una cantidad entera de unidades disponibles.");
    }
    if (!producto_stock && !sabor_extra) throw new Error("Selecciona un producto de la carta o un sabor de salsa extra.");
    const minimoUnidades = document.getElementById("minimo-unidades-inv" + suffix)?.value.trim() ?? "";
    if (minimoUnidades && !/^\d+$/.test(minimoUnidades)) throw new Error("El mínimo debe ser un número entero de unidades.");
    return {
      nombre, categoria, ...(!salsa ? { volumen_litros: litros || null } : {}), cantidad: unidades === "" ? null : Number(unidades),
      producto_stock, sabor_extra, notas: valor("notas-inv"),
      minimo_cantidad: minimoUnidades === "" ? null : Number(minimoUnidades),
    };
  }
  const unidad_peso = valor("cantidad-inv-unidad");
  const es_preparacion = categoria === "preparaciones";
  const unidad_minimo = document.getElementById("minimo-inv-unidad" + suffix)?.value || "kg";
  const minimo = document.getElementById("minimo-inv" + suffix) ? peso("minimo-inv", unidad_minimo) : null;
  if (minimo !== null && Number(minimo) < 0) throw new Error("El mínimo no puede ser negativo.");
  return {
    nombre,
    categoria,
    peso_kg: es_preparacion ? null : peso("cantidad-inv", unidad_peso),
    unidad_peso,
    minimo_kg: es_preparacion ? null : minimo,
    unidad_minimo,
    notas: valor("notas-inv"),
  };
}

function renderInventario() {
  const campos = camposInventario();
  return `
    <section class="panel inventario-panel">
      <h2>Inventario</h2>
      <p class="sub">Insumos por peso. Bebestibles y salsas por unidades vinculadas a la carta.</p>
      <form id="form-agregar-inv" class="inv-form">
        ${campos.map(([label, control]) => `<div class="field"><span>${label}</span>${control}</div>`).join("")}
        <button class="btn btn-primary" type="submit">Agregar insumo</button>
      </form>
      <div class="inv-filtros">
        <input id="buscar-inv" type="search" aria-label="Buscar insumo" placeholder="Buscar insumo">
        <select id="filtrar-inv" aria-label="Filtrar por categoría">
          <option value="">Todas las categorías</option>
          ${categoriasInventario.map(([id, label]) => `<option value="${id}">${label}</option>`).join("")}
        </select>
      </div>
      <div class="inv-guardar" id="inv-guardar" role="status" hidden>
        <span id="inv-pendientes"></span>
        <button class="btn btn-primary" id="btn-guardar-inv" type="button" style="width:auto">Guardar cambios</button>
        <button class="btn btn-ghost" id="btn-descartar-inv" type="button" style="width:auto">Descartar</button>
      </div>
      <table class="table inv-tabla" id="tabla-existencias">
        <thead><tr>${campos.map(([label]) => `<th>${label}</th>`).join("")}<th>Acciones</th></tr></thead>
        <tbody>
          ${state.inventario.map((item) => `
            <tr data-inv-id="${item.id}" data-inv-categoria="${escapeHtml(item.categoria || "otros")}" data-inv-nombre="${escapeHtml(item.nombre)}">
              ${camposInventario(item).map(([label, control]) => `<td data-label="${label}">${control}${label === "Existencia" && Number(item.peso_kg) < 0 ? '<small class="receta-error">Consumo superior al stock registrado</small>' : ""}</td>`).join("")}
              <td class="inv-acciones">
                <div class="row-actions">
                  ${item.categoria === "preparaciones" ? "" : `
                    <button class="btn btn-primary" data-compra-inv="${item.id}" type="button" title="Sumar lo que llegó">+ Compra</button>
                    <button class="btn btn-ghost" data-merma-inv="${item.id}" type="button"
                      ${item.estado_stock === "sin_registro" ? 'disabled title="Primero cuenta este insumo o registra una compra"' : 'title="Restar lo que se perdió"'}>Merma</button>`}
                  <button class="btn btn-danger" data-quitar-inv="${item.id}" type="button">Quitar</button>
                </div>
              </td>
            </tr>`).join("")}
        </tbody>
      </table>
      <p id="inv-vacio" ${state.inventario.length ? "hidden" : ""}>No hay insumos para mostrar.</p>
    </section>
    ${renderProductosSinDescuento()}
    ${renderPorciones()}
    ${renderHistorialMermas()}`;
}

/** Productos a la venta que hoy no descuentan inventario (sin receta, sin porción o sin vincular). */
function renderProductosSinDescuento() {
  const pendientes = state.productos.filter((p) => p.estado === "activo" && p.inventario && !p.inventario.descuenta);
  if (!pendientes.length) return "";
  const filas = pendientes
    .sort((a, b) => a.nombre.localeCompare(b.nombre, "es"))
    .map((p) => `<li><strong>${escapeHtml(p.nombre)}</strong> <span class="muted">· ${escapeHtml(labelCategoria(p.categoria))} · ${escapeHtml(p.inventario.aviso)}</span></li>`)
    .join("");
  return `
    <section class="panel inventario-panel" id="productos-sin-descuento">
      <details>
        <summary><strong>${pendientes.length} productos a la venta aún no descuentan inventario</strong>
          <span class="muted">· complétalos en Carta (botón «Receta» o «Editar»)</span></summary>
        <ul class="sin-descuento-lista">${filas}</ul>
      </details>
    </section>`;
}

function resumenPorcion(ingredientes) {
  return ingredientes.map((i) => `${Math.round(Number(i.peso_kg) * 1000)} g ${escapeHtml(i.insumo_nombre)}`).join(" · ");
}

function renderPorciones() {
  const todas = state.porciones.flatMap((g) => g.componentes);
  if (!todas.length) return "";
  const pendientes = todas.filter((c) => !c.ingredientes.length).length;
  const editable = puedeAjustarInventario();
  const grupos = state.porciones.map((grupo) => {
    const faltan = grupo.componentes.filter((c) => !c.ingredientes.length).length;
    const filas = grupo.componentes.map((c) => `
      <li class="porcion-fila">
        <span class="porcion-nombre">${escapeHtml(c.nombre)}</span>
        <span class="porcion-detalle">${c.ingredientes.length ? resumenPorcion(c.ingredientes) : '<span class="insignia-stock is-sin-registro">Sin configurar</span>'}</span>
        ${editable ? `<button type="button" class="btn btn-mint porcion-editar" data-porcion="${escapeHtml(c.componente)}">Editar</button>` : ""}
      </li>`).join("");
    return `
      <details class="porcion-grupo">
        <summary><strong>${escapeHtml(grupo.titulo)}</strong>
          <span class="muted">${faltan ? `${faltan} sin configurar` : "Completo"}</span></summary>
        <ul class="porcion-lista">${filas}</ul>
      </details>`;
  }).join("");
  return `
    <section class="panel inventario-panel" id="porciones-armables">
      <h2>Porciones Arma tu Roll / Gohan</h2>
      <p class="sub">Estos productos no llevan receta: indica cuántos gramos usa cada opción y, al vender, se descuenta solo lo que eligió el cliente
        (por ejemplo: base + envoltura + relleno + queso o vegetal). Los toppings de salsa descuentan 1 unidad de su salsa.</p>
      ${pendientes ? `<p class="aviso-stock">${pendientes} de ${todas.length} opciones aún no descuentan inventario porque no tienen porción.</p>` : ""}
      ${grupos}
    </section>`;
}

async function cargarPorciones() {
  try {
    state.porciones = await api.porciones();
  } catch {
    state.porciones = [];
  }
}

function abrirPorcion(componente, boton) {
  const item = state.porciones.flatMap((g) => g.componentes).find((c) => c.componente === componente);
  if (!item) return;
  boton.disabled = true;
  const dialog = document.createElement("dialog");
  dialog.className = "panel receta-dialog";
  dialog.setAttribute("aria-label", `Porción de ${item.nombre}`);
  dialog.addEventListener("close", () => { dialog.remove(); boton.disabled = false; }, { once: true });
  const opciones = state.inventario
    .filter((insumo) => !["bebestibles", "salsas_liquidas"].includes(insumo.categoria))
    .sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
  const fila = (ing = {}) => `
    <div class="receta-fila">
      <select name="insumo" aria-label="Insumo">
        <option value="">Seleccionar insumo</option>
        ${opciones.map((insumo) => `<option value="${insumo.id}" ${insumo.id === ing.insumo ? "selected" : ""}>${escapeHtml(insumo.nombre)}</option>`).join("")}
      </select>
      <input name="gramos" inputmode="numeric" aria-label="Gramos por porción" placeholder="g por porción"
        value="${ing.peso_kg == null ? "" : Math.round(Number(ing.peso_kg) * 1000)}">
      <button type="button" class="btn btn-ghost" data-quitar-fila aria-label="Quitar ingrediente">×</button>
    </div>`;
  dialog.innerHTML = `
    <form>
      <h2>${escapeHtml(item.nombre)}</h2>
      <p class="sub">Gramos de cada insumo que usa <strong>una porción</strong> de esta opción. Si no lleva nada, deja la lista vacía.</p>
      <div class="receta-ingredientes">${item.ingredientes.map(fila).join("") || fila()}</div>
      <p class="receta-error" role="alert"></p>
      <div class="row-actions">
        <button class="btn btn-mint" type="button" data-agregar>Agregar ingrediente</button>
        <button class="btn btn-primary" type="submit">Guardar porción</button>
        <button class="btn" type="button" data-cerrar>Cerrar</button>
      </div>
    </form>`;
  const lista = dialog.querySelector(".receta-ingredientes");
  lista.addEventListener("click", (event) => {
    if (event.target.matches("[data-quitar-fila]")) event.target.closest(".receta-fila").remove();
  });
  dialog.querySelector("[data-agregar]").onclick = () => lista.insertAdjacentHTML("beforeend", fila());
  dialog.querySelector("[data-cerrar]").onclick = () => dialog.close();
  dialog.querySelector("form").onsubmit = async (event) => {
    event.preventDefault();
    const error = dialog.querySelector(".receta-error");
    error.textContent = "";
    try {
      const ingredientes = Array.from(lista.querySelectorAll(".receta-fila"), (f) => ({
        insumo: Number(f.querySelector("[name=insumo]").value),
        texto: f.querySelector("[name=gramos]").value.trim(),
      })).filter(({ insumo, texto }) => insumo || texto).map(({ insumo, texto }) => {
        if (!insumo) throw new Error("Selecciona el insumo de cada fila.");
        if (!/^\d+$/.test(texto) || Number(texto) <= 0) throw new Error("Ingresa gramos enteros mayores a cero.");
        return { insumo, peso_kg: (Number(texto) / 1000).toFixed(3) };
      });
      if (new Set(ingredientes.map((i) => i.insumo)).size !== ingredientes.length) {
        throw new Error("Agrega cada insumo una sola vez.");
      }
      const abiertos = [...document.querySelectorAll(".porcion-grupo")].map((d) => d.open);
      state.porciones = await api.guardarPorcion(item.componente, ingredientes);
      dialog.close();
      toast(`Porción guardada: ${item.nombre}`);
      render();
      document.querySelectorAll(".porcion-grupo").forEach((d, i) => { d.open = Boolean(abiertos[i]); });
    } catch (err) {
      error.textContent = err.message;
    }
  };
  document.body.append(dialog);
  dialog.showModal();
}

function renderHistorialMermas() {
  const filas = state.mermas.map((m) => {
    const cantidad = m.peso_kg != null ? cantidadInsumo(m.peso_kg, "kg") : cantidadInsumo(m.cantidad, "u");
    const origen = m.pedido ? `Pedido web #${m.pedido}` : m.venta ? `Venta #${m.venta}` : (m.nota ? escapeHtml(m.nota) : "—");
    return `<tr>
      <td data-label="Fecha">${escapeHtml(new Date(m.creado_en).toLocaleString("es-CL", { dateStyle: "short", timeStyle: "short" }))}</td>
      <td data-label="Motivo">${escapeHtml(m.motivo_display || "—")}</td>
      <td data-label="Origen">${origen}</td>
      <td data-label="Producto">${escapeHtml(m.producto_nombre || "—")}</td>
      <td data-label="Insumo">${escapeHtml(m.insumo_nombre)}</td>
      <td data-label="Cantidad perdida">${cantidad}</td>
      <td data-label="Registrado por">${escapeHtml(m.usuario_nombre || "—")}</td>
    </tr>`;
  }).join("");
  const totales = new Map();
  for (const m of state.mermas) {
    const clave = `${m.insumo_nombre}|${m.peso_kg != null ? "kg" : "u"}`;
    totales.set(clave, (totales.get(clave) || 0) + Number(m.peso_kg ?? m.cantidad ?? 0));
  }
  const resumen = [...totales].sort(([a], [b]) => a.localeCompare(b, "es"))
    .map(([clave, total]) => {
      const [nombre, unidad] = clave.split("|");
      return `<li>${escapeHtml(nombre)}: <strong>${cantidadInsumo(total, unidad)}</strong></li>`;
    }).join("");
  const { desde, hasta } = state.mermasFiltro;
  return `
    <section class="panel inventario-panel" id="historial-mermas">
      <h2>Historial de mermas</h2>
      <p class="sub">Lo que se perdió: pedidos o ventas anuladas ya preparadas, insumos que se echaron a perder u otros motivos. Para registrar una pérdida, usa el botón «Merma» del insumo.</p>
      <form id="form-filtro-mermas" class="inv-filtros">
        <label>Desde <input type="date" id="mermas-desde" value="${escapeHtml(desde)}"></label>
        <label>Hasta <input type="date" id="mermas-hasta" value="${escapeHtml(hasta)}"></label>
        <button class="btn btn-mint" type="submit" style="width:auto">Filtrar</button>
      </form>
      ${resumen ? `<ul class="mermas-resumen">${resumen}</ul>` : ""}
      <table class="table inv-tabla">
        <thead><tr><th>Fecha</th><th>Motivo</th><th>Origen / nota</th><th>Producto</th><th>Insumo</th><th>Cantidad perdida</th><th>Registrado por</th></tr></thead>
        <tbody>${filas || `<tr><td colspan="7" class="muted">No hay mermas registradas en este período.</td></tr>`}</tbody>
      </table>
    </section>`;
}

/** Receta de una preparación propia (ej. Apanado Furay), en gramos por cada 1 kg preparado. */
async function abrirPreparacion(item, boton) {
  boton.disabled = true;
  const dialog = document.createElement("dialog");
  dialog.className = "panel receta-dialog";
  dialog.setAttribute("aria-label", `Receta de ${item.nombre}`);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  const opciones = state.inventario
    .filter((insumo) => insumo.id !== item.id && !["bebestibles", "salsas_liquidas"].includes(insumo.categoria))
    .sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
  const fila = (componente = {}) => `
    <div class="receta-fila">
      <select name="insumo" aria-label="Insumo">
        <option value="">Seleccionar insumo</option>
        ${opciones.map((insumo) => `<option value="${insumo.id}" ${insumo.id === componente.insumo ? "selected" : ""}>${escapeHtml(insumo.nombre)}</option>`).join("")}
      </select>
      <input name="gramos" inputmode="numeric" aria-label="Gramos por kilo" placeholder="g por kg"
        value="${componente.peso_kg == null ? "" : Math.round(Number(componente.peso_kg) * 1000)}">
      <button type="button" class="btn btn-ghost" data-quitar-fila aria-label="Quitar ingrediente">×</button>
    </div>`;
  dialog.innerHTML = `
    <form>
      <h2>Receta de ${escapeHtml(item.nombre)}</h2>
      <p class="sub">Indica cuántos gramos de cada insumo lleva <strong>1 kg</strong> de ${escapeHtml(item.nombre)}.
        En la receta de cada producto agrega cuántos gramos de ${escapeHtml(item.nombre)} usa; al venderlo se descuentan estos ingredientes en proporción.</p>
      <div class="receta-ingredientes">${(item.componentes_preparacion || []).map(fila).join("") || fila()}</div>
      <p class="receta-error" role="alert"></p>
      <div class="row-actions">
        <button class="btn btn-mint" type="button" data-agregar>Agregar ingrediente</button>
        <button class="btn btn-primary" type="submit">Guardar receta</button>
        <button class="btn" type="button" data-cerrar>Cerrar</button>
      </div>
    </form>`;
  const lista = dialog.querySelector(".receta-ingredientes");
  lista.addEventListener("click", (event) => {
    if (event.target.matches("[data-quitar-fila]")) event.target.closest(".receta-fila").remove();
  });
  dialog.querySelector("[data-agregar]").onclick = () => lista.insertAdjacentHTML("beforeend", fila());
  dialog.querySelector("[data-cerrar]").onclick = () => dialog.close();
  dialog.querySelector("form").onsubmit = async (event) => {
    event.preventDefault();
    const error = dialog.querySelector(".receta-error");
    error.textContent = "";
    try {
      const componentes = Array.from(lista.querySelectorAll(".receta-fila"), (f) => ({
        insumo: Number(f.querySelector("[name=insumo]").value),
        texto: f.querySelector("[name=gramos]").value.trim(),
      })).filter(({ insumo, texto }) => insumo || texto).map(({ insumo, texto }) => {
        if (!insumo) throw new Error("Selecciona el insumo de cada fila.");
        if (!/^\d+$/.test(texto) || Number(texto) <= 0) throw new Error("Ingresa gramos enteros mayores a cero.");
        return { insumo, peso_kg: (Number(texto) / 1000).toFixed(3) };
      });
      if (new Set(componentes.map((c) => c.insumo)).size !== componentes.length) {
        throw new Error("Agrega cada insumo una sola vez.");
      }
      await api.guardarPreparacion(item.id, componentes);
      state.inventario = await api.inventario();
      dialog.close();
      toast("Receta de la preparación guardada");
      render();
    } catch (err) {
      error.textContent = err.message;
    }
  };
  document.body.append(dialog);
  dialog.showModal();
  boton.disabled = false;
}

/** Oculta la existencia y muestra la nota de receta cuando la categoría es una preparación. */
function mostrarPesoSegunCategoria(contenedor, categoria) {
  if (!contenedor) return;
  const porVolumen = ["bebestibles", "salsas_liquidas"].includes(categoria);
  const preparacion = categoria === "preparaciones";
  const minimo = contenedor.querySelector("[data-inv-minimo]");
  if (minimo) minimo.hidden = porVolumen || preparacion;
  if (porVolumen) return;
  const pesoInv = contenedor.querySelector("[data-inv-peso]");
  const nota = contenedor.querySelector("[data-inv-preparacion]");
  if (pesoInv) pesoInv.hidden = preparacion;
  if (nota) nota.hidden = !preparacion;
}

function filasInventarioSinGuardar() {
  return document.querySelectorAll("#tabla-existencias tr.is-dirty").length;
}

function actualizarBarraInventario() {
  const barra = document.getElementById("inv-guardar");
  if (!barra) return;
  const pendientes = filasInventarioSinGuardar();
  barra.hidden = pendientes === 0;
  const texto = document.getElementById("inv-pendientes");
  if (texto) texto.textContent = pendientes === 1 ? "1 insumo con cambios sin guardar" : `${pendientes} insumos con cambios sin guardar`;
}

/** Guarda lo escrito en filas sin guardar para que un redibujado (por ejemplo, al llegar un pedido) no lo borre. */
function capturarBorradorInventario() {
  const borrador = new Map();
  document.querySelectorAll("#tabla-existencias tr.is-dirty").forEach((fila) => {
    const valores = {};
    fila.querySelectorAll("input[id], select[id]").forEach((campo) => {
      valores[campo.id] = campo.type === "checkbox" ? campo.checked : campo.value;
    });
    borrador.set(fila.dataset.invId, { valores, error: fila.classList.contains("has-error") });
  });
  return borrador;
}

function restaurarBorradorInventario(borrador) {
  for (const [id, { valores, error }] of borrador) {
    const fila = document.querySelector(`#tabla-existencias tr[data-inv-id="${id}"]`);
    if (!fila) continue;
    for (const [campoId, valor] of Object.entries(valores)) {
      const campo = document.getElementById(campoId);
      if (!campo) continue;
      if (campo.type === "checkbox") campo.checked = valor;
      else campo.value = valor;
    }
    fila.classList.add("is-dirty");
    fila.classList.toggle("has-error", error);
    mostrarPesoSegunCategoria(fila, document.getElementById(`categoria-inv-${id}`)?.value);
  }
  actualizarBarraInventario();
}

/** Antes de salir de Inventario con cambios sin guardar, pregunta. */
function confirmarSalirDeInventario() {
  if (state.view !== "inventario" || !filasInventarioSinGuardar()) return true;
  return confirm("Hay cambios en el inventario sin guardar. ¿Salir sin guardarlos?");
}

window.addEventListener("beforeunload", (event) => {
  if (state.view === "inventario" && filasInventarioSinGuardar()) {
    event.preventDefault();
    event.returnValue = "";
  }
});

/** Ventana para «+ Compra» (suma) o «Merma» (resta lo que se perdió). */
function abrirMovimientoInventario(item, tipo) {
  const compra = tipo === "compra";
  const porUnidad = ["bebestibles", "salsas_liquidas"].includes(item.categoria);
  const actual = porUnidad
    ? (item.cantidad == null ? "sin contar" : `${item.cantidad} u`)
    : (item.peso_kg == null ? "sin contar" : cantidadInsumo(item.peso_kg, "kg"));
  const dialog = document.createElement("dialog");
  dialog.className = "panel receta-dialog movimiento-dialog";
  dialog.setAttribute("aria-label", `${compra ? "Registrar compra" : "Registrar merma"} de ${item.nombre}`);
  dialog.innerHTML = `
    <form>
      <h2>${compra ? "Registrar compra" : "Registrar merma"} · ${escapeHtml(item.nombre)}</h2>
      <p class="sub">Hay ahora: <strong>${actual}</strong>. ${compra
        ? "Escribe solo lo que llegó: se suma a lo que había."
        : "Escribe lo que se perdió: se resta de lo que hay."}</p>
      <div class="horario-times">
        <div class="field">
          <label for="mov-cantidad">${compra ? "Cantidad que llegó" : "Cantidad perdida"}</label>
          <input id="mov-cantidad" inputmode="decimal" required autofocus placeholder="${porUnidad ? "Unidades" : "Ej: 2,5"}">
        </div>
        ${porUnidad ? "" : `<div class="field">
          <label for="mov-unidad">Unidad</label>
          <select id="mov-unidad">
            <option value="kg" ${item.unidad_peso === "g" ? "" : "selected"}>kg</option>
            <option value="g" ${item.unidad_peso === "g" ? "selected" : ""}>g</option>
          </select>
        </div>`}
      </div>
      ${compra ? "" : `
        <fieldset class="mov-motivo">
          <legend>Motivo</legend>
          <label><input type="radio" name="motivo" value="vencido" checked> Se echó a perder</label>
          <label><input type="radio" name="motivo" value="otro"> Otro motivo</label>
        </fieldset>`}
      <div class="field">
        <label for="mov-nota">Nota (opcional)</label>
        <input id="mov-nota" maxlength="255" placeholder="${compra ? "Ej: proveedor, factura" : "Ej: se cortó la luz"}">
      </div>
      <p class="receta-error" role="alert"></p>
      <div class="row-actions">
        <button class="btn btn-primary" type="submit">${compra ? "Sumar al inventario" : "Restar del inventario"}</button>
        <button class="btn" type="button" data-cerrar>Cancelar</button>
      </div>
    </form>`;
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.querySelector("[data-cerrar]").onclick = () => dialog.close();
  dialog.querySelector("form").onsubmit = async (event) => {
    event.preventDefault();
    const error = dialog.querySelector(".receta-error");
    const boton = event.submitter;
    error.textContent = "";
    const texto = dialog.querySelector("#mov-cantidad").value.trim().replace(",", ".");
    const body = { nota: dialog.querySelector("#mov-nota").value.trim() };
    if (porUnidad) {
      if (!/^\d+$/.test(texto) || Number(texto) <= 0) {
        error.textContent = "Escribe un número entero de unidades mayor a 0.";
        return;
      }
      body.cantidad = Number(texto);
    } else {
      const unidad = dialog.querySelector("#mov-unidad").value;
      const formato = unidad === "g" ? /^\d+$/ : /^\d+(?:\.\d{1,3})?$/;
      const kg = Number(texto) / (unidad === "g" ? 1000 : 1);
      if (!formato.test(texto) || kg <= 0) {
        error.textContent = unidad === "g" ? "Escribe gramos enteros mayores a 0." : "Escribe kilos mayores a 0 (hasta 3 decimales).";
        return;
      }
      body.peso_kg = kg.toFixed(3);
      // Evita confundir gramos con kilos (ej. escribir 500 con la unidad en kg).
      if (kg >= 50 && !confirm(`¿Seguro? Vas a ${compra ? "sumar" : "restar"} ${cantidadInsumo(kg, "kg")} de ${item.nombre}.`)) return;
    }
    if (!compra) body.motivo = dialog.querySelector("[name=motivo]:checked").value;
    boton.disabled = true;
    try {
      const actualizado = compra ? await api.compraInventario(item.id, body) : await api.mermaInventario(item.id, body);
      dialog.close();
      state.inventario = await api.inventario();
      if (!compra) await cargarMermas();
      const ahora = porUnidad ? `${actualizado.cantidad} u` : cantidadInsumo(actualizado.peso_kg, "kg");
      toast(`${item.nombre}: ahora hay ${ahora}`);
      await refreshAlertasStock();
      render();
    } catch (err) {
      boton.disabled = false;
      error.textContent = err.message;
    }
  };
  document.body.append(dialog);
  dialog.showModal();
}

async function cargarMermas() {
  try {
    state.mermas = await api.mermas(state.mermasFiltro);
  } catch {
    state.mermas = [];
  }
}

function renderReportes() {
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

function cerrarZonaModal() {
  state.zonaModalOpen = false;
  state.zonaForm = emptyZonaForm();
}

function renderZonaModal() {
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

/** Texto legible a partir de un error de la API (puede venir como JSON por campo). */
function mensajeErrorApi(e) {
  const raw = e?.message || String(e || "");
  try {
    const data = JSON.parse(raw);
    if (data && typeof data === "object") {
      return Object.values(data).flat().join(" ") || raw;
    }
  } catch {
    /* no era JSON */
  }
  return raw;
}

const ROLES_USUARIO = [
  ["cajero", "Cajero"],
  ["administrador", "Administrador"],
];

function fechaHoraCorta(iso) {
  if (!iso) return "Nunca";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("es-CL", { dateStyle: "short", timeStyle: "short" });
}

function renderUsuarios() {
  const yo = state.user?.id;
  const filas = (state.usuarios || [])
    .map((u) => {
      const nombre = [u.first_name, u.last_name].filter(Boolean).join(" ") || "—";
      const esYo = String(u.id) === String(yo);
      const estado = u.is_active
        ? `<span class="pedido-estado is-aceptado">Activo</span>`
        : `<span class="pedido-estado is-pendiente">Desactivado</span>`;
      const botonEstado = esYo
        ? `<span class="muted">Tu cuenta</span>`
        : u.is_active
          ? `<button type="button" class="btn btn-danger btn-tiny" data-desactivar-usuario="${u.id}" style="width:auto">Desactivar</button>`
          : `<button type="button" class="btn btn-mint btn-tiny" data-activar-usuario="${u.id}" style="width:auto">Activar</button>`;
      return `
      <tr>
        <td><strong>${escapeHtml(u.username)}</strong></td>
        <td>${escapeHtml(nombre)}</td>
        <td>${escapeHtml(u.rol_nombre || u.rol)}</td>
        <td>${estado}</td>
        <td>${escapeHtml(fechaHoraCorta(u.last_login))}</td>
        <td>
          <div class="row-actions" style="margin:0;flex-wrap:wrap;gap:6px">
            <button type="button" class="btn btn-ghost btn-tiny" data-editar-usuario="${u.id}" style="width:auto">Editar</button>
            <button type="button" class="btn btn-ghost btn-tiny" data-clave-usuario="${u.id}" style="width:auto">Contraseña</button>
            ${botonEstado}
          </div>
        </td>
      </tr>`;
    })
    .join("");

  return `
    <section class="panel">
      <h2>Usuarios</h2>
      <p class="sub">Crea las cuentas del equipo y desactiva a quien ya no trabaja en el local. Una cuenta desactivada no puede entrar, pero sus ventas y cierres quedan registrados con su nombre.</p>
      <div class="row-actions" style="margin-top:0">
        <button class="btn btn-primary" type="button" id="btn-agregar-usuario" style="width:auto">Agregar usuario</button>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Usuario</th><th>Nombre</th><th>Rol</th><th>Estado</th><th>Último ingreso</th><th></th></tr></thead>
          <tbody>${filas || `<tr><td colspan="6" class="muted">Todavía no hay usuarios.</td></tr>`}</tbody>
        </table>
      </div>
    </section>
    ${renderUsuarioModal()}
  `;
}

function renderUsuarioModal() {
  const m = state.usuarioModal;
  if (!m) return "";
  const titulo =
    m.modo === "crear" ? "Agregar usuario" : m.modo === "editar" ? "Editar usuario" : "Restablecer contraseña";
  const camposClave = `
            <div class="field">
              <label for="usuario-clave">${m.modo === "clave" ? "Nueva contraseña" : "Contraseña"}</label>
              <input id="usuario-clave" type="password" required minlength="8" autocomplete="new-password" />
            </div>
            <div class="field">
              <label for="usuario-clave2">Repite la contraseña</label>
              <input id="usuario-clave2" type="password" required minlength="8" autocomplete="new-password" />
              <p class="sub">Mínimo 8 caracteres. No puede ser solo números ni una contraseña muy común.</p>
            </div>`;
  const camposDatos = `
            <div class="field">
              <label for="usuario-username">Usuario (para entrar)</label>
              <input id="usuario-username" required maxlength="150" autocomplete="off" value="${escapeHtml(m.username || "")}" placeholder="Ej: camila" />
            </div>
            <div class="field">
              <label for="usuario-nombre">Nombre</label>
              <input id="usuario-nombre" maxlength="150" value="${escapeHtml(m.first_name || "")}" />
            </div>
            <div class="field">
              <label for="usuario-apellido">Apellido</label>
              <input id="usuario-apellido" maxlength="150" value="${escapeHtml(m.last_name || "")}" />
            </div>
            <div class="field">
              <label for="usuario-rol">Rol</label>
              <select id="usuario-rol" ${m.esYo ? "disabled" : ""}>
                ${ROLES_USUARIO.map(([v, t]) => `<option value="${v}" ${m.rol === v ? "selected" : ""}>${t}</option>`).join("")}
              </select>
              ${m.esYo ? `<p class="sub">No puedes cambiar tu propio rol.</p>` : ""}
            </div>`;
  return `
    <div class="pedido-overlay" id="usuario-overlay" role="dialog" aria-modal="true" aria-labelledby="usuario-modal-title">
      <div class="pedido-modal" style="max-width:440px">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Usuarios${m.modo === "crear" ? "" : ` · ${escapeHtml(m.username || "")}`}</p>
            <h2 id="usuario-modal-title">${titulo}</h2>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-usuario" aria-label="Cerrar">×</button>
        </header>
        <form id="form-usuario">
          <div class="pedido-modal-body">
            ${m.modo === "clave" ? "" : camposDatos}
            ${m.modo === "editar" ? "" : camposClave}
            ${m.error ? `<p class="cart-error" role="alert">${escapeHtml(m.error)}</p>` : ""}
          </div>
          <footer class="pedido-modal-foot row-actions" style="margin:0">
            <button class="btn btn-primary" type="submit" style="width:auto" ${m.guardando ? "disabled" : ""}>${m.guardando ? "Guardando…" : m.modo === "crear" ? "Crear usuario" : "Guardar"}</button>
            <button class="btn btn-ghost" type="button" id="btn-cancelar-usuario" style="width:auto">Cancelar</button>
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

function emptyHorarioForm() {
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

function horarioFormFromApi(data) {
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

async function loadHorario() {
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

function renderHorario() {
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

function renderDelivery() {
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

/** Suma días a una fecha YYYY-MM-DD sin problemas de zona horaria. */
function sumarDias(ymd, dias) {
  const [a, m, d] = ymd.split("-").map(Number);
  const f = new Date(Date.UTC(a, m - 1, d + dias));
  return f.toISOString().slice(0, 10);
}

/** Lunes de la semana que contiene la fecha YYYY-MM-DD. */
function lunesDe(ymd) {
  const [a, m, d] = ymd.split("-").map(Number);
  const dow = new Date(Date.UTC(a, m - 1, d)).getUTCDay(); // 0 = domingo
  return sumarDias(ymd, dow === 0 ? -6 : 1 - dow);
}

const MESES = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];

/** Rango { desde, hasta } según el período elegido en Costos y gastos. */
function rangoGastos() {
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
function moverPeriodoGastos(dir) {
  const ref = state.gastosRef || fechaLocalHoy();
  if (state.gastosPeriodo === "dia") state.gastosRef = sumarDias(ref, dir);
  else if (state.gastosPeriodo === "semana") state.gastosRef = sumarDias(ref, 7 * dir);
  else if (state.gastosPeriodo === "mes") {
    const [a, m] = ref.split("-").map(Number);
    state.gastosRef = new Date(Date.UTC(a, m - 1 + dir, 1)).toISOString().slice(0, 10);
  }
}

async function loadGastos() {
  const { desde, hasta } = rangoGastos();
  const isAdmin = state.user?.rol === "administrador";
  const [gastos, resumen] = await Promise.all([
    api.gastos({ desde, hasta, ...state.gastosFiltro }),
    isAdmin ? api.resumenGastos(desde, hasta) : Promise.resolve(null),
  ]);
  state.gastos = gastos;
  state.gastosResumen = resumen;
}

function renderGastos() {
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
              <div class="stat">
                <div class="label">Ventas del período</div>
                <div class="value">${money(r.total_ventas)}</div>
              </div>
              <div class="stat">
                <div class="label">Costos</div>
                <div class="value">− ${money(r.total_costos)}</div>
              </div>
              <div class="stat">
                <div class="label">Gastos</div>
                <div class="value">− ${money(r.total_gastos)}</div>
              </div>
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

async function loadEgresos() {
  const fecha = fechaLocalHoy();
  const [egresos, efectivo] = await Promise.all([
    api.egresos(fecha),
    api.efectivoDisponible(fecha),
  ]);
  state.egresos = egresos;
  state.efectivoCaja = efectivo;
}

function renderEgresos() {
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
              <div class="stat">
                <div class="label">Ventas en efectivo</div>
                <div class="value">${money(e.total_efectivo)}</div>
              </div>
              <div class="stat">
                <div class="label">Egresos</div>
                <div class="value">− ${money(e.total_egresos)}</div>
              </div>
              <div class="stat">
                <div class="label">Efectivo final</div>
                <div class="value">${money(e.efectivo_en_caja)}</div>
              </div>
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

function renderCaja() {
  const p = state.cajaPreview;
  const cierre = state.cajaCerrada;
  const movimientos = cierre?.movimientos || [];

  const nombreMetodo = (metodo) => {
    const nombres = {
      efectivo: "Efectivo",
      debito: "Débito",
      credito: "Crédito",
      transferencia: "Transferencia",
      webpay: "Webpay",
      tarjeta: "Tarjeta",
    };

    return nombres[metodo] || metodo;
  };

  const detalleMovimientos = movimientos
    .map((mov) => {
      const pagos = (mov.pagos || [])
        .map(
          (pago) =>
            `${nombreMetodo(pago.metodo)} ${money(pago.monto)}`
        )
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
          <td style="text-align:right">
            <strong>${money(mov.total)}</strong>
          </td>
        </tr>
      `;
    })
    .join("");

  return `
    <section class="panel">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap">
        <div>
          <h2>${cierre ? "Cierre de caja" : "Cierre de caja"}</h2>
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
                <div class="value" style="font-size:1rem;color:var(--text)">
                  ${escapeHtml(formatFecha(p.fecha))}
                </div>
              </div>

              <div class="stat">
                <div class="label">Ventas en efectivo</div>
                <div class="value">${money(p.total_efectivo)}</div>
              </div>

              <div class="stat">
                <div class="label">Egresos</div>
                <div class="value">− ${money(p.total_egresos || 0)}</div>
              </div>

              <div class="stat">
                <div class="label">Efectivo final</div>
                <div class="value">${money(p.efectivo_en_caja ?? p.total_efectivo)}</div>
              </div>

              <div class="stat">
                <div class="label">Débito</div>
                <div class="value">${money(p.total_debito)}</div>
              </div>

              <div class="stat">
                <div class="label">Crédito</div>
                <div class="value">${money(p.total_credito)}</div>
              </div>

              <div class="stat">
                <div class="label">Transferencias</div>
                <div class="value">${money(p.total_transferencias)}</div>
              </div>

              <div class="stat">
                <div class="label">Webpay</div>
                <div class="value">${money(p.total_webpay)}</div>
              </div>

              <div class="stat">
                <div class="label">Total</div>
                <div class="value">${money(p.total_general)}</div>
              </div>

              <div class="stat">
                <div class="label">Ventas</div>
                <div class="value">${p.cantidad_ventas}</div>
              </div>

              <div class="stat">
                <div class="label">Costos y gastos</div>
                <div class="value">− ${money(p.gastos_no_efectivo?.total || 0)}</div>
              </div>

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
                    ${
                      detalleMovimientos ||
                      `
                        <tr>
                          <td colspan="5" class="muted">
                            No hubo movimientos durante el día.
                          </td>
                        </tr>
                      `
                    }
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
                    ${filasEgresosCaja(cierre.egresos) ||
                      `<tr><td colspan="4" class="muted">No hubo egresos durante el día.</td></tr>`}
                  </tbody>
                </table>
              </div>

              <div class="row-actions">
                <button
                  class="btn btn-primary"
                  id="btn-imprimir-cierre"
                  type="button"
                  style="width:auto"
                >
                  Imprimir cierre
                </button>
              </div>
            </div>
          `
          : `
            <div class="row-actions">
              <button
                class="btn btn-mint"
                id="btn-preview-caja"
                type="button"
              >
                Actualizar 
              </button>

              <button
                class="btn btn-primary"
                id="btn-cerrar-caja"
                type="button"
                style="width:auto"
                ${p?.turno_abierto ? "disabled title=\"Cierra el turno abierto antes de cerrar el día\"" : ""}
              >
                Cerrar caja de hoy
              </button>
            </div>
          `
      }
    </section>
  `;
}

/** Panel superior de Caja: turno abierto (con cierre) o formulario para abrir. */
function renderTurnoActualCaja(p, cierre) {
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
            <input id="turno-contado" type="number" min="0" step="1" placeholder="Ej. ${Math.round(Number(r.efectivo_esperado) || 0)}" required />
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
          <input id="turno-fondo" type="number" min="0" step="1" placeholder="Ej. 20000" required />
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
function renderTurnosDelDia(p) {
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
function renderGastosDelDia(p) {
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

function filasEgresosCaja(egresos) {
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

function cerrarProductoModal() {
  state.productoModalOpen = false;
  state.productoForm = emptyProductoForm();
}

/**
 * Productos que descuentan un peso fijo por porción: extras de shawarma, palta
 * extra y productos comprados listos (papas fritas y aros de cebolla congelados).
 * Debe coincidir con descuenta_por_porcion() del backend.
 */
function esExtraPorPeso(categoria, nombre) {
  const clave = nombre.trim().toLowerCase();
  // El ají verde es un vegetal (no existe salsa de ají verde): descuenta por porción como los demás extras.
  return categoria === "extras_shawarma"
    || (categoria === "agregados" && clave === "palta extra")
    || categoria === "papas"
    || clave.startsWith("aros de cebolla");
}

/**
 * Productos que descuentan inventario con su propia receta. Debe coincidir con
 * ProductoViewSet.receta() del backend:
 * - Arma tu Roll, Gohan, Proteína Furay y topping ceviche → Porciones (Inventario).
 * - Toppings de salsa → 1 unidad de su salsa. Bebestibles y salsas → por unidad.
 * - Extras y aros → porción fija. Papas: porción de congeladas + receta de lo
 *   demás (carne, queso…), excepto las normales, que son solo papas.
 */
function llevaReceta(p) {
  const nombre = p.nombre.trim().toLowerCase();
  if (p.promo_grupos?.length) return false;
  if (["bebestibles", "salsas_shawarma", "extras_shawarma"].includes(p.categoria)) return false;
  if (esGohan(p) || esProductoEnvolturaRoll(p)) return false;
  if (["salsa extra", "palta extra", "proteína furay"].includes(nombre) || nombre.startsWith("topping ")) return false;
  if (p.categoria === "papas") return nombre !== "papas fritas normales";
  return !esExtraPorPeso(p.categoria, p.nombre);
}

function renderProductoModal() {
  if (!state.productoModalOpen) return "";
  const f = state.productoForm || emptyProductoForm();
  const editando = Boolean(f.id);
  return `
    <div class="pedido-overlay" id="producto-overlay" role="dialog" aria-modal="true">
      <div class="pedido-modal producto-modal">
        <header class="pedido-modal-head">
          <div>
            <p class="pedido-kicker">Carta</p>
            <h2>${editando ? "Editar producto" : "Agregar producto"}</h2>
          </div>
          <button type="button" class="modal-x" id="btn-cerrar-producto" aria-label="Cerrar">×</button>
        </header>
        <form id="form-producto">
          <div class="pedido-modal-body pedido-scroll" tabindex="0" aria-label="Datos del producto">
            <div class="field">
              <label for="prod-nombre">Nombre</label>
              <input id="prod-nombre" required maxlength="150" value="${escapeHtml(f.nombre)}" placeholder="Ej. Gyozas (5u)" ${f.nombre_fijo ? "readonly" : ""} />
              ${f.nombre_fijo ? '<small class="muted">El sistema usa este nombre para descontar el inventario: no se puede cambiar el nombre ni la categoría. Sí puedes cambiar el precio, la foto o la descripción, o desactivarlo.</small>' : ""}
            </div>
            <div class="field">
              <label for="prod-descripcion">Descripción</label>
              <textarea id="prod-descripcion" rows="2" maxlength="500" placeholder="Opcional">${escapeHtml(
                f.descripcion || ""
              )}</textarea>
            </div>
            <div class="field">
              <label for="prod-imagen">Adjuntar imagen (JPG, PNG o WebP, hasta 1 MB)</label>
              <input id="prod-imagen" type="file" accept="image/jpeg,image/png,image/webp" />
              ${f.imagen ? '<label><input type="checkbox" id="prod-quitar-imagen" /> Quitar imagen actual</label>' : ''}
            </div>
            <div class="horario-times" style="margin-bottom:14px">
              <div class="field" style="margin:0">
                <label for="prod-precio">Precio final (CLP)</label>
                <input id="prod-precio" type="number" min="1" step="1" inputmode="numeric" required value="${escapeHtml(
                  precioInputClp(f.precio)
                )}" placeholder="5000" />
              </div>
              <div class="field" style="margin:0">
                <label for="prod-categoria">Categoría</label>
                <select id="prod-categoria" required ${f.nombre_fijo ? "disabled" : ""}>
                  ${CATEGORIAS_PRODUCTO.map(
                    ([id, label]) =>
                      `<option value="${id}" ${f.categoria === id ? "selected" : ""}>${escapeHtml(
                        label
                      )}</option>`
                  ).join("")}
                </select>
              </div>
            </div>
            <fieldset id="extra-inventario" class="promo-calendario" ${esExtraPorPeso(f.categoria, f.nombre) ? "" : "hidden"}>
              <legend>Descuento de inventario por porción</legend>
              <p class="sub">Para productos comprados listos (papas, aros de cebolla): elige el insumo congelado y cuántos gramos lleva cada porción. En las papas con agregados (carne, queso, guacamole…), lo demás va en el botón «Receta».</p>
              <div class="horario-times">
                <div class="field">
                  <label for="extra-insumo">Insumo</label>
                  <select id="extra-insumo">
                    <option value="">Seleccionar insumo</option>
                    ${state.inventario.filter((item) => !["bebestibles", "salsas_liquidas"].includes(item.categoria)).map((item) =>
                      `<option value="${item.id}" ${item.id === f.extra_insumo ? "selected" : ""}>${escapeHtml(item.nombre)}</option>`
                    ).join("")}
                  </select>
                </div>
                <div class="field">
                  <label for="extra-gramos">Gramos por porción</label>
                  <input id="extra-gramos" type="number" min="1" step="1" placeholder="Por registrar" value="${f.extra_peso_kg == null ? "" : Math.round(Number(f.extra_peso_kg) * 1000)}">
                </div>
              </div>
            </fieldset>
            <fieldset id="promo-calendario" class="promo-calendario" ${f.categoria === "promociones" ? "" : "hidden"}>
              <legend>Vigencia de la promoción</legend>
              <p class="sub">Hora de Punta Arenas. Si no marcas días, aplica todos los días.</p>
              <div class="promo-dias">
                ${["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"].map((dia, index) => `
                  <label><input type="checkbox" name="promo-dias" value="${index}" ${f.promo_dias?.includes(index) ? "checked" : ""} /> ${dia}</label>
                `).join("")}
              </div>
              <div class="horario-times">
                <div class="field">
                  <label for="promo-desde">Hora de inicio</label>
                  <input type="time" id="promo-desde" value="${escapeHtml(f.promo_desde || "")}" />
                </div>
                <div class="field">
                  <label for="promo-hasta">Hora de término</label>
                  <input type="time" id="promo-hasta" value="${escapeHtml(f.promo_hasta || "")}" />
                </div>
              </div>
              <div class="field">
                <label for="promo-fin">Último día de vigencia (opcional)</label>
                <input type="date" id="promo-fin" value="${escapeHtml(f.promo_fin || "")}" />
              </div>
              <p class="sub">Deja ambas horas vacías para que aplique todo el día.</p>
            </fieldset>
            <fieldset id="promo-composicion" class="promo-calendario" ${f.categoria === "promociones" ? "" : "hidden"}>
              <legend>Productos incluidos</legend>
              <p>Selecciona un producto y sus unidades por fila.</p>
              ${f.promo_grupos?.some((grupo) => grupo.productos.length > 1) ? "<p>Al guardar, cada fila quedará con el producto seleccionado y su cantidad.</p>" : ""}
              <div data-promo-grupos>${(f.promo_grupos?.length ? f.promo_grupos : [undefined]).map((grupo) => filaGrupoPromocion(state.productos, grupo)).join("")}</div>
              <button type="button" class="btn btn-mint" id="agregar-promo-grupo">Agregar producto</button>
            </fieldset>
            <div class="field">
              <span class="field-label">Visibilidad</span>
              <label class="prod-visible-box" for="prod-visible">
                <input
                  id="prod-visible"
                  type="checkbox"
                  ${f.estado !== "inactivo" ? "checked" : ""}
                />
                <span>Visible en carta</span>
              </label>
            </div>
          </div>
          <footer class="pedido-modal-foot row-actions" style="margin:0">
            <button class="btn btn-primary" type="submit" style="width:auto">${
              editando ? "Guardar cambios" : "Agregar"
            }</button>
            <button class="btn btn-ghost" type="button" id="btn-cancelar-producto" style="width:auto">Cancelar</button>
          </footer>
        </form>
      </div>
    </div>
  `;
}

function productosCartaAdmin() {
  const q = state.cartaBusqueda.trim().toLowerCase();
  return (state.productos || [])
    .filter((p) => {
      if (state.cartaFiltro !== "todas" && p.categoria !== state.cartaFiltro) return false;
      if (!q) return true;
      return (
        String(p.nombre || "").toLowerCase().includes(q) ||
        String(p.descripcion || "").toLowerCase().includes(q)
      );
    })
    .slice()
    .sort((a, b) => {
      if (a.estado !== b.estado) return a.estado === "activo" ? -1 : 1;
      return String(a.nombre).localeCompare(String(b.nombre), "es");
    });
}

function componentesReceta(producto) {
  if (esTabla(producto)) {
    return rollsDeTabla(producto.nombre).flatMap((roll, rIdx) => {
      const titulo = `Roll ${rIdx + 1} · ${roll.env}`;
      return [
        [claveIngredienteTabla(rIdx, 9), `${titulo} · Envoltura o base`],
        ...roll.ingredientes.map((nombre, iIdx) => [
          claveIngredienteTabla(rIdx, iIdx), `${titulo} · ${nombre}`,
        ]),
      ];
    });
  }
  if (esShawarma(producto)) return componentesRecetaShawarma(producto);
  // Gohan y Arma tu Roll usan Porciones (Inventario); cualquier otro producto de
  // esas categorías (ej. una Sushi Burger) lleva una receta normal.
  if (esProductoEnvolturaRoll(producto)) return opcionesRecetaRoll();
  if (esGohan(producto)) return componentesRecetaGohan();
  return producto.categoria === "tablas" ? [] : [["opcional", "Ingrediente que el cliente puede quitar"]];
}

async function abrirReceta(producto, boton) {
  boton.disabled = true;
  const dialog = document.createElement("dialog");
  dialog.className = "panel receta-dialog";
  dialog.setAttribute("aria-label", `Receta de ${producto.nombre}`);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.innerHTML = '<h2>Receta</h2><p role="status">Cargando ingredientes…</p><button class="btn" type="button">Cerrar</button>';
  dialog.querySelector("button").onclick = () => dialog.close();
  document.body.append(dialog);
  dialog.showModal();
  try {
    const [inventario, ingredientes] = await Promise.all([
      api.inventario(),
      api.receta(producto.id),
    ]);
    if (!dialog.open) return;
    const insumos = inventario.filter((insumo) => !["bebestibles", "salsas_liquidas"].includes(insumo.categoria));
    dialog.innerHTML = `
      <form>
        <h2>Receta de ${escapeHtml(producto.nombre)}</h2>
        <p>Agrega los insumos y las cantidades para una porción.</p>
        ${insumos.length ? "" : "<p>Agrega insumos desde Inventario para crear la receta.</p>"}
        <div class="receta-ingredientes"></div>
        <p class="receta-error" role="alert"></p>
        <div class="row-actions">
          <button class="btn btn-mint" type="button" data-agregar>${insumos.length ? "Agregar ingrediente" : "Registrar insumo en Inventario"}</button>
          <button class="btn btn-primary" type="submit">Guardar receta</button>
          <button class="btn" type="button" data-cerrar>Cancelar</button>
        </div>
      </form>`;
    const lista = dialog.querySelector(".receta-ingredientes");
    const componentes = componentesReceta(producto);
    const normalizar = (texto) => texto.trim().normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
    const agregar = (contenedor, ingrediente = {}, componenteFijo = null, nombreSugerido = "") => {
      const fila = document.createElement("div");
      fila.className = "receta-fila";
      const sugerido = nombreSugerido ? insumos.find((item) =>
        normalizar(item.nombre) === normalizar(nombreSugerido)
      ) : null;
      let componente = componenteFijo ?? ingrediente.componente ?? "";
      fila.innerHTML = `
        <label>Insumo <select name="insumo" required>
          <option value="">Seleccionar insumo</option>
          ${insumos.map((insumo) => `<option value="${insumo.id}" ${insumo.id === (ingrediente.insumo ?? sugerido?.id) ? "selected" : ""}>${escapeHtml(insumo.nombre)}</option>`).join("")}
        </select></label>
        <label>Cantidad <input name="peso" inputmode="decimal" required value="${ingrediente.peso_kg ? Math.round(Number(ingrediente.peso_kg) * 1000) : ""}"></label>
        <label>Unidad <select name="unidad"><option value="g">g</option><option value="kg">kg</option></select></label>
        <button class="btn btn-danger" type="button" aria-label="Quitar insumo">Quitar</button>`;
      const selector = fila.querySelector("[name=insumo]");
      fila.dataset.componente = componente;
      if (componenteFijo === null) {
        selector.addEventListener("change", () => {
          const nombre = normalizar(selector.selectedOptions[0].textContent);
          const candidatos = componentes.filter(([clave, titulo]) => {
            if (clave.startsWith("shawarma:ingrediente:")) {
              return normalizar(titulo).split(/\s+y\s+/).some((parte) =>
                parte === nombre || parte.startsWith(nombre + " ")
              );
            }
            return normalizar(titulo.split(" · ").at(-1)) === nombre;
          });
          if (candidatos.length === 1) componente = candidatos[0][0];
          else if (componentes[0]?.[0] === "opcional") componente = "opcional";
          else componente = "";
          fila.dataset.componente = componente;
        });
      }
      fila.querySelector("button").onclick = () => fila.remove();
      contenedor.append(fila);
      return fila;
    };

    const botonAgregar = dialog.querySelector("[data-agregar]");
    if (esTabla(producto) && insumos.length) {
      botonAgregar.hidden = true;
      const base = document.createElement("section");
      base.className = "receta-parte";
      base.innerHTML = '<h3>Insumos de toda la tabla</h3><p>Agrega aquí solo lo que se usa en toda la tabla.</p>';
      const filasBase = document.createElement("div");
      base.append(filasBase);
      ingredientes.filter((item) => !item.componente).forEach((item) => agregar(filasBase, item, ""));
      const botonBase = document.createElement("button");
      botonBase.type = "button";
      botonBase.className = "btn btn-mint";
      botonBase.textContent = "Agregar insumo de la tabla";
      botonBase.onclick = () => agregar(filasBase, {}, "").querySelector("select").focus();
      base.append(botonBase);
      lista.append(base);
      const componentesMostrados = new Set([""]);
      for (const [indice, roll] of rollsDeTabla(producto.nombre).entries()) {
        const grupo = document.createElement("details");
        grupo.className = "receta-roll";
        grupo.innerHTML = `<summary>Roll ${indice + 1} · ${escapeHtml(roll.env)}</summary>`;
        for (const [posicion, nombre] of [...roll.ingredientes.entries(), [9, "Envoltura o base del roll"]]) {
          const clave = claveIngredienteTabla(indice, posicion);
          componentesMostrados.add(clave);
          const seccion = document.createElement("section");
          seccion.className = "receta-parte";
          seccion.innerHTML = `<h3>${escapeHtml(nombre)}</h3>`;
          const filas = document.createElement("div");
          seccion.append(filas);
          ingredientes.filter((item) => item.componente === clave).forEach((item) => agregar(filas, item, clave));
          const boton = document.createElement("button");
          boton.type = "button";
          boton.className = "btn btn-mint";
          boton.textContent = "Agregar insumo";
          boton.onclick = () => agregar(filas, {}, clave, nombre).querySelector("select").focus();
          seccion.append(boton);
          grupo.append(seccion);
        }
        lista.append(grupo);
      }
      for (const item of ingredientes.filter((item) => !componentesMostrados.has(item.componente || ""))) {
        agregar(filasBase, item, item.componente);
      }
      dialog.querySelector("form > p").textContent =
        "Abre un roll y carga la cantidad de cada insumo donde se usa. El sistema suma los pesos al vender la tabla.";
    } else {
      ingredientes.forEach((item) => agregar(lista, item));
      if (!ingredientes.length && insumos.length) agregar(lista);
      botonAgregar.onclick = () => {
        if (insumos.length) {
          agregar(lista).querySelector("select").focus();
          return;
        }
        dialog.close();
        document.querySelector('[data-view="inventario"]')?.click();
      };
    }
    dialog.querySelector("[data-cerrar]").onclick = () => dialog.close();
    dialog.querySelector("form").onsubmit = async (event) => {
      event.preventDefault();
      const guardar = event.submitter;
      guardar.disabled = true;
      const error = dialog.querySelector(".receta-error");
      error.textContent = "";
      try {
        const receta = Array.from(lista.querySelectorAll(".receta-fila"), (fila) => {
          const insumo = Number(fila.querySelector("[name=insumo]").value);
          const unidad = fila.querySelector("[name=unidad]").value;
          const texto = fila.querySelector("[name=peso]").value.trim().replace(",", ".");
          const formato = unidad === "g" ? /^\d+$/ : /^\d+(?:\.\d{1,3})?$/;
          const kg = Number(texto) / (unidad === "g" ? 1000 : 1);
          if (!formato.test(texto) || kg <= 0 || kg > 9999999.999) {
            throw new Error("Ingresa un peso positivo en gramos enteros o kilos con hasta tres decimales.");
          }
          const componente = fila.dataset.componente;
          return { insumo, peso_kg: kg.toFixed(3), componente };
        });
        if (new Set(receta.map(({ insumo, componente }) => `${insumo}:${componente}`)).size !== receta.length) {
          throw new Error("Agrega cada insumo una sola vez por componente.");
        }
        await api.guardarReceta(producto.id, receta);
        dialog.close();
        if (state.activarTrasReceta === producto.id && receta.length) {
          state.activarTrasReceta = null;
          await api.actualizarProducto(producto.id, { estado: "activo" });
          toast("Receta guardada y producto activado");
        } else {
          toast("Receta guardada");
        }
        state.productos = await api.productos();
        render();
      } catch (err) {
        error.textContent = err.message;
      } finally {
        guardar.disabled = false;
      }
    };
  } catch (err) {
    if (dialog.open) {
      const mensaje = dialog.querySelector("[role=status]");
      if (mensaje) mensaje.textContent = "No se pudo cargar la receta. " + err.message;
    }
  } finally {
    boton.disabled = false;
  }
}

function renderCartaAdmin() {
  const lista = productosCartaAdmin();
  const rows = lista
    .map(
      (p) => `
      <tr class="${p.estado !== "activo" ? "is-muted-row" : ""}">
        <td>${escapeHtml(p.nombre)}${p.inventario?.aviso
          ? `<br><span class="insignia-stock ${p.inventario.descuenta ? "is-bajo" : "is-agotado"}" title="${escapeHtml(p.inventario.aviso)}">${escapeHtml(p.inventario.aviso)}</span>`
          : ""}</td>
        <td>${escapeHtml(labelCategoria(p.categoria))}</td>
        <td>${money(p.precio)}</td>
        <td class="carta-estado-cell" title="${
          p.estado === "activo" ? "Visible" : "Oculto"
        }">
          <span class="carta-estado-mark ${
            p.estado === "activo" ? "is-on" : "is-off"
          }" aria-label="${p.estado === "activo" ? "Visible" : "Oculto"}">${
            p.estado === "activo" ? "✓" : "×"
          }</span>
        </td>
        <td class="zona-actions carta-receta-acciones">
          ${llevaReceta(p) ? `<button class="btn btn-mint receta-boton" type="button" data-receta-prod="${p.id}">Receta</button>` : ""}
          <div class="kebab">
            <button class="kebab-btn" type="button" data-prod-menu aria-label="Opciones de ${escapeHtml(
              p.nombre
            )}" aria-expanded="false" aria-haspopup="menu">
              <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg>
            </button>
            <div class="kebab-menu" role="menu" hidden>
              <button type="button" role="menuitem" data-editar-prod="${p.id}">
                Editar
              </button>
              <button type="button" role="menuitem" data-eliminar-prod="${p.id}">Eliminar</button>
            </div>
          </div>
        </td>
      </tr>`
    )
    .join("");

  return `
    <section class="panel">
      <h2>Carta</h2>
      <p class="sub">Agrega, edita o desactiva productos. Lo inactivo no aparece en la caja ni en pedidos web.</p>
      <div class="row-actions" style="margin-top:0;align-items:end;flex-wrap:wrap">
        <div class="field" style="margin:0;min-width:180px">
          <label for="carta-filtro">Categoría</label>
          <select id="carta-filtro">
            ${[["todas", "Todas"], ...CATEGORIAS_PRODUCTO].map(
              ([id, label]) =>
                `<option value="${id}" ${state.cartaFiltro === id ? "selected" : ""}>${escapeHtml(
                  label
                )}</option>`
            ).join("")}
          </select>
        </div>
        <div class="field" style="margin:0;flex:1;min-width:180px">
          <label for="carta-buscar">Buscar</label>
          <input id="carta-buscar" type="search" placeholder="Nombre…" value="${escapeHtml(
            state.cartaBusqueda
          )}" />
        </div>
        <button class="btn btn-primary" type="button" id="btn-agregar-producto" style="width:auto">Agregar</button>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Producto</th><th>Categoría</th><th>Precio</th><th>Visible</th><th></th></tr></thead>
          <tbody>${
            rows ||
            `<tr><td colspan="5" class="muted">No hay productos con ese filtro.</td></tr>`
          }</tbody>
        </table>
      </div>
    </section>
    ${renderProductoModal()}
  `;
}

function render() {
  if (!state.user || !getTokens()) {
    if (state.authScreen === "register") renderRegister();
    else renderLogin();
    return;
  }

  let content = "";
  if (state.view === "pos") content = renderPos();
  if (state.view === "pedidos") content = renderPedidos();
  if (state.view === "ventas") content = renderVentas();
  if (state.view === "inventario") content = renderInventario();
  if (state.view === "carta") content = renderCartaAdmin();
  if (state.view === "delivery") content = renderDelivery();
  if (state.view === "horario") content = renderHorario();
  if (state.view === "caja") content = renderCaja();
  if (state.view === "egresos") content = renderEgresos();
  if (state.view === "gastos") content = renderGastos();
  if (state.view === "reportes") content = renderReportes();
  if (state.view === "usuarios") content = renderUsuarios();

  const scrollPedido = document.querySelector("#pedido-overlay .pedido-scroll")?.scrollTop ?? 0;
  const borradorInventario = state.view === "inventario" ? capturarBorradorInventario() : new Map();
  app.innerHTML = shell(content);
  const pedido = document.querySelector("#pedido-overlay .pedido-scroll");
  if (pedido) pedido.scrollTop = scrollPedido;
  bindShell();
  if (borradorInventario.size) restaurarBorradorInventario(borradorInventario);
}

function bindShell() {
  document.getElementById("btn-logout")?.addEventListener("click", async () => {
    if (!confirmarSalirDeInventario()) return;
    await logout();
    state.user = null;
    state.authScreen = "login";
    state.cart = [];
    stopPedidosPolling();
    state.pedidos = [];
    state.pedidosKnownIds = new Set();
    state.pedidosAvisados = new Set();
    document.getElementById("aviso-pedidos")?.remove();
    render();
  });

  document.getElementById("btn-sync")?.addEventListener("click", () => trySync(true));
  document.querySelector("[data-view-inventario]")?.addEventListener("click", () => {
    document.querySelector('[data-view="inventario"]')?.click();
  });

  document.querySelectorAll("[data-view]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (btn.dataset.view !== state.view && !confirmarSalirDeInventario()) return;
      state.view = btn.dataset.view;
      try {
        if (state.view === "pedidos") {
          await refreshPedidos({ silent: false });
        }
        if (state.view === "ventas") {
          state.ventas = await api.ventas();
          state.ventaDetalle = null;
        }
        if (state.view === "inventario") {
          state.inventario = await api.inventario();
          state.productos = await api.productos();
          await Promise.all([cargarMermas(), cargarPorciones()]);
        }
        if (state.view === "carta") {
          [state.productos, state.inventario] = await Promise.all([api.productos(), api.inventario()]);
        }
        if (state.view === "delivery") await loadZonas();
        if (state.view === "horario") await loadHorario();
        if (state.view === "pos") await refreshTurno();
        if (state.view === "caja") {
          await refreshTurno();
          state.cajaPreview = await api.cajaPreview();

          if (state.cajaPreview?.cerrado_en) {
            state.cajaCerrada = state.cajaPreview;
          } else {
            state.cajaCerrada = null;
          }
        }
        if (state.view === "reportes") {
          state.reporte = await api.reporteDiario(state.reporteFecha);
        }
        if (state.view === "egresos") await loadEgresos();
        if (state.view === "gastos") await loadGastos();
        if (state.view === "usuarios") {
          state.usuarioModal = null;
          state.usuarios = await api.usuarios();
        }
      } catch (e) {
        toast(e.message, true);
      }
      render();
    });
  });

  document.getElementById("btn-reload-pedidos")?.addEventListener("click", () =>
    refreshPedidos({ silent: false })
  );

  document.querySelectorAll("[data-comanda-pedido]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.comandaPedido);
      const p = state.pedidos.find((x) => x.id === id);
      if (!p) return;
      if (!imprimirComandaCocina(pedidoAVentaNorm(p))) {
        toast("Permite ventanas emergentes para imprimir", true);
      }
    });
  });

  document.querySelectorAll("[data-recibir-pedido]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.dataset.recibirPedido);
      try {
        await api.recibirPedido(id);
        toast(`Pedido #${id} recibido`);
        await refreshPedidos({ silent: true });
        render();
      } catch (e) {
        toast(e.message, true);
      }
    });
  });

  document.querySelectorAll("[data-aceptar-pedido]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.dataset.aceptarPedido);
      const pedido = state.pedidos.find((x) => x.id === id);
      if (pedido?.faltantes?.length) {
        const decision = await elegirOpcion({
          titulo: `Pedido #${id} sin stock suficiente`,
          mensaje: `Falta: ${pedido.faltantes.map((f) => `${f.nombre} (${cantidadInsumo(f.falta, f.unidad)})`).join(", ")}.`,
          opciones: [{
            valor: "aceptar", clase: "btn-primary", texto: "Aceptar igual",
            detalle: "El inventario quedará en negativo para no dejar de vender.",
          }],
        });
        if (decision !== "aceptar") return;
      }
      btn.disabled = true;
      // Abrir ventana antes del await para evitar bloqueo de popups; se cierra si falla el envío o cae internet.
      const winComanda = prepararVentanaComanda();
      try {
        const aceptado = await api.aceptarPedido(id);
        const okPrint = imprimirComandaCocina(
          pedidoAVentaNorm(aceptado || pedido),
          winComanda
        );
        if (!okPrint) {
          cerrarVentana(winComanda);
          toast(`Pedido #${id} aceptado · permite ventanas emergentes o usa «Comanda» para imprimir`);
        } else {
          toast(`Pedido #${id} aceptado · comanda enviada a impresión`);
        }
        await refreshPedidos({ silent: true });
        render();
      } catch (e) {
        cerrarVentana(winComanda);
        btn.disabled = false;
        toast(e.message, true);
      }
    });
  });

  document.querySelectorAll("[data-rechazar-pedido]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.dataset.rechazarPedido);
      const pedido = state.pedidos.find((x) => x.id === id);
      const webpay = pedido?.metodo_pago === "webpay";
      const motivo = await elegirOpcion({
        titulo: `Rechazar pedido #${id}`,
        mensaje: webpay ? "Se pedirá a Webpay la devolución del pago al cliente." : "",
        opciones: [
          {
            valor: "sin_stock", clase: "btn-danger", texto: "Rechazar por falta de stock",
            detalle: "El cliente verá: «Pedido cancelado por insuficiencia de stock. Contáctate con el local».",
          },
          {
            valor: "otro", clase: "btn-ghost", texto: "Rechazar por otro motivo",
            detalle: "El cliente verá: «Pedido cancelado por el local. Contáctate con el local».",
          },
        ],
      });
      if (!motivo) return;
      btn.disabled = true;
      try {
        await api.cancelarPedido(id, { motivo });
        toast(`Pedido #${id} rechazado`);
        await refreshPedidos({ silent: true });
        render();
      } catch (e) {
        btn.disabled = false;
        toast(e.message, true);
      }
    });
  });

  document.querySelectorAll("[data-anular-pedido]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.dataset.anularPedido);
      const destino = await elegirDestinoAnulacion(`Anular pedido #${id}`);
      if (!destino) return;
      btn.disabled = true;
      try {
        await api.cancelarPedido(id, { motivo: "otro", destino });
        toast(destino === "merma" ? `Pedido #${id} anulado · registrado como merma` : `Pedido #${id} anulado · inventario devuelto`);
        await refreshPedidos({ silent: true });
        render();
      } catch (e) {
        btn.disabled = false;
        toast(e.message, true);
      }
    });
  });

  document.querySelectorAll("[data-cat]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.categoria = btn.dataset.cat;
      render();
    });
  });

  document.querySelectorAll("[data-add]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const rawId = btn.dataset.add;
      if (rawId === "arma-tu-roll") {
        abrirRollModal();
        return;
      }
      const id = Number(rawId);
      const p = state.productos.find((x) => x.id === id);
      if (!p) return;
      if (!promocionVigente(p)) {
        render();
        toast("La promoción ya no está vigente.", true);
        return;
      }

      // Tablas: modal de personalización → Agregar desde ahí
      if (esTabla(p)) {
        const rolls = rollsDeTabla(p.nombre).map((roll, i) => ({
          id: i,
          env: roll.env,
          ingredientes: roll.ingredientes.map((nombre) => ({
            nombre,
            incluido: true,
          })),
        }));
        state.tablaConfig = {
          producto: p,
          rolls,
          nota: "",
          salsas: emptySalsasRollState(),
        };
        state.shawarmaConfig = null;
        state.rollConfig = null;
        state.gohanConfig = null;
        state.addModal = null;
        state.cartOpen = false;
        render();
        return;
      }

      if (esGohan(p)) {
        abrirGohanModal();
        return;
      }

      // Shawarmas: ingredientes + salsas
      if (esShawarma(p)) {
        const parsed = parseIngredientesShawarma(p);
        const opcionesSalsa = opcionesShawarma(state.productos, "salsas_shawarma");
        state.shawarmaConfig = {
          producto: p,
          ings: parsed.fijos.map((nombre) => ({ nombre, incluido: true })),
          eligeProteina: parsed.eligeProteina,
          proteinaOpciones: parsed.proteinaOpciones,
          proteina: parsed.eligeProteina ? null : null,
          masa: MASA_DEFAULT,
          opcionesSalsa,
          opcionesExtras: opcionesShawarma(state.productos, "extras_shawarma"),
          salsas: opcionesSalsa.slice(0, 1),
          extras: [],
          cantidad: 1,
        };
        state.tablaConfig = null;
        state.rollConfig = null;
        state.gohanConfig = null;
        state.addModal = null;
        state.cartOpen = false;
        render();
        return;
      }

      if (p.promo_grupos?.length) {
        abrirComposicionPromocion(p, state.productos, (linea) => {
          state.cart.push(linea);
          render();
        });
        return;
      }
      // Resto: modal solo cantidad
      state.addModal = { producto: p, cantidad: 1, nota: "", conPalta: false };
      state.tablaConfig = null;
      state.shawarmaConfig = null;
      state.rollConfig = null;
      state.gohanConfig = null;
      state.cartOpen = false;
      render();
    });
  });

  vincularIngredientesOpcionales(state.addModal);
  // Modal agregar ítem simple
  document.getElementById("btn-cerrar-add")?.addEventListener("click", () => {
    state.addModal = null;
    render();
  });
  document.getElementById("add-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "add-overlay") {
      state.addModal = null;
      render();
    }
  });
  document.getElementById("btn-add-dec")?.addEventListener("click", () => {
    const input = document.getElementById("add-cantidad");
    if (!input) return;
    input.value = String(Math.max(1, (Number(input.value) || 1) - 1));
  });
  document.getElementById("btn-add-inc")?.addEventListener("click", () => {
    const input = document.getElementById("add-cantidad");
    if (!input) return;
    input.value = String(Math.max(1, (Number(input.value) || 1) + 1));
  });
  document.getElementById("add-palta")?.addEventListener("change", (e) => {
    if (!state.addModal) return;
    state.addModal.conPalta = e.target.checked;
    const qty = Number(document.getElementById("add-cantidad")?.value) || 1;
    state.addModal.cantidad = Math.max(1, qty);
    render();
  });
  document.getElementById("btn-add-confirmar")?.addEventListener("click", () => {
    const cfg = state.addModal;
    if (!cfg) return;
    const p = cfg.producto;
    const cantidad = Math.max(
      1,
      Number(document.getElementById("add-cantidad")?.value) || 1
    );
    const conPalta = p.categoria === "ceviches" && Boolean(cfg.conPalta);
    if (conPalta && !idPaltaExtra()) {
      toast("Falta el producto «Palta extra» en la carta. Ejecuta seed_menu.", true);
      return;
    }
    const unit = Number(p.precio) + (conPalta ? PRECIO_PALTA_EXTRA : 0);
    const omitidos = cfg.insumosOmitidos || [];
    const line = state.cart.find(
      (l) =>
        !omitidos.length && l.producto === p.id &&
        !l.rolls &&
        !l.shawarma &&
        !l.rollArmado &&
        !l.gohanArmado &&
        !l.nota &&
        Boolean(l.conPalta) === conPalta
    );
    if (line) line.cantidad += cantidad;
    else
      state.cart.push({
        producto: p.id,
        nombre: p.nombre,
        precio: unit,
        precioBase: Number(p.precio),
        cantidad,
        categoria: p.categoria,
        descripcion: p.descripcion || "",
        conPalta,
        extrasPalta: conPalta ? 1 : 0,
        nota: [conPalta ? "Con palta extra" : "", ...notaIngredientesOmitidos(cfg)].filter(Boolean).join(" · "),
        seleccion_receta: { omitidos },
      });
    state.addModal = null;
    render();
  });

  // Configurador de tablas (quitar ingredientes por roll)
  document.querySelectorAll("[data-toggle-ing]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [rIdx, iIdx] = btn.dataset.toggleIng.split(":").map(Number);
      const ing = state.tablaConfig?.rolls?.[rIdx]?.ingredientes?.[iIdx];
      if (!ing) return;
      const roll = state.tablaConfig.rolls[rIdx];
      const activos = roll.ingredientes.filter((x) => x.incluido).length;
      if (ing.incluido && activos <= 1) {
        toast("Deja al menos un ingrediente en el roll", true);
        return;
      }
      ing.incluido = !ing.incluido;
      syncIngToggleEl(btn, ing.incluido, ing.nombre);
    });
  });
  document.getElementById("btn-cerrar-tabla")?.addEventListener("click", () => {
    cerrarTablaModal();
  });
  document.getElementById("tabla-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "tabla-overlay") cerrarTablaModal();
  });
  document.getElementById("btn-tabla-todos")?.addEventListener("click", () => {
    if (!state.tablaConfig) return;
    state.tablaConfig.rolls.forEach((roll) => {
      roll.ingredientes.forEach((ing) => {
        ing.incluido = true;
      });
    });
    syncTablaIngsUI();
  });
  document.querySelectorAll("[data-tabla-salsa]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.tablaConfig) return;
      const salsa = btn.dataset.tablaSalsa;
      state.tablaConfig.salsas = state.tablaConfig.salsas || emptySalsasRollState();
      state.tablaConfig.salsas[salsa] = !state.tablaConfig.salsas[salsa];
      syncTablaSalsaUI();
    });
  });
  document.getElementById("btn-tabla-confirmar")?.addEventListener("click", () => {
    const cfg = state.tablaConfig;
    if (!cfg) return;
    const p = cfg.producto;
    const salsas = salsasSeleccionadasRoll(cfg.salsas);
    if (salsas.length > 0 && !idSalsaExtra()) {
      toast("Falta el producto «Salsa extra» en la carta. Ejecuta seed_menu.", true);
      return;
    }
    const rolls = cfg.rolls.map((roll) => {
      const incluidos = roll.ingredientes.filter((i) => i.incluido).map((i) => i.nombre);
      const quitados = roll.ingredientes.filter((i) => !i.incluido).map((i) => i.nombre);
      return {
        env: roll.env,
        label: labelRoll(roll),
        incluidos,
        quitados,
      };
    });
    const resumen_quitados = rolls
      .filter((r) => r.quitados.length)
      .map((r) => `${r.env} sin ${r.quitados.join(", ")}`);
    const unit = Number(p.precio) + salsas.length * PRECIO_SALSA_EXTRA_ROLL;

    state.cart.push({
      producto: p.id,
      nombre: p.nombre,
      precio: unit,
      precioBase: Number(p.precio),
      cantidad: 1,
      categoria: p.categoria,
      descripcion: p.descripcion || "",
      rolls,
      rolls_quitados: resumen_quitados,
      // Las tablas vienen definidas: no se quitan ni se cambian ingredientes.
      seleccion_receta: {},
      salsas,
      extrasSalsaRoll: salsas.length,
    });
    cerrarTablaModal();
  });

  // Configurador shawarmas
  document.querySelectorAll("[data-toggle-shawarma-ing]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const iIdx = Number(btn.dataset.toggleShawarmaIng);
      const ing = state.shawarmaConfig?.ings?.[iIdx];
      if (!ing) return;
      const activos = state.shawarmaConfig.ings.filter((x) => x.incluido).length;
      const tieneProteina = Boolean(state.shawarmaConfig.proteina);
      if (ing.incluido && activos <= 1 && !state.shawarmaConfig.eligeProteina) {
        toast("Deja al menos un ingrediente", true);
        return;
      }
      if (ing.incluido && activos <= 0 && state.shawarmaConfig.eligeProteina && !tieneProteina) {
        toast("Deja al menos un ingrediente o la proteína", true);
        return;
      }
      ing.incluido = !ing.incluido;
      syncIngToggleEl(btn, ing.incluido, ing.nombre);
    });
  });
  document.querySelectorAll("[data-salsa-btn], [data-extra-shawarma]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cfg = state.shawarmaConfig;
      if (!cfg) return;
      if (btn.dataset.salsaBtn) {
        cfg.salsas = toggleOpcionShawarma(cfg.salsas, cfg.opcionesSalsa, btn.dataset.salsaBtn);
      } else {
        cfg.extras = toggleOpcionShawarma(cfg.extras, cfg.opcionesExtras, btn.dataset.extraShawarma);
      }
      syncSalsaUI();
    });
  });
  document.querySelectorAll("[data-proteina]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.shawarmaConfig) return;
      state.shawarmaConfig.proteina = btn.dataset.proteina;
      syncProteinaUI();
    });
  });
  document.getElementById("btn-cerrar-shawarma")?.addEventListener("click", () => {
    cerrarShawarmaModal();
  });
  document.getElementById("shawarma-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "shawarma-overlay") cerrarShawarmaModal();
  });
  document.getElementById("btn-shawarma-dec")?.addEventListener("click", () => {
    if (!state.shawarmaConfig) return;
    state.shawarmaConfig.cantidad = Math.max(1, (state.shawarmaConfig.cantidad || 1) - 1);
    syncShawarmaPrecio();
  });
  document.getElementById("btn-shawarma-inc")?.addEventListener("click", () => {
    if (!state.shawarmaConfig) return;
    state.shawarmaConfig.cantidad = Math.max(1, (state.shawarmaConfig.cantidad || 1) + 1);
    syncShawarmaPrecio();
  });
  document.getElementById("shawarma-cantidad")?.addEventListener("change", (e) => {
    if (!state.shawarmaConfig) return;
    state.shawarmaConfig.cantidad = Math.max(1, Number(e.target.value) || 1);
    syncShawarmaPrecio();
  });
  document.querySelectorAll("[data-masa]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.shawarmaConfig) return;
      state.shawarmaConfig.masa = btn.dataset.masa;
      syncMasaUI();
    });
  });
  document.getElementById("btn-shawarma-reset")?.addEventListener("click", () => {
    if (!state.shawarmaConfig) return;
    resetShawarmaConfigDefaults(state.shawarmaConfig);
    syncMasaUI();
    syncShawarmaIngsUI();
    syncProteinaUI();
    syncSalsaUI();
  });
  document.getElementById("btn-shawarma-confirmar")?.addEventListener("click", () => {
    const cfg = state.shawarmaConfig;
    if (!cfg) return;
    const p = cfg.producto;
    if (!cfg.masa) {
      toast("Elige la masa", true);
      return;
    }
    if (cfg.eligeProteina && !cfg.proteina) {
      toast("Elige Carne o Pollo", true);
      return;
    }
    const salsasSel = cfg.salsas.map((opcion) => opcion.nombre);
    if (!salsasSel.length) {
      toast("Elige al menos una salsa (la primera va incluida)", true);
      return;
    }
    const ingsIncluidos = cfg.ings.filter((i) => i.incluido).map((i) => i.nombre);
    if (!ingsIncluidos.length && !cfg.proteina) {
      toast("Deja al menos un ingrediente", true);
      return;
    }
    const cantidad = Math.max(
      1,
      Number(document.getElementById("shawarma-cantidad")?.value) || cfg.cantidad || 1
    );
    const extras = Math.max(0, salsasSel.length - 1);
    const unit = precioUnitarioShawarma(cfg);
    const shawarmaLabel = labelShawarmaLinea({
      ingredientes: ingsIncluidos,
      proteina: cfg.proteina,
      salsas: salsasSel,
      extras,
      masa: cfg.masa,
    });

    state.cart.push({
      producto: p.id,
      nombre: p.nombre,
      precio: unit,
      precioBase: Number(p.precio),
      cantidad,
      categoria: p.categoria,
      descripcion: p.descripcion || "",
      shawarma: shawarmaLabel,
      salsas: salsasSel,
      adicionalesShawarma: adicionalesShawarma(cfg),
      seleccion_receta: seleccionRecetaShawarma(cfg),
      ingsShawarma: ingsIncluidos,
      proteina: cfg.proteina || "",
      masa: cfg.masa,
    });
    cerrarShawarmaModal();
  });

  // Configurador Arma tu Roll
  document.querySelectorAll("[data-roll-env]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.rollConfig) return;
      state.rollConfig.envoltura = btn.dataset.rollEnv;
      syncRollModalUI();
    });
  });
  document.querySelectorAll("[data-roll-relleno]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.rollConfig) return;
      state.rollConfig.relleno = btn.dataset.rollRelleno;
      syncRollModalUI();
    });
  });
  document.querySelectorAll("[data-roll-acomp]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.rollConfig) return;
      const tipo = btn.dataset.rollAcomp;
      if (tipo === "queso") {
        state.rollConfig.acompanamientoTipo = "queso";
        state.rollConfig.vegetal = null;
      } else {
        state.rollConfig.acompanamientoTipo = "vegetal";
        state.rollConfig.vegetal = btn.dataset.rollVegetal;
      }
      syncRollModalUI();
    });
  });
  document.querySelectorAll("[data-roll-topping]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.rollConfig) return;
      const key = btn.dataset.rollTopping;
      state.rollConfig.toppings[key] = !state.rollConfig.toppings[key];
      syncRollModalUI();
    });
  });
  document.querySelectorAll("[data-roll-salsa]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.rollConfig) return;
      const salsa = btn.dataset.rollSalsa;
      state.rollConfig.salsas[salsa] = !state.rollConfig.salsas[salsa];
      syncRollModalUI();
    });
  });
  document.getElementById("btn-cerrar-roll")?.addEventListener("click", () => {
    cerrarRollModal();
  });
  document.getElementById("roll-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "roll-overlay") cerrarRollModal();
  });
  document.getElementById("btn-roll-dec")?.addEventListener("click", () => {
    if (!state.rollConfig) return;
    state.rollConfig.cantidad = Math.max(1, (state.rollConfig.cantidad || 1) - 1);
    syncRollModalUI();
  });
  document.getElementById("btn-roll-inc")?.addEventListener("click", () => {
    if (!state.rollConfig) return;
    state.rollConfig.cantidad = Math.max(1, (state.rollConfig.cantidad || 1) + 1);
    syncRollModalUI();
  });
  document.getElementById("roll-cantidad")?.addEventListener("change", (e) => {
    if (!state.rollConfig) return;
    state.rollConfig.cantidad = Math.max(1, Number(e.target.value) || 1);
    syncRollModalUI();
  });
  document.getElementById("btn-roll-confirmar")?.addEventListener("click", () => {
    const cfg = state.rollConfig;
    if (!cfg || !rollConfigCompleta(cfg)) {
      toast("Elige envoltura, relleno y acompañamiento", true);
      return;
    }
    const { envSel, tops, salsas, unit } = rollModalSnapshot(cfg);
    if (!envSel) {
      toast("Falta la envoltura en la carta. Ejecuta seed_menu.", true);
      return;
    }
    if (salsas.length > 0 && !idSalsaExtra()) {
      toast("Falta el producto «Salsa extra» en la carta. Ejecuta seed_menu.", true);
      return;
    }
    const cantidad = Math.max(
      1,
      Number(document.getElementById("roll-cantidad")?.value) || cfg.cantidad || 1
    );
    const toppingsLabels = tops.map((t) => t.label);
    const rollArmado = labelRollArmado({
      envoltura: cfg.envoltura,
      relleno: cfg.relleno,
      acompanamientoTipo: cfg.acompanamientoTipo,
      vegetal: cfg.vegetal,
      toppingsLabels,
      salsas,
    });
    state.cart.push({
      producto: envSel.producto.id,
      nombre: "Arma tu Roll",
      precio: unit,
      precioBase: Number(envSel.precio),
      cantidad,
      categoria: "rolls",
      descripcion: "",
      rollArmado,
      salsas,
      extrasSalsaRoll: salsas.length,
      seleccion_receta: seleccionRecetaRoll(cfg),
      toppingsDetalle: tops.map((t) => ({
        id: t.productoObj.id,
        nombre: t.producto,
        label: t.label,
        precio: t.precio,
      })),
    });
    cerrarRollModal();
  });

  // Configurador Arma tu Gohan
  document.querySelectorAll("[data-gohan-espol]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.gohanConfig) return;
      state.gohanConfig.espolvoreado = btn.dataset.gohanEspol;
      syncGohanModalUI();
    });
  });
  document.querySelectorAll("[data-gohan-proteina]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.gohanConfig) return;
      state.gohanConfig.proteina = btn.dataset.gohanProteina;
      syncGohanModalUI();
    });
  });
  document.getElementById("btn-gohan-furay")?.addEventListener("click", () => {
    if (!state.gohanConfig) return;
    state.gohanConfig.furay = !state.gohanConfig.furay;
    syncGohanModalUI();
  });
  document.querySelectorAll("[data-gohan-veg]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.gohanConfig) return;
      const veg = btn.dataset.gohanVeg;
      const list = [...(state.gohanConfig.vegetales || [])];
      const idx = list.indexOf(veg);
      if (idx >= 0) {
        list.splice(idx, 1);
      } else if (list.length >= 2) {
        showGohanVegError("Solo puedes elegir 2");
        return;
      } else {
        list.push(veg);
      }
      state.gohanConfig.vegetales = list;
      state.gohanConfig.vegError = null;
      syncGohanModalUI();
    });
  });
  document.getElementById("btn-cerrar-gohan")?.addEventListener("click", () => {
    cerrarGohanModal();
  });
  document.getElementById("gohan-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "gohan-overlay") cerrarGohanModal();
  });
  document.getElementById("btn-gohan-dec")?.addEventListener("click", () => {
    if (!state.gohanConfig) return;
    state.gohanConfig.cantidad = Math.max(1, (state.gohanConfig.cantidad || 1) - 1);
    syncGohanModalUI();
  });
  document.getElementById("btn-gohan-inc")?.addEventListener("click", () => {
    if (!state.gohanConfig) return;
    state.gohanConfig.cantidad = Math.max(1, (state.gohanConfig.cantidad || 1) + 1);
    syncGohanModalUI();
  });
  document.getElementById("gohan-cantidad")?.addEventListener("change", (e) => {
    if (!state.gohanConfig) return;
    state.gohanConfig.cantidad = Math.max(1, Number(e.target.value) || 1);
    syncGohanModalUI();
  });
  document.getElementById("btn-gohan-confirmar")?.addEventListener("click", () => {
    const cfg = state.gohanConfig;
    if (!cfg || !gohanConfigCompleta(cfg)) {
      toast("Elige espolvoreado, proteína y 2 vegetales", true);
      return;
    }
    const { p, furay, precioFuray, unit } = gohanModalSnapshot(cfg);
    if (!p) {
      toast("Falta el producto Gohan. Ejecuta seed_menu.", true);
      return;
    }
    if (cfg.furay && !furay) {
      toast(`Falta el producto «${NOMBRE_FURAY}». Ejecuta seed_menu.`, true);
      return;
    }
    const cantidad = Math.max(
      1,
      Number(document.getElementById("gohan-cantidad")?.value) || cfg.cantidad || 1
    );
    state.cart.push({
      producto: p.id,
      nombre: "Arma tu Gohan",
      precio: unit,
      precioBase: Number(p.precio),
      cantidad,
      categoria: "gohan",
      descripcion: "",
      gohanArmado: labelGohanArmado(cfg),
      seleccion_receta: seleccionRecetaGohan(cfg),
      furay: Boolean(cfg.furay),
      extrasFuray: cfg.furay ? 1 : 0,
      furayProductoId: furay?.id || null,
      furayPrecio: precioFuray,
    });
    cerrarGohanModal();
  });

  const openPedido = () => {
    state.cartOpen = true;
    render();
  };
  const closePedido = () => {
    state.cartOpen = false;
    render();
  };
  document.getElementById("btn-abrir-pedido")?.addEventListener("click", openPedido);
  document.getElementById("btn-ampliar-pedido")?.addEventListener("click", openPedido);
  document.getElementById("btn-cerrar-pedido")?.addEventListener("click", closePedido);
  document.getElementById("pedido-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "pedido-overlay") closePedido();
  });

  document.querySelectorAll("[data-inc]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.cart[Number(btn.dataset.inc)].cantidad += 1;
      render();
    });
  });
  document.querySelectorAll("[data-dec]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const i = Number(btn.dataset.dec);
      state.cart[i].cantidad -= 1;
      if (state.cart[i].cantidad <= 0) state.cart.splice(i, 1);
      render();
    });
  });
  document.querySelectorAll("[data-del]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.cart.splice(Number(btn.dataset.del), 1);
      render();
    });
  });

 document.getElementById("descuento")?.addEventListener("change", (e) => {
  const valor = Math.round(Number(e.target.value) || 0);
  state.descuento = valor > 0 ? valor : 0;
  render();
});
 document.getElementById("metodo_pago")?.addEventListener("change", (e) => {
  state.metodo_pago = e.target.value;

  if (state.metodo_pago !== "mixto") {
    state.pago_mixto = {
      efectivo: 0,
      debito: 0,
      credito: 0,
      transferencia: 0,
    };
  }

  render();
});
document.querySelectorAll("[data-pago-mixto]").forEach((input) => {
  input.addEventListener("input", (e) => {
    const metodo = e.target.dataset.pagoMixto;

    state.pago_mixto[metodo] = Math.max(
      0,
      Number(e.target.value) || 0
    );
    const totalIngresado = Object.values(state.pago_mixto).reduce(
  (total, monto) => total + (Number(monto) || 0),
  0
);

const resumen = document.getElementById("resumen-pago-mixto");

if (resumen) {
  resumen.textContent =
    `Ingresado: ${money(totalIngresado)} · Total venta: ${money(cartTotal())}`;
}
  });
});
  document.getElementById("tipo_entrega")?.addEventListener("change", (e) => {
    state.tipo_entrega = e.target.value;
    if (state.tipo_entrega === "retiro") {
      state.cobro_delivery = 0;
      state.zona_delivery_id = null;
      state.direccion_delivery = "";
    } else if (!zonaSeleccionada()) {
      const primera = zonasActivas()[0];
      if (primera) aplicarZona(primera.id);
    } else {
      aplicarZona(state.zona_delivery_id);
    }
    render();
  });
  document.getElementById("zona_delivery")?.addEventListener("change", (e) => {
    aplicarZona(e.target.value);
    render();
  });

  document.getElementById("direccion_delivery")?.addEventListener("input", (e) => {
    state.direccion_delivery = e.target.value;
  });

  document.getElementById("nota_pedido")?.addEventListener("input", (e) => {
    state.nota_pedido = e.target.value;
  });

  document.getElementById("cliente_nombre")?.addEventListener("input", (e) => {
  state.cliente_nombre = e.target.value;
  });

  document.getElementById("paga_con")?.addEventListener("input", (e) => {
  state.paga_con = e.target.value;
  const vueltoEl = document.getElementById("vuelto-display");
  if (vueltoEl) {
    const pagaCon = Number(state.paga_con) || 0;
    const total = cartTotal();
    const vuelto = Math.max(0, pagaCon - total);

    vueltoEl.textContent = money(vuelto);
    vueltoEl.style.color = pagaCon < total ? '#d9534f' : '#2e7d32';
  }
});
  

document.getElementById("metodo_pago")?.addEventListener("change", (e) => {
  state.metodo_pago = e.target.value;
  if (state.metodo_pago !== "Efectivo" && state.metodo_pago !== "efectivo") {
    state.paga_con = ""; // Se limpia si cambias a Tarjeta o Transferencia
  }
  render();
});

  document.getElementById("btn-limpiar")?.addEventListener("click", () => {
    state.cart = [];
    state.cartOpen = false;
    state.nota_pedido = "";
    state.cliente_nombre = "";
    state.paga_con = "";
    state.direccion_delivery = "";
    render();
  });

  document.getElementById("btn-cobrar")?.addEventListener("click", cobrar);

  document.getElementById("btn-reload-ventas")?.addEventListener("click", async () => {
    try {
      state.ventas = await api.ventas();
      render();
    } catch (e) {
      toast(e.message, true);
    }
  });

  document.querySelectorAll("[data-detalle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.detalle);
      state.ventaDetalle = state.ventas.find((v) => v.id === id) || null;
      render();
    });
  });

  document.getElementById("btn-cerrar-detalle")?.addEventListener("click", () => {
    state.ventaDetalle = null;
    render();
  });
  document.getElementById("detalle-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "detalle-overlay") {
      state.ventaDetalle = null;
      render();
    }
  });

  document.getElementById("btn-detalle-ticket")?.addEventListener("click", () => {
    if (!state.ventaDetalle) return;
    const norm = normalizarVentaParaTicket(state.ventaDetalle);
    if (!imprimirTicketCliente(norm)) toast("Permite ventanas emergentes para imprimir", true);
  });
  document.getElementById("btn-detalle-cocina")?.addEventListener("click", () => {
    if (!state.ventaDetalle) return;
    const norm = normalizarVentaParaTicket(state.ventaDetalle);
    if (!imprimirComandaCocina(norm)) toast("Permite ventanas emergentes para imprimir", true);
  });
  document.getElementById("btn-detalle-anular")?.addEventListener("click", async () => {
    if (!state.ventaDetalle) return;
    const destino = await elegirDestinoAnulacion(`Anular venta #${state.ventaDetalle.id}`);
    if (!destino) return;
    try {
      await api.anularVenta(state.ventaDetalle.id, destino);
      state.ventas = await api.ventas();
      state.ventaDetalle = null;
      toast(destino === "merma" ? "Venta anulada · registrada como merma" : "Venta anulada · inventario devuelto");
      render();
    } catch (e) {
      toast(e.message, true);
    }
  });

  document.getElementById("btn-cerrar-postcobro")?.addEventListener("click", () => {
    state.postCobro = null;
    render();
  });
  document.getElementById("postcobro-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "postcobro-overlay") {
      state.postCobro = null;
      render();
    }
  });
  document.getElementById("btn-print-ticket")?.addEventListener("click", () => {
    if (!state.postCobro) return;
    const ventaConCliente = {
      ...state.postCobro,
      cliente_nombre:
        state.postCobro.cliente_nombre ||
        state.postCobro.cliente ||
        state.cliente_nombre ||
        document.getElementById("cliente_nombre")?.value.trim() ||
        "",
    };
    if (!imprimirTicketCliente(normalizarVentaParaTicket(ventaConCliente))) {
      toast("Permite ventanas emergentes para imprimir", true);
    }
  });

  document.getElementById("btn-print-cocina")?.addEventListener("click", () => {
    if (!state.postCobro) return;
    const ventaConCliente = {
    ...state.postCobro,
    cliente_nombre:
      state.postCobro.cliente_nombre ||
      state.postCobro.cliente ||
      state.cliente_nombre ||
      document.getElementById("cliente_nombre")?.value.trim() ||
      "",
    };
    if (!imprimirComandaCocina(normalizarVentaParaTicket(ventaConCliente))) {
      toast("Permite ventanas emergentes para imprimir", true);
    }
  });
  
  document.getElementById("reporte-fecha")?.addEventListener("change", async (e) => {
  state.reporteFecha = e.target.value;

  try {
    state.reporte = await api.reporteDiario(state.reporteFecha);
    render();
  } catch (e) {
    toast(e.message, true);
  }
});
  document.getElementById("btn-print-reporte")?.addEventListener("click", () => {
    if (!state.reporte) return;
    imprimirReporteDiario(state.reporte);
  });

  document.getElementById("form-zona")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const nombre = document.getElementById("zona-nombre").value.trim();
    const descripcion = document.getElementById("zona-descripcion").value.trim();
    const precio = Math.round(Number(document.getElementById("zona-precio").value));
    const body = {
      nombre,
      descripcion,
      precio,
    };
    try {
      if (state.zonaForm?.id) {
        await api.actualizarZonaDelivery(state.zonaForm.id, body);
        toast("Zona actualizada");
      } else {
        await api.crearZonaDelivery(body);
        toast("Zona agregada");
      }
      cerrarZonaModal();
      await loadZonas();
      render();
    } catch (err) {
      toast(err.message, true);
    }
  });

  document.getElementById("btn-reintentar-horario")?.addEventListener("click", async () => {
    await loadHorario();
    render();
  });

  document.querySelectorAll("#form-horario [data-dia]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.horarioLoaded || btn.disabled) return;
      const key = btn.dataset.dia;
      const input = document.querySelector(`#form-horario [name="${key}"]`);
      if (!input) return;
      const on = !input.checked;
      input.checked = on;
      btn.classList.toggle("is-on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
  });

  const bindTurnoToggle = (activoName, inicioName, finName) => {
    document.querySelector(`#form-horario [name="${activoName}"]`)?.addEventListener(
      "change",
      (e) => {
        if (!state.horarioLoaded) return;
        const on = e.target.checked;
        [inicioName, finName].forEach((name) => {
          const input = document.querySelector(`#form-horario [name="${name}"]`);
          if (!input) return;
          input.disabled = !on;
          input.required = on;
        });
      }
    );
  };
  bindTurnoToggle("turno1_activo", "turno1_inicio", "turno1_fin");
  bindTurnoToggle("turno2_activo", "turno2_inicio", "turno2_fin");

  document.getElementById("form-horario")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.horarioLoaded || !state.horarioForm) {
      toast("No se pudo cargar el horario. Reintenta antes de guardar.", true);
      return;
    }
    const form = e.target;
    const bool = (name) => Boolean(form.elements[name]?.checked);
    if (!bool("turno1_activo") && !bool("turno2_activo")) {
      toast("Activa al menos un turno (1 o 2).", true);
      return;
    }
    const body = {
      habilitado: bool("habilitado"),
      lunes: bool("lunes"),
      martes: bool("martes"),
      miercoles: bool("miercoles"),
      jueves: bool("jueves"),
      viernes: bool("viernes"),
      sabado: bool("sabado"),
      domingo: bool("domingo"),
      turno1_activo: bool("turno1_activo"),
      turno1_inicio: form.elements.turno1_inicio.value || "12:00",
      turno1_fin: form.elements.turno1_fin.value || "15:45",
      turno2_activo: bool("turno2_activo"),
      turno2_inicio: form.elements.turno2_inicio.value || "18:00",
      turno2_fin: form.elements.turno2_fin.value || "22:45",
      texto_horario: form.elements.texto_horario.value.trim(),
      mensaje_cerrado: form.elements.mensaje_cerrado.value.trim(),
      tiempo_estimado_delivery: form.elements.tiempo_estimado_delivery.value.trim(),
      tiempo_estimado_retiro: form.elements.tiempo_estimado_retiro.value.trim(),
    };
    state.horarioSaving = true;
    state.horarioError = "";
    render();
    try {
      state.horarioForm = horarioFormFromApi(await api.guardarHorarioPedidos(body));
      state.horarioLoaded = true;
      toast("Horario guardado");
    } catch (err) {
      state.horarioError = err.message || "No se pudo guardar";
      toast(state.horarioError, true);
    } finally {
      state.horarioSaving = false;
      render();
    }
  });

  document.getElementById("carta-filtro")?.addEventListener("change", (e) => {
    state.cartaFiltro = e.target.value;
    render();
  });
  document.getElementById("carta-buscar")?.addEventListener("input", (e) => {
    state.cartaBusqueda = e.target.value;
    render();
    const input = document.getElementById("carta-buscar");
    if (input) {
      input.focus();
      const len = input.value.length;
      input.setSelectionRange(len, len);
    }
  });

  document.getElementById("btn-agregar-producto")?.addEventListener("click", () => {
    state.productoForm = emptyProductoForm();
    if (state.cartaFiltro !== "todas") state.productoForm.categoria = state.cartaFiltro;
    state.productoModalOpen = true;
    render();
    document.getElementById("prod-nombre")?.focus();
  });

  const cerrarModalProducto = () => {
    cerrarProductoModal();
    render();
  };
  document.getElementById("btn-cancelar-producto")?.addEventListener("click", cerrarModalProducto);
  document.getElementById("btn-cerrar-producto")?.addEventListener("click", cerrarModalProducto);
  document.getElementById("producto-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "producto-overlay") cerrarModalProducto();
  });

  document.getElementById("prod-categoria")?.addEventListener("change", (e) => {
    const ocultar = e.target.value !== "promociones";
    document.getElementById("promo-calendario").hidden = ocultar;
    document.getElementById("promo-composicion").hidden = ocultar;
    actualizarCamposExtra();
  });
  const actualizarCamposExtra = () => {
    const categoria = document.getElementById("prod-categoria").value;
    const nombre = document.getElementById("prod-nombre").value;
    document.getElementById("extra-inventario").hidden = !esExtraPorPeso(categoria, nombre);
  };
  document.getElementById("prod-nombre")?.addEventListener("input", actualizarCamposExtra);
  const gruposPromo = document.querySelector("[data-promo-grupos]");
  document.getElementById("agregar-promo-grupo")?.addEventListener("click", () => {
    gruposPromo.insertAdjacentHTML("beforeend", filaGrupoPromocion(state.productos));
  });
  gruposPromo?.addEventListener("click", (e) => {
    e.target.closest("[data-quitar-grupo]")?.closest("fieldset").remove();
  });
  document.getElementById("form-producto")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = {
      nombre: document.getElementById("prod-nombre").value.trim(),
      descripcion: document.getElementById("prod-descripcion").value.trim(),
      precio: Math.round(Number(document.getElementById("prod-precio").value)),
      categoria: document.getElementById("prod-categoria").value,
      estado: document.getElementById("prod-visible")?.checked
        ? "activo"
        : "inactivo",
    };
    if (esExtraPorPeso(body.categoria, body.nombre)) {
      const insumo = Number(document.getElementById("extra-insumo").value) || null;
      const gramos = document.getElementById("extra-gramos").value;
      if (gramos && (!insumo || !Number.isSafeInteger(Number(gramos)) || Number(gramos) <= 0)) {
        toast("Selecciona un insumo para guardar los gramos por porción.", true);
        return;
      }
      body.extra_insumo = insumo;
      body.extra_peso_kg = gramos ? (Number(gramos) / 1000).toFixed(3) : null;
    }
    if (body.categoria === "promociones") {
      body.promo_grupos = Array.from(gruposPromo.children, (grupo) => {
        const producto = Number(grupo.querySelector("[data-promo-producto-principal]").value);
        return {
          cantidad: Number(grupo.querySelector("[data-promo-cantidad]").value),
          productos: producto ? [producto] : [],
        };
      });
      if (!body.promo_grupos.length || body.promo_grupos.some((grupo) => !grupo.productos.length)) {
        toast("Selecciona un producto en cada fila de la promoción.", true);
        return;
      }
      body.promo_dias = [...document.querySelectorAll('[name="promo-dias"]:checked')]
        .map((input) => Number(input.value));
      body.promo_desde = document.getElementById("promo-desde").value || null;
      body.promo_hasta = document.getElementById("promo-hasta").value || null;
      body.promo_fin = document.getElementById("promo-fin").value || null;
      if (Boolean(body.promo_desde) !== Boolean(body.promo_hasta) ||
          (body.promo_desde && body.promo_desde >= body.promo_hasta)) {
        toast("Indica un inicio y un término posterior dentro del mismo día.", true);
        return;
      }
    }
    try {
      const imagen = document.getElementById("prod-imagen")?.files[0];
      if (imagen) {
        if (imagen.size > 1048576) throw new Error("La imagen debe pesar hasta 1 MB.");
        body.imagen = await new Promise((resolve, reject) => {
          const lector = new FileReader();
          lector.onload = () => resolve(lector.result);
          lector.onerror = () => reject(new Error("No se pudo leer la imagen."));
          lector.readAsDataURL(imagen);
        });
      } else if (document.getElementById("prod-quitar-imagen")?.checked) {
        body.imagen = "";
      }
      let pendienteReceta = null;
      if (state.productoForm?.id) {
        const actualizado = await api.actualizarProducto(state.productoForm.id, body);
        const aviso = actualizado?.inventario?.aviso || "";
        const desalineada = aviso.includes("Revisa la receta");
        toast(desalineada ? `Producto actualizado. ${aviso}` : "Producto actualizado", desalineada);
      } else {
        const creado = await api.crearProducto(body);
        if (body.estado === "activo" && creado?.estado === "inactivo") pendienteReceta = creado;
        else toast("Producto agregado");
      }
      cerrarProductoModal();
      state.productos = await api.productos();
      render();
      if (pendienteReceta) {
        // Un producto nuevo se activa cuando tiene receta: así cada venta descuenta inventario.
        state.activarTrasReceta = pendienteReceta.id;
        toast("Producto agregado. Agrega su receta: se activará al guardarla.");
        abrirReceta(pendienteReceta, document.createElement("button"));
      }
    } catch (err) {
      toast(err.message, true);
    }
  });

  document.querySelectorAll("[data-prod-menu]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const wrap = btn.closest(".kebab");
      const menu = wrap?.querySelector(".kebab-menu");
      const open = menu && !menu.hidden;
      document.querySelectorAll(".kebab-menu").forEach((el) => {
        el.hidden = true;
      });
      document.querySelectorAll("[data-prod-menu],[data-zona-menu]").forEach((el) => {
        el.setAttribute("aria-expanded", "false");
      });
      if (menu && !open) {
        menu.hidden = false;
        btn.setAttribute("aria-expanded", "true");
      }
    });
  });

  document.querySelectorAll("[data-receta-prod]").forEach((btn) => {
    btn.onclick = () => {
      const producto = state.productos.find((item) => String(item.id) === btn.dataset.recetaProd);
      if (producto) abrirReceta(producto, btn);
    };
  });

  document.querySelectorAll("[data-eliminar-prod]").forEach((btn) => {
    btn.onclick = async () => {
      const producto = state.productos.find((item) => String(item.id) === btn.dataset.eliminarProd);
      if (!producto || !confirm(`¿Eliminar «${producto.nombre}» de la venta? Su historial se conservará.`)) return;
      try {
        await api.eliminarProducto(producto.id);
        state.productos = await api.productos();
        render();
        toast("Producto retirado de la carta");
      } catch (err) {
        toast(err.message, true);
      }
    };
  });

  document.querySelectorAll("[data-editar-prod]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const p = state.productos.find((x) => String(x.id) === String(btn.dataset.editarProd));
      if (!p) return;
      state.productoForm = {
        id: p.id,
        nombre: p.nombre || "",
        descripcion: p.descripcion || "",
        precio: precioInputClp(p.precio),
        imagen: p.imagen || "",
        promo_dias: p.promo_dias,
        promo_desde: p.promo_desde,
        promo_hasta: p.promo_hasta,
        promo_fin: p.promo_fin,
        promo_grupos: p.promo_grupos,
        extra_insumo: p.extra_insumo,
        extra_peso_kg: p.extra_peso_kg,
        nombre_fijo: Boolean(p.nombre_fijo),
        categoria: p.categoria || "picoteo",
        estado: p.estado || "activo",
      };
      state.productoModalOpen = true;
      render();
    });
  });

  // --- Usuarios (solo administrador) ---
  const abrirModalUsuario = (modal) => {
    state.usuarioModal = modal;
    render();
    document.getElementById(modal.modo === "clave" ? "usuario-clave" : "usuario-username")?.focus();
  };
  const cerrarModalUsuario = () => {
    state.usuarioModal = null;
    render();
  };
  const buscarUsuario = (id) => (state.usuarios || []).find((u) => String(u.id) === String(id));

  document.getElementById("btn-agregar-usuario")?.addEventListener("click", () =>
    abrirModalUsuario({ modo: "crear", username: "", first_name: "", last_name: "", rol: "cajero" })
  );
  document.querySelectorAll("[data-editar-usuario]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const u = buscarUsuario(btn.dataset.editarUsuario);
      if (!u) return;
      abrirModalUsuario({
        modo: "editar", id: u.id, username: u.username, first_name: u.first_name || "",
        last_name: u.last_name || "", rol: u.rol, esYo: String(u.id) === String(state.user?.id),
      });
    });
  });
  document.querySelectorAll("[data-clave-usuario]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const u = buscarUsuario(btn.dataset.claveUsuario);
      if (u) abrirModalUsuario({ modo: "clave", id: u.id, username: u.username });
    });
  });
  document.getElementById("btn-cancelar-usuario")?.addEventListener("click", cerrarModalUsuario);
  document.getElementById("btn-cerrar-usuario")?.addEventListener("click", cerrarModalUsuario);
  document.getElementById("usuario-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "usuario-overlay") cerrarModalUsuario();
  });

  document.getElementById("form-usuario")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const m = state.usuarioModal;
    if (!m || m.guardando) return;
    const valor = (id) => document.getElementById(id)?.value ?? "";
    const datos = {
      username: valor("usuario-username").trim(),
      first_name: valor("usuario-nombre").trim(),
      last_name: valor("usuario-apellido").trim(),
      rol: valor("usuario-rol") || m.rol,
    };
    const clave = valor("usuario-clave");
    if (m.modo !== "editar" && clave !== valor("usuario-clave2")) {
      state.usuarioModal = { ...m, ...(m.modo === "clave" ? {} : datos), error: "Las contraseñas no coinciden." };
      render();
      return;
    }
    const datosModal = m.modo === "clave" ? {} : datos;
    state.usuarioModal = { ...m, ...datosModal, guardando: true, error: "" };
    render();
    try {
      if (m.modo === "crear") {
        await api.crearUsuario({ ...datos, password: clave });
        toast(`Usuario ${datos.username} creado`);
      } else if (m.modo === "editar") {
        const cambios = { username: datos.username, first_name: datos.first_name, last_name: datos.last_name };
        if (!m.esYo) cambios.rol = datos.rol;
        await api.actualizarUsuario(m.id, cambios);
        toast("Usuario actualizado");
      } else {
        await api.cambiarClaveUsuario(m.id, clave);
        toast(`Contraseña de ${m.username} actualizada`);
      }
      state.usuarioModal = null;
      state.usuarios = await api.usuarios();
    } catch (err) {
      state.usuarioModal = { ...state.usuarioModal, guardando: false, error: mensajeErrorApi(err) };
    }
    render();
  });

  document.querySelectorAll("[data-desactivar-usuario]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const u = buscarUsuario(btn.dataset.desactivarUsuario);
      if (!u) return;
      const decision = await elegirOpcion({
        titulo: `Desactivar a ${u.username}`,
        mensaje: "No podrá entrar al sistema. Sus ventas y cierres siguen guardados, y puedes volver a activarlo cuando quieras.",
        opciones: [{ valor: "si", clase: "btn-danger", texto: "Desactivar" }],
      });
      if (decision !== "si") return;
      try {
        await api.desactivarUsuario(u.id);
        state.usuarios = await api.usuarios();
        toast(`${u.username} desactivado`);
      } catch (err) {
        toast(mensajeErrorApi(err), true);
      }
      render();
    });
  });
  document.querySelectorAll("[data-activar-usuario]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const u = buscarUsuario(btn.dataset.activarUsuario);
      if (!u) return;
      try {
        await api.activarUsuario(u.id);
        state.usuarios = await api.usuarios();
        toast(`${u.username} activado`);
      } catch (err) {
        toast(mensajeErrorApi(err), true);
      }
      render();
    });
  });

  document.getElementById("btn-agregar-zona")?.addEventListener("click", () => {
    state.zonaForm = emptyZonaForm();
    state.zonaModalOpen = true;
    render();
    document.getElementById("zona-nombre")?.focus();
  });

  const cerrarModalZona = () => {
    cerrarZonaModal();
    render();
  };
  document.getElementById("btn-cancelar-zona")?.addEventListener("click", cerrarModalZona);
  document.getElementById("btn-cerrar-zona")?.addEventListener("click", cerrarModalZona);
  document.getElementById("zona-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "zona-overlay") cerrarModalZona();
  });

  if (!window.__zonaMenuOutside) {
    window.__zonaMenuOutside = true;
    document.addEventListener("click", () => {
      document.querySelectorAll(".kebab-menu").forEach((el) => {
        el.hidden = true;
      });
      document.querySelectorAll("[data-zona-menu]").forEach((el) => {
        el.setAttribute("aria-expanded", "false");
      });
    });
  }

  document.querySelectorAll("[data-zona-menu]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const wrap = btn.closest(".kebab");
      const menu = wrap?.querySelector(".kebab-menu");
      const willOpen = menu?.hidden !== false;
      document.querySelectorAll(".kebab-menu").forEach((el) => {
        el.hidden = true;
      });
      document.querySelectorAll("[data-zona-menu]").forEach((el) => {
        el.setAttribute("aria-expanded", "false");
      });
      if (willOpen && menu) {
        menu.hidden = false;
        btn.setAttribute("aria-expanded", "true");
      }
    });
  });

  document.querySelectorAll("[data-editar-zona]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const zona = state.zonas.find((z) => String(z.id) === String(btn.dataset.editarZona));
      if (!zona) return;
      state.zonaForm = {
        id: zona.id,
        nombre: zona.nombre || "",
        descripcion: zona.descripcion || "",
        precio: precioInputClp(zona.precio) || "0",
      };
      state.zonaModalOpen = true;
      render();
      document.getElementById("zona-nombre")?.focus();
    });
  });

  document.querySelectorAll("[data-eliminar-zona]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const zona = state.zonas.find((z) => String(z.id) === String(btn.dataset.eliminarZona));
      if (!confirm(`¿Eliminar la zona ${zona?.nombre || ""}?`)) return;
      try {
        await api.eliminarZonaDelivery(btn.dataset.eliminarZona);
        if (String(state.zonaForm?.id) === String(btn.dataset.eliminarZona)) {
          cerrarZonaModal();
        }
        await loadZonas();
        toast("Zona eliminada");
        render();
      } catch (err) {
        toast(err.message, true);
      }
    });
  });

  const categoriaNueva = document.getElementById("categoria-inv");
  categoriaNueva?.addEventListener("change", () => {
    const form = categoriaNueva.form;
    const salsa = categoriaNueva.value === "salsas_liquidas";
    const porVolumen = salsa || categoriaNueva.value === "bebestibles";
    form.querySelector("[data-inv-peso]").hidden = porVolumen;
    form.querySelector("[data-inv-bebida]").hidden = !porVolumen;
    form.querySelector("[data-inv-sabor]").hidden = !salsa;
    form.querySelector("[data-inv-producto]").hidden = salsa;
    form.querySelector("[data-inv-litros]").hidden = salsa;
    form.querySelector("[data-inv-unidad-label]").textContent = salsa ? "Porciones disponibles" : "Unidades";
    const campoNombre = form.querySelector("#nombre-inv");
    campoNombre.closest(".field").hidden = salsa;
    campoNombre.required = !salsa;
    const selector = form.querySelector("#producto-stock-inv");
    selector.innerHTML = '<option value="">Seleccionar producto</option>'
      + opcionesProductoStock(categoriaNueva.value);
  });

  const buscarInv = document.getElementById("buscar-inv");
  const filtrarInv = document.getElementById("filtrar-inv");
  const filtrarInventario = () => {
    const buscar = buscarInv.value.trim().toLocaleLowerCase("es-CL");
    const categoria = filtrarInv.value;
    let visibles = 0;
    document.querySelectorAll("[data-inv-categoria]").forEach((fila) => {
      fila.hidden = Boolean(categoria && categoria !== fila.dataset.invCategoria)
        || !fila.dataset.invNombre.toLocaleLowerCase("es-CL").includes(buscar);
      if (!fila.hidden) visibles++;
    });
    document.getElementById("inv-vacio").hidden = visibles > 0;
  };
  buscarInv?.addEventListener("input", filtrarInventario);
  filtrarInv?.addEventListener("change", filtrarInventario);

  // Preparación propia (categoría «Preparaciones propias»): no lleva existencia.
  document.getElementById("categoria-inv")?.addEventListener("change", (event) => {
    mostrarPesoSegunCategoria(event.target.form, event.target.value);
  });
  document.querySelectorAll("[data-compra-inv], [data-merma-inv]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.compraInv || btn.dataset.mermaInv);
      const fila = document.querySelector(`#tabla-existencias tr[data-inv-id="${id}"]`);
      if (fila?.classList.contains("is-dirty")) {
        toast("Primero guarda o descarta los cambios de este insumo.", true);
        return;
      }
      const item = state.inventario.find((x) => x.id === id);
      if (item) abrirMovimientoInventario(item, btn.dataset.compraInv ? "compra" : "merma");
    });
  });
  document.querySelectorAll("[data-porcion]").forEach((btn) => {
    btn.addEventListener("click", () => abrirPorcion(btn.dataset.porcion, btn));
  });
  document.querySelectorAll("[data-preparacion-inv]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = state.inventario.find((x) => x.id === Number(btn.dataset.preparacionInv));
      if (item) abrirPreparacion(item, btn);
    });
  });
  document.getElementById("form-filtro-mermas")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    state.mermasFiltro = {
      desde: document.getElementById("mermas-desde").value,
      hasta: document.getElementById("mermas-hasta").value,
    };
    await cargarMermas();
    render();
    document.getElementById("historial-mermas")?.scrollIntoView();
  });

  document.getElementById("form-agregar-inv")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api.agregarInventario(datosInventario());
      state.inventario = await api.inventario();
      toast("Insumo agregado al inventario");
      render();
    } catch (err) {
      toast(err.message, true);
    }
  });

  // Cambios en varias filas: se marcan y se guardan todos juntos con un solo botón.
  const tablaExistencias = document.getElementById("tabla-existencias");
  const marcarFila = (event) => {
    const fila = event.target.closest("tr[data-inv-id]");
    if (!fila) return;
    fila.classList.add("is-dirty");
    if (event.target.id?.startsWith("categoria-inv-")) mostrarPesoSegunCategoria(fila, event.target.value);
    actualizarBarraInventario();
  };
  tablaExistencias?.addEventListener("input", marcarFila);
  tablaExistencias?.addEventListener("change", marcarFila);
  actualizarBarraInventario();

  document.getElementById("btn-descartar-inv")?.addEventListener("click", () => {
    document.querySelectorAll("#tabla-existencias tr.is-dirty").forEach((fila) => fila.classList.remove("is-dirty"));
    render();
  });

  document.getElementById("btn-guardar-inv")?.addEventListener("click", async (event) => {
    const boton = event.currentTarget;
    const filas = [...document.querySelectorAll("#tabla-existencias tr.is-dirty")];
    if (!filas.length) return;
    boton.disabled = true;
    const errores = [];
    for (const fila of filas) {
      const id = fila.dataset.invId;
      fila.classList.remove("has-error");
      try {
        await api.patchInventario(id, datosInventario(id));
        fila.classList.remove("is-dirty");
      } catch (err) {
        fila.classList.add("has-error");
        errores.push(`${fila.dataset.invNombre}: ${err.message}`);
      }
    }
    try {
      state.inventario = await api.inventario();
      await refreshAlertasStock();
    } catch (err) {
      errores.push(err.message);
    }
    // render() conserva las filas que no se pudieron guardar, con lo que se escribió.
    render();
    if (errores.length) {
      toast(`No se guardaron ${errores.length} fila(s). ${errores[0]}`, true);
    } else {
      toast(filas.length === 1 ? "Cambio guardado" : `${filas.length} cambios guardados`);
    }
  });

  document.querySelectorAll("[data-quitar-inv]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("¿Quitar este insumo del inventario?")) return;
      try {
        await api.quitarInventario(btn.dataset.quitarInv);
        state.inventario = await api.inventario();
        toast("Quitado del inventario");
        render();
      } catch (err) {
        toast(err.message, true);
      }
    });
  });

  document.getElementById("btn-preview-caja")?.addEventListener("click", async () => {
    try {
      state.cajaPreview = await api.cajaPreview();
      render();
    } catch (e) {
      toast(e.message, true);
    }
  });

  document.getElementById("form-abrir-turno")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fondo = Number(document.getElementById("turno-fondo").value);
    const obs = document.getElementById("turno-apertura-obs").value.trim();
    if (!Number.isFinite(fondo) || fondo < 0) {
      toast("Ingresa el fondo inicial (0 o más)", true);
      return;
    }
    try {
      const turno = await api.abrirTurno(fondo, obs);
      state.turnoActual = turno;
      state.cajaPreview = await api.cajaPreview();
      toast(`Turno ${turno.numero} abierto con fondo ${money(fondo)}`);
      render();
    } catch (err) {
      toast(err.message, true);
    }
  });

  document.getElementById("form-cerrar-turno")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const t = state.turnoActual;
    if (!t) return;
    const contado = Number(document.getElementById("turno-contado").value);
    const obs = document.getElementById("turno-cierre-obs").value.trim();
    if (!Number.isFinite(contado) || contado < 0) {
      toast("Ingresa el efectivo contado (0 o más)", true);
      return;
    }
    if (!confirm(`¿Cerrar el turno ${t.numero} con ${money(contado)} contados?`)) return;
    try {
      const cerrado = await api.cerrarTurno(t.id, contado, obs);
      state.turnoActual = null;
      state.cajaPreview = await api.cajaPreview();
      const d = Number(cerrado?.resumen?.diferencia || 0);
      toast(
        d === 0
          ? `Turno ${cerrado.numero} cerrado. La caja cuadra.`
          : `Turno ${cerrado.numero} cerrado. Diferencia: ${money(d)}`,
        d !== 0
      );
      render();
    } catch (err) {
      toast(err.message, true);
    }
  });

    document.getElementById("btn-cerrar-caja")?.addEventListener("click", async () => {
    const fecha = state.cajaPreview?.fecha || fechaLocalHoy();

    try {
      await api.cerrarCaja(fecha);
      state.cajaCerrada = await api.cajaPreview(fecha);
      toast(`Caja cerrada: ${formatFecha(fecha)}`);
      state.cajaPreview = await api.cajaPreview(fecha);
      render();
    } catch (e) {
      toast(e.message, true);
    }
  });

  document.getElementById("form-egreso")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const monto = Number(document.getElementById("egreso-monto").value);
    const descripcion = document.getElementById("egreso-descripcion").value.trim();

    if (!Number.isFinite(monto) || monto <= 0) {
      toast("Ingresa un monto mayor a 0", true);
      return;
    }
    if (!descripcion) {
      toast("Indica el motivo del egreso", true);
      return;
    }
    const disponible = Number(state.efectivoCaja?.efectivo_en_caja ?? 0);
    if (monto > disponible) {
      toast(`No hay suficiente efectivo en caja (disponible ${money(disponible)})`, true);
      return;
    }

    try {
      await api.crearEgreso({ monto, descripcion });
      await loadEgresos();
      toast(`Egreso registrado: ${money(monto)}`);
      render();
    } catch (err) {
      toast(err.message, true);
    }
  });

  document.getElementById("form-gasto")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const valor = (id) => document.getElementById(id).value.trim();
    const monto = Number(valor("gasto-monto"));
    const body = {
      fecha: valor("gasto-fecha"),
      tipo: valor("gasto-tipo"),
      categoria: valor("gasto-categoria"),
      descripcion: valor("gasto-descripcion"),
      monto,
      medio_pago: valor("gasto-medio"),
      proveedor: valor("gasto-proveedor"),
      documento: valor("gasto-documento"),
    };

    if (!body.fecha) {
      toast("Indica la fecha", true);
      return;
    }
    if (!Number.isFinite(monto) || monto <= 0) {
      toast("Ingresa un monto mayor a 0", true);
      return;
    }
    if (!body.descripcion) {
      toast("Describe el costo o gasto", true);
      return;
    }

    try {
      await api.crearGasto(body);
      const { desde, hasta } = rangoGastos();
      if (body.fecha < desde || body.fecha > hasta) {
        if (state.gastosPeriodo === "rango") {
          state.gastosDesde = body.fecha < desde ? body.fecha : desde;
          state.gastosHasta = body.fecha > hasta ? body.fecha : hasta;
        } else {
          state.gastosRef = body.fecha;
        }
      }
      await loadGastos();
      toast(`Registrado: ${money(monto)}`);
      render();
    } catch (err) {
      toast(err.message, true);
    }
  });

  document.querySelectorAll("[data-anular-gasto]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("¿Anular este registro?")) return;
      try {
        await api.anularGasto(btn.dataset.anularGasto);
        await loadGastos();
        toast("Registro anulado");
        render();
      } catch (err) {
        toast(err.message, true);
      }
    });
  });

  const recargarGastos = async () => {
    try {
      await loadGastos();
    } catch (err) {
      toast(err.message, true);
    }
    render();
  };

  document.querySelectorAll("[data-gastos-periodo]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nuevo = btn.dataset.gastosPeriodo;
      if (nuevo === "rango" && state.gastosPeriodo !== "rango") {
        const actual = rangoGastos();
        state.gastosDesde = actual.desde;
        state.gastosHasta = actual.hasta;
      }
      state.gastosPeriodo = nuevo;
      recargarGastos();
    });
  });

  document.getElementById("btn-gastos-ant")?.addEventListener("click", () => {
    moverPeriodoGastos(-1);
    recargarGastos();
  });

  document.getElementById("btn-gastos-sig")?.addEventListener("click", () => {
    moverPeriodoGastos(1);
    recargarGastos();
  });

  document.getElementById("btn-gastos-hoy")?.addEventListener("click", () => {
    state.gastosRef = fechaLocalHoy();
    recargarGastos();
  });

  document.getElementById("btn-gastos-aplicar-rango")?.addEventListener("click", () => {
    const desde = document.getElementById("gastos-desde").value;
    const hasta = document.getElementById("gastos-hasta").value;
    if (!desde || !hasta) {
      toast("Elige las dos fechas", true);
      return;
    }
    if (desde > hasta) {
      toast("La fecha 'desde' debe ser anterior a 'hasta'", true);
      return;
    }
    state.gastosDesde = desde;
    state.gastosHasta = hasta;
    recargarGastos();
  });

  document.querySelectorAll("[data-filtro-gasto]").forEach((sel) => {
    sel.addEventListener("change", () => {
      state.gastosFiltro = {
        ...state.gastosFiltro,
        [sel.dataset.filtroGasto]: sel.value,
      };
      recargarGastos();
    });
  });

  document.getElementById("btn-gastos-limpiar-filtros")?.addEventListener("click", () => {
    state.gastosFiltro = { tipo: "", categoria: "", medio_pago: "" };
    recargarGastos();
  });

  document.querySelectorAll("[data-anular-egreso]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("¿Anular este egreso? El monto vuelve a sumarse al efectivo en caja.")) return;
      try {
        await api.anularEgreso(btn.dataset.anularEgreso);
        await loadEgresos();
        toast("Egreso anulado");
        render();
      } catch (err) {
        toast(err.message, true);
      }
    });
  });

  document.getElementById("btn-imprimir-cierre")?.addEventListener("click", () => {
    if (!state.cajaCerrada) return;

    const ok = imprimirCierreCaja(state.cajaCerrada);

    if (!ok) {
      toast("Permite ventanas emergentes para imprimir el cierre", true);
    }
  });
}

async function cobrar() {
  const vencidas = promocionesVencidas(state.cart, state.productos);
  if (vencidas.length) {
    state.cart = state.cart.filter((linea) => !vencidas.includes(linea));
    render();
    toast("Se retiraron las promociones vencidas. Revisa el pedido antes de cobrar.", true);
    return;
  }
  if (!state.cart.length) {
    toast("Agrega al menos un producto para enviar el pedido", true);
    return;
  }

  // Con internet, solo se cobra con un turno abierto. Sin internet se permite
  // cobrar (la venta queda en el navegador y se sincroniza después).
  if (state.online) {
    await refreshTurno();
    if (!state.turnoActual) {
      toast("No hay turno abierto. La administradora debe abrir el turno en Caja.", true);
      render();
      return;
    }
  }

  if (state.tipo_entrega === "delivery") {
    if (state.online) {
      await loadZonas();
      if (state.zonasError) {
        toast(state.zonasError, true);
        return;
      }
      const vista = zonaSeleccionada();
      const precioVisto = Number(state.cobro_delivery) || 0;
      const vigente = zonasActivas().find((z) => String(z.id) === String(vista?.id));
      if (!vigente) {
        state.zona_delivery_id = null;
        state.cobro_delivery = 0;
        toast("Esa zona ya no está. Elige otra.", true);
        render();
        return;
      }
      aplicarZona(vigente.id);
      if ((Number(vigente.precio) || 0) !== precioVisto) {
        toast(`El delivery ahora es ${money(vigente.precio)}. Revisa el total y cobra de nuevo.`, true);
        render();
        return;
      }
    }
    const zona = zonaSeleccionada();
    if (!zona) {
      toast("Elige una zona de delivery.", true);
      return;
    }
    const dir = (state.direccion_delivery || "").trim();
    if (!dir) {
      toast("Indica la dirección de delivery", true);
      document.getElementById("direccion_delivery")?.focus();
      return;
    }
    state.direccion_delivery = dir;
  }

  

  // El campo de descuento se guarda al salir de la casilla; se relee por si
  // la cajera presionó Cobrar sin salir de ella.
  const inputDescuento = document.getElementById("descuento");
  if (inputDescuento) {
    const valor = Math.round(Number(inputDescuento.value) || 0);
    state.descuento = valor > 0 ? valor : 0;
  }
  if (cartDescuento() > 0 && cartDescuento() >= cartSubtotal()) {
    toast(`El descuento debe ser menor que el total de los productos (${money(cartSubtotal())})`, true);
    render();
    return;
  }

  const notaParts = [];
  if (state.tipo_entrega === "delivery") {
    const zona = zonaSeleccionada();
    if (zona) {
      const cobertura = zona.descripcion ? ` (${zona.descripcion})` : "";
      notaParts.push(`Zona: ${zona.nombre}${cobertura}`);
    }
  }
  if (state.tipo_entrega === "delivery" && state.direccion_delivery.trim()) {
    notaParts.push(`Dirección: ${state.direccion_delivery.trim()}`);
  }
  if ((state.nota_pedido || "").trim()) {
    notaParts.push(state.nota_pedido.trim());
  }
  const notasPedido = notaParts.join(" || ");
  const pagaConMonto = Number(state.paga_con) || 0;
  const vueltoCalculado = Math.max(0, pagaConMonto - cartTotal());
  const inputCliente = document.getElementById("cliente_nombre");
  if (inputCliente) {
    state.cliente_nombre = inputCliente.value.trim();
  }
  const totalVenta = cartTotal();
  let pagos = [];

if (state.metodo_pago === "mixto") {
  pagos = Object.entries(state.pago_mixto)
    .map(([metodo, monto]) => ({
      metodo,
      monto: Number(monto) || 0,
    }))
    .filter((pago) => pago.monto > 0);

  const totalPagos = pagos.reduce(
    (total, pago) => total + pago.monto,
    0
  );

  if (pagos.length < 2) {
    toast("El pago mixto debe usar al menos dos medios de pago", true);
    return;
  }

  if (totalPagos !== totalVenta) {
    toast(
      `Los pagos suman ${money(totalPagos)} y la venta total es ${money(totalVenta)}`,
      true
    );
    return;
  }
} else {
  pagos = [
    {
      metodo: state.metodo_pago,
      monto: totalVenta,
    },
  ];
}
// Abrir ventanas de impresión solo después de validar el pago
  const ventanasPrint = prepararVentanasImpresion();

  const payload = {
    client_uuid: crypto.randomUUID(),
    fecha_hora: new Date().toISOString(),
    cajero_id: state.user?.id ?? null,
    metodo_pago:
      state.metodo_pago === "debito" || state.metodo_pago === "credito"
        ? "tarjeta"
        : state.metodo_pago === "mixto"
          ? "efectivo"
          : state.metodo_pago,
    paga_con: state.metodo_pago === "Efectivo" || state.metodo_pago === "efectivo" ? pagaConMonto : cartTotal(),
    vuelto: state.metodo_pago === "Efectivo" || state.metodo_pago === "efectivo" ? vueltoCalculado : 0,
    pagos: pagos.map((pago) => ({
      metodo: pago.metodo,
      monto: String(pago.monto),
    })),
    tipo_entrega: state.tipo_entrega,
    cliente_nombre: state.cliente_nombre || document.getElementById('cliente_nombre')?.value || "",
    cobro_delivery: state.tipo_entrega === "delivery" ? String(state.cobro_delivery || 0) : "0",
    descuento: String(cartDescuento()),
    zona_delivery: state.tipo_entrega === "delivery" ? zonaSeleccionada()?.id ?? null : null,
    detalles: state.cart.flatMap((l) => {
      let notas = "";
      if (l.rolls?.length) {
        notas = l.rolls
          .map((r) => {
            const base = r.label || `${r.env}`;
            return r.quitados?.length ? `${base}` : base;
          })
          .join(" | ");
        if (l.rolls_quitados?.length) {
          notas += ` || Cambios: ${l.rolls_quitados.join(" ; ")}`;
        }
      }
      if (l.shawarma) {
        notas = l.shawarma;
      }
      if (l.rollArmado) {
        notas = l.rollArmado;
      }
      if (l.gohanArmado) {
        notas = l.gohanArmado;
      }
      if (l.nota) {
        notas = notas ? `${notas} || ${l.nota}` : l.nota;
      }
      const rows = [
        {
          producto: l.producto,
          cantidad: l.cantidad,
          nombre: l.nombre,
          precio: l.precioBase != null ? l.precioBase : l.precio,
          notas,
          seleccion_receta: l.seleccion_receta || {},
          rolls: l.rolls || [],
          rolls_quitados: l.rolls_quitados || [],
        },
      ];
      rows.push(...detallesAdicionalesShawarma(l));
      const extrasSalsaRoll = Number(l.extrasSalsaRoll) || 0;
      if (extrasSalsaRoll > 0) {
        const salsaId = idSalsaExtra();
        if (salsaId) {
          rows.push(...(l.salsas || []).map((sabor) => ({
            producto: salsaId,
            cantidad: l.cantidad,
            seleccion_receta: { sabor_extra: sabor },
            nombre: "Salsa extra",
            precio: PRECIO_SALSA_EXTRA_ROLL,
            notas: `Salsas de ${l.nombre}: ${sabor}`,
            rolls: [],
            rolls_quitados: [],
          })));
        }
      }
      for (const t of l.toppingsDetalle || []) {
        rows.push({
          producto: t.id,
          cantidad: l.cantidad,
          nombre: t.nombre,
          precio: t.precio,
          notas: `Topping ${t.label} en Arma tu Roll`,
          rolls: [],
          rolls_quitados: [],
        });
      }
      const extrasFuray = Number(l.extrasFuray) || 0;
      if (extrasFuray > 0 && l.furayProductoId) {
        rows.push({
          producto: l.furayProductoId,
          cantidad: extrasFuray * l.cantidad,
          nombre: NOMBRE_FURAY,
          precio: l.furayPrecio,
          notas: `Furay en Arma tu Gohan`,
          rolls: [],
          rolls_quitados: [],
        });
      }
      const extrasPalta = Number(l.extrasPalta) || 0;
      if (extrasPalta > 0) {
        const paltaId = idPaltaExtra();
        if (paltaId) {
          rows.push({
            producto: paltaId,
            cantidad: extrasPalta * l.cantidad,
            nombre: "Palta extra",
            precio: PRECIO_PALTA_EXTRA,
            notas: `Palta extra en ${l.nombre}`,
            rolls: [],
            rolls_quitados: [],
          });
        }
      }
      return rows;
    }),
    total_local: cartTotal(),
    notas: notasPedido,
  };

  try {
    let ventaApi = null;
    let offline = false;

    if (state.online) {
      try {
        ventaApi = await api.crearVenta({
          client_uuid: payload.client_uuid,
          metodo_pago: payload.metodo_pago,
          pagos: payload.pagos,
          tipo_entrega: payload.tipo_entrega,
          cobro_delivery: payload.cobro_delivery,
          zona_delivery: payload.zona_delivery,
          descuento: payload.descuento,
          notas: payload.notas,
          detalles: payload.detalles.map((d) => ({
            producto: d.producto,
            cantidad: d.cantidad,
            notas: d.notas || "",
            seleccion_receta: d.seleccion_receta || {},
          })),
        });
      } catch (e) {
        // Solo encolar si no hay respuesta del servidor (red). 4xx = rechazo real.
        const status = e?.status;
        if (status && status >= 400 && status < 500) {
          cerrarVentanasImpresion(ventanasPrint);
          toast(e.message || "El servidor rechazó la venta", true);
          return;
        }
        await savePendingSale(payload);
        await refreshPending();
        offline = true;
        toast("Sin respuesta del servidor: venta guardada offline", true);
      }
    } else {
      await savePendingSale(payload);
      await refreshPending();
      offline = true;
      toast("Sin internet: venta guardada en este dispositivo");
    }

    state.cart = [];
    state.cartOpen = false;
    state.nota_pedido = "";
    state.direccion_delivery = "";
    state.descuento = 0;
    
    const datosVenta = {
      ...payload,
      ...(ventaApi || {}),
      cliente_nombre: payload.cliente_nombre || payload.cliente || (ventaApi && ventaApi.cliente_nombre) || ""
    };

    state.postCobro = normalizarVentaParaTicket(ventaApi || payload, {
  offline,
  cajero: state.user?.username,
});

// LÍNEA ÚNICA Y SEGURA: inyecta el cliente directamente si no venía en la respuesta
if (state.postCobro) {
  state.postCobro.cliente_nombre = payload.cliente_nombre || payload.cliente || state.cliente_nombre || "";
}

if (!offline) toast("Venta registrada");

const okPrint = imprimirTicketYCocina(state.postCobro, ventanasPrint);
if (!okPrint) {
  toast("Permite ventanas emergentes para imprimir ticket y cocina", true);
}

if (state.online && !offline) {
  try {
    await loadProductos();
  } catch {
    /* ignore */
  }
}
render();
  } catch (e) {
    cerrarVentanasImpresion(ventanasPrint);
    toast(e.message || "No se pudo cobrar", true);
  }
}

function imprimirCierreCaja(cierre) {
  if (!cierre) return false;

  const nombreMetodo = (metodo) => {
    const nombres = {
      efectivo: "Efectivo",
      debito: "Débito",
      credito: "Crédito",
      transferencia: "Transferencia",
      webpay: "Webpay",
      tarjeta: "Tarjeta",
    };

    return nombres[metodo] || metodo;
  };

  const movimientos = (cierre.movimientos || [])
    .map((mov) => {
      const pagos = (mov.pagos || [])
        .map(
          (pago) =>
            `${nombreMetodo(pago.metodo)} ${money(pago.monto)}`
        )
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
          body {
            font-family: system-ui, sans-serif;
            padding: 32px;
            color: #111;
          }

          h1 {
            margin-bottom: 4px;
          }

          .subtitulo {
            margin-top: 0;
            color: #555;
          }

          .estado {
            display: inline-block;
            margin: 12px 0 20px;
            padding: 6px 12px;
            border: 2px solid #111;
            border-radius: 20px;
            font-weight: 700;
          }

          .resumen {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 8px 24px;
            margin: 16px 0 28px;
          }

          .total {
            font-size: 18px;
            font-weight: 800;
          }

          table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 12px;
          }

          th,
          td {
            padding: 8px 6px;
            border-bottom: 1px solid #ccc;
            text-align: left;
            font-size: 13px;
          }

          th {
            font-weight: 700;
          }

          .numero {
            text-align: right;
            font-weight: 700;
          }

          @media print {
            body {
              padding: 0;
            }
          }
        </style>
      </head>

      <body>
        <h1>El Tenedor — Cierre de caja</h1>

        <p class="subtitulo">
          Fecha: <strong>${escapeHtml(formatFecha(cierre.fecha))}</strong>
        </p>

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
          <div class="total">
            Total: ${money(cierre.total_general)}
          </div>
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
            ${
              movimientos ||
              `
                <tr>
                  <td colspan="5">
                    No hubo movimientos durante el día.
                  </td>
                </tr>
              `
            }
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
            ${filasEgresosCaja(cierre.egresos) ||
              `<tr><td colspan="4">No hubo egresos durante el día.</td></tr>`}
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

function imprimirReporteDiario(r) {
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
        * {
          box-sizing: border-box;
        }

        body {
          font-family: Arial, Helvetica, sans-serif;
          color: #222;
          margin: 0;
          padding: 28px;
          background: #fff;
        }

        .reporte {
          max-width: 760px;
          margin: 0 auto;
        }

        .header {
          border-bottom: 2px solid #222;
          padding-bottom: 14px;
          margin-bottom: 20px;
        }

        .marca {
          font-size: 24px;
          font-weight: 800;
          margin: 0;
        }

        .subtitulo {
          margin: 4px 0 0;
          color: #666;
          font-size: 13px;
        }

        .fecha {
          margin-top: 10px;
          font-size: 14px;
        }

        h2 {
          font-size: 15px;
          margin: 22px 0 10px;
          text-transform: uppercase;
          letter-spacing: .5px;
        }

        .resumen {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 10px;
        }

        .dato {
          border: 1px solid #ddd;
          border-radius: 8px;
          padding: 10px 12px;
        }

        .dato-label {
          color: #666;
          font-size: 11px;
          text-transform: uppercase;
          margin-bottom: 4px;
        }

        .dato-valor {
          font-size: 17px;
          font-weight: 700;
        }

        .pagos {
          display: grid;
          grid-template-columns: repeat(5, 1fr);
          gap: 8px;
        }

        .pago {
          border: 1px solid #ddd;
          border-radius: 7px;
          padding: 9px;
          font-size: 12px;
        }

        .pago strong {
          display: block;
          margin-top: 4px;
          font-size: 14px;
        }

        .entregas {
          display: flex;
          gap: 30px;
          border: 1px solid #ddd;
          border-radius: 8px;
          padding: 10px 12px;
          font-size: 13px;
        }

        table {
          width: 100%;
          border-collapse: collapse;
          margin-top: 8px;
        }

        th {
          background: #f4f4f4;
          font-size: 12px;
          text-transform: uppercase;
          text-align: left;
          padding: 9px 8px;
          border-bottom: 1px solid #ccc;
        }

        td {
          font-size: 13px;
          padding: 9px 8px;
          border-bottom: 1px solid #e5e5e5;
        }

        .center {
          text-align: center;
        }

        .right {
          text-align: right;
        }

        .footer {
          margin-top: 28px;
          padding-top: 12px;
          border-top: 1px solid #ddd;
          text-align: center;
          color: #777;
          font-size: 11px;
        }

        @media print {
          body {
            padding: 0;
          }

          .reporte {
            max-width: none;
          }
        }
      </style>
    </head>

    <body>
      <main class="reporte">

        <header class="header">
          <p class="marca">el Tenedor</p>
          <p class="subtitulo">Reporte diario de ventas</p>
          <div class="fecha">
            <strong>Fecha:</strong> ${escapeHtml(fecha)}
          </div>
        </header>

        <h2>Resumen del día</h2>

        <div class="resumen">
          <div class="dato">
            <div class="dato-label">Ventas</div>
            <div class="dato-valor">${r.cantidad_ventas}</div>
          </div>

          <div class="dato">
            <div class="dato-label">Anuladas</div>
            <div class="dato-valor">${r.cantidad_anuladas}</div>
          </div>

          <div class="dato">
            <div class="dato-label">Total del día</div>
            <div class="dato-valor">${money(r.total_general)}</div>
          </div>
        </div>

        <h2>Medios de pago</h2>

        <div class="pagos">
          <div class="pago">
            Efectivo
            <strong>${money(r.total_efectivo)}</strong>
          </div>

          <div class="pago">
            Débito
            <strong>${money(r.total_debito)}</strong>
          </div>

          <div class="pago">
            Crédito
            <strong>${money(r.total_credito)}</strong>
          </div>

          <div class="pago">
            Transferencia
            <strong>${money(r.total_transferencias)}</strong>
          </div>

          <div class="pago">
            Webpay
            <strong>${money(r.total_webpay)}</strong>
          </div>
        </div>

        <h2>Entregas</h2>

        <div class="entregas">
          <span>
            Retiro:
            <strong>${r.por_entrega?.retiro ?? 0}</strong>
          </span>

          <span>
            Delivery:
            <strong>${r.por_entrega?.delivery ?? 0}</strong>
          </span>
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
            ${
              rows ||
              `
                <tr>
                  <td colspan="3">Sin ventas registradas ese día.</td>
                </tr>
              `
            }
          </tbody>
        </table>

        <div class="footer">
          Reporte generado por el sistema de gestión de el Tenedor.
        </div>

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

bootstrap();

setInterval(() => {
  if (state.view !== "pos" || document.hidden || !state.user) return;
  const ahora = new Date();
  document.querySelectorAll("[data-promocion]").forEach((tarjeta) => {
    const producto = state.productos.find((p) => String(p.id) === tarjeta.dataset.promocion);
    tarjeta.hidden = !producto || !promocionVigente(producto, ahora);
  });
}, 1000);

if ("serviceWorker" in navigator && import.meta.env.PROD) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}