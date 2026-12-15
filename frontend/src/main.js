import { abrirComposicionPromocion, filaGrupoPromocion } from "./promociones-composicion.js";
import { notaIngredientesOmitidos, renderIngredientesOpcionales, vincularIngredientesOpcionales } from "./dom.js";
import "./style.css";
import {
  api,
  clearSession,
  getTokens,
  login,
  logout,
  register,
  setCachedUser,
} from "./api.js";
import { countPendingSales, savePendingSale } from "./db.js";
import { escapeHtml } from "./dom.js";
import { confirmarAccion } from "./shared/confirm.js";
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
  PRECIO_SALSA_EXTRA_ROLL,
  SALSAS_ROLL,
  SABORES_SALSA_INVENTARIO,
  emptySalsasRollState,
  envolturasDisponibles,
  esProductoOcultoRoll,
  esProductoEnvolturaRoll,
  labelRollArmado,
  seleccionRecetaRoll,
  opcionesRecetaRoll,
  rollConfigCompleta,
  salsasSeleccionadasRoll,
  tarjetaArmaTuRoll,
} from "./rolls.js";
import {
  NOMBRE_FURAY,
  emptyGohanConfig,
  esGohan,
  esProductoOcultoGohan,
  gohanConfigCompleta,
  labelGohanArmado,
  seleccionRecetaGohan,
  componentesRecetaGohan,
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
import {
  fechaLocalHoy,
  formatFecha,
  money,
  precioInputClp,
  precioModalHeader,
} from "./shared/format.js";
import {
  CATEGORIAS_POS as CATEGORIAS,
  CATEGORIAS_PRODUCTO,
  PRECIO_PALTA_EXTRA,
  cartItemsCount as calcularCartItemsCount,
  cartSubtotal as calcularCartSubtotal,
  idPaltaExtra as buscarIdPaltaExtra,
  idSalsaExtra as buscarIdSalsaExtra,
  labelCategoria,
  zonaPorId,
} from "./shared/catalogo.js";
import {
  createEmptyRollConfig,
  renderRollOptionBlocks,
  rollModalSnapshot as crearRollModalSnapshot,
  syncRollChips,
} from "./shared/modal-roll.js";
import {
  gohanModalSnapshot as crearGohanModalSnapshot,
  renderGohanOptionBlocks,
  syncGohanChips,
} from "./shared/modal-gohan.js";
import {
  beepNuevoPedido,
  brandLockup,
  elegirDestinoAnulacion,
  elegirOpcion,
  emptyProductoForm,
  emptyZonaForm,
  state,
  toast,
} from "./state.js";
import {
  renderPostCobroModal,
  renderVentas,
  textoAvisoInventario,
} from "./views/ventas.js";
import { imprimirReporteDiario, renderReportes } from "./views/reportes.js";
import {
  cerrarZonaModal,
  horarioFormFromApi,
  loadHorario,
  renderDelivery,
  renderHorario,
} from "./views/delivery.js";
import {
  loadEgresos,
  loadGastos,
  moverPeriodoGastos,
  rangoGastos,
  renderEgresos,
  renderGastos,
} from "./views/gastos.js";
import { imprimirCierreCaja, renderCaja } from "./views/caja.js";
import { bindUsuarios, renderUsuarios } from "./views/usuarios.js";

const app = document.getElementById("app");

function zonasActivas() {
  return state.zonas || [];
}

function zonaSeleccionada() {
  return zonaPorId(zonasActivas(), state.zona_delivery_id);
}

function aplicarZona(id) {
  const zona = zonaPorId(zonasActivas(), id);
  if (!zona) {
    state.zona_delivery_id = null;
    state.cobro_delivery = 0;
    return null;
  }
  state.zona_delivery_id = zona.id;
  state.cobro_delivery = Number(zona.precio) || 0;
  return zona;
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

/** Actualiza totales del carrito al tipear el descuento (sin re-render completo). */
function refrescarTotalesDescuento() {
  const d = cartDescuento();
  const subtotalConDelivery =
    cartSubtotal() + (state.tipo_entrega === "delivery" ? Number(state.cobro_delivery) || 0 : 0);
  const lineSub = document.getElementById("cart-descuento-line");
  const lineDesc = document.getElementById("cart-descuento-monto-line");
  const err = document.getElementById("cart-descuento-error");
  const totalEl = document.getElementById("cart-total-val");
  const subVal = document.getElementById("cart-subtotal-val");
  const descVal = document.getElementById("cart-descuento-val");
  if (lineSub) lineSub.style.display = d > 0 ? "" : "none";
  if (lineDesc) lineDesc.style.display = d > 0 ? "" : "none";
  if (subVal) subVal.textContent = money(subtotalConDelivery);
  if (descVal) descVal.textContent = `− ${money(d)}`;
  if (err) {
    const invalido = d > 0 && d >= cartSubtotal();
    err.style.display = invalido ? "" : "none";
    if (invalido) {
      err.textContent = `El descuento debe ser menor que el total de los productos (${money(cartSubtotal())}).`;
    }
  }
  if (totalEl) totalEl.textContent = money(cartTotal());
  const vueltoEl = document.getElementById("vuelto-display");
  if (vueltoEl && (state.metodo_pago === "Efectivo" || state.metodo_pago === "efectivo")) {
    const pagaCon = Number(state.paga_con) || 0;
    const total = cartTotal();
    vueltoEl.textContent = money(Math.max(0, pagaCon - total));
    vueltoEl.style.color = pagaCon < total ? "#d9534f" : "#2e7d32";
  }
}

/** Valor de los productos del carrito, sin delivery ni descuento. */
function cartSubtotal() {
  return calcularCartSubtotal(state.cart);
}

/** Descuento vigente en pesos (0 si no hay, no es válido o el usuario no es administrador). */
function cartDescuento() {
  if (state.user?.rol !== "administrador") return 0;
  const d = Math.round(Number(state.descuento) || 0);
  return d > 0 ? d : 0;
}

function cartTotal() {
  const delivery =
    state.tipo_entrega === "delivery" ? Number(state.cobro_delivery) || 0 : 0;
  return Math.max(0, cartSubtotal() + delivery - cartDescuento());
}

function idSalsaExtra() {
  return buscarIdSalsaExtra(state.productos);
}

function idPaltaExtra() {
  return buscarIdPaltaExtra(state.productos);
}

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
        ${isAdmin ? `<button data-view="gastos" class="${state.view === "gastos" ? "active" : ""}">Costos y gastos</button>` : ""}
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
  return calcularCartItemsCount(state.cart);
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
      ${
        state.user?.rol === "administrador"
          ? `<div class="field">
        <label for="descuento">Descuento ($)</label>
        <input
          id="descuento"
          type="number"
          min="0"
          step="1"
          inputmode="numeric"
          placeholder="Ej. 1000 (sin puntos)"
          value="${cartDescuento() || ""}"
        />
      </div>`
          : ""
      }
      <div id="cart-descuento-line" class="cart-total" style="font-weight:600;${cartDescuento() > 0 ? "" : "display:none"}"><span>Subtotal</span><span id="cart-subtotal-val">${money(cartSubtotal() + (state.tipo_entrega === "delivery" ? Number(state.cobro_delivery) || 0 : 0))}</span></div>
      <div id="cart-descuento-monto-line" class="cart-total" style="font-weight:600;${cartDescuento() > 0 ? "" : "display:none"}"><span>Descuento</span><span id="cart-descuento-val">− ${money(cartDescuento())}</span></div>
      <p id="cart-descuento-error" class="cart-error" role="alert" style="${cartDescuento() > 0 && cartDescuento() >= cartSubtotal() ? "" : "display:none"}">El descuento debe ser menor que el total de los productos (${money(cartSubtotal())}).</p>
      <div class="cart-total"><span>Total</span><span class="price-tag" id="cart-total-val">${money(cartTotal())}</span></div>${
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
  state.rollConfig = createEmptyRollConfig();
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
  return crearRollModalSnapshot(cfg, state.productos);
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
  syncRollChips(cfg);
  const confirm = document.getElementById("btn-roll-confirmar");
  if (confirm) confirm.disabled = !rollConfigCompleta(cfg);
}

function renderRollModal() {
  const cfg = state.rollConfig;
  if (!cfg) return "";
  const snap = rollModalSnapshot(cfg);
  const { unit, cant, salsas } = snap;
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
          ${renderRollOptionBlocks(cfg, snap, {
            blockClass: "opt-block",
            chipsClass: "shawarma-ings",
            chipClass: "salsa-chip",
            titles: {
              envoltura: `<p class="tabla-hint">Elige tu envoltura</p>`,
              relleno: `<p class="tabla-hint">Elige carne o vegetal</p>`,
              acomp: `<p class="tabla-hint">Elige acompañamiento</p>`,
              topping: `<p class="tabla-hint">Agrega en topping</p>`,
              salsas: (precio) => `<p class="tabla-hint">Salsas extras · ${precio} c/u</p>`,
            },
          })}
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
  return crearGohanModalSnapshot(cfg, state.productos);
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
  syncGohanChips(cfg);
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
  const snap = gohanModalSnapshot(cfg);
  const { unit, cant, precioFuray } = snap;
  const completa = gohanConfigCompleta(cfg);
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
          ${renderGohanOptionBlocks(cfg, snap, {
            blockClass: "opt-block",
            chipsClass: "shawarma-ings",
            chipClass: "salsa-chip",
            introHtml: `<p class="tabla-hint">Incluye arroz, queso phila, salsa y espolvoreado</p>`,
            titles: {
              espolvoreado: `<p class="tabla-hint">Elige tu espolvoreado</p>`,
              proteina: `<p class="tabla-hint">Elige proteína o vegetal</p>`,
              vegetales: (vegCount) =>
                `<p class="tabla-hint" id="gohan-veg-label">Elige 2 vegetales<span id="gohan-veg-hint">${
                  vegCount ? ` · ${vegCount}/2` : ""
                }</span></p>`,
            },
            vegErrorHtml: (vegError) =>
              `<p class="tabla-hint is-error" id="gohan-veg-error" ${vegError ? "" : "hidden"}>${
                vegError ? escapeHtml(vegError) : ""
              }</p>`,
          })}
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

let visibilityHandler = null;

function startPedidosPolling() {
  stopPedidosPolling();
  refreshPedidos({ silent: true });
  refreshTurno({ rerender: true });
  refreshAlertasStock();
  let vueltas = 0;
  state.pedidosPollTimer = setInterval(() => {
    if (document.hidden) return;
    refreshPedidos({ silent: true });
    refreshTurno({ rerender: true });
    vueltas += 1;
    if (vueltas % 6 === 0) refreshAlertasStock(); // cada minuto
  }, 10000);
  if (visibilityHandler) {
    document.removeEventListener("visibilitychange", visibilityHandler);
  }
  visibilityHandler = () => {
    if (!document.hidden && state.user) {
      refreshPedidos({ silent: true });
      refreshTurno({ rerender: true });
    }
  };
  document.addEventListener("visibilitychange", visibilityHandler);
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
  if (visibilityHandler) {
    document.removeEventListener("visibilitychange", visibilityHandler);
    visibilityHandler = null;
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

const INVENTARIO_TABS = [
  { id: "existencias", label: "Existencias" },
  { id: "porciones", label: "Porciones Arma tu Roll / Gohan" },
  { id: "mermas", label: "Historial de mermas" },
  { id: "sin-stock", label: "Ventas sin stock" },
];

function inventarioTabActiva() {
  const ids = INVENTARIO_TABS.map((t) => t.id);
  return ids.includes(state.inventarioTab) ? state.inventarioTab : "existencias";
}

function renderInventarioTabs() {
  const activa = inventarioTabActiva();
  return `
    <nav class="inv-tabs" aria-label="Secciones de inventario">
      ${INVENTARIO_TABS.map((tab) => `
        <button type="button" data-inv-tab="${tab.id}" class="${activa === tab.id ? "active" : ""}"
          aria-current="${activa === tab.id ? "page" : "false"}">${escapeHtml(tab.label)}</button>
      `).join("")}
    </nav>`;
}

function renderInventarioExistencias() {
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
    ${renderProductosSinDescuento()}`;
}

function renderInventario() {
  const tab = inventarioTabActiva();
  let cuerpo = "";
  if (tab === "existencias") cuerpo = renderInventarioExistencias();
  else if (tab === "porciones") cuerpo = renderPorciones();
  else if (tab === "mermas") cuerpo = renderHistorialMermas();
  else if (tab === "sin-stock") cuerpo = renderHistorialSinStock();
  return `${renderInventarioTabs()}${cuerpo}`;
}

/** Ventas y pedidos que no se pudieron descontar bien: las «ventas fantasma». */
function renderHistorialSinStock() {
  const filas = state.sinStock.map((r) => `<tr>
      <td data-label="Fecha">${escapeHtml(new Date(r.fecha).toLocaleString("es-CL", { dateStyle: "short", timeStyle: "short" }))}</td>
      <td data-label="Origen">${r.origen === "pedido" ? `Pedido web #${escapeHtml(r.id)}` : `Venta #${escapeHtml(r.id)}`}${r.estado === "anulada" || r.estado === "cancelado" ? ' <span class="muted">(anulada)</span>' : ""}</td>
      <td data-label="Qué pasó"><ul class="avisos-lista">${(r.avisos || []).map((a) => `<li>${escapeHtml(textoAvisoInventario(a))}</li>`).join("")}</ul></td>
      <td data-label="Registrado por">${escapeHtml(r.usuario || "—")}</td>
    </tr>`).join("");
  const { desde, hasta } = state.sinStockFiltro;
  return `
    <section class="panel inventario-panel" id="historial-sin-stock">
      <h2>Ventas sin stock</h2>
      <p class="sub">Ventas y pedidos web que se registraron sin poder descontar bien el inventario: productos sin receta (no restaron nada) o insumos sin existencia suficiente (quedaron en negativo). Sirve para saber qué contar, comprar o configurar primero.</p>
      <form id="form-filtro-sin-stock" class="inv-filtros">
        <label>Desde <input type="date" id="sin-stock-desde" value="${escapeHtml(desde)}"></label>
        <label>Hasta <input type="date" id="sin-stock-hasta" value="${escapeHtml(hasta)}"></label>
        <button class="btn btn-mint" type="submit" style="width:auto">Filtrar</button>
      </form>
      <table class="table inv-tabla">
        <thead><tr><th>Fecha</th><th>Origen</th><th>Qué pasó</th><th>Registrado por</th></tr></thead>
        <tbody>${filas || `<tr><td colspan="4" class="muted">No hay ventas sin stock en este período.</td></tr>`}</tbody>
      </table>
    </section>`;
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
      ${!todas.length
        ? `<p class="muted">Aún no hay opciones de Arma tu Roll / Gohan para configurar.</p>`
        : `${pendientes ? `<p class="aviso-stock">${pendientes} de ${todas.length} opciones aún no descuentan inventario porque no tienen porción.</p>` : ""}
      ${grupos}`}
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

async function cargarSinStock() {
  try {
    state.sinStock = await api.ventasSinStock(state.sinStockFiltro);
  } catch {
    state.sinStock = [];
  }
}

async function cargarMermas() {
  try {
    state.mermas = await api.mermas(state.mermasFiltro);
  } catch {
    state.mermas = [];
  }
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
      <form novalidate>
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
        <label>Insumo <select name="insumo">
          <option value="">Seleccionar insumo</option>
          ${insumos.map((insumo) => `<option value="${insumo.id}" ${insumo.id === (ingrediente.insumo ?? sugerido?.id) ? "selected" : ""}>${escapeHtml(insumo.nombre)}</option>`).join("")}
        </select></label>
        <label>Cantidad <input name="peso" inputmode="decimal" value="${ingrediente.peso_kg ? Math.round(Number(ingrediente.peso_kg) * 1000) : ""}"></label>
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
          if (!insumo) {
            throw new Error("Elige un insumo en cada fila o quita las filas vacías.");
          }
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
  if (state.view === "gastos") {
    // Costos y gastos es solo del administrador; otro rol vuelve a Ventas.
    if (state.user?.rol !== "administrador") state.view = "pos";
    else content = renderGastos();
  }
  if (state.view === "pos" && !content) content = renderPos();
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
          if (!INVENTARIO_TABS.some((t) => t.id === state.inventarioTab)) {
            state.inventarioTab = "existencias";
          }
          state.inventario = await api.inventario();
          state.productos = await api.productos();
          await Promise.all([cargarMermas(), cargarPorciones(), cargarSinStock()]);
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

 document.getElementById("descuento")?.addEventListener("input", (e) => {
  const valor = Math.round(Number(e.target.value) || 0);
  state.descuento = valor > 0 ? valor : 0;
  refrescarTotalesDescuento();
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
      const anulada = await api.anularVenta(state.ventaDetalle.id, destino);
      state.ventas = await api.ventas();
      state.ventaDetalle = null;
      if (anulada?.aviso_inventario) toast(`Venta anulada · ${anulada.aviso_inventario}`, true);
      else toast(destino === "merma" ? "Venta anulada · registrada como merma" : "Venta anulada · inventario devuelto");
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

  bindUsuarios(render);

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
  document.querySelectorAll("[data-inv-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.invTab;
      if (!tab || tab === state.inventarioTab) return;
      if (state.inventarioTab === "existencias" && filasInventarioSinGuardar()) {
        if (!confirm("Hay cambios en el inventario sin guardar. ¿Cambiar de sección sin guardarlos?")) return;
      }
      state.inventarioTab = tab;
      render();
    });
  });
  document.getElementById("form-filtro-sin-stock")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    state.sinStockFiltro = {
      desde: document.getElementById("sin-stock-desde").value,
      hasta: document.getElementById("sin-stock-hasta").value,
    };
    state.inventarioTab = "sin-stock";
    await cargarSinStock();
    render();
  });
  document.getElementById("form-filtro-mermas")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    state.mermasFiltro = {
      desde: document.getElementById("mermas-desde").value,
      hasta: document.getElementById("mermas-hasta").value,
    };
    state.inventarioTab = "mermas";
    await cargarMermas();
    render();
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
    const ok = await confirmarAccion(
      `¿Cerrar el turno ${t.numero} con ${money(contado)} contados?`,
      {
        title: "Cerrar turno",
        confirmLabel: `Cerrar turno ${t.numero}`,
        cancelLabel: "Cancelar",
      }
    );
    if (!ok) return;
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

  

  // Relee el descuento por si el valor del input no quedó en state.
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
  state.postCobro.avisos_inventario = (ventaApi && ventaApi.avisos_inventario) || [];
}

if (!offline) {
  if (ventaApi?.avisos_inventario?.length) toast("Venta registrada · revisa el aviso de inventario", true);
  else toast("Venta registrada");
}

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

bootstrap();

setInterval(() => {
  if (state.view !== "pos" || document.hidden || !state.user) return;
  const ahora = new Date();
  document.querySelectorAll("[data-promocion]").forEach((tarjeta) => {
    const producto = state.productos.find((p) => String(p.id) === tarjeta.dataset.promocion);
    tarjeta.hidden = !producto || !promocionVigente(producto, ahora);
  });
}, 15000);

if ("serviceWorker" in navigator && import.meta.env.PROD) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
