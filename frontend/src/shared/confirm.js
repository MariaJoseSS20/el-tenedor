/**
 * Confirmación con el diseño del POS (overlay + panel), no el confirm() del navegador.
 * @param {string} mensaje
 * @param {{ title?: string, confirmLabel?: string, cancelLabel?: string }} [opts]
 * @returns {Promise<boolean>}
 */
export function confirmarAccion(mensaje, opts = {}) {
  const title = opts.title || "Confirmar";
  const confirmLabel = opts.confirmLabel || "Aceptar";
  const cancelLabel = opts.cancelLabel || "Cancelar";

  return new Promise((resolve) => {
    document.getElementById("confirm-overlay")?.remove();

    const overlay = document.createElement("div");
    overlay.id = "confirm-overlay";
    overlay.className = "pedido-overlay";
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.setAttribute("aria-labelledby", "confirm-title");

    overlay.innerHTML = `
      <div class="pedido-modal" style="max-width:420px">
        <header class="pedido-modal-head">
          <h2 id="confirm-title">${escapeHtml(title)}</h2>
          <button type="button" class="modal-x" data-confirm-cancel aria-label="Cerrar">×</button>
        </header>
        <div class="pedido-modal-body">
          <p style="margin:0;line-height:1.45;color:var(--navy)">${escapeHtml(mensaje)}</p>
        </div>
        <footer class="pedido-modal-foot row-actions" style="margin:0;justify-content:flex-end;gap:10px">
          <button type="button" class="btn btn-ghost" data-confirm-cancel style="width:auto">${escapeHtml(cancelLabel)}</button>
          <button type="button" class="btn btn-primary" data-confirm-ok style="width:auto">${escapeHtml(confirmLabel)}</button>
        </footer>
      </div>
    `;

    const cerrar = (ok) => {
      overlay.remove();
      document.removeEventListener("keydown", onKey);
      resolve(ok);
    };

    const onKey = (e) => {
      if (e.key === "Escape") cerrar(false);
      if (e.key === "Enter") {
        e.preventDefault();
        cerrar(true);
      }
    };

    overlay.addEventListener("click", (e) => {
      if (e.target === overlay) cerrar(false);
    });
    overlay.querySelectorAll("[data-confirm-cancel]").forEach((btn) => {
      btn.addEventListener("click", () => cerrar(false));
    });
    overlay.querySelector("[data-confirm-ok]")?.addEventListener("click", () => cerrar(true));

    document.addEventListener("keydown", onKey);
    document.body.append(overlay);
    overlay.querySelector("[data-confirm-ok]")?.focus();
  });
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
