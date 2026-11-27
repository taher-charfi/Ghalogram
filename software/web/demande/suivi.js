// /suivi/{token}  the grower follows the request: progress, appointment, orchards, reports; move or cancel.
// /accord/{token} the absent owner gives or refuses consent.
// API: /public/requests/track/*, /public/requests/consent/* (backend/app/routers/requests_public.py)
import { S } from "./strings.js";
import { VARIETY_AR } from "../i18n.js";
import { drawOrchard, satelliteMap } from "./map.js";

let main, ctx;
const L = () => ctx.lang();
const t = (k) => S[L()][k] ?? S.fr[k] ?? k;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const vName = (v) => (L() === "ar" ? VARIETY_AR[v] || v : v);
const fNum = (x, d = 0) => Number(x).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/ /g, " ");
const fDay = (iso, opts = { weekday: "long", day: "numeric", month: "long" }) =>
  new Date(String(iso).slice(0, 10) + "T12:00:00").toLocaleDateString(L() === "ar" ? "ar-TN" : "fr-FR", opts);
const STATUS_TONE = { awaiting_consent: "warn", submitted: "muted", scheduled: "ok", done: "ok", cancelled: "bad", rejected: "bad" };

async function call(method, path, body) {
  const r = await fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  if (r.status === 404) return { notFound: true };
  const j = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof j?.detail === "string" ? j.detail : t("err"));
  return j;
}
const stateView = (title, body) => { main.innerHTML = `<div class="card state"><h1>${esc(title)}</h1><p>${esc(body)}</p></div>`; };

// ---------------------------------------------------------------- tracking
export async function renderSuivi(mainEl, helpers, token) {
  main = mainEl; ctx = helpers;
  document.title = `${t("t_title")} · Ghalogram`;
  main.innerHTML = `<div class="skeleton"><div style="height:40px;width:40%"></div><div style="height:140px"></div><div style="height:260px"></div></div>`;
  let v;
  try { v = await call("GET", `/public/requests/track/${encodeURIComponent(token)}`); } catch { return stateView(t("err"), ""); }
  if (v.notFound) return stateView(t("nf_t"), t("nf_p"));
  const ap = v.appointment;
  main.innerHTML = `<div class="dm">
    <header class="dm-head"><span class="eyebrow">${t("t_ref")} <span class="mono">${esc(v.ref)}</span></span>
      <h1>${t("t_title")}</h1><span class="pill ${STATUS_TONE[v.status]}">${t(`st_${v.status}`)}</span></header>

    <ol class="dm-track">${v.steps.map((s) => `<li class="${s.done ? "done" : ""}"><b>${s.done ? "✓" : ""}</b><span>${t(`step_${s.key}`)}</span></li>`).join("")}</ol>

    <div class="dm-cols">
      <section class="card dm-card">
        ${v.owner_pending ? `<p class="dm-note warn">${t("waiting_owner")} <b>${esc(v.owner_pending)}</b>.</p>` : ""}
        <div class="dm-appt">
          <span class="eyebrow">${ap ? t("appointment") : t("wished")}</span>
          ${ap ? `<div class="dm-appt-day"><b>${fDay(ap.day, { day: "numeric" })}</b><span>${fDay(ap.day, { month: "long" })}</span></div>
                  <p>${fDay(ap.day, { weekday: "long" })} · ${t(`per_${ap.period}`)}${ap.operator ? ` · ${t("operator")} : ${esc(ap.operator)}` : ""}</p>`
               : v.wished.day ? `<p><b>${fDay(v.wished.day)}</b> · ${t(`per_${v.wished.period}`)}${v.wished.tour_area ? ` · ${t("tour")} ${esc(v.wished.tour_area)}` : ""}</p>` : "<p>—</p>"}
        </div>
        <dl class="kv"><dt>${t("price_t")}</dt><dd>${fNum(v.price_estimate_dt)} DT</dd><dt>${t("duration")}</dt><dd>${v.duration_min} ${t("min")}</dd></dl>
        ${v.reports.length ? `<h3 class="dm-h3">${t("reports")}</h3>${v.reports.map((r) =>
          `<a class="dm-report" href="${esc(r.share_url)}"><b>${esc(r.orchard)}</b><span>${fNum(r.kg / 1000, 1)} t · ${fNum(r.kg_low / 1000, 1)}–${fNum(r.kg_high / 1000, 1)} t</span><i>${t("see_report")} →</i></a>`).join("")}` : ""}
        ${v.can_change ? `<div class="dm-row"><button class="btn ghost sm" id="tMove">${t("move")}</button><button class="btn ghost sm" id="tCancel">${t("cancel")}</button></div>
          <div id="tDays" hidden></div>` : ""}
        <p class="dm-err" role="alert" id="dmErr"></p>
      </section>
      <section class="card dm-card">
        <h3 class="dm-h3">${t("orchards")}</h3>
        <div class="dm-map small" id="tMap"></div>
        ${v.orchards.map((o) => `<div class="dm-orch"><b>${esc(o.name)}</b>
          <span>${esc(vName(o.variety))} · ${fNum(o.trees)} ${t("t_trees")}${o.area_ha ? ` · ${fNum(o.area_ha, 2)} ${t("ha")}` : ""}</span>
          <span class="pill ${o.layout_status === "verified" ? "ok" : "muted"}">${t(`layout_${o.layout_status}`)}</span></div>`).join("")}
      </section>
    </div></div>`;

  satelliteMap(main.querySelector("#tMap"), { interactive: true }).then((map) => {
    const bounds = v.orchards.map((o) => drawOrchard(map, o)).filter(Boolean);
    if (bounds.length) map.fitBounds(bounds.reduce((a, b) => a.extend(b)), { padding: [24, 24], maxZoom: 18 });
  }).catch(() => { main.querySelector("#tMap").innerHTML = `<p class="dm-map-err">${t("map_err")}</p>`; });

  const err = (m) => { main.querySelector("#dmErr").textContent = m; };
  main.querySelector("#tCancel")?.addEventListener("click", async () => {
    if (!confirm(t("cancel_q"))) return;
    try { await call("POST", `/public/requests/track/${token}/cancel`); renderSuivi(main, ctx, token); } catch (e) { err(e.message); }
  });
  main.querySelector("#tMove")?.addEventListener("click", async () => {
    const box = main.querySelector("#tDays");
    box.hidden = false;
    let days;
    try { days = await call("GET", `/public/requests/track/${token}/days`); } catch (e) { return err(e.message); }
    let pick = null, period = "any";
    box.innerHTML = `<h3 class="dm-h3">${t("move_t")}</h3>
      <div class="dm-days">${days.map((d) => `<button type="button" class="dm-day ${d.kind}" data-day="${d.day}" data-tour="${d.tour_id || ""}">
        <b>${fDay(d.day, { weekday: "short" })}</b><span class="n">${fDay(d.day, { day: "numeric" })}</span><span>${fDay(d.day, { month: "short" })}</span></button>`).join("")}</div>
      <div class="seg" role="group">${["any", "morning", "afternoon"].map((p) => `<button type="button" data-per="${p}" aria-pressed="${p === "any"}">${t(`per_${p}`)}</button>`).join("")}</div>
      <button class="btn sm" id="tMoveOk" disabled>${t("next")}</button>`;
    box.querySelectorAll("[data-day]").forEach((b) => b.onclick = () => {
      pick = { day: b.dataset.day, tour_id: b.dataset.tour || null };
      box.querySelectorAll("[data-day]").forEach((x) => x.setAttribute("aria-pressed", x === b));
      box.querySelector("#tMoveOk").disabled = false;
    });
    box.querySelectorAll("[data-per]").forEach((b) => b.onclick = () => { period = b.dataset.per; box.querySelectorAll("[data-per]").forEach((x) => x.setAttribute("aria-pressed", x === b)); });
    box.querySelector("#tMoveOk").onclick = async () => {
      try { await call("POST", `/public/requests/track/${token}/move`, { ...pick, period }); alert(t("move_ok")); renderSuivi(main, ctx, token); }
      catch (e) { err(e.message); }
    };
  });
}

// ---------------------------------------------------------------- owner's consent
export async function renderAccord(mainEl, helpers, token) {
  main = mainEl; ctx = helpers;
  document.title = `${t("a_title")} · Ghalogram`;
  let v;
  try { v = await call("GET", `/public/requests/consent/${encodeURIComponent(token)}`); } catch { return stateView(t("err"), ""); }
  if (v.notFound) return stateView(t("a_title"), t("a_nf"));
  main.innerHTML = `<div class="dm dm-narrow">
    <header class="dm-head"><span class="eyebrow">${t("t_ref")} <span class="mono">${esc(v.ref)}</span></span><h1>${t("a_title")}</h1>
      <p><b>${esc(v.requester)}</b> ${t("a_lead")}</p></header>
    <section class="card dm-card">
      <div class="dm-map small" id="aMap"></div>
      ${v.orchards.map((o) => `<div class="dm-orch"><b>${esc(o.name)}</b><span>${esc(o.village)} · ${esc(vName(o.variety))}</span></div>`).join("")}
      ${v.wished_day ? `<p class="fine">${t("wished")} : ${fDay(v.wished_day)}</p>` : ""}
      <h3 class="dm-h3">${t("a_what")}</h3>
      <ul class="dm-list">${t("a_what_l").map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <label class="dm-notes">${t("a_name")}<input id="aName" value="${esc(v.owner)}" autocomplete="name"></label>
      <div class="dm-row"><button class="btn" id="aYes">${t("a_yes")}</button><button class="btn ghost" id="aNo">${t("a_no")}</button></div>
      <p class="dm-err" role="alert" id="dmErr"></p>
    </section></div>`;
  satelliteMap(main.querySelector("#aMap")).then((map) => {
    const b = v.orchards.map((o) => drawOrchard(map, o)).filter(Boolean);
    if (b.length) map.fitBounds(b.reduce((a, c) => a.extend(c)), { padding: [24, 24], maxZoom: 18 });
  }).catch(() => {});
  const answer = async (accept) => {
    try {
      await call("POST", `/public/requests/consent/${token}`, { accept, name: main.querySelector("#aName").value });
      stateView(accept ? t("a_yes_t") : t("a_no_t"), accept ? "" : t("a_no_p"));
    } catch (e) { main.querySelector("#dmErr").textContent = e.message; }
  };
  main.querySelector("#aYes").onclick = () => answer(true);
  main.querySelector("#aNo").onclick = () => answer(false);
}
