/** Lógica y bloques compartidos del modal "Arma tu Gohan" (POS y carta web). */

import { escapeHtml } from "../dom.js";
import {
  ESPOLVOREADOS_GOHAN,
  PROTEINAS_GOHAN,
  VEGETALES_GOHAN,
  precioUnitarioGohan,
  productoFuray,
  productoGohan,
} from "../gohan.js";
import { money } from "./format.js";

export function gohanModalSnapshot(cfg, productos) {
  const p = cfg.producto || productoGohan(productos);
  const furay = productoFuray(productos);
  const precioFuray = furay ? Number(furay.precio) || 0 : 0;
  const unit = precioUnitarioGohan(p?.precio, cfg.furay, precioFuray);
  return { p, furay, precioFuray, unit, cant: cfg.cantidad || 1 };
}

export function syncGohanChips(cfg) {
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
}

export function renderGohanOptionBlocks(cfg, { furay, precioFuray }, ui) {
  const { blockClass, chipsClass, chipClass, introHtml, titles, vegErrorHtml } = ui;
  const vegCount = (cfg.vegetales || []).length;
  return `
    ${introHtml}
    <div class="${blockClass}">
      ${titles.espolvoreado}
      <div class="${chipsClass}">
        ${ESPOLVOREADOS_GOHAN.map(
          (e) => `
          <button type="button" class="${chipClass} ${
            cfg.espolvoreado === e ? "is-on" : ""
          }" data-gohan-espol="${escapeHtml(e)}" aria-pressed="${
            cfg.espolvoreado === e
          }">${escapeHtml(e)}</button>`
        ).join("")}
      </div>
    </div>
    <div class="${blockClass}">
      ${titles.proteina}
      <div class="${chipsClass}">
        ${PROTEINAS_GOHAN.map(
          (r) => `
          <button type="button" class="${chipClass} ${
            cfg.proteina === r ? "is-on" : ""
          }" data-gohan-proteina="${escapeHtml(r)}" aria-pressed="${
            cfg.proteina === r
          }">${escapeHtml(r)}</button>`
        ).join("")}
      </div>
      ${
        furay
          ? `<div class="${chipsClass}" style="margin-top:8px">
          <button type="button" class="${chipClass} ${
            cfg.furay ? "is-on" : ""
          }" id="btn-gohan-furay" aria-pressed="${Boolean(cfg.furay)}">Furay · +${money(
            precioFuray
          )}</button>
        </div>`
          : ""
      }
    </div>
    <div class="${blockClass}">
      ${titles.vegetales(vegCount)}
      ${vegErrorHtml(cfg.vegError)}
      <div class="${chipsClass}">
        ${VEGETALES_GOHAN.map(
          (v) => `
          <button type="button" class="${chipClass} ${
            (cfg.vegetales || []).includes(v) ? "is-on" : ""
          }" data-gohan-veg="${escapeHtml(v)}" aria-pressed="${(cfg.vegetales || []).includes(
            v
          )}">${escapeHtml(v)}</button>`
        ).join("")}
      </div>
    </div>
  `;
}
