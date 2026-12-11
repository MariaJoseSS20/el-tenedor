const rawBase = import.meta.env.VITE_API_URL || "";
const API_BASE = String(rawBase).replace(/\/$/, "");

// Clave legacy limpiada automáticamente: los JWT ahora viven en cookies HttpOnly.
const LEGACY_TOKEN_KEY = "el_tenedor_tokens";
const USER_KEY = "el_tenedor_user";

export function getTokens() {
  // Mantiene compatibilidad con comprobaciones de sesión activa sin exponer tokens en localStorage.
  return getCachedUser() ? { cookie: true } : null;
}

export function clearSession() {
  localStorage.removeItem(LEGACY_TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function getCachedUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || "null");
  } catch {
    return null;
  }
}

export function setCachedUser(user) {
  localStorage.removeItem(LEGACY_TOKEN_KEY);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

async function request(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  let res = await fetch(`${API_BASE}${path}`, {
    ...options,
    credentials: "include",
    headers,
  });

  if (res.status === 401 && path !== "/api/token/" && path !== "/api/token/refresh/") {
    const refreshed = await refreshAccess();
    if (refreshed) {
      res = await fetch(`${API_BASE}${path}`, {
        ...options,
        credentials: "include",
        headers,
      });
    }
  }

  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }

  if (!res.ok) {
    let detail =
      (typeof data?.detail === "string" && data.detail) ||
      (Array.isArray(data?.non_field_errors) && data.non_field_errors.join(" ")) ||
      (typeof data?.productos === "string" && data.productos) ||
      (data && typeof data === "object" && JSON.stringify(data) !== "null"
        ? JSON.stringify(data)
        : null) ||
      (typeof data === "string" ? data : null) ||
      text ||
      res.statusText ||
      `Error HTTP ${res.status}`;
    if (typeof detail === "string" && /<!DOCTYPE html>|<html[\s>]/i.test(detail)) {
      const title = detail.match(/<title>([^<]+)<\/title>/i)?.[1]?.trim();
      const pre = detail.match(/<pre class="exception_value">([^<]+)<\/pre>/i)?.[1]?.trim();
      detail =
        pre ||
        title ||
        `Error del servidor (HTTP ${res.status}). Revisa migraciones o reinicia la API.`;
    }
    if (detail === "null" || detail === "{}" || detail === "[]") {
      detail = `No se pudo conectar con el servidor (HTTP ${res.status}). ¿Está corriendo la API?`;
    }
    const err = new Error(detail);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

/** DRF PageNumberPagination entrega {count, next, previous, results}. */
function asList(data) {
  if (Array.isArray(data)) return data;
  if (data && Array.isArray(data.results)) return data.results;
  return [];
}

/** Sigue `next` hasta traer todas las páginas (la carta no cabe en las 50 primeras). */
async function fetchAllPages(path) {
  const data = await request(path);
  if (Array.isArray(data)) return data;
  const all = asList(data);
  let next = data?.next;
  while (next) {
    const url = new URL(next, "http://local");
    const page = await request(`${url.pathname}${url.search}`);
    all.push(...asList(page));
    next = page?.next;
  }
  return all;
}

let refreshPromise = null;

async function refreshAccess() {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE}/api/token/refresh/`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!res.ok) {
        clearSession();
        return false;
      }
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export async function login(username, password) {
  await request("/api/token/", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  const user = await request("/api/me/");
  setCachedUser(user);
  return user;
}

export async function logout() {
  try {
    await fetch(`${API_BASE}/api/logout/`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
  } catch {
    /* si no hay red igual limpiamos el caché local */
  } finally {
    clearSession();
  }
}

export async function register({
  username,
  password,
  password_confirm,
  first_name = "",
}) {
  const data = await request("/api/registro/", {
    method: "POST",
    body: JSON.stringify({
      username,
      password,
      password_confirm,
      first_name,
    }),
  });
  const user = data.user || (await request("/api/me/"));
  setCachedUser(user);
  return user;
}

export const api = {
  me: () => request("/api/me/"),
  productos: () => fetchAllPages("/api/productos/"),
  crearProducto: (body) =>
    request("/api/productos/", { method: "POST", body: JSON.stringify(body) }),
  eliminarProducto: (id) => request(`/api/productos/${id}/`, { method: "DELETE" }),
  actualizarProducto: (id, body) =>
    request(`/api/productos/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  receta: (id) => request(`/api/productos/${id}/receta/`),
  guardarReceta: (id, ingredientes) => request(`/api/productos/${id}/receta/`, {
    method: "PUT",
    body: JSON.stringify(ingredientes),
  }),
  // Trae todas las páginas: con más de 50 insumos, los últimos no aparecían en pantalla ni en las recetas.
  inventario: () => fetchAllPages("/api/inventario/"),
  agregarInventario: (body) =>
    request("/api/inventario/", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  quitarInventario: (id) =>
    request(`/api/inventario/${id}/`, { method: "DELETE" }),
  patchInventario: (id, body) =>
    request(`/api/inventario/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  ventas: () => request("/api/ventas/").then(asList),
  crearVenta: (body) =>
    request("/api/ventas/", { method: "POST", body: JSON.stringify(body) }),
  /** destino: "merma" (se preparó) o "devolucion" (no se preparó: vuelve al inventario). */
  anularVenta: (id, destino = "") =>
    request(`/api/ventas/${id}/`, {
      method: "PATCH",
      body: JSON.stringify({ estado: "anulada", ...(destino ? { destino } : {}) }),
    }),
  syncVentas: (lote) =>
    request("/api/sync-ventas/", {
      method: "POST",
      body: JSON.stringify(lote),
    }),
  pedidos: () => fetchAllPages("/api/pedidos/"),
  recibirPedido: (id) =>
    request(`/api/pedidos/${id}/recibir/`, { method: "POST", body: "{}" }),
  /** Solo Administrador: acepta el pedido web y descuenta inventario (puede quedar negativo). */
  aceptarPedido: (id) =>
    request(`/api/pedidos/${id}/aceptar/`, { method: "POST", body: "{}" }),
  /** Solo Administrador. motivo: "sin_stock" | "otro"; destino si ya estaba aceptado. */
  cancelarPedido: (id, { motivo = "sin_stock", destino = "" } = {}) =>
    request(`/api/pedidos/${id}/cancelar/`, {
      method: "POST",
      body: JSON.stringify({ motivo, ...(destino ? { destino } : {}) }),
    }),
  mermas: ({ desde = "", hasta = "" } = {}) => {
    const q = new URLSearchParams();
    if (desde) q.set("desde", desde);
    if (hasta) q.set("hasta", hasta);
    const qs = q.toString();
    return request(`/api/inventario/mermas/${qs ? `?${qs}` : ""}`).then(asList);
  },
  /** Ventas y pedidos que no se pudieron descontar bien (sin receta o sin stock). */
  ventasSinStock: ({ desde = "", hasta = "" } = {}) => {
    const q = new URLSearchParams();
    if (desde) q.set("desde", desde);
    if (hasta) q.set("hasta", hasta);
    const qs = q.toString();
    return request(`/api/inventario/sin-stock/${qs ? `?${qs}` : ""}`).then(asList);
  },
  preparacion: (id) => request(`/api/inventario/${id}/preparacion/`),
  /** Registrar compra: se suma a lo que había. body: {peso_kg} o {cantidad}, nota. */
  compraInventario: (id, body) =>
    request(`/api/inventario/${id}/compra/`, { method: "POST", body: JSON.stringify(body) }),
  /** Registrar merma manual: resta lo perdido. body: {peso_kg|cantidad, motivo: "vencido"|"otro", nota}. */
  mermaInventario: (id, body) =>
    request(`/api/inventario/${id}/merma/`, { method: "POST", body: JSON.stringify(body) }),
  alertasInventario: () => request("/api/inventario/alertas/"),
  /** Porciones del Arma tu Roll / Gohan y toppings (sin receta por producto). */
  porciones: () => request("/api/inventario/porciones/"),
  guardarPorcion: (componente, ingredientes) =>
    request("/api/inventario/porciones/", {
      method: "PUT",
      body: JSON.stringify({ componente, ingredientes }),
    }),
  guardarPreparacion: (id, componentes) =>
    request(`/api/inventario/${id}/preparacion/`, {
      method: "PUT",
      body: JSON.stringify(componentes),
    }),
  cajaPreview: (fecha) => {
    const q = fecha ? `?fecha=${fecha}` : "";
    return request(`/api/caja-diaria/preview/${q}`);
  },
  cerrarCaja: (fecha) =>
    request("/api/caja-diaria/", {
      method: "POST",
      body: JSON.stringify({ fecha }),
    }),
  cajas: () => request("/api/caja-diaria/").then(asList),
  /** Turnos de caja: el administrador abre (con fondo) y cierra (con efectivo contado). */
  turnoActual: () => request("/api/turnos/actual/"),
  abrirTurno: (fondo_inicial, observacion = "") =>
    request("/api/turnos/abrir/", {
      method: "POST",
      body: JSON.stringify({ fondo_inicial, observacion }),
    }),
  cerrarTurno: (id, efectivo_contado, observacion = "") =>
    request(`/api/turnos/${id}/cerrar/`, {
      method: "POST",
      body: JSON.stringify({ efectivo_contado, observacion }),
    }),
  egresos: (fecha) => {
    const q = fecha ? `?fecha=${fecha}` : "";
    return request(`/api/egresos/${q}`).then(asList);
  },
  crearEgreso: (body) =>
    request("/api/egresos/", { method: "POST", body: JSON.stringify(body) }),
  anularEgreso: (id) =>
    request(`/api/egresos/${id}/`, {
      method: "PATCH",
      body: JSON.stringify({ estado: "anulado" }),
    }),
  gastos: (filtros = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(filtros)) {
      if (v) params.set(k, v);
    }
    const q = params.toString() ? `?${params}` : "";
    return fetchAllPages(`/api/gastos/${q}`);
  },
  crearGasto: (body) =>
    request("/api/gastos/", { method: "POST", body: JSON.stringify(body) }),
  anularGasto: (id) =>
    request(`/api/gastos/${id}/`, {
      method: "PATCH",
      body: JSON.stringify({ estado: "anulado" }),
    }),
  resumenGastos: (desde, hasta) =>
    request(`/api/gastos/resumen/?desde=${desde}&hasta=${hasta}`),
  efectivoDisponible: (fecha) => {
    const q = fecha ? `?fecha=${fecha}` : "";
    return request(`/api/egresos/efectivo-disponible/${q}`);
  },
  reporteDiario: (fecha) => {
    const q = fecha ? `?fecha=${fecha}` : "";
    return request(`/api/reportes/diario/${q}`);
  },
  zonasDelivery: () => request("/api/zonas-delivery/").then(asList),
  crearZonaDelivery: (body) =>
    request("/api/zonas-delivery/", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  actualizarZonaDelivery: (id, body) =>
    request(`/api/zonas-delivery/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  eliminarZonaDelivery: (id) =>
    request(`/api/zonas-delivery/${id}/`, { method: "DELETE" }),
  horarioPedidosConfig: () => request("/api/horario-pedidos/config/"),
  guardarHorarioPedidos: (body) =>
    request("/api/horario-pedidos/config/", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  usuarios: () => request("/api/usuarios/").then(asList),
  crearUsuario: (body) =>
    request("/api/usuarios/", { method: "POST", body: JSON.stringify(body) }),
  actualizarUsuario: (id, body) =>
    request(`/api/usuarios/${id}/`, { method: "PATCH", body: JSON.stringify(body) }),
  desactivarUsuario: (id) =>
    request(`/api/usuarios/${id}/desactivar/`, { method: "POST" }),
  activarUsuario: (id) =>
    request(`/api/usuarios/${id}/activar/`, { method: "POST" }),
  cambiarClaveUsuario: (id, password) =>
    request(`/api/usuarios/${id}/cambiar-clave/`, {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
};
