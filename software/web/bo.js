// Ghalogram back-office (/bo): internal tool for the Ghalogram team (French only).
// Sections: overview; requests (bo-requests.js): requests, tours, messages; field: visits, clients (profiles),
// orchards, reports, accuracy; access: team, cooperatives.
// Customers have no login: they are profiles (Clients) and get their reports by share link.

const TOKEN_KEY = "ghalo-bo-token";
const store = {
  get() { try { return localStorage.getItem(TOKEN_KEY); } catch { return null; } },
  set(v) { try { v ? localStorage.setItem(TOKEN_KEY, v) : localStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ } },
};
export const boLoggedIn = () => !!store.get();
export const boLogout = () => store.set(null);

import { messagesPage, requestsPage, toursPage } from "./bo-requests.js";

const SECTIONS = [
  ["", "Vue d'ensemble"],
  [null, "Demandes clients"], ["demandes", "Demandes"], ["tournees", "Tournées"], ["messages", "Messages à envoyer"],
  [null, "Terrain"], ["visites", "Visites"], ["clients", "Clients"], ["vergers", "Vergers"],
  ["rapports", "Rapports"], ["precision", "Précision"],
  [null, "Accès"], ["equipe", "Équipe Ghalogram"], ["cooperatives", "Coopératives"],
];
const VARIETIES = ["Maltaise demi-sanguine", "Thomson navel", "Clementine"];
const KIND = { grower: "Producteur", owner: "Propriétaire absent", khaddar: "Khaddar", coop: "Coopérative" };
const ROLE = { admin: "Admin", operator: "Opérateur", coop_manager: "Coopérative" };
const STATUS = { planned: ["Planifiée", "muted"], in_progress: ["En cours", "citrus"], done: ["Faite", "ok"], cancelled: ["Annulée", "bad"] };

let H, main, onAuth;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const t1 = (kg) => (kg / 1000).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).replace(/ /g, " ");
const n0 = (n) => Math.round(n).toLocaleString("fr-FR").replace(/ /g, " ");
const day = (iso) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
const today = () => new Date().toISOString().slice(0, 10);

async function api(method, path, body) {
  const r = await fetch(path, {
    method, headers: { Authorization: `Bearer ${store.get()}`, ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (r.status === 401) { store.set(null); onAuth(); throw new Error("Session expirée, reconnectez-vous."); }
  if (r.status === 204) return null;
  const j = await r.json().catch(() => null);
  if (!r.ok) {
    const d = j?.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((e) => `${e.loc?.slice(-1)[0]} : ${e.msg}`).join(" · ") : d?.message || `Erreur ${r.status}`);
  }
  return j;
}

function toast(msg, bad = false) {
  let el = document.querySelector(".bo-toast");
  if (!el) { el = document.createElement("div"); el.className = "bo-toast"; el.setAttribute("role", "status"); document.body.append(el); }
  el.textContent = msg;
  el.classList.toggle("bad", bad);
  el.classList.add("show");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove("show"), 2800);
}

// ---------------------------------------------------------------- entry
export async function renderBackoffice(mainEl, helpers) {
  H = helpers; main = mainEl; onAuth = helpers.onAuth;
  document.title = "Back-office · Ghalogram";
  if (!store.get()) return renderLogin();
  const section = location.pathname.split("/")[2] || "";
  main.innerHTML = `<div class="bo">
    <nav class="bo-nav" aria-label="Back-office">${SECTIONS.map(([k, label]) => k === null ? `<span class="bo-nav-label">${label}</span>` :
      `<a href="/bo${k ? "/" + k : ""}" data-sec="${k}" aria-current="${k === section ? "page" : "false"}">${label}</a>`).join("")}</nav>
    <div class="bo-body" id="bo-body"><div class="skeleton"><div style="height:40px;width:40%"></div><div style="height:260px"></div></div></div>
  </div>`;
  main.querySelectorAll(".bo-nav a").forEach((a) => a.addEventListener("click", (e) => {
    e.preventDefault(); history.pushState(null, "", a.getAttribute("href")); renderBackoffice(main, H);
  }));
  const body = main.querySelector("#bo-body");
  try {
    const kit = { api, toast, head, pill, esc, day };
    const requestSections = { demandes: (b) => requestsPage(b, kit), tournees: (b) => toursPage(b, kit), messages: (b) => messagesPage(b, kit) };
    await ({ "": overview, ...requestSections, visites: visits, clients, vergers: orchards, rapports: reports, precision: accuracy, equipe: teamPage, cooperatives: coopsPage }[section] || overview)(body);
  } catch (e) {
    body.innerHTML = `<div class="card state"><h1>Impossible de charger</h1><p>${esc(e.message)}</p></div>`;
  }
}

function renderLogin(error = "") {
  main.innerHTML = `<div class="card login">
    <span class="eyebrow">Ghalogram</span><h1>Back-office</h1>
    <p class="lead">Réservé à l'équipe Ghalogram.</p>
    <form id="boLogin" autocomplete="on">
      <label>E-mail<input id="bemail" type="email" autocomplete="username" required></label>
      <label>Mot de passe<input id="bpass" type="password" autocomplete="current-password" required></label>
      <p class="err" role="alert">${esc(error)}</p>
      <button class="btn" type="submit">Se connecter</button>
    </form></div>`;
  main.querySelector("#boLogin").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const r = await fetch("/auth/token", { method: "POST", body: new URLSearchParams({
      username: main.querySelector("#bemail").value.trim(), password: main.querySelector("#bpass").value }) }).catch(() => null);
    if (!r) return renderLogin("Le serveur ne répond pas.");
    if (r.status === 401) return renderLogin("E-mail ou mot de passe incorrect.");
    const j = await r.json();
    if (j.role !== "admin") return renderLogin("Ce compte n'a pas accès au back-office.");
    store.set(j.access_token);
    onAuth();
  });
}

const head = (title, sub, actions = "") =>
  `<div class="bo-head"><div><h1>${title}</h1>${sub ? `<p>${sub}</p>` : ""}</div><div class="bo-actions">${actions}</div></div>`;
const pill = (text, tone = "muted") => `<span class="pill ${tone}">${esc(text)}</span>`;
const gradePill = (g) => pill(`Qualité ${g}`, g === "A" ? "ok" : g === "B" ? "warn" : "citrus");

// ---------------------------------------------------------------- overview
async function overview(body) {
  const o = await api("GET", "/admin/overview");
  const acc = o.accuracy;
  const alerts = [   // [text, section]
    o.requests_to_plan && [`${o.requests_to_plan} demande(s) à planifier`, "demandes"],
    o.messages_pending && [`${o.messages_pending} message(s) à envoyer`, "messages"],
    o.visits_unassigned && [`${o.visits_unassigned} visite(s) sans opérateur`, "visites"],
    o.visits_without_consent && [`${o.visits_without_consent} visite(s) sans accord du propriétaire`, "visites"],
  ].filter(Boolean);
  body.innerHTML = head("Vue d'ensemble", "La saison en un coup d'œil.") + `
    ${alerts.length ? `<div class="bo-alert">${alerts.map(([a, sec]) => `<a href="/bo/${sec}" data-go>${esc(a)} →</a>`).join("")}</div>` : ""}
    <section class="kpis">
      <div class="card kpi"><div class="v">${o.reports}</div><div class="l">Rapports scellés</div></div>
      <div class="card kpi"><div class="v">${o.tonnes_measured.toLocaleString("fr-FR")} t</div><div class="l">Récolte mesurée</div></div>
      <div class="card kpi"><div class="v">${o.visits_open}</div><div class="l">Visites ouvertes · ${o.visits_this_week} cette semaine</div></div>
      <div class="card kpi"><div class="v">${acc.n ? `±${String(acc.mean_abs_error_pct).replace(".", ",")} %` : "—"}</div><div class="l">Écart moyen avec la récolte pesée${acc.n ? ` · ${acc.n} verger(s)` : ""}</div></div>
    </section>
    <div class="cgrid">
      <section class="card sec"><div class="sec-head"><h2>Prochaines visites</h2></div>
        ${o.upcoming.length ? `<div class="visits">${o.upcoming.map((v) => { const d = new Date(v.date); return `<div class="visit">
          <div class="d"><b>${d.getDate()}</b><span>${d.toLocaleDateString("fr-FR", { month: "short" })}</span></div>
          <div class="who">${esc(v.orchard)}<span>${esc(v.village)} · ${v.operator ? esc(v.operator) : "<b style='color:var(--warn)'>sans opérateur</b>"}</span></div>
          ${v.consent ? pill("Accord", "ok") : pill("Sans accord", "warn")}</div>`; }).join("")}</div>` : `<p class="fine">Aucune visite prévue.</p>`}
      </section>
      <section class="card sec"><div class="sec-head"><h2>Qualité des rapports</h2><p>Note donnée par les contrôles de qualité au scellement.</p></div>
        <div class="grades">${["A", "B", "C"].map((g) => { const n = o.grades[g], p = o.reports ? n / o.reports : 0; return `<div class="hbar"><span class="g">${g}</span>
          <div class="tr"><i style="width:${(100 * p).toFixed(1)}%;background:${g === "A" ? "var(--ok)" : g === "B" ? "var(--warn)" : "var(--citrus)"}"></i></div><span class="p">${n}</span></div>`; }).join("")}</div>
        <dl class="kv" style="margin-top:8px"><dt>Clients</dt><dd>${o.customers}</dd><dt>Vergers</dt><dd>${o.orchards}</dd><dt>Coopératives</dt><dd>${o.coops}</dd><dt>Opérateurs actifs</dt><dd>${o.operators}</dd></dl>
      </section>
    </div>`;
  body.querySelectorAll("[data-go]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); history.pushState(null, "", a.getAttribute("href")); renderBackoffice(main, H); }));
}

// ---------------------------------------------------------------- visits
async function visits(body) {
  const [vs, orchardsL, users] = await Promise.all([api("GET", "/admin/visits"), api("GET", "/admin/orchards"), api("GET", "/admin/users")]);
  const ops = users.filter((u) => u.role === "operator" && u.active);
  const filter = body.dataset.filter || "open";
  const shown = vs.filter((v) => filter === "all" || (filter === "open" ? ["planned", "in_progress"].includes(v.status) : v.status === filter));
  body.innerHTML = head("Visites", "Planifier les mesures, attribuer les opérateurs, vérifier l'accord du propriétaire.",
    `<button class="btn sm" id="newVisitBtn">Nouvelle visite</button>`) + `
    <form class="card bo-form" id="visitForm" hidden>
      <h2>Nouvelle visite</h2>
      <div class="bo-grid">
        <label>Verger<select name="orchard_id" required>${orchardsL.map((o) => `<option value="${o.id}" data-customer="${o.customer_id}">${esc(o.code)} · ${esc(o.name)}</option>`).join("")}</select></label>
        <label>Date<input type="date" name="scheduled_for" value="${today()}" required></label>
        <label>Opérateur<select name="operator_id"><option value="">— à attribuer —</option>${ops.map((u) => `<option value="${u.id}">${esc(u.full_name)}</option>`).join("")}</select></label>
        <label>Prix (DT)<input type="number" name="price_dt" min="0" step="5" value="60"></label>
      </div>
      <label class="check-in"><input type="checkbox" name="owner_consent"> Accord du propriétaire enregistré</label>
      <label class="check-in"><input type="checkbox" name="grouped"> Visite groupée avec des voisins</label>
      <div class="bo-actions"><button class="btn" type="submit">Enregistrer la visite</button><button class="btn ghost" type="button" id="cancelVisit">Annuler</button></div>
    </form>
    <div class="chips">${[["open", "Ouvertes"], ["done", "Faites"], ["cancelled", "Annulées"], ["all", "Toutes"]].map(([k, l]) =>
      `<button class="chip" data-filter="${k}" aria-pressed="${filter === k}">${l}</button>`).join("")}</div>
    <section class="card sec"><div class="tbl-wrap"><table class="members bo-table">
      <thead><tr><th>Date</th><th>Verger</th><th>Opérateur</th><th>Accord</th><th>Prix</th><th>Statut</th><th></th></tr></thead>
      <tbody>${shown.map((v) => { const [sl, st] = STATUS[v.status]; const open = ["planned", "in_progress"].includes(v.status); return `<tr data-id="${v.id}">
        <td class="n" style="text-align:start">${esc(day(v.scheduled_for))}</td>
        <td class="who"><b>${esc(v.orchard.name)}</b><span>${esc(v.orchard.code)} · ${esc(v.orchard.variety)} · ${v.orchard.trees_declared} arbres</span></td>
        <td>${open ? `<select data-act="operator" aria-label="Opérateur"><option value="">— à attribuer —</option>${ops.map((u) => `<option value="${u.id}" ${u.id === v.operator_id ? "selected" : ""}>${esc(u.full_name)}</option>`).join("")}</select>`
          : esc(users.find((u) => u.id === v.operator_id)?.full_name || "—")}</td>
        <td>${open ? `<label class="switch"><input type="checkbox" data-act="consent" ${v.owner_consent ? "checked" : ""}><span>${v.owner_consent ? "Oui" : "Non"}</span></label>` : (v.owner_consent ? "Oui" : "Non")}</td>
        <td class="n">${n0(v.price_dt)} DT${v.grouped ? " · groupée" : ""}</td>
        <td>${pill(sl, st)}</td>
        <td>${open ? `<button class="btn sm ghost" data-act="cancel">Annuler</button>` : ""}</td></tr>`; }).join("") || `<tr><td colspan="7" class="fine">Aucune visite.</td></tr>`}</tbody>
    </table></div></section>`;

  const form = body.querySelector("#visitForm");
  body.querySelector("#newVisitBtn").onclick = () => { form.hidden = false; form.querySelector("select").focus(); };
  body.querySelector("#cancelVisit").onclick = () => { form.hidden = true; };
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form), sel = form.querySelector("[name=orchard_id]");
    try {
      await api("POST", "/admin/visits", {
        orchard_id: f.get("orchard_id"), ordered_by_id: sel.selectedOptions[0].dataset.customer,
        scheduled_for: f.get("scheduled_for"), operator_id: f.get("operator_id") || null,
        price_dt: +f.get("price_dt"), owner_consent: f.has("owner_consent"), grouped: f.has("grouped"),
      });
      toast("Visite enregistrée");
      visits(body);
    } catch (err) { toast(err.message, true); }
  });
  body.querySelectorAll("[data-filter]").forEach((b) => b.onclick = () => { body.dataset.filter = b.dataset.filter; visits(body); });
  body.querySelectorAll("tr[data-id]").forEach((tr) => {
    const id = tr.dataset.id, patch = async (p, msg) => {
      try { await api("PATCH", `/admin/visits/${id}`, p); toast(msg); visits(body); } catch (err) { toast(err.message, true); }
    };
    tr.querySelector("[data-act=operator]")?.addEventListener("change", (e) => patch({ operator_id: e.target.value || null }, "Opérateur mis à jour"));
    tr.querySelector("[data-act=consent]")?.addEventListener("change", (e) => patch({ owner_consent: e.target.checked }, e.target.checked ? "Accord enregistré" : "Accord retiré"));
    tr.querySelector("[data-act=cancel]")?.addEventListener("click", () => { if (confirm("Annuler cette visite ?")) patch({ status: "cancelled" }, "Visite annulée"); });
  });
}

// ---------------------------------------------------------------- orchards
async function orchards(body) {
  const [os, cs] = await Promise.all([api("GET", "/admin/orchards"), api("GET", "/admin/customers")]);
  const byId = Object.fromEntries(cs.map((c) => [c.id, c]));
  const ha = os.reduce((s, o) => s + (o.area_ha || 0), 0);
  body.innerHTML = head("Vergers", `${os.length} vergers · ${n0(os.reduce((s, o) => s + o.trees_declared, 0))} arbres · ${String(ha.toFixed(1)).replace(".", ",")} ha`,
    `<button class="btn sm" id="newOrch">Nouveau verger</button>`) + `
    <form class="card bo-form" id="orchForm" hidden><h2>Nouveau verger</h2>
      <div class="bo-grid">
        <label>Client<select name="customer_id" required>${cs.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></label>
        <label>Nom du verger<input name="name" required placeholder="Verger de …"></label>
        <label>Localité<input name="village"></label>
        <label>Variété<select name="variety">${VARIETIES.map((v) => `<option>${v}</option>`).join("")}</select></label>
        <label>Nombre d'arbres<input type="number" name="trees_declared" min="1" required></label>
        <label>Surface (ha)<input type="number" name="area_ha" min="0" step="0.01"></label>
        <label>Latitude<input type="number" name="lat" step="0.00001"></label>
        <label>Longitude<input type="number" name="lon" step="0.00001"></label>
      </div>
      <p class="fine">Le code du verger est attribué automatiquement. Les zones et la position des arbres viendront du plan satellite. Le client doit exister : sinon, créez-le dans « Clients ».</p>
      <div class="bo-actions"><button class="btn" type="submit">Enregistrer le verger</button><button class="btn ghost" type="button" data-close>Annuler</button></div>
    </form>
    <input class="bo-search" type="search" placeholder="Rechercher un code, un verger, un client, une localité…" aria-label="Rechercher un verger" data-search>
    <section class="card sec"><div class="tbl-wrap"><table class="members bo-table">
      <thead><tr><th>Code</th><th>Verger</th><th>Client</th><th>Variété</th><th class="n">Arbres</th><th class="n">Surface</th></tr></thead>
      <tbody>${os.map((o) => { const c = byId[o.customer_id]; return `<tr data-q="${esc(`${o.code} ${o.name} ${o.village} ${c?.name || ""} ${o.variety}`.toLowerCase())}">
        <td class="code-link" style="color:var(--ink-2)">${esc(o.code)}</td>
        <td class="who"><b>${esc(o.name)}</b><span>${esc(o.village)}</span></td>
        <td>${c ? `<a href="/bo/clients#${c.id}" data-client="${c.id}">${esc(c.name)}</a>` : "—"}</td><td>${esc(o.variety)}</td>
        <td class="n">${n0(o.trees_declared)}</td><td class="n">${o.area_ha != null ? String(o.area_ha).replace(".", ",") + " ha" : "—"}</td></tr>`; }).join("") || `<tr><td colspan="6" class="fine">Aucun verger.</td></tr>`}</tbody>
    </table></div></section>`;

  const of = body.querySelector("#orchForm");
  body.querySelector("#newOrch").onclick = () => { of.hidden = false; of.querySelector("select").focus(); };
  of.querySelector("[data-close]").onclick = () => { of.hidden = true; };
  of.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(of)), num = (v) => (v === "" ? null : +v);
    try {
      const o = await api("POST", "/admin/orchards", { ...f, trees_declared: +f.trees_declared, area_ha: num(f.area_ha), lat: num(f.lat), lon: num(f.lon) });
      toast(`Verger ${o.code} enregistré`); orchards(body);
    } catch (err) { toast(err.message, true); }
  });
  wireSearch(body);
  wireClientLinks(body);
}

// ---------------------------------------------------------------- clients
// Customers have no login: these profiles are what Ghalogram keeps about them.
function wireSearch(body) {
  body.querySelector("[data-search]")?.addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    body.querySelectorAll("tr[data-q]").forEach((tr) => { tr.hidden = !!q && !tr.dataset.q.includes(q); });
  });
}
function wireClientLinks(body) {
  body.querySelectorAll("[data-client]").forEach((el) => el.addEventListener("click", (e) => {
    if (e.target.closest("a[target], button")) return;
    e.preventDefault();
    history.pushState(null, "", `/bo/clients#${el.dataset.client}`);
    renderBackoffice(main, H);
  }));
}

async function clients(body) {
  const [cs, os, vs, rs, coops] = await Promise.all([api("GET", "/admin/customers"), api("GET", "/admin/orchards"),
    api("GET", "/admin/visits"), api("GET", "/admin/reports"), api("GET", "/admin/coops")]);
  const coopName = Object.fromEntries(coops.map((c) => [c.id, c.name]));
  const orchardOwner = Object.fromEntries(os.map((o) => [o.code, o.customer_id]));
  const of = (cid) => ({
    orchards: os.filter((o) => o.customer_id === cid),
    visits: vs.filter((v) => v.orchard.customer_id === cid),
    reports: rs.filter((r) => orchardOwner[r.orchard_code] === cid),
  });
  const id = decodeURIComponent(location.hash.slice(1));
  const c = cs.find((x) => x.id === id);
  if (c) return clientDetail(body, c, of(c.id), coops, coopName);

  const filter = body.dataset.kind || "all";
  const isOpen = (v) => v.status === "planned" || v.status === "in_progress";
  const rows = cs.map((x) => {
    const d = of(x.id), live = d.reports.filter((r) => !r.revoked);
    const next = d.visits.filter(isOpen).sort((a, b) => a.scheduled_for.localeCompare(b.scheduled_for))[0];
    return { c: x, ...d, last: live[0], next };
  });
  const shown = rows.filter((r) => filter === "all" || r.c.kind === filter);
  const count = (k) => cs.filter((x) => x.kind === k).length;
  body.innerHTML = head("Clients", "Les profils de nos clients : producteurs, propriétaires, khaddars et coopératives. Ils n'ont pas de compte ; ils reçoivent leurs rapports par lien.",
    `<button class="btn sm" id="newCust">Nouveau client</button>`) + `
    <section class="kpis">
      <div class="card kpi"><div class="v">${cs.length}</div><div class="l">Clients</div></div>
      <div class="card kpi"><div class="v">${rows.filter((r) => r.last).length}</div><div class="l">Mesurés (au moins un rapport)</div></div>
      <div class="card kpi"><div class="v">${cs.filter((x) => x.coop_id).length}</div><div class="l">Membres d'une coopérative</div></div>
      <div class="card kpi"><div class="v">${rows.filter((r) => r.next).length}</div><div class="l">Avec une visite prévue</div></div>
    </section>
    ${customerForm(coops)}
    <div class="bo-tools">
      <div class="chips">${[["all", "Tous", cs.length], ...Object.entries(KIND).map(([k, l]) => [k, l, count(k)])].filter(([k, , n]) => k === "all" || n).map(([k, l, n]) =>
        `<button class="chip" data-kind="${k}" aria-pressed="${filter === k}">${l} <span class="fine">${n}</span></button>`).join("")}</div>
      <input class="bo-search" type="search" placeholder="Rechercher un nom, un téléphone, une localité…" aria-label="Rechercher un client" data-search>
    </div>
    <section class="card sec"><div class="tbl-wrap"><table class="members bo-table clients-table">
      <thead><tr><th>Client</th><th>Type</th><th>Téléphone</th><th>Coopérative</th><th class="n">Vergers</th><th class="n">Rapports</th><th>Dernière mesure</th><th>Prochaine visite</th></tr></thead>
      <tbody>${shown.map((r) => `<tr class="row-link" data-client="${r.c.id}" tabindex="0" data-q="${esc(`${r.c.name} ${r.c.phone} ${r.c.village} ${coopName[r.c.coop_id] || ""}`.toLowerCase())}">
        <td class="who"><b>${esc(r.c.name)}</b><span>${esc(r.c.village) || "—"}</span></td>
        <td>${pill(KIND[r.c.kind] || r.c.kind, r.c.kind === "coop" ? "citrus" : "muted")}</td>
        <td>${r.c.phone ? `<a href="tel:${esc(r.c.phone.replace(/\s/g, ""))}">${esc(r.c.phone)}</a>` : `<span class="fine">—</span>`}</td>
        <td>${esc(coopName[r.c.coop_id] || "—")}</td>
        <td class="n">${r.orchards.length}</td><td class="n">${r.reports.length}</td>
        <td>${r.last ? `<b class="num">${t1(r.last.kg)} t</b> <span class="fine">${esc(day(r.last.issued_at))}</span>` : `<span class="fine">Jamais mesuré</span>`}</td>
        <td>${r.next ? `${esc(day(r.next.scheduled_for))}${r.next.owner_consent ? "" : " " + pill("Sans accord", "warn")}` : `<span class="fine">—</span>`}</td></tr>`).join("")
        || `<tr><td colspan="8" class="fine">Aucun client.</td></tr>`}</tbody>
    </table></div></section>`;

  body.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => { body.dataset.kind = b.dataset.kind; clients(body); }));
  body.querySelectorAll("tr.row-link").forEach((tr) => tr.addEventListener("keydown", (e) => { if (e.key === "Enter") tr.click(); }));
  wireCustomerForm(body, () => clients(body));
  wireSearch(body);
  wireClientLinks(body);
}

function customerForm(coops, c = null) {
  const v = (k) => esc(c?.[k] ?? "");
  return `<form class="card bo-form" id="custForm" ${c ? "" : "hidden"}><h2>${c ? "Modifier le profil" : "Nouveau client"}</h2>
      <div class="bo-grid">
        <label>Nom<input name="name" required value="${v("name")}"></label>
        <label>Type<select name="kind">${Object.entries(KIND).map(([k, l]) => `<option value="${k}" ${c?.kind === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label>Téléphone<input name="phone" inputmode="tel" value="${v("phone")}"></label>
        <label>Localité<input name="village" value="${v("village")}"></label>
        <label>Coopérative<select name="coop_id"><option value="">—</option>${coops.map((x) => `<option value="${x.id}" ${c?.coop_id === x.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select></label>
      </div>
      <div class="bo-actions"><button class="btn" type="submit">${c ? "Enregistrer" : "Enregistrer le client"}</button><button class="btn ghost" type="button" data-close>Annuler</button></div>
    </form>`;
}

function wireCustomerForm(body, done, c = null) {
  const cf = body.querySelector("#custForm");
  body.querySelector("#newCust")?.addEventListener("click", () => { cf.hidden = false; cf.querySelector("input").focus(); });
  cf.querySelector("[data-close]").onclick = () => { if (c) done(); else cf.hidden = true; };
  cf.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(cf));
    const payload = { ...f, coop_id: f.coop_id || null };
    try {
      if (c) { await api("PATCH", `/admin/customers/${c.id}`, payload); toast("Profil mis à jour"); }
      else { await api("POST", "/admin/customers", payload); toast("Client enregistré"); }
      done();
    } catch (err) { toast(err.message, true); }
  });
}

function clientDetail(body, c, d, coops, coopName, editing = false) {
  const live = d.reports.filter((r) => !r.revoked);
  // an orchard measured several times counts once, with its latest report (reports come newest first)
  const latest = Object.values(Object.fromEntries(live.slice().reverse().map((r) => [r.orchard_code, r])));
  const kg = latest.reduce((s, r) => s + r.kg, 0);
  const back = `<a class="back-link" href="/bo/clients" data-back>← Tous les clients</a>`;
  const shareUrl = (r) => `${location.origin}/r/${encodeURIComponent(r.share_token)}`;
  body.innerHTML = `${back}` + head(esc(c.name),
    `${KIND[c.kind] || c.kind}${c.village ? " · " + esc(c.village) : ""}${c.coop_id ? " · " + esc(coopName[c.coop_id] || "") : ""}`,
    editing ? "" : `<button class="btn sm ghost" id="editCust">Modifier le profil</button>`) + `
    ${editing ? customerForm(coops, c) : ""}
    <section class="kpis">
      <div class="card kpi"><div class="v">${d.orchards.length}</div><div class="l">Vergers · ${n0(d.orchards.reduce((s, o) => s + o.trees_declared, 0))} arbres</div></div>
      <div class="card kpi"><div class="v">${live.length}</div><div class="l">Rapports scellés</div></div>
      <div class="card kpi"><div class="v">${live.length ? t1(kg) + " t" : "—"}</div><div class="l">Récolte mesurée · dernier rapport par verger</div></div>
      <div class="card kpi"><div class="v">${n0(d.visits.filter((v) => v.status !== "cancelled").reduce((s, v) => s + v.price_dt, 0))} DT</div><div class="l">Mesures commandées</div></div>
    </section>
    <div class="cgrid client-grid">
      <section class="card sec"><div class="sec-head"><h2>Profil</h2></div>
        <dl class="kv">
          <dt>Type</dt><dd>${KIND[c.kind] || c.kind}</dd>
          <dt>Téléphone</dt><dd>${c.phone ? `<a href="tel:${esc(c.phone.replace(/\s/g, ""))}">${esc(c.phone)}</a>` : "—"}</dd>
          <dt>Localité</dt><dd>${esc(c.village) || "—"}</dd>
          <dt>Coopérative</dt><dd>${esc(coopName[c.coop_id] || "—")}</dd>
          <dt>Compte</dt><dd>Aucun (lien)</dd>
        </dl>
      </section>
      <section class="card sec"><div class="sec-head"><h2>Vergers</h2></div>
        ${d.orchards.length ? `<div class="tbl-wrap"><table class="members"><thead><tr><th>Verger</th><th>Variété</th><th class="n">Arbres</th><th class="n">Surface</th></tr></thead>
          <tbody>${d.orchards.map((o) => `<tr><td class="who"><b>${esc(o.name)}</b><span>${esc(o.code)} · ${esc(o.village)}</span></td>
            <td>${esc(o.variety)}</td><td class="n">${n0(o.trees_declared)}</td><td class="n">${o.area_ha != null ? String(o.area_ha).replace(".", ",") + " ha" : "—"}</td></tr>`).join("")}</tbody></table></div>`
          : `<p class="fine">Aucun verger. Ajoutez-en un dans « Vergers ».</p>`}
      </section>
    </div>
    <section class="card sec"><div class="sec-head"><h2>Rapports</h2><p>Le client n'a pas de compte : renvoyez-lui le lien de son rapport par WhatsApp ou SMS.</p></div>
      ${d.reports.length ? `<div class="tbl-wrap"><table class="members bo-table"><thead><tr><th>Rapport</th><th>Verger</th><th>Estimation</th><th>Qualité</th><th>Récolte pesée</th><th></th></tr></thead>
        <tbody>${d.reports.map((r) => `<tr class="${r.revoked ? "pending" : ""}">
          <td class="who"><b class="mono" style="font-size:12.5px">${esc(r.report_code)}</b><span>${esc(day(r.issued_at))} · ${esc(r.verify_code)}</span></td>
          <td class="who"><b>${esc(r.orchard_name)}</b><span>${esc(r.variety)}</span></td>
          <td><b class="num">${t1(r.kg)} t</b><br><span class="fine">${t1(r.kg_low)}–${t1(r.kg_high)} t</span></td>
          <td>${r.revoked ? pill("Retiré", "bad") : gradePill(r.grade)}</td>
          <td>${r.ground_truth ? `<b class="num">${t1(r.ground_truth.harvested_kg)} t</b>` : `<span class="fine">${r.revoked ? "—" : "À saisir dans Rapports"}</span>`}</td>
          <td class="bo-row-actions">${r.revoked ? "" : `<button class="btn sm ghost" type="button" data-copy="${esc(shareUrl(r))}">Copier le lien</button>`}
            <a class="btn sm ghost" href="/r/${encodeURIComponent(r.share_token)}" target="_blank" rel="noopener">Ouvrir</a></td></tr>`).join("")}</tbody></table></div>`
        : `<p class="fine">Pas encore de rapport.</p>`}
    </section>
    <section class="card sec"><div class="sec-head"><h2>Visites</h2></div>
      ${d.visits.length ? `<div class="tbl-wrap"><table class="members"><thead><tr><th>Date</th><th>Verger</th><th>Accord</th><th class="n">Prix</th><th>Statut</th></tr></thead>
        <tbody>${d.visits.slice().sort((a, b) => b.scheduled_for.localeCompare(a.scheduled_for)).map((v) => `<tr><td>${esc(day(v.scheduled_for))}</td>
          <td class="who"><b>${esc(v.orchard.name)}</b><span>${esc(v.orchard.code)}</span></td>
          <td>${v.owner_consent ? pill("Oui", "ok") : pill("Non", "warn")}</td><td class="n">${n0(v.price_dt)} DT</td>
          <td>${pill(...(STATUS[v.status] || [v.status]))}</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="fine">Aucune visite. Planifiez-en une dans « Visites ».</p>`}
    </section>`;

  body.querySelector("[data-back]").addEventListener("click", (e) => { e.preventDefault(); history.pushState(null, "", "/bo/clients"); renderBackoffice(main, H); });
  body.querySelector("#editCust")?.addEventListener("click", () => { clientDetail(body, c, d, coops, coopName, true); body.querySelector("#custForm input").focus(); });
  if (editing) wireCustomerForm(body, () => clients(body), c);
  body.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(b.dataset.copy); toast("Lien copié : collez-le dans WhatsApp ou un SMS"); }
    catch { prompt("Copiez le lien du rapport :", b.dataset.copy); }
  }));
}

// ---------------------------------------------------------------- reports
async function reports(body) {
  const rs = await api("GET", "/admin/reports");
  body.innerHTML = head("Rapports", "Chaque rapport scellé. Enregistrez la récolte pesée après la vente : c'est ce qui prouve la précision de la mesure.") + `
    <section class="card sec"><div class="tbl-wrap"><table class="members bo-table">
      <thead><tr><th>Rapport</th><th>Verger</th><th>Estimation</th><th>Qualité</th><th>Récolte pesée</th><th></th></tr></thead>
      <tbody>${rs.map((r) => `<tr data-code="${esc(r.report_code)}" class="${r.revoked ? "pending" : ""}">
        <td class="who"><b class="mono" style="font-size:12.5px">${esc(r.report_code)}</b><span>${esc(day(r.issued_at))} · ${esc(r.operator)}</span></td>
        <td class="who"><b>${esc(r.orchard_name)}</b><span>${esc(r.customer)} · ${esc(r.variety)}</span></td>
        <td class="n" style="text-align:start"><b>${t1(r.kg)} t</b><br><span class="fine">${t1(r.kg_low)}–${t1(r.kg_high)} t</span></td>
        <td>${r.revoked ? pill("Retiré", "bad") : gradePill(r.grade)}</td>
        <td>${r.ground_truth ? `<b class="num">${t1(r.ground_truth.harvested_kg)} t</b> ${pill(`${r.ground_truth.error_pct > 0 ? "+" : ""}${String(r.ground_truth.error_pct).replace(".", ",")} %`,
          Math.abs(r.ground_truth.error_pct) <= 10 ? "ok" : "warn")}`
          : r.revoked ? "—" : `<form class="gt" data-gt><input type="number" name="kg" placeholder="kg pesés" min="1" required aria-label="Kilos pesés"><input type="date" name="date" value="${today()}" required aria-label="Date de récolte"><button class="btn sm ghost" type="submit">Enregistrer</button></form>`}</td>
        <td class="bo-row-actions"><a class="btn sm ghost" href="/r/${encodeURIComponent(r.share_token)}" target="_blank" rel="noopener">Ouvrir</a>
          ${r.revoked ? "" : `<button class="btn sm ghost danger" data-revoke>Retirer</button>`}</td></tr>`).join("") || `<tr><td colspan="6" class="fine">Aucun rapport.</td></tr>`}</tbody>
    </table></div></section>`;
  body.querySelectorAll("tr[data-code]").forEach((tr) => {
    const code = tr.dataset.code;
    tr.querySelector("[data-gt]")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      try {
        const r = await api("POST", `/reports/${code}/ground-truth`, { harvested_kg: +f.get("kg"), harvest_date: f.get("date"), method: "back-office" });
        toast(`Récolte enregistrée · écart ${r.error_pct > 0 ? "+" : ""}${r.error_pct} %`);
        reports(body);
      } catch (err) { toast(err.message, true); }
    });
    tr.querySelector("[data-revoke]")?.addEventListener("click", async () => {
      if (!confirm(`Retirer le rapport ${code} ? Sa page affichera qu'il a été retiré et la vérification échouera.`)) return;
      try { await api("POST", `/admin/reports/${code}/revoke`); toast("Rapport retiré"); reports(body); } catch (err) { toast(err.message, true); }
    });
  });
}

// ---------------------------------------------------------------- accuracy
async function accuracy(body) {
  const a = await api("GET", "/admin/accuracy");
  if (!a.n) {
    body.innerHTML = head("Précision", "Comparaison de nos estimations avec les récoltes pesées.") +
      `<div class="card state"><h1>Pas encore de récolte pesée</h1><p>Enregistrez le poids réel d'une récolte dans l'onglet Rapports pour suivre la précision.</p></div>`;
    return;
  }
  const W = 520, Hh = 320, pad = 46, vals = a.items.flatMap((i) => [i.kg, i.harvested_kg, i.kg_low, i.kg_high]);
  const lo = Math.floor(Math.min(...vals) / 5000) * 5000, hi = Math.ceil(Math.max(...vals) / 5000) * 5000;
  const X = (v) => pad + ((v - lo) / (hi - lo)) * (W - pad - 14), Y = (v) => Hh - pad + 14 - ((v - lo) / (hi - lo)) * (Hh - pad - 14);
  const ticks = []; for (let v = lo; v <= hi; v += 5000) ticks.push(v);
  body.innerHTML = head("Précision", "Nos estimations face aux récoltes pesées : l'indicateur qui prouve la mesure.") + `
    <section class="kpis">
      <div class="card kpi"><div class="v">${a.n}</div><div class="l">Vergers pesés</div></div>
      <div class="card kpi"><div class="v">±${String(a.mean_abs_error_pct).replace(".", ",")} %</div><div class="l">Écart moyen absolu</div></div>
      <div class="card kpi"><div class="v">${a.mean_error_pct > 0 ? "+" : ""}${String(a.mean_error_pct).replace(".", ",")} %</div><div class="l">Biais moyen (+ = surestimation)</div></div>
      <div class="card kpi"><div class="v">${Math.round(100 * a.inside_range_share)} %</div><div class="l">Récoltes dans la fourchette annoncée (objectif 90 %)</div></div>
    </section>
    <section class="card sec"><div class="sec-head"><h2>Estimé contre pesé</h2><p>Chaque point est un verger, avec sa fourchette. Sur la diagonale, l'estimation est exacte.</p></div>
      <div class="svgbox" style="max-width:640px"><svg viewBox="0 0 ${W} ${Hh}">
        ${ticks.map((v) => `<line x1="${pad}" x2="${W - 14}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${pad - 8}" y="${Y(v) + 4}" font-size="11" text-anchor="end" fill="var(--ink-3)" font-family="Poppins">${v / 1000} t</text>
          <text x="${X(v)}" y="${Hh - pad + 32}" font-size="11" text-anchor="middle" fill="var(--ink-3)" font-family="Poppins">${v / 1000} t</text>`).join("")}
        <line x1="${X(lo)}" y1="${Y(lo)}" x2="${X(hi)}" y2="${Y(hi)}" stroke="var(--ink-3)" stroke-dasharray="4 4"/>
        ${a.items.map((i) => `<line x1="${X(i.harvested_kg)}" x2="${X(i.harvested_kg)}" y1="${Y(i.kg_low)}" y2="${Y(i.kg_high)}" stroke="${i.inside_range ? "var(--ok)" : "var(--bad)"}" stroke-width="2" opacity=".6"/>
          <circle cx="${X(i.harvested_kg)}" cy="${Y(i.kg)}" r="5" fill="${i.inside_range ? "var(--ok)" : "var(--bad)"}"><title>${esc(i.report_code)} · estimé ${t1(i.kg)} t · pesé ${t1(i.harvested_kg)} t</title></circle>`).join("")}
        <text x="${W - 14}" y="${Hh - 2}" font-size="11" text-anchor="end" fill="var(--ink-2)" font-family="Poppins">Récolte pesée</text>
        <text x="${pad}" y="10" font-size="11" fill="var(--ink-2)" font-family="Poppins">Estimation</text>
      </svg></div>
    </section>
    <section class="card sec"><div class="tbl-wrap"><table class="members bo-table">
      <thead><tr><th>Rapport</th><th class="n">Estimé</th><th class="n">Fourchette</th><th class="n">Pesé</th><th class="n">Écart</th><th>Dans la fourchette</th></tr></thead>
      <tbody>${a.items.map((i) => `<tr><td class="mono" style="font-size:12.5px">${esc(i.report_code)}</td><td class="n">${t1(i.kg)} t</td><td class="n">${t1(i.kg_low)}–${t1(i.kg_high)} t</td>
        <td class="n">${t1(i.harvested_kg)} t</td><td class="n">${i.error_pct > 0 ? "+" : ""}${String(i.error_pct).replace(".", ",")} %</td><td>${i.inside_range ? pill("Oui", "ok") : pill("Non", "bad")}</td></tr>`).join("")}</tbody>
    </table></div></section>`;
}

// ---------------------------------------------------------------- access pages
// Two pages under « Accès »: the Ghalogram team (admins, operators) and cooperative managers.
const ACCESS = {
  team: { roles: ["operator", "admin"], formTitle: "Nouveau compte de l'équipe", add: "+ Membre de l'équipe",
    title: "Équipe Ghalogram", sub: "Admins du back-office et opérateurs qui mesurent sur le terrain." },
  coop: { roles: ["coop_manager"], formTitle: "Nouvel accès coopérative", add: "+ Accès coopérative",
    title: "Coopératives", sub: "Contrat de saison de chaque SMSA et gérants qui accèdent à l'espace coopérative." },
};
const teamPage = (body) => accessPage(body, "team");
const coopsPage = (body) => accessPage(body, "coop");

async function accessPage(body, group) {
  const cfg = ACCESS[group];
  const [users, coops, cs, vs] = await Promise.all([api("GET", "/admin/users"), api("GET", "/admin/coops"),
    api("GET", "/admin/customers"), group === "team" ? api("GET", "/admin/visits") : []]);
  const mine = users.filter((u) => cfg.roles.includes(u.role));

  const access = (u) => `<label class="switch"><input type="checkbox" data-act="active" data-id="${u.id}" ${u.active ? "checked" : ""}><span>${u.active ? "Actif" : "Désactivé"}</span></label>`;
  const empty = (cols, text) => `<tr><td colspan="${cols}" class="fine">${text}</td></tr>`;
  const table = (heads, rows) => `<section class="card sec"><div class="tbl-wrap"><table class="members bo-table">
      <thead><tr>${heads}</tr></thead><tbody>${rows}</tbody></table></div></section>`;

  let content = "";
  if (group === "team") {
    const openVisits = (id) => vs.filter((v) => v.operator_id === id && (v.status === "planned" || v.status === "in_progress")).length;
    const staff = mine.sort((a, b) => (a.role === b.role ? a.full_name.localeCompare(b.full_name) : a.role === "admin" ? -1 : 1));
    const nOps = staff.filter((u) => u.role === "operator" && u.active).length;
    content = `<section class="kpis team-kpis">
        <div class="card kpi"><div class="v">${nOps}</div><div class="l">Opérateurs actifs</div></div>
        <div class="card kpi"><div class="v">${staff.filter((u) => u.role === "admin").length}</div><div class="l">Admins</div></div>
        <div class="card kpi"><div class="v">${vs.filter((v) => v.status === "planned" || v.status === "in_progress").length}</div><div class="l">Visites ouvertes</div></div>
      </section>` + table(`<th>Nom</th><th>E-mail</th><th>Rôle</th><th class="n">Visites ouvertes</th><th>Accès</th>`,
      staff.map((u) => `<tr class="${u.active ? "" : "pending"}"><td class="who"><b>${esc(u.full_name)}</b></td><td>${esc(u.email)}</td>
        <td>${pill(ROLE[u.role], u.role === "admin" ? "citrus" : "ok")}</td>
        <td class="n">${u.role === "operator" ? openVisits(u.id) : "—"}</td><td>${access(u)}</td></tr>`).join("") || empty(5, "Aucun compte."));
  } else {
    const managers = mine;
    content = table(`<th>Coopérative</th><th>Saison</th><th class="n">Membres</th><th class="n">Rapports inclus</th><th class="n">Prix du contrat</th><th>Gérants</th>`,
      coops.map((c) => { const ms = managers.filter((u) => u.coop_id === c.id); return `<tr>
        <td class="who"><b>${esc(c.name)}</b><span>${esc(c.place)}</span></td><td>${esc(c.season)}</td>
        <td class="n">${cs.filter((x) => x.coop_id === c.id).length}</td><td class="n">${c.reports_included}</td><td class="n">${n0(c.contract_price_dt)} DT</td>
        <td>${ms.length ? `<div class="mgrs">${ms.map((u) => `<div class="mgr ${u.active ? "" : "off"}"><span class="who"><b>${esc(u.full_name)}</b><span>${esc(u.email)}</span></span>${access(u)}</div>`).join("")}</div>`
          : `<button class="btn sm ghost" type="button" data-new data-coop="${c.id}">Ajouter un gérant</button>`}</td></tr>`; }).join("") || empty(6, "Aucune coopérative."));
  }

  body.innerHTML = head(cfg.title, cfg.sub, `<button class="btn sm" type="button" data-new>${cfg.add}</button>`) + `
    <form class="card bo-form" id="userForm" hidden><h2>${cfg.formTitle}</h2>
      <div class="bo-grid">
        <label>Nom complet<input name="full_name" required></label>
        <label>E-mail<input type="email" name="email" required></label>
        <label>Mot de passe (10 caractères minimum)<input type="password" name="password" minlength="10" required autocomplete="new-password"></label>
        ${group === "team" ? `<label>Rôle<select name="role"><option value="operator">Opérateur terrain</option><option value="admin">Admin (back-office)</option></select></label>` : ""}
        ${group === "coop" ? `<label>Coopérative<select name="coop_id">${coops.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></label>` : ""}
      </div>
      <div class="bo-actions"><button class="btn" type="submit">Créer le compte</button><button class="btn ghost" type="button" data-close>Annuler</button></div>
    </form>${content}`;

  const uf = body.querySelector("#userForm");
  const openForm = (pick) => {
    if (pick?.coop) uf.querySelector("[name=coop_id]").value = pick.coop;
    uf.hidden = false;
    uf.scrollIntoView({ behavior: "smooth", block: "start" });
    uf.querySelector("input").focus({ preventScroll: true });
  };
  body.querySelectorAll("[data-new]").forEach((b) => b.addEventListener("click", () => openForm({ coop: b.dataset.coop })));
  uf.querySelector("[data-close]").onclick = () => { uf.hidden = true; uf.reset(); };
  uf.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(uf));
    const role = group === "team" ? f.role : cfg.roles[0];
    if (group === "coop" && !f.coop_id) return toast("Aucune coopérative enregistrée.", true);
    const bodyJ = { full_name: f.full_name, email: f.email, password: f.password, role,
      coop_id: role === "coop_manager" ? f.coop_id : null };
    try { await api("POST", "/admin/users", bodyJ); toast("Compte créé"); accessPage(body, group); } catch (err) { toast(err.message, true); }
  });
  body.querySelectorAll("[data-act=active]").forEach((cb) => cb.addEventListener("change", async () => {
    try { await api("PATCH", `/admin/users/${cb.dataset.id}`, { active: cb.checked }); toast(cb.checked ? "Compte réactivé" : "Compte désactivé"); accessPage(body, group); }
    catch (err) { toast(err.message, true); cb.checked = !cb.checked; }
  }));
}
