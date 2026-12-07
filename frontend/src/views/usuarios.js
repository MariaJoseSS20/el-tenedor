/** Usuarios del equipo (solo Administrador): crear, editar, restablecer contraseña y desactivar. */

import { api } from "../api.js";
import { escapeHtml } from "../dom.js";
import { elegirOpcion, state, toast } from "../state.js";

/** Texto legible a partir de un error de la API (puede venir como JSON por campo). */
export function mensajeErrorApi(e) {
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

export function renderUsuarios() {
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

/** Engancha los eventos de la vista. `render` vuelve a dibujar la app. */
export function bindUsuarios(render) {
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
}
