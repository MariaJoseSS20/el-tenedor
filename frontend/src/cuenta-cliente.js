/**
 * Cuenta del cliente en la página de pedidos (pedir.html).
 *
 * Nada que ver con el POS: el cliente tiene su propia sesión (cookie del
 * servidor) y sus propias rutas (/api/clientes/...). Aquí: botón «Ingresar»,
 * registro con consentimiento, ingreso, recuperar contraseña, «Mis pedidos»
 * y «Mis datos».
 */

import { escapeHtml } from "./dom.js";
import { money } from "./shared/format.js";

const rawBase = import.meta.env.VITE_API_URL || "";
const API_BASE = String(rawBase).replace(/\/$/, "");

// Respaldo de la sesión para navegadores que bloquean cookies entre sitios
// (Safari en iPhone). El servidor acepta la cookie o esta cabecera.
const CLAVE_SESION = "el_tenedor_cliente_sesion";

function leerSesionGuardada() {
  try {
    return localStorage.getItem(CLAVE_SESION) || "";
  } catch {
    return "";
  }
}

function guardarSesion(valor) {
  try {
    if (valor) localStorage.setItem(CLAVE_SESION, valor);
    else localStorage.removeItem(CLAVE_SESION);
  } catch {
    /* modo privado: queda solo la cookie */
  }
}

/** Cabeceras con la sesión del cliente, para cualquier petición de la página. */
export function cabecerasSesionCliente() {
  const sesion = leerSesionGuardada();
  return sesion ? { "X-Cliente-Sesion": sesion } : {};
}

/** Quita la sesión del objeto que devuelve el servidor y la guarda aparte. */
function conSesion(data) {
  if (data && typeof data === "object" && "sesion" in data) {
    guardarSesion(data.sesion);
    const { sesion: _omitida, ...resto } = data;
    return resto;
  }
  return data;
}

export const cuenta = {
  cliente: null,
  /** null | "ingresar" | "registro" | "verificar" | "recuperar" | "restablecer" | "pedidos" | "datos" | "privacidad" | "borrar" | "confirmar-borrar" */
  panel: null,
  volverA: null,
  cargando: false,
  error: "",
  aviso: "",
  pedidos: [],
  tokenRecuperar: "",
  /** Último correo escrito en ingresar/recuperar (se pierde si se redibuja el modal). */
  emailBorrador: "",
  /** Datos escritos en el registro, para no perderlos al ver la política de privacidad. */
  borrador: {},
};

/** Marca el formulario en carga sin redibujar toda la página (evita el parpadeo del modal). */
function setCargandoFormulario(activo) {
  cuenta.cargando = activo;
  const form = document.getElementById("form-cuenta");
  if (!form) return;
  const btn = form.querySelector('button[type="submit"]');
  form.querySelectorAll("input, button").forEach((el) => {
    el.disabled = activo;
  });
  if (!btn) return;
  if (activo) {
    if (!btn.dataset.labelOriginal) btn.dataset.labelOriginal = btn.textContent;
    btn.textContent = "Un momento…";
  } else if (btn.dataset.labelOriginal) {
    btn.textContent = btn.dataset.labelOriginal;
    delete btn.dataset.labelOriginal;
  }
}

const CAMPOS_CUENTA = {
  email: "c-email",
  password: "c-password",
  password2: "c-password2",
  nombre: "c-nombre",
  apellidos: "c-apellidos",
  telefono: "c-telefono",
  direccion: "c-direccion",
  rut: "c-rut",
  codigo: "c-codigo",
  motivo_detalle: "c-motivo-detalle",
};

function limpiarAvisosFormulario() {
  document.querySelector("#form-cuenta .cuenta-error")?.remove();
  document.querySelector("#form-cuenta .cuenta-aviso")?.remove();
}

function limpiarErroresCampos() {
  document.querySelectorAll("#form-cuenta .pedir-field.has-error").forEach((el) => {
    el.classList.remove("has-error");
    el.querySelector("small.cuenta-campo-error")?.remove();
    el.querySelectorAll("small.cuenta-ayuda").forEach((a) => {
      a.classList.remove("is-oculto");
    });
  });
  document.querySelectorAll("#form-cuenta .cuenta-check.has-error, #form-cuenta .cuenta-motivos.has-error").forEach((el) => {
    el.classList.remove("has-error");
    el.querySelector("small.cuenta-campo-error")?.remove();
  });
}

function pintarErrorEnCampo(inputId, mensaje) {
  const input = document.getElementById(inputId);
  const wrap = input?.closest(".pedir-field");
  if (!wrap || !mensaje) return;
  wrap.classList.add("has-error");
  // Con error, ocultar la ayuda (display:block de .pedir-field small anula [hidden]).
  wrap.querySelectorAll("small.cuenta-ayuda").forEach((a) => {
    a.classList.add("is-oculto");
  });
  let s = wrap.querySelector("small.cuenta-campo-error");
  if (!s) {
    s = document.createElement("small");
    s.className = "cuenta-campo-error";
    s.setAttribute("role", "alert");
    input.after(s);
  }
  s.textContent = mensaje;
}

function pintarErrorEnBloque(selector, mensaje) {
  const bloque = document.querySelector(selector);
  if (!bloque || !mensaje) return false;
  bloque.classList.add("has-error");
  let s = bloque.querySelector("small.cuenta-campo-error");
  if (!s) {
    s = document.createElement("small");
    s.className = "cuenta-campo-error";
    s.setAttribute("role", "alert");
    bloque.append(s);
  }
  s.textContent = mensaje;
  return true;
}

function pintarErroresCampos(errores) {
  if (!errores || typeof errores !== "object") return false;
  let hay = false;
  for (const [clave, mensaje] of Object.entries(errores)) {
    if (!mensaje) continue;
    if (clave === "acepta_privacidad") {
      if (pintarErrorEnBloque("#form-cuenta .cuenta-check", mensaje)) hay = true;
      continue;
    }
    if (clave === "motivo") {
      if (pintarErrorEnBloque("#form-cuenta .cuenta-motivos", mensaje)) hay = true;
      continue;
    }
    const id = CAMPOS_CUENTA[clave];
    if (!id) continue;
    pintarErrorEnCampo(id, mensaje);
    hay = true;
  }
  if (hay) {
    document.querySelector("#form-cuenta .pedir-field.has-error input, #form-cuenta .cuenta-check.has-error input, #form-cuenta .cuenta-motivos.has-error input")?.focus();
  }
  return hay;
}

function camposDeErrorApi(data) {
  if (!data || typeof data !== "object" || Array.isArray(data)) return {};
  const out = {};
  for (const [k, v] of Object.entries(data)) {
    if (k === "detail" || k === "pendiente" || k === "sesion") continue;
    if (!(k in CAMPOS_CUENTA) && k !== "acepta_privacidad" && k !== "motivo") continue;
    if (Array.isArray(v)) {
      const texto = v.filter((x) => typeof x === "string").join(" ");
      if (texto) out[k] = texto;
    } else if (typeof v === "string") {
      out[k] = v;
    }
  }
  return out;
}

function validarRegistroLocal(password) {
  const errores = {};
  if (!valor("c-email")) errores.email = "Escribe tu correo.";
  if (!password) errores.password = "Elige una contraseña (mínimo 8 caracteres, no solo números).";
  else if (password.length < 8) errores.password = "Mínimo 8 caracteres. No puede ser solo números.";
  if (!valor("c-nombre")) errores.nombre = "Escribe tu nombre.";
  if (!valor("c-apellidos")) errores.apellidos = "Escribe tus apellidos.";
  if (!valor("c-telefono")) errores.telefono = "Escribe tu teléfono.";
  else if (valor("c-telefono").replace(/\D/g, "").length < 8) {
    errores.telefono = "Ingresa un teléfono válido (ej: +56 9 1234 5678).";
  }
  if (!document.getElementById("c-acepta")?.checked) {
    errores.acepta_privacidad = "Debes aceptar la política de privacidad.";
  }
  return errores;
}

function validarBorrarLocal(password) {
  const errores = {};
  const motivo = document.querySelector('input[name="c-motivo"]:checked')?.value || "";
  const detalle = valor("c-motivo-detalle");
  if (!motivo) errores.motivo = "Elige por qué quieres eliminar tu cuenta.";
  else if (motivo === "otro" && detalle.trim().length < 3) {
    errores.motivo_detalle = "Cuéntanos brevemente el motivo.";
  }
  if (!password) errores.password = "Escribe tu contraseña para confirmar.";
  return errores;
}

function pintarAvisoFormulario(tipo, texto) {
  const form = document.getElementById("form-cuenta");
  if (!form || !texto) return;
  limpiarAvisosFormulario();
  const p = document.createElement("p");
  p.className = tipo === "error" ? "cuenta-error" : "cuenta-aviso";
  p.setAttribute("role", tipo === "error" ? "alert" : "status");
  p.textContent = texto;
  const btn = form.querySelector('button[type="submit"]');
  if (btn) btn.before(p);
  else form.append(p);
}

/** Actualiza el botón del header sin remount de toda la página. */
function actualizarBotonCuenta() {
  const btn = document.getElementById("btn-cuenta");
  if (!btn) return;
  if (cuenta.cliente) {
    btn.classList.add("is-on");
    btn.innerHTML = `<span>Mi cuenta</span><strong>${escapeHtml(cuenta.cliente.nombre)}</strong>`;
  } else {
    btn.classList.remove("is-on");
    btn.innerHTML = `<span>Cuenta</span><strong>Ingresar</strong>`;
  }
}

/** Cierra el modal de cuenta sin redibujar carta/pedido (evita el flash al ingresar). */
function cerrarPanelEnDom() {
  cuenta.panel = null;
  cuenta.error = "";
  cuenta.aviso = "";
  cuenta.volverA = null;
  cuenta.cargando = false;
  document.getElementById("cuenta-overlay")?.remove();
  actualizarBotonCuenta();
}

const ESTADOS = {
  por_aceptar: ["Por confirmar", "is-espera"],
  esperando_pago: ["Esperando pago", "is-espera"],
  aceptado: ["En preparación", "is-ok"],
  entregado: ["Entregado", "is-ok"],
  cancelado: ["Cancelado", "is-mal"],
  rechazado: ["No realizado", "is-mal"],
};

async function clienteFetch(path, { method = "GET", body } = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: "include",
    headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...cabecerasSesionCliente() },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return null;
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    if (res.status === 401) guardarSesion("");
    const err = new Error(mensajeDeError(res, data));
    err.status = res.status;
    err.campos = camposDeErrorApi(data);
    throw err;
  }
  return conSesion(data);
}

function mensajeDeError(res, data) {
  if (res.status === 429) return "Hay muchos intentos seguidos. Espera un minuto e intenta de nuevo.";
  if (data && typeof data === "object") {
    if (typeof data.detail === "string") return data.detail;
    const partes = Object.values(data).flat().filter((v) => typeof v === "string");
    if (partes.length) return partes.join(" ");
  }
  return "No pudimos conectar con el local. Revisa tu internet e intenta nuevamente.";
}

/** Al abrir la página: ¿hay sesión? ¿viene un enlace para cambiar la contraseña? */
export async function iniciarCuenta(render) {
  const params = new URLSearchParams(window.location.search);
  const token = params.get("recuperar");
  if (token) {
    cuenta.tokenRecuperar = token;
    cuenta.panel = "restablecer";
    params.delete("recuperar");
    const resto = params.toString();
    window.history.replaceState({}, "", window.location.pathname + (resto ? `?${resto}` : ""));
  }
  try {
    cuenta.cliente = await clienteFetch("/api/clientes/yo/");
  } catch {
    cuenta.cliente = null;
  }
  render();
}

/** Callbacks del último bindCuenta (para abrir/cambiar panel sin remount global). */
let _render = null;
let _alIngresar = null;

/** Inserta el overlay por primera vez (sin tocar carta/pedido). */
function crearOverlayCuenta() {
  const html = renderPanelCuenta().trim();
  if (!html) return;
  document.getElementById("app")?.insertAdjacentHTML("beforeend", html);
  bindPanelCuenta();
}

/**
 * Actualiza título/cuerpo del modal sin recrear el backdrop.
 * Recrear el overlay entero (outerHTML) provocaba el parpadeo show/hide/show.
 */
function refrescarContenidoPanel() {
  const fn = PANELES[cuenta.panel];
  if (!fn) return;
  const overlay = document.getElementById("cuenta-overlay");
  if (!overlay) {
    crearOverlayCuenta();
    return;
  }
  const { titulo, cuerpo } = fn();
  const kicker = overlay.querySelector(".pedir-modal-kicker");
  const h2 = overlay.querySelector("#cuenta-titulo");
  const body = overlay.querySelector(".pedir-modal-body");
  if (kicker) {
    kicker.textContent = cuenta.cliente
      ? `Hola, ${cuenta.cliente.nombre}`
      : "Tu cuenta en El Tenedor";
  }
  if (h2) h2.textContent = titulo;
  if (body) body.innerHTML = cuerpo;
  bindPanelCuenta();
}

function pintarPanelCuenta() {
  if (!cuenta.panel) {
    document.getElementById("cuenta-overlay")?.remove();
    return;
  }
  if (document.getElementById("cuenta-overlay")) refrescarContenidoPanel();
  else crearOverlayCuenta();
}

function abrir(panel, { aviso = "" } = {}) {
  cuenta.panel = panel;
  cuenta.error = "";
  cuenta.aviso = aviso;
  // Mostrar al tiro el estado actual (cache). No forzar “Cargando…” si ya hay datos:
  // eso + reemplazar el body hacía el parpadeo show/hide/show.
  if (panel === "pedidos") cuenta.cargando = cuenta.pedidos.length === 0;
  else cuenta.cargando = false;
  pintarPanelCuenta();
  if (panel === "pedidos") cargarPedidos();
  setTimeout(() => document.querySelector("#cuenta-overlay input:not([type=checkbox])")?.focus(), 0);
}

function cerrar() {
  cerrarPanelEnDom();
}

function htmlListaPedidos() {
  if (cuenta.cargando && !cuenta.pedidos.length) {
    return `<p class="pedir-modal-note">Cargando tus pedidos…</p>`;
  }
  if (cuenta.error && !cuenta.pedidos.length) {
    return `<p class="cuenta-error" role="alert">${escapeHtml(cuenta.error)}</p>`;
  }
  if (!cuenta.pedidos.length) {
    return `<p class="pedir-modal-note">Todavía no tienes pedidos con esta cuenta.</p>`;
  }
  return cuenta.pedidos
    .map((p) => {
      const [etiqueta, tono] = ESTADOS[p.estado] || [p.titulo, ""];
      const fecha = new Date(p.creado_en).toLocaleString("es-CL", { dateStyle: "medium", timeStyle: "short" });
      const productos = p.detalles
        .map((d) => `${d.cantidad} × ${escapeHtml(d.producto)}`)
        .join("<br>");
      return `<article class="cuenta-pedido">
          <header>
            <div><strong>Pedido #${p.id}</strong><small>${escapeHtml(fecha)} · ${p.tipo_entrega === "delivery" ? "Delivery" : "Retiro"}</small></div>
            <span class="cuenta-estado ${tono}">${escapeHtml(etiqueta)}</span>
          </header>
          <p class="cuenta-pedido-msg">${escapeHtml(p.mensaje)}</p>
          <p class="cuenta-pedido-items">${productos}</p>
          <p class="cuenta-pedido-total">Total <strong>${money(p.total)}</strong></p>
        </article>`;
    })
    .join("");
}

/** Tras fetch: solo toca la lista y el botón, no el modal completo (evita reiniciar animaciones). */
function pintarListaPedidosEnDom() {
  const lista = document.querySelector("#cuenta-overlay .cuenta-pedidos");
  const btn = document.getElementById("btn-cuenta-actualizar");
  if (!lista) {
    refrescarContenidoPanel();
    return;
  }
  lista.innerHTML = htmlListaPedidos();
  if (btn) {
    btn.disabled = false;
    btn.textContent = "Actualizar estados";
  }
}

async function cargarPedidos() {
  const btn = document.getElementById("btn-cuenta-actualizar");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Actualizando…";
  }
  try {
    cuenta.pedidos = await clienteFetch("/api/clientes/pedidos/");
    cuenta.error = "";
  } catch (e) {
    if (e.status === 401) {
      cuenta.cliente = null;
      actualizarBotonCuenta();
    }
    cuenta.error = e.message;
  }
  cuenta.cargando = false;
  if (cuenta.panel === "pedidos") pintarListaPedidosEnDom();
}

async function reenviarCodigoVerificacion() {
  if (cuenta.cargando || !cuenta.emailBorrador) return;
  cuenta.error = "";
  cuenta.aviso = "";
  limpiarAvisosFormulario();
  setCargandoFormulario(true);
  try {
    const r = await clienteFetch("/api/clientes/reenviar-codigo/", {
      method: "POST",
      body: { email: cuenta.emailBorrador },
    });
    cuenta.aviso = r?.detail || "Si hay un registro pendiente, te enviamos un código nuevo.";
    setCargandoFormulario(false);
    pintarAvisoFormulario("aviso", cuenta.aviso);
  } catch (err) {
    cuenta.error = err.message;
    setCargandoFormulario(false);
    pintarAvisoFormulario("error", cuenta.error);
  }
}

async function reenviarCodigoBorrado() {
  if (cuenta.cargando) return;
  cuenta.error = "";
  cuenta.aviso = "";
  limpiarAvisosFormulario();
  setCargandoFormulario(true);
  try {
    const r = await clienteFetch("/api/clientes/reenviar-codigo-borrado/", { method: "POST", body: {} });
    cuenta.aviso = r?.detail || "Te enviamos un código nuevo.";
    setCargandoFormulario(false);
    pintarAvisoFormulario("aviso", cuenta.aviso);
  } catch (err) {
    cuenta.error = err.message;
    setCargandoFormulario(false);
    pintarAvisoFormulario("error", cuenta.error);
  }
}

// ---------------------------------------------------------------------------
// Botón del encabezado
// ---------------------------------------------------------------------------

export function renderBotonCuenta() {
  if (cuenta.cliente) {
    return `<button type="button" class="pedir-cuenta-btn is-on" id="btn-cuenta" aria-haspopup="dialog">
      <span>Mi cuenta</span><strong>${escapeHtml(cuenta.cliente.nombre)}</strong>
    </button>`;
  }
  return `<button type="button" class="pedir-cuenta-btn" id="btn-cuenta" aria-haspopup="dialog">
    <span>Cuenta</span><strong>Ingresar</strong>
  </button>`;
}

// ---------------------------------------------------------------------------
// Ventana de la cuenta
// ---------------------------------------------------------------------------

function campo(id, etiqueta, { tipo = "text", valor = "", auto = "", extra = "", ayuda = "" } = {}) {
  return `<div class="pedir-field">
    <label for="${id}">${etiqueta}</label>
    <input id="${id}" name="${id}" type="${tipo}" value="${escapeHtml(valor)}" ${auto ? `autocomplete="${auto}"` : ""} ${extra} />
    ${ayuda ? `<small class="cuenta-ayuda">${ayuda}</small>` : ""}
  </div>`;
}

function avisos() {
  return `${cuenta.error ? `<p class="cuenta-error" role="alert">${escapeHtml(cuenta.error)}</p>` : ""}
    ${cuenta.aviso ? `<p class="cuenta-aviso" role="status">${escapeHtml(cuenta.aviso)}</p>` : ""}`;
}

function boton(texto) {
  return `<button type="submit" class="pedir-btn-primary" ${cuenta.cargando ? "disabled" : ""}>${cuenta.cargando ? "Un momento…" : texto}</button>`;
}

function panelIngresar() {
  return {
    titulo: "Ingresar",
    cuerpo: `<form id="form-cuenta" data-accion="ingresar" novalidate>
      ${campo("c-email", "Correo", { tipo: "email", valor: cuenta.emailBorrador, auto: "email", extra: "required" })}
      ${campo("c-password", "Contraseña", { tipo: "password", auto: "current-password", extra: "required" })}
      ${avisos()}
      ${boton("Ingresar")}
      <p class="cuenta-links">
        <button type="button" class="cuenta-link" data-cuenta-ir="recuperar">Olvidé mi contraseña</button>
        <button type="button" class="cuenta-link" data-cuenta-ir="registro">Crear una cuenta</button>
      </p>
    </form>`,
  };
}

function panelRegistro() {
  const b = cuenta.borrador;
  return {
    titulo: "Crear cuenta",
    cuerpo: `<form id="form-cuenta" data-accion="registro" novalidate>
      <p class="pedir-modal-note">Con tu cuenta pides más rápido y ves el estado de todos tus pedidos.</p>
      ${campo("c-email", "Correo", { tipo: "email", valor: b.email, auto: "email", extra: "required" })}
      ${campo("c-password", "Contraseña", { tipo: "password", auto: "new-password", extra: 'required minlength="8"', ayuda: "Mínimo 8 caracteres. No puede ser solo números." })}
      <div class="cuenta-dos">
        ${campo("c-nombre", "Nombre", { valor: b.nombre, auto: "given-name", extra: "required" })}
        ${campo("c-apellidos", "Apellidos", { valor: b.apellidos, auto: "family-name", extra: "required" })}
      </div>
      ${campo("c-telefono", "Teléfono", { tipo: "tel", valor: b.telefono, auto: "tel", extra: 'required inputmode="tel" placeholder="+56 9 …"' })}
      ${campo("c-direccion", "Dirección para delivery (opcional)", { valor: b.direccion, auto: "street-address", extra: 'placeholder="Calle, número, depto…"' })}
      ${campo("c-rut", "RUT (opcional, solo si necesitas factura)", { valor: b.rut, extra: 'placeholder="12.345.678-9"' })}
      <label class="cuenta-check">
        <input type="checkbox" id="c-acepta" ${b.acepta ? "checked" : ""} />
        <span>Acepto la <button type="button" class="cuenta-link" data-cuenta-ir="privacidad">política de privacidad</button> y que El Tenedor use mis datos para preparar y entregar mis pedidos.</span>
      </label>
      ${avisos()}
      ${boton("Crear cuenta")}
      <p class="cuenta-links"><button type="button" class="cuenta-link" data-cuenta-ir="ingresar">Ya tengo cuenta</button></p>
    </form>`,
  };
}

function panelVerificar() {
  const correo = cuenta.emailBorrador || "";
  return {
    titulo: "Verifica tu correo",
    cuerpo: `<form id="form-cuenta" data-accion="verificar" novalidate>
      <p class="pedir-modal-note">Datos recibidos. Te enviamos un código de 6 dígitos a <strong>${escapeHtml(correo)}</strong>. Escríbelo aquí para activar tu cuenta (válido 15 minutos). Revisa también spam.</p>
      ${campo("c-codigo", "Código", { tipo: "text", auto: "one-time-code", extra: 'required inputmode="numeric" pattern="[0-9]{6}" maxlength="6"' })}
      ${avisos()}
      ${boton("Confirmar código")}
      <p class="cuenta-links">
        <button type="button" class="cuenta-link" id="btn-reenviar-codigo">Reenviar código</button>
        <button type="button" class="cuenta-link" data-cuenta-ir="registro">Volver al registro</button>
      </p>
    </form>`,
  };
}

function panelRecuperar() {
  return {
    titulo: "Recuperar contraseña",
    cuerpo: `<form id="form-cuenta" data-accion="recuperar" novalidate>
      <p class="pedir-modal-note">Escribe el correo de tu cuenta y te enviaremos un enlace para crear una contraseña nueva. El enlace dura 60 minutos.</p>
      ${campo("c-email", "Correo", { tipo: "email", valor: cuenta.emailBorrador, auto: "email", extra: "required" })}
      ${avisos()}
      ${boton("Enviar enlace")}
      <p class="cuenta-links"><button type="button" class="cuenta-link" data-cuenta-ir="ingresar">Volver a ingresar</button></p>
    </form>`,
  };
}

function panelRestablecer() {
  return {
    titulo: "Nueva contraseña",
    cuerpo: `<form id="form-cuenta" data-accion="restablecer" novalidate>
      ${campo("c-password", "Contraseña nueva", { tipo: "password", auto: "new-password", extra: 'required minlength="8"', ayuda: "Mínimo 8 caracteres. No puede ser solo números." })}
      ${campo("c-password2", "Repite la contraseña", { tipo: "password", auto: "new-password", extra: 'required minlength="8"' })}
      ${avisos()}
      ${boton("Guardar contraseña")}
    </form>`,
  };
}

function panelPedidos() {
  const lista = htmlListaPedidos();
  return {
    titulo: "Mis pedidos",
    cuerpo: `${navCuenta("pedidos")}
      ${avisos()}
      <div class="cuenta-pedidos">${lista}</div>
      <button type="button" class="pedir-btn-tienda" id="btn-cuenta-actualizar" ${cuenta.cargando ? "disabled" : ""}>Actualizar estados</button>`,
  };
}

function panelDatos() {
  const c = cuenta.cliente || {};
  return {
    titulo: "Mis datos",
    cuerpo: `${navCuenta("datos")}
      <form id="form-cuenta" data-accion="datos" novalidate>
        ${campo("c-email", "Correo", { tipo: "email", valor: c.email, extra: "disabled" })}
        <div class="cuenta-dos">
          ${campo("c-nombre", "Nombre", { valor: c.nombre, auto: "given-name", extra: "required" })}
          ${campo("c-apellidos", "Apellidos", { valor: c.apellidos, auto: "family-name", extra: "required" })}
        </div>
        ${campo("c-telefono", "Teléfono", { tipo: "tel", valor: c.telefono, auto: "tel", extra: "required" })}
        ${campo("c-direccion", "Dirección para delivery", { valor: c.direccion, auto: "street-address" })}
        ${campo("c-rut", "RUT (opcional, para factura)", { valor: c.rut })}
        ${avisos()}
        ${boton("Guardar cambios")}
      </form>
      <p class="cuenta-links">
        <button type="button" class="cuenta-link" id="btn-cuenta-salir">Cerrar sesión</button>
        <button type="button" class="cuenta-link is-peligro" data-cuenta-ir="borrar">Eliminar mi cuenta</button>
      </p>`,
  };
}

const MOTIVOS_BORRADO = [
  ["ya_no_pido", "Ya no hago pedidos aquí"],
  ["sin_cuenta", "Prefiero pedir sin cuenta"],
  ["privacidad", "Me preocupa la privacidad de mis datos"],
  ["problema", "Tuve un problema con un pedido o el servicio"],
  ["otro", "Otro motivo"],
];

function panelBorrar() {
  const opciones = MOTIVOS_BORRADO.map(
    ([id, label]) => `<label class="cuenta-check">
        <input type="radio" name="c-motivo" value="${id}" ${id === "ya_no_pido" ? "checked" : ""} />
        <span>${escapeHtml(label)}</span>
      </label>`
  ).join("");
  return {
    titulo: "Eliminar mi cuenta",
    cuerpo: `<form id="form-cuenta" data-accion="borrar" novalidate>
      <p class="pedir-modal-note">Se borran tu cuenta y tus datos personales. Los pedidos que ya hiciste quedan en el registro del local, sin tu cuenta. Esto no se puede deshacer.</p>
      <p class="pedir-modal-note"><strong>¿Por qué quieres eliminar tu cuenta?</strong></p>
      <div class="cuenta-motivos" role="radiogroup" aria-label="Motivo de eliminación">${opciones}</div>
      ${campo("c-motivo-detalle", "Cuéntanos (si elegiste otro)", { extra: 'maxlength="280" placeholder="Opcional, salvo si elegiste “Otro motivo”"' })}
      ${campo("c-password", "Escribe tu contraseña para confirmar", { tipo: "password", auto: "current-password", extra: "required" })}
      ${avisos()}
      <button type="submit" class="pedir-btn-primary cuenta-btn-peligro" ${cuenta.cargando ? "disabled" : ""}>Enviar código y continuar</button>
      <p class="cuenta-links"><button type="button" class="cuenta-link" data-cuenta-ir="datos">Volver</button></p>
    </form>`,
  };
}

function panelConfirmarBorrar() {
  const correo = cuenta.cliente?.email || "";
  return {
    titulo: "Confirma la eliminación",
    cuerpo: `<form id="form-cuenta" data-accion="confirmar-borrar" novalidate>
      <p class="pedir-modal-note">Te enviamos un código de 6 dígitos a <strong>${escapeHtml(correo)}</strong>. Escríbelo para eliminar tu cuenta de forma definitiva.</p>
      ${campo("c-codigo", "Código", { tipo: "text", auto: "one-time-code", extra: 'required inputmode="numeric" pattern="[0-9]{6}" maxlength="6"' })}
      ${avisos()}
      <button type="submit" class="pedir-btn-primary cuenta-btn-peligro" ${cuenta.cargando ? "disabled" : ""}>Eliminar mi cuenta</button>
      <p class="cuenta-links">
        <button type="button" class="cuenta-link" id="btn-reenviar-codigo-borrado">Reenviar código</button>
        <button type="button" class="cuenta-link" data-cuenta-ir="borrar">Volver</button>
      </p>
    </form>`,
  };
}

function panelPrivacidad() {
  return {
    titulo: "Política de privacidad",
    cuerpo: `<div class="cuenta-privacidad">
      <p><strong>Quién trata tus datos:</strong> El Tenedor — General del Canto, Calle General Estanislao del Canto 326, Punta Arenas. Contacto: WhatsApp +56 9 5433 2805.</p>
      <p><strong>Qué datos pedimos:</strong> correo, nombre, apellidos, teléfono y, si quieres, dirección para delivery y RUT para factura.</p>
      <p><strong>Para qué:</strong> crear tu cuenta, preparar y entregar tus pedidos, mostrarte su estado y ayudarte a recuperar tu contraseña. No los usamos para publicidad ni los vendemos.</p>
      <p><strong>Con quién se comparten:</strong> solo con quien es necesario para tu pedido: el servicio de pago (Webpay de Transbank) cuando pagas en línea y el servicio que envía los correos de recuperación.</p>
      <p><strong>Cuánto tiempo:</strong> mientras tengas tu cuenta. Si la eliminas, borramos tus datos personales; los pedidos quedan sin tu cuenta, porque el local debe conservar sus ventas.</p>
      <p><strong>Tus derechos:</strong> puedes ver y corregir tus datos en «Mis datos», eliminar tu cuenta cuando quieras, y pedirnos acceso, oposición o portabilidad escribiéndonos por WhatsApp. Te respondemos según la Ley N° 19.628 sobre protección de datos personales.</p>
      <p><strong>Base:</strong> tu consentimiento, que das al crear la cuenta y puedes retirar eliminándola.</p>
    </div>
    <button type="button" class="pedir-btn-primary" data-cuenta-ir="${cuenta.volverA || "registro"}">Volver</button>`,
  };
}

function navCuenta(activo) {
  return `<nav class="cuenta-nav" aria-label="Mi cuenta">
    <button type="button" class="${activo === "pedidos" ? "is-on" : ""}" data-cuenta-ir="pedidos">Mis pedidos</button>
    <button type="button" class="${activo === "datos" ? "is-on" : ""}" data-cuenta-ir="datos">Mis datos</button>
  </nav>`;
}

const PANELES = {
  ingresar: panelIngresar,
  registro: panelRegistro,
  verificar: panelVerificar,
  recuperar: panelRecuperar,
  restablecer: panelRestablecer,
  pedidos: panelPedidos,
  datos: panelDatos,
  borrar: panelBorrar,
  "confirmar-borrar": panelConfirmarBorrar,
  privacidad: panelPrivacidad,
};

export function renderPanelCuenta() {
  const fn = PANELES[cuenta.panel];
  if (!fn) return "";
  const { titulo, cuerpo } = fn();
  const kicker = cuenta.cliente ? `Hola, ${escapeHtml(cuenta.cliente.nombre)}` : "Tu cuenta en El Tenedor";
  return `
    <div class="pedir-modal-backdrop is-open" id="cuenta-overlay" role="dialog" aria-modal="true" aria-labelledby="cuenta-titulo">
      <div class="pedir-modal cuenta-modal">
        <header>
          <div>
            <p class="pedir-modal-kicker">${kicker}</p>
            <h2 id="cuenta-titulo">${titulo}</h2>
          </div>
          <button type="button" class="pedir-icon-btn" id="btn-cerrar-cuenta" aria-label="Cerrar">×</button>
        </header>
        <div class="pedir-modal-body">${cuerpo}</div>
      </div>
    </div>`;
}

// ---------------------------------------------------------------------------
// Eventos
// ---------------------------------------------------------------------------

const valor = (id) => (document.getElementById(id)?.value || "").trim();

function guardarBorrador() {
  if (cuenta.panel !== "registro") return;
  cuenta.borrador = {
    email: valor("c-email"),
    nombre: valor("c-nombre"),
    apellidos: valor("c-apellidos"),
    telefono: valor("c-telefono"),
    direccion: valor("c-direccion"),
    rut: valor("c-rut"),
    acepta: Boolean(document.getElementById("c-acepta")?.checked),
  };
}

async function onSalirCuenta() {
  try {
    await clienteFetch("/api/clientes/salir/", { method: "POST" });
  } catch {
    /* la cookie igual se borra al expirar */
  }
  guardarSesion("");
  cuenta.cliente = null;
  cuenta.pedidos = [];
  cerrarPanelEnDom();
}

/** Eventos del overlay: delegación una vez + submit del form actual. */
function bindPanelCuenta() {
  const overlay = document.getElementById("cuenta-overlay");
  if (!overlay) return;

  if (overlay.dataset.bound !== "1") {
    overlay.dataset.bound = "1";
    overlay.addEventListener("click", (e) => {
      if (e.target.id === "cuenta-overlay" || e.target.closest("#btn-cerrar-cuenta")) {
        cerrar();
        return;
      }
      const ir = e.target.closest("[data-cuenta-ir]");
      if (ir) {
        const destino = ir.dataset.cuentaIr;
        if (destino === "privacidad") {
          guardarBorrador();
          cuenta.volverA = cuenta.panel;
        }
        abrir(destino);
        return;
      }
      if (e.target.closest("#btn-cuenta-actualizar")) {
        cargarPedidos();
        return;
      }
      if (e.target.closest("#btn-reenviar-codigo")) {
        reenviarCodigoVerificacion();
        return;
      }
      if (e.target.closest("#btn-reenviar-codigo-borrado")) {
        reenviarCodigoBorrado();
        return;
      }
      if (e.target.closest("#btn-cuenta-salir")) {
        onSalirCuenta();
      }
    });
  }

  document.getElementById("form-cuenta")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (cuenta.cargando) return;
    const accion = e.currentTarget.dataset.accion;
    cuenta.error = "";
    cuenta.aviso = "";
    limpiarAvisosFormulario();
    limpiarErroresCampos();

    const password = document.getElementById("c-password")?.value || "";
    const email = valor("c-email");

    if (accion === "registro") {
      guardarBorrador();
      const locales = validarRegistroLocal(password);
      if (Object.keys(locales).length) {
        pintarErroresCampos(locales);
        return;
      }
    }
    if (accion === "borrar") {
      const locales = validarBorrarLocal(password);
      if (Object.keys(locales).length) {
        pintarErroresCampos(locales);
        return;
      }
    }
    if (accion === "restablecer" && password !== (document.getElementById("c-password2")?.value || "")) {
      pintarErroresCampos({ password2: "Las contraseñas no coinciden." });
      return;
    }

    const datosPerfil = {
      nombre: valor("c-nombre"),
      apellidos: valor("c-apellidos"),
      telefono: valor("c-telefono"),
      direccion: valor("c-direccion"),
      rut: valor("c-rut"),
    };
    if (email) cuenta.emailBorrador = email;
    setCargandoFormulario(true);
    try {
      if (accion === "ingresar") {
        cuenta.cliente = await clienteFetch("/api/clientes/ingresar/", {
          method: "POST",
          body: { email, password },
        });
        cuenta.emailBorrador = "";
        _alIngresar?.(cuenta.cliente);
        actualizarBotonCuenta();
        // Misma ventana → Mis pedidos (sin cerrar/recrear el modal).
        abrir("pedidos");
        return;
      }
      if (accion === "registro") {
        const b = cuenta.borrador;
        const r = await clienteFetch("/api/clientes/registro/", {
          method: "POST",
          body: {
            email: b.email, password, nombre: b.nombre, apellidos: b.apellidos,
            telefono: b.telefono, direccion: b.direccion, rut: b.rut, acepta_privacidad: true,
          },
        });
        const detalle = r?.detail || "Te enviamos un código a tu correo. Ingrésalo para terminar.";
        cuenta.borrador = {};
        cuenta.emailBorrador = r?.email || b.email;
        abrir("verificar", { aviso: detalle });
        return;
      }
      if (accion === "verificar") {
        const codigo = valor("c-codigo");
        cuenta.cliente = await clienteFetch("/api/clientes/verificar-registro/", {
          method: "POST",
          body: { email: cuenta.emailBorrador, codigo },
        });
        cuenta.emailBorrador = "";
        _alIngresar?.(cuenta.cliente);
        actualizarBotonCuenta();
        abrir("pedidos", { aviso: "¡Cuenta creada correctamente! Ya puedes pedir e ingresar cuando quieras." });
        return;
      }
      if (accion === "recuperar") {
        const r = await clienteFetch("/api/clientes/recuperar/", { method: "POST", body: { email } });
        cuenta.aviso = r?.detail || "Revisa tu correo.";
        setCargandoFormulario(false);
        pintarAvisoFormulario("aviso", cuenta.aviso);
        return;
      }
      if (accion === "restablecer") {
        cuenta.cliente = await clienteFetch("/api/clientes/restablecer/", {
          method: "POST",
          body: { token: cuenta.tokenRecuperar, password },
        });
        cuenta.tokenRecuperar = "";
        _alIngresar?.(cuenta.cliente);
        actualizarBotonCuenta();
        abrir("pedidos");
        return;
      }
      if (accion === "datos") {
        cuenta.cliente = await clienteFetch("/api/clientes/yo/", {
          method: "PATCH",
          body: datosPerfil,
        });
        cuenta.aviso = "Datos guardados.";
        setCargandoFormulario(false);
        actualizarBotonCuenta();
        pintarAvisoFormulario("aviso", cuenta.aviso);
        return;
      }
      if (accion === "borrar") {
        const motivo = document.querySelector('input[name="c-motivo"]:checked')?.value || "";
        const motivo_detalle = valor("c-motivo-detalle");
        const r = await clienteFetch("/api/clientes/yo/", {
          method: "DELETE",
          body: { password, motivo, motivo_detalle },
        });
        abrir("confirmar-borrar", {
          aviso: r?.detail || "Te enviamos un código a tu correo para confirmar.",
        });
        return;
      }
      if (accion === "confirmar-borrar") {
        const codigo = valor("c-codigo");
        await clienteFetch("/api/clientes/confirmar-borrado/", {
          method: "POST",
          body: { codigo },
        });
        guardarSesion("");
        cuenta.cliente = null;
        cuenta.pedidos = [];
        cerrarPanelEnDom();
        return;
      }
    } catch (err) {
      if (err.status === 401) {
        cuenta.cliente = null;
        actualizarBotonCuenta();
      }
      setCargandoFormulario(false);
      const porCampo = err.campos && pintarErroresCampos(err.campos);
      if (!porCampo) {
        cuenta.error = err.message;
        pintarAvisoFormulario("error", cuenta.error);
      }
      return;
    }
    cuenta.cargando = false;
    if (_render) _render();
  });
}

/**
 * @param render vuelve a dibujar la página (solo arranque / errores de carta)
 * @param alIngresar(cliente) se llama cuando el cliente inicia sesión o crea su cuenta
 */
export function bindCuenta(render, alIngresar) {
  _render = render;
  _alIngresar = alIngresar;
  const btn = document.getElementById("btn-cuenta");
  // Evita listeners duplicados si bind() corre sin remount del botón.
  if (btn && btn.dataset.cuentaBound !== "1") {
    btn.dataset.cuentaBound = "1";
    btn.addEventListener("click", () => abrir(cuenta.cliente ? "pedidos" : "ingresar"));
  }
  bindPanelCuenta();
}
