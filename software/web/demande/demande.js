// /demande — the grower asks for a measurement, in 5 steps:
//   1 Verger      pin on the satellite map, optional outline, variety, trees, access
//   2 Besoin      purpose, deadline, harvest month
//   3 Rendez-vous estimated price + days offered (tour days first), period
//   4 Vous        name, phone (one-time code), owner or not, consent
//   5 Envoyer     summary, send -> reference + private tracking link
// API: /public/requests/* (backend/app/routers/requests_public.py). The draft stays on this device only.
import { S } from "./strings.js";
import { VARIETY_AR } from "../i18n.js";
import { OutlineTool, areaHa, crosses, satelliteMap } from "./map.js";

const DRAFT_KEY = "ghalo-demande-draft";
const blankOrchard = () => ({ name: "", village: "", pin: null, outline: [], variety: "", trees: "", trees_unknown: false,
                              rows: "", age: "", ripeness: "", access_note: "" });
const fresh = () => ({ step: 0, cur: 0, orchards: [blankOrchard()], purpose: "sell", deadline: "", harvest_month: "",
                       appointment: { day: null, period: "any", tour_id: null }, someone_present: true,
                       requester: { name: "", phone: "", village: "", kind: "grower", is_owner: true },
                       owner: { name: "", phone: "" }, consent: false, notes: "" });

let st, main, ctx, config, quote = null, proof = null, devCode = null, map = null, tool = null;
const L = () => ctx.lang();
const t = (k) => S[L()][k] ?? S.fr[k] ?? k;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const vName = (v) => (L() === "ar" ? VARIETY_AR[v] || v : v);
const fNum = (x, d = 0) => Number(x).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/ /g, " ");
const fDay = (iso, opts = { weekday: "long", day: "numeric", month: "long" }) =>
  new Date(iso + "T12:00:00").toLocaleDateString(L() === "ar" ? "ar-TN" : "fr-FR", opts);

const save = () => { try { localStorage.setItem(DRAFT_KEY, JSON.stringify(st)); } catch { /* storage blocked */ } };
const load = () => { try { return JSON.parse(localStorage.getItem(DRAFT_KEY)); } catch { return null; } };

async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof j?.detail === "string" ? j.detail : t("err"));
  return j;
}

// ---------------------------------------------------------------- entry
export async function renderDemande(mainEl, helpers) {
  main = mainEl; ctx = helpers;
  document.title = `${t("d_title")} · Ghalogram`;
  if (!st) st = { ...fresh(), ...(load() || {}) };
  if (!config) {
    main.innerHTML = `<div class="skeleton"><div style="height:40px;width:50%"></div><div style="height:380px"></div></div>`;
    try { config = await (await fetch("/public/requests/config")).json(); } catch { config = { varieties: [], phone_verification: "off", center: { lat: 36.62, lon: 10.6, zoom: 11 } }; }
  }
  draw();
}

function draw() {
  if (map) { map.remove(); map = null; tool = null; }
  const steps = t("steps");
  main.innerHTML = `<div class="dm">
    <header class="dm-head"><span class="eyebrow">Ghalogram</span><h1>${t("d_title")}</h1><p>${t("d_lead")}</p></header>
    <ol class="dm-steps" aria-label="Étapes">${steps.map((s, i) =>
      `<li class="${i < st.step ? "done" : i === st.step ? "now" : ""}"><b>${i < st.step ? "✓" : i + 1}</b><span>${s}</span></li>`).join("")}</ol>
    <section class="card dm-card" id="dmStep"></section>
    <p class="dm-err" role="alert" id="dmErr"></p>
    <nav class="dm-nav">
      ${st.step > 0 ? `<button class="btn ghost" id="dmBack" type="button">${t("back")}</button>` : "<span></span>"}
      <button class="btn" id="dmNext" type="button">${st.step === 4 ? t("send") : t("next")}</button>
    </nav></div>`;
  const box = main.querySelector("#dmStep");
  [stepOrchard, stepNeed, stepDay, stepYou, stepSummary][st.step](box);
  main.querySelector("#dmBack")?.addEventListener("click", () => { st.step--; save(); draw(); scrollTo({ top: 0, behavior: "smooth" }); });
  main.querySelector("#dmNext").addEventListener("click", next);
}

const fail = (msg) => { const e = main.querySelector("#dmErr"); e.textContent = msg; e.scrollIntoView({ block: "center", behavior: "smooth" }); return false; };

async function next() {
  main.querySelector("#dmErr").textContent = "";
  const ok = [checkOrchards, () => true, checkDay, checkYou, () => true][st.step]();
  if (!ok) return;
  if (st.step === 4) return send();
  st.step++; save(); draw(); scrollTo({ top: 0, behavior: "smooth" });
}

// ---------------------------------------------------------------- 1 orchard
function stepOrchard(box) {
  const o = st.orchards[st.cur];
  const vars = config.varieties.length ? config.varieties : ["Maltaise demi-sanguine", "Thomson navel", "Clementine"];
  const opt = (k, val, cur) => `<option value="${val}" ${val === cur ? "selected" : ""}>${t(k)}</option>`;
  box.innerHTML = `
    ${st.orchards.length > 1 ? `<div class="chips dm-tabs">${st.orchards.map((_, i) => `<button class="chip" data-tab="${i}" aria-pressed="${i === st.cur}">${t("orchard_n")} ${i + 1}</button>`).join("")}</div>` : ""}
    <div class="dm-sec"><h2>${t("s1_t")}</h2><p>${t("s1_p")}</p></div>
    <div class="dm-map-wrap">
      <div class="dm-map" id="dmMap"><p class="fine" style="padding:16px">…</p></div>
      <div class="dm-map-tools">
        <div class="seg" role="group"><button type="button" data-mode="pin">📍 ${t("mode_pin")}</button><button type="button" data-mode="outline">✏️ ${t("mode_outline")}</button></div>
        <button class="btn sm ghost" type="button" id="dmLocate">◎ ${t("locate")}</button>
      </div>
      <div class="dm-row dm-coords">
        <input id="dmCoords" type="text" inputmode="text" autocomplete="off" placeholder="${t("coords_ph")}">
        <button class="btn sm ghost" type="button" id="dmGo">${t("coords_go")}</button>
      </div>
      <div class="dm-outline-bar" id="dmBar"></div>
    </div>
    <div class="dm-grid">
      <label>${t("variety")}<select name="variety"><option value="">—</option>${vars.map((v) => `<option value="${esc(v)}" ${v === o.variety ? "selected" : ""}>${esc(vName(v))}</option>`).join("")}</select></label>
      <label>${t("trees")}<input name="trees" type="number" min="1" max="50000" inputmode="numeric" value="${esc(o.trees)}" ${o.trees_unknown ? "disabled" : ""}>
        <span class="check-in"><input type="checkbox" name="trees_unknown" ${o.trees_unknown ? "checked" : ""}> ${t("trees_unknown")}</span></label>
      <label>${t("rows")}<input name="rows" type="number" min="1" inputmode="numeric" value="${esc(o.rows)}"></label>
      <label>${t("age")}<select name="age">${opt("none", "", o.age)}${["young", "adult", "old", "mixed"].map((k) => opt(`age_${k}`, k, o.age)).join("")}</select></label>
      <label>${t("ripeness")}<select name="ripeness">${opt("none", "", o.ripeness)}${["green", "turning", "ripe"].map((k) => opt(`r_${k}`, k, o.ripeness)).join("")}</select></label>
      <label>${t("o_village")}<input name="village" value="${esc(o.village)}" autocomplete="address-level2"></label>
      <label>${t("o_name")}<input name="name" value="${esc(o.name)}" placeholder="${esc(t("o_name_ph"))}"></label>
      <label class="wide">${t("access")}<input name="access_note" value="${esc(o.access_note)}" placeholder="${esc(t("access_ph"))}"></label>
    </div>
    <div class="dm-row">
      ${st.orchards.length < 5 ? `<button class="btn sm ghost" type="button" id="dmAdd">＋ ${t("add_orchard")}</button>` : ""}
      ${st.orchards.length > 1 ? `<button class="btn sm ghost" type="button" id="dmDel">${t("remove_orchard")}</button>` : ""}
    </div>`;

  box.querySelectorAll("input, select").forEach((el) => el.addEventListener("input", () => {
    if (el.name === "trees_unknown") { o.trees_unknown = el.checked; box.querySelector("[name=trees]").disabled = el.checked; }
    else o[el.name] = el.value;
    save();
  }));
  box.querySelectorAll("[data-tab]").forEach((b) => b.onclick = () => { st.cur = +b.dataset.tab; save(); draw(); });
  box.querySelector("#dmAdd")?.addEventListener("click", () => { st.orchards.push({ ...blankOrchard(), village: o.village, variety: o.variety }); st.cur = st.orchards.length - 1; save(); draw(); });
  box.querySelector("#dmDel")?.addEventListener("click", () => { st.orchards.splice(st.cur, 1); st.cur = 0; save(); draw(); });
  mountMap(box, o);
}

async function mountMap(box, o) {
  const el = box.querySelector("#dmMap"), bar = box.querySelector("#dmBar");
  const c = config.center || { lat: 36.62, lon: 10.6, zoom: 11 };
  try {
    map = await satelliteMap(el, { center: [c.lat, c.lon], zoom: c.zoom });
  } catch { el.innerHTML = `<p class="dm-map-err">${t("map_err")}</p>`; return; }
  el.querySelector(".fine")?.remove();
  tool = new OutlineTool(map, { pin: o.pin, outline: o.outline, onChange: ({ pin, outline }) => {
    o.pin = pin; o.outline = outline; save(); showBar();
  } });
  tool.fit();
  const setMode = (m) => { tool.setMode(m); box.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.mode === m)); showBar(); };
  box.querySelectorAll("[data-mode]").forEach((b) => b.onclick = () => setMode(b.dataset.mode));
  setMode(o.outline.length ? "outline" : "pin");
  box.querySelector("#dmLocate").onclick = () => {
    // browsers give the position only to secure pages (https or localhost): say so instead of doing nothing
    if (!window.isSecureContext || !navigator.geolocation) return fail(t("loc_insecure"));
    const err = main.querySelector("#dmErr");
    if (err) err.textContent = t("locating");
    navigator.geolocation.getCurrentPosition((p) => {
      if (err) err.textContent = "";
      map.setView([p.coords.latitude, p.coords.longitude], 18);
      if (!o.pin) tool.tap({ lat: p.coords.latitude, lng: p.coords.longitude });
    }, () => fail(t("loc_denied")), { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
  };

  // position typed or pasted from Google Maps: "36.81, 10.18", or a long link with @lat,lng / q=lat,lng / !3dlat!4dlng
  const go = () => {
    const c = map.getCenter(), p = parseCoords(box.querySelector("#dmCoords").value, { lat: c.lat, lng: c.lng });
    if (!p) return fail(t("coords_bad"));
    main.querySelector("#dmErr").textContent = "";
    map.setView([p.lat, p.lng], 18);
    if (!o.pin) tool.tap(p);
  };
  box.querySelector("#dmGo").onclick = go;
  box.querySelector("#dmCoords").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); go(); } };

  function showBar() {
    const n = o.outline.length, a = areaHa(o.outline), bad = n >= 4 && crosses(o.outline);
    bar.innerHTML = tool.mode === "outline"
      ? `<span class="fine">${t("outline_help")}</span>
         <span class="dm-area ${bad ? "bad" : ""}">${bad ? t("crossing") : n >= 3 ? `${t("area")} : <b>${fNum(a, 2)} ${t("ha")}</b> · ${n} ${t("corners")}` : `${n} ${t("corners")}`}</span>
         <span class="dm-row"><button class="btn sm ghost" type="button" data-act="undo" ${n ? "" : "disabled"}>↶ ${t("undo")}</button>
         <button class="btn sm ghost" type="button" data-act="clear" ${n ? "" : "disabled"}>${t("clear")}</button></span>`
      : `<span class="fine">${o.pin ? (n >= 3 ? `${t("area")} : <b>${fNum(a, 2)} ${t("ha")}</b>` : t("no_outline")) : t("pin_needed")}</span>`;
    bar.querySelector("[data-act=undo]")?.addEventListener("click", () => tool.undo());
    bar.querySelector("[data-act=clear]")?.addEventListener("click", () => tool.clear());
  }
}

function checkOrchards() {
  for (let i = 0; i < st.orchards.length; i++) {
    const o = st.orchards[i], go = (m) => { if (st.cur !== i) { st.cur = i; draw(); } return fail(m); };
    if (!o.pin && o.outline.length < 3) return go(t("pin_needed"));
    if (o.outline.length && o.outline.length < 3) return go(t("outline_help"));
    if (o.outline.length >= 4 && crosses(o.outline)) return go(t("crossing"));
    if (!o.variety) return go(t("req_variety"));
  }
  return true;
}

const orchardPayload = (o) => {
  const c = o.outline.length >= 3 ? o.outline : null;
  const loc = o.pin || { lat: c.reduce((s, p) => s + p.lat, 0) / c.length, lon: c.reduce((s, p) => s + p.lon, 0) / c.length };
  return { name: o.name, village: o.village || st.requester.village, location: loc, outline: c, variety: o.variety,
           trees: !o.trees_unknown && +o.trees > 0 ? +o.trees : null, rows: +o.rows > 0 ? +o.rows : null,
           age: o.age, ripeness: o.ripeness, access_note: o.access_note };
};

// ---------------------------------------------------------------- 2 need
function stepNeed(box) {
  const months = [...Array(6)].map((_, i) => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() + i); return d.toISOString().slice(0, 7); });
  box.innerHTML = `<div class="dm-sec"><h2>${t("s2_t")}</h2></div>
    <div class="dm-choices">${["sell", "negotiate", "plan", "coop", "other"].map((k) =>
      `<button type="button" class="dm-choice" data-p="${k}" aria-pressed="${st.purpose === k}">${t(`p_${k}`)}</button>`).join("")}</div>
    <div class="dm-grid">
      <label>${t("deadline")}<input type="date" name="deadline" value="${esc(st.deadline)}" min="${new Date().toISOString().slice(0, 10)}"><span class="fine">${t("deadline_help")}</span></label>
      <label>${t("harvest")}<select name="harvest_month"><option value="">${t("none")}</option>${months.map((m) =>
        `<option value="${m}" ${m === st.harvest_month ? "selected" : ""}>${new Date(m + "-15").toLocaleDateString(L() === "ar" ? "ar-TN" : "fr-FR", { month: "long", year: "numeric" })}</option>`).join("")}</select></label>
    </div>`;
  box.querySelectorAll("[data-p]").forEach((b) => b.onclick = () => {
    st.purpose = b.dataset.p; save(); box.querySelectorAll("[data-p]").forEach((x) => x.setAttribute("aria-pressed", x === b));
  });
  box.querySelectorAll("input, select").forEach((el) => el.addEventListener("input", () => { st[el.name] = el.value; quote = null; save(); }));
}

// ---------------------------------------------------------------- 3 day and price
async function stepDay(box) {
  box.innerHTML = `<div class="skeleton"><div style="height:120px"></div><div style="height:200px"></div></div>`;
  try {
    quote = await post("/public/requests/quote", { orchards: st.orchards.map(orchardPayload), deadline: st.deadline || null });
  } catch (e) { box.innerHTML = `<p class="dm-map-err">${esc(e.message)}</p>`; return; }
  const tours = quote.days.filter((d) => d.kind === "tour"), regular = quote.days.filter((d) => d.kind === "regular");
  if (st.appointment.day && !quote.days.some((d) => d.day === st.appointment.day)) st.appointment = { ...st.appointment, day: null, tour_id: null };
  const dayBtn = (d) => `<button type="button" class="dm-day ${d.kind}" data-day="${d.day}" data-tour="${d.tour_id || ""}"
      aria-pressed="${st.appointment.day === d.day}"><b>${fDay(d.day, { weekday: "short" })}</b><span class="n">${fDay(d.day, { day: "numeric" })}</span>
      <span>${fDay(d.day, { month: "short" })}</span>${d.after_deadline ? `<i class="late" title="${esc(t("after_deadline"))}">!</i>` : ""}</button>`;
  box.innerHTML = `
    <div class="dm-price">
      <div><span class="eyebrow">${t("price_t")}</span>
        <div class="dm-price-v"><b id="dmPrice">${fNum(quote.total_regular_dt)}</b> DT</div>
        <p class="fine">${t("price_p")}</p></div>
      <dl class="kv">${quote.orchards.map((o, i) => `<dt>${t("orchard_n")} ${i + 1}</dt><dd>${fNum(o.area_ha, 1)} ${t("ha")}${o.area_from === "trees" ? " ≈" : ""}</dd>`).join("")}
        <dt>${t("duration")}</dt><dd>${quote.duration_min} ${t("min")}</dd></dl>
    </div>
    <div class="dm-sec"><h2>${t("s3_t")}</h2></div>
    ${tours.length ? `<div class="dm-tour-note"><span class="pill citrus">−${fNum(quote.total_regular_dt - quote.total_tour_dt)} DT</span> ${t("tour_save")}</div>
      <div class="dm-days">${tours.map((d) => dayBtn(d)).join("")}</div>` : ""}
    ${regular.length ? `<h3 class="dm-h3">${t("regular")}</h3><div class="dm-days">${regular.map(dayBtn).join("")}</div>` : ""}
    ${!quote.days.length ? `<p class="fine">${t("no_days")}</p>` : ""}
    <h3 class="dm-h3">${t("period")}</h3>
    <div class="seg" role="group">${["any", "morning", "afternoon"].map((p) => `<button type="button" data-per="${p}" aria-pressed="${st.appointment.period === p}">${t(`per_${p}`)}</button>`).join("")}</div>
    <label class="check-in"><input type="checkbox" id="dmPresent" ${st.someone_present ? "checked" : ""}> ${t("present")}</label>`;
  const showPrice = () => {
    const tour = !!st.appointment.tour_id;
    box.querySelector("#dmPrice").textContent = fNum(tour ? quote.total_tour_dt : quote.total_regular_dt);
  };
  box.querySelectorAll("[data-day]").forEach((b) => b.onclick = () => {
    st.appointment = { ...st.appointment, day: b.dataset.day, tour_id: b.dataset.tour || null };
    box.querySelectorAll("[data-day]").forEach((x) => x.setAttribute("aria-pressed", x === b));
    showPrice(); save();
  });
  box.querySelectorAll("[data-per]").forEach((b) => b.onclick = () => {
    st.appointment.period = b.dataset.per; box.querySelectorAll("[data-per]").forEach((x) => x.setAttribute("aria-pressed", x === b)); save();
  });
  box.querySelector("#dmPresent").onchange = (e) => { st.someone_present = e.target.checked; save(); };
  showPrice();
}

function checkDay() { return st.appointment.day || !quote?.days?.length ? true : fail(t("day_needed")); }

// ---------------------------------------------------------------- 4 you
function stepYou(box) {
  const r = st.requester, off = config.phone_verification === "off";
  box.innerHTML = `<div class="dm-sec"><h2>${t("s4_t")}</h2></div>
    <div class="dm-grid">
      <label>${t("name")}<input name="name" value="${esc(r.name)}" autocomplete="name" required></label>
      <label>${t("o_village")}<input name="village" value="${esc(r.village)}" autocomplete="address-level2"></label>
      <label>${t("i_am")}<select name="kind">${["grower", "owner", "khaddar", "coop"].map((k) => `<option value="${k}" ${k === r.kind ? "selected" : ""}>${t(`k_${k}`)}</option>`).join("")}</select></label>
    </div>
    <div class="dm-phone">
      <label>${t("phone")}<input name="phone" type="tel" inputmode="tel" value="${esc(r.phone)}" autocomplete="tel" placeholder="22 123 456" ${proof ? "disabled" : ""}></label>
      ${off ? `<p class="fine">${t("no_check")}</p>` : proof ? `<span class="pill ok">✓ ${t("verified")}</span>` : `
        <button class="btn sm" type="button" id="dmCode">${t("send_code")}</button>
        <div class="dm-code" ${devCode === null ? "hidden" : ""}>
          ${devCode ? `<p class="fine">${t("dev_code")} <b class="mono">${devCode}</b></p>` : ""}
          <label>${t("code")}<input id="dmCodeIn" inputmode="numeric" maxlength="6" autocomplete="one-time-code"></label>
          <button class="btn sm" type="button" id="dmCheck">${t("check_code")}</button></div>
        <p class="fine">${t("phone_help")}</p>`}
    </div>
    <label class="check-in"><input type="checkbox" name="is_owner" ${r.is_owner ? "checked" : ""}> ${t("is_owner")}</label>
    <div class="dm-owner" ${r.is_owner ? "hidden" : ""}>
      <h3 class="dm-h3">${t("owner_t")}</h3><p class="fine">${t("owner_p")}</p>
      <div class="dm-grid"><label>${t("owner_name")}<input data-owner="name" value="${esc(st.owner.name)}"></label>
        <label>${t("owner_phone")}<input data-owner="phone" type="tel" value="${esc(st.owner.phone)}"></label></div>
    </div>
    <label class="check-in dm-consent" ${r.is_owner ? "" : "hidden"}><input type="checkbox" id="dmConsent" ${st.consent ? "checked" : ""}> ${t("consent")}</label>
    <label class="dm-notes">${t("notes")}<textarea name="notes" rows="2">${esc(st.notes)}</textarea></label>`;

  box.querySelectorAll(".dm-grid [name], [name=phone]").forEach((el) => el.addEventListener("input", () => { r[el.name] = el.value; save(); }));
  box.querySelector("[name=notes]").addEventListener("input", (e) => { st.notes = e.target.value; save(); });
  box.querySelectorAll("[data-owner]").forEach((el) => el.addEventListener("input", () => { st.owner[el.dataset.owner] = el.value; save(); }));
  box.querySelector("[name=is_owner]").onchange = (e) => {
    r.is_owner = e.target.checked; save();
    box.querySelector(".dm-owner").hidden = r.is_owner; box.querySelector(".dm-consent").hidden = !r.is_owner;
  };
  box.querySelector("#dmConsent").onchange = (e) => { st.consent = e.target.checked; save(); };
  box.querySelector("#dmCode")?.addEventListener("click", async () => {
    try { const j = await post("/public/requests/phone/start", { phone: r.phone }); devCode = j.dev_code || ""; draw(); }
    catch (e) { fail(e.message); }
  });
  box.querySelector("#dmCheck")?.addEventListener("click", async () => {
    try { proof = (await post("/public/requests/phone/verify", { phone: r.phone, code: box.querySelector("#dmCodeIn").value })).phone_proof; draw(); }
    catch (e) { fail(e.message); }
  });
}

function checkYou() {
  const r = st.requester;
  if (r.name.trim().length < 2) return fail(t("req_name"));
  if (r.phone.replace(/\D/g, "").length < 8) return fail(t("req_phone"));
  if (config.phone_verification !== "off" && !proof) return fail(t("req_phone"));
  if (!r.is_owner && (!st.owner.name.trim() || st.owner.phone.replace(/\D/g, "").length < 8)) return fail(t("req_owner"));
  if (r.is_owner && !st.consent) return fail(t("req_consent"));
  return true;
}

// ---------------------------------------------------------------- 5 summary and send
function stepSummary(box) {
  const r = st.requester, d = quote?.days.find((x) => x.day === st.appointment.day);
  const price = st.appointment.tour_id ? quote?.total_tour_dt : quote?.total_regular_dt;
  const row = (label, value, step) => `<div class="dm-sum-row"><span>${label}</span><b>${value}</b><button class="link" type="button" data-step="${step}">${t("edit")}</button></div>`;
  box.innerHTML = `<div class="dm-sec"><h2>${t("s5_t")}</h2></div>
    <div class="dm-sum">
      ${st.orchards.map((o, i) => row(`${t("orchard_n")} ${i + 1}`, `${esc(vName(o.variety))} · ${o.trees_unknown || !o.trees ? "?" : fNum(o.trees)} ${t("t_trees")}${o.outline.length >= 3 ? ` · ${fNum(areaHa(o.outline), 2)} ${t("ha")}` : ""}`, 0)).join("")}
      ${row(t("s2_t"), `${t(`p_${st.purpose}`)}${st.deadline ? ` · ${fDay(st.deadline, { day: "numeric", month: "long" })}` : ""}`, 1)}
      ${row(t("appointment"), d ? `${fDay(d.day)} · ${t(`per_${st.appointment.period}`)}${d.kind === "tour" ? ` · ${t("tour")}` : ""}` : "—", 2)}
      ${row(t("price_t"), `${fNum(price ?? 0)} DT`, 2)}
      ${row(t("name"), `${esc(r.name)} · ${esc(r.phone)}`, 3)}
      ${!r.is_owner ? row(t("owner_t"), `${esc(st.owner.name)} · ${esc(st.owner.phone)}`, 3) : ""}
    </div>`;
  box.querySelectorAll("[data-step]").forEach((b) => b.onclick = () => { st.step = +b.dataset.step; save(); draw(); });
}

async function send() {
  const btn = main.querySelector("#dmNext");
  btn.disabled = true; btn.textContent = t("sending");
  const r = st.requester;
  const body = {
    requester: { name: r.name.trim(), phone: r.phone, village: r.village, kind: r.kind, is_owner: r.is_owner, lang: L() },
    owner: r.is_owner ? null : st.owner, orchards: st.orchards.map(orchardPayload),
    purpose: st.purpose, deadline: st.deadline || null, harvest_month: st.harvest_month,
    appointment: { day: st.appointment.day || quote?.days?.[0]?.day || new Date(Date.now() + 3 * 864e5).toISOString().slice(0, 10),
                   period: st.appointment.period, tour_id: st.appointment.tour_id },
    someone_present: st.someone_present, notes: st.notes,
    consent: r.is_owner ? { accepted: st.consent, name: r.name } : null, phone_proof: proof,
  };
  try {
    const res = await post("/public/requests", body);
    try { localStorage.removeItem(DRAFT_KEY); } catch { /* ignore */ }
    st = null; proof = null; devCode = null; quote = null;
    done(res);
  } catch (e) {
    btn.disabled = false; btn.textContent = t("send"); fail(e.message);
  }
}

function done(res) {
  const url = location.origin + res.track_url;
  main.innerHTML = `<div class="card state dm-done">
    <div class="dm-done-ic">✓</div><h1>${t("done_t")}</h1>
    <p>${t("done_p")}</p><div class="dm-ref mono">${esc(res.ref)}</div>
    ${res.status === "awaiting_consent" ? `<p class="pill warn">${t("done_owner")}</p>` : ""}
    <p class="fine">${t("track_p")}</p>
    <div class="dm-row"><a class="btn" href="${esc(res.track_url)}" data-nav>${t("track")}</a>
      <button class="btn ghost" type="button" id="dmCopy">${t("copy")}</button></div>
    <button class="link" type="button" id="dmNew">${t("new_req")}</button></div>`;
  main.querySelector("#dmCopy").onclick = async (e) => { try { await navigator.clipboard.writeText(url); e.target.textContent = t("copied"); } catch { prompt("", url); } };
  main.querySelector("#dmNew").onclick = () => { st = fresh(); draw(); };
  main.querySelector("[data-nav]").onclick = (e) => { e.preventDefault(); history.pushState(null, "", res.track_url); ctx.onNavigate(); };
}

// Open Location Code (Google "Plus Code"): full "8F8GPGQQ+H33" or short "PGQQ+H33 Marisa", the short one
// completed from a reference point (the map's centre) as Google does.
const OLC = "23456789CFGHJMPQRVWX";
function olcDecode(code) {
  let lat = -90, lng = -180, res = 20;
  for (let i = 0; i < Math.min(code.length, 10); i += 2) {
    lat += OLC.indexOf(code[i]) * res; lng += OLC.indexOf(code[i + 1]) * res;
    if (i < 8) res /= 20;
  }
  let la = res, lo = res;
  if (code.length > 10) { la /= 5; lo /= 4; const d = OLC.indexOf(code[10]); lat += Math.floor(d / 4) * la; lng += (d % 4) * lo; }
  return { lat: lat + la / 2, lng: lng + lo / 2 };
}
function olcEncodePrefix(lat, lng, n) {
  lat = Math.min(89.9999, Math.max(-90, lat)) + 90; lng = ((lng + 180) % 360 + 360) % 360;
  let out = "", res = 20;
  while (out.length < n) { const a = Math.floor(lat / res), b = Math.floor(lng / res); out += OLC[a] + OLC[b]; lat -= a * res; lng -= b * res; res /= 20; }
  return out.slice(0, n);
}
function parsePlusCode(s, ref) {
  const m = s.toUpperCase().match(/(?:^|\s)([23456789CFGHJMPQRVWX]{2,8})\+([23456789CFGHJMPQRVWX]{0,3})(?=\s|$|,)/);
  if (!m || m[1].length % 2) return null;
  const head = m[1], tail = m[2], pad = 8 - head.length;
  if (!pad) return olcDecode(head + tail);
  if (!ref) return null;
  const p = olcDecode(olcEncodePrefix(ref.lat, ref.lng, pad) + head + tail), res = Math.pow(20, 2 - pad / 2), h = res / 2;
  if (p.lat - ref.lat > h) p.lat -= res; else if (ref.lat - p.lat > h) p.lat += res;
  if (p.lng - ref.lng > h) p.lng -= res; else if (ref.lng - p.lng > h) p.lng += res;
  return p;
}

export function parseCoords(text, ref) {
  const s = decodeURIComponent((text || "").trim());
  const plus = parsePlusCode(s, ref);
  if (plus) return plus;
  const pats = [/!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)/, /@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)/,
    /[?&](?:q|query|ll|destination)=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)/, /(-?\d{1,2}\.\d+)\s*[,; ]\s*(-?\d{1,3}\.\d+)/];
  for (const re of pats) {
    const m = s.match(re);
    if (!m) continue;
    const lat = +m[1], lng = +m[2];
    if (Math.abs(lat) <= 90 && Math.abs(lng) <= 180) return { lat, lng };
  }
  return null;
}
