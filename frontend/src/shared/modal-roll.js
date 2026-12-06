/** Lógica y bloques compartidos del modal "Arma tu Roll" (POS y carta web). */

import { escapeHtml } from "../dom.js";
import {
  ACOMP_QUESO,
  PRECIO_SALSA_EXTRA_ROLL,
  RELLENOS_ROLL,
  SALSAS_ROLL,
  VEGETALES_ROLL,
  emptySalsasRollState,
  emptyToppingsState,
  envolturasDisponibles,
  precioUnitarioRoll,
  salsasSeleccionadasRoll,
  toppingsDisponibles,
  toppingsSeleccionados,
} from "../rolls.js";
import { money } from "./format.js";

export function createEmptyRollConfig() {
  return {
    envoltura: null,
    relleno: null,
    acompanamientoTipo: null,
    vegetal: null,
    toppings: emptyToppingsState(),
    salsas: emptySalsasRollState(),
    cantidad: 1,
  };
}

export function rollModalSnapshot(cfg, productos) {
  const envOpts = envolturasDisponibles(productos);
  const topOpts = toppingsDisponibles(productos);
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

export function syncRollChips(cfg) {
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
}

export function renderRollOptionBlocks(cfg, { envOpts, topOpts, salsas }, ui) {
  const { blockClass, chipsClass, chipClass, titles, showSalsasNote = false } = ui;
  return `
    <div class="${blockClass}">
      ${titles.envoltura}
      <div class="${chipsClass}">
        ${envOpts
          .map(
            (e) => `
          <button type="button" class="${chipClass} ${
            cfg.envoltura === e.env ? "is-on" : ""
          }" data-roll-env="${escapeHtml(e.env)}" aria-pressed="${
            cfg.envoltura === e.env
          }">${escapeHtml(e.env)} · ${money(e.precio)}</button>`
          )
          .join("")}
      </div>
    </div>
    <div class="${blockClass}">
      ${titles.relleno}
      <div class="${chipsClass}">
        ${RELLENOS_ROLL.map(
          (r) => `
          <button type="button" class="${chipClass} ${
            cfg.relleno === r ? "is-on" : ""
          }" data-roll-relleno="${escapeHtml(r)}" aria-pressed="${
            cfg.relleno === r
          }">${escapeHtml(r)}</button>`
        ).join("")}
      </div>
    </div>
    <div class="${blockClass}">
      ${titles.acomp}
      <div class="${chipsClass}">
        <button type="button" class="${chipClass} ${
          cfg.acompanamientoTipo === "queso" ? "is-on" : ""
        }" data-roll-acomp="queso" aria-pressed="${
          cfg.acompanamientoTipo === "queso"
        }">${escapeHtml(ACOMP_QUESO)}</button>
        ${VEGETALES_ROLL.map(
          (v) => `
          <button type="button" class="${chipClass} ${
            cfg.acompanamientoTipo === "vegetal" && cfg.vegetal === v ? "is-on" : ""
          }" data-roll-acomp="vegetal" data-roll-vegetal="${escapeHtml(v)}" aria-pressed="${
            cfg.acompanamientoTipo === "vegetal" && cfg.vegetal === v
          }">${escapeHtml(v)}</button>`
        ).join("")}
      </div>
    </div>
    ${
      topOpts.length
        ? `<div class="${blockClass}">
      ${titles.topping}
      <div class="${chipsClass}">
        ${topOpts
          .map(
            (t) => `
          <button type="button" class="${chipClass} ${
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
    <div class="${blockClass}">
      ${titles.salsas(money(PRECIO_SALSA_EXTRA_ROLL))}
      <div class="${chipsClass}">
        ${SALSAS_ROLL.map(
          (s) => `
          <button type="button" class="${chipClass} ${
            cfg.salsas[s] ? "is-on" : ""
          }" data-roll-salsa="${escapeHtml(s)}" aria-pressed="${Boolean(
            cfg.salsas[s]
          )}">${escapeHtml(s)}</button>`
        ).join("")}
      </div>
      ${showSalsasNote && salsas.length ? `<p class="pedir-modal-note">${salsas.length} salsa(s)</p>` : ""}
    </div>
  `;
}
