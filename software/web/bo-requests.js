// Back-office sections for grower requests (French only), called from bo.js:
//   Demandes   requests from /demande or taken on the phone: read, plan (day + operator), record consent, refuse
//   Tournées   days an operator spends in one area; nearby growers get them first, cheaper
//   Messages   SMS / WhatsApp messages to send by hand (WhatsApp link), then mark as sent
// API: /admin/requests, /admin/tours, /admin/messages (backend/app/routers/requests_admin.py)
import { drawOrchard, satelliteMap } from "./demande/map.js";

export const REQ_STATUS = {
  awaiting_consent: ["Attend le propriétaire", "warn"], submitted: ["À planifier", "citrus"], scheduled: ["Planifiée", "ok"],
  done: ["Terminée", "muted"], cancelled: ["Annulée", "bad"], rejected: ["Refusée", "bad"],
};
const PURPOSE = { sell: "Vendre sur pied", negotiate: "Négocier", plan: "Organiser la cueillette", coop: "Coopérative", other: "Autre" };
const PERIOD = { any: "Journée", morning: "Matin", afternoon: "Après-midi" };
const MSG_KIND = { received: "Accusé de réception", consent_needed: "Demande d'accord", consent_given: "Accord reçu", scheduled: "Rendez-vous",
                   cancelled: "Annulation", rejected: "Refus", report_ready: "Rapport prêt" };

// ---------------------------------------------------------------- requests
export async function requestsPage(body, k) {
  const { api, head, pill, esc, day } = k;
  const id = new URLSearchParams(location.search).get("id");
  if (id) return requestDetail(body, k, id);
  const filter = body.dataset.rfilter || "open";
  const all = await api("GET", "/admin/requests");
  const open = ["awaiting_consent", "submitted", "scheduled"];
  const shown = all.filter((r) => filter === "all" || (filter === "open" ? open.includes(r.status) : r.status === filter));
  const count = (s) => all.filter((r) => r.status === s).length;
  body.innerHTML = head("Demandes", "Ce que les producteurs demandent sur /demande ou au téléphone. Une demande planifiée crée une visite par verger.",
      `<a class="btn sm ghost" href="/demande" target="_blank" rel="noopener">Ouvrir le formulaire public ↗</a>`) + `
    <section class="kpis">
      <div class="card kpi"><div class="v">${count("submitted")}</div><div class="l">À planifier</div></div>
      <div class="card kpi"><div class="v">${count("awaiting_consent")}</div><div class="l">Attendent le propriétaire</div></div>
      <div class="card kpi"><div class="v">${count("scheduled")}</div><div class="l">Planifiées</div></div>
      <div class="card kpi"><div class="v">${all.filter((r) => !r.phone_verified && open.includes(r.status)).length}</div><div class="l">Numéros à rappeler</div></div>
    </section>
    <div class="chips">${[["open", "Ouvertes"], ["submitted", "À planifier"], ["awaiting_consent", "Sans accord"], ["scheduled", "Planifiées"], ["done", "Terminées"], ["all", "Toutes"]]
      .map(([key, l]) => `<button class="chip" data-f="${key}" aria-pressed="${filter === key}">${l}</button>`).join("")}</div>
    <section class="card sec"><div class="tbl-wrap"><table class="members bo-table">
      <thead><tr><th>Réf.</th><th>Client</th><th>Vergers</th><th>Souhait</th><th>Date limite</th><th>Prix est.</th><th>Statut</th></tr></thead>
      <tbody>${shown.map((r) => { const [sl, tone] = REQ_STATUS[r.status]; return `<tr data-id="${r.id}" class="clickable">
        <td class="mono">${esc(r.ref)}${r.channel !== "web" ? `<span class="fine"> · ${r.channel === "phone" ? "tél." : esc(r.channel)}</span>` : ""}</td>
        <td class="who"><b>${esc(r.customer)}</b><span>${esc(r.phone)} ${r.phone_verified ? "✓" : `<b style="color:var(--warn)">non vérifié</b>`} · ${esc(r.village || "")}</span></td>
        <td class="who"><b>${r.orchards} verger(s)</b><span>${r.trees} arbres${r.area_ha ? ` · ${String(r.area_ha).replace(".", ",")} ha` : ""}</span></td>
        <td>${r.scheduled_for ? `<b>${esc(day(r.scheduled_for))}</b>` : r.wished_day ? esc(day(r.wished_day)) : "—"}<span class="fine"> ${PERIOD[r.wished_period] || ""}${r.tour ? ` · tournée ${esc(r.tour)}` : ""}</span></td>
        <td>${r.deadline ? esc(day(r.deadline)) : "—"}</td>
        <td class="n">${r.price_estimate_dt} DT</td>
        <td>${pill(sl, tone)}</td></tr>`; }).join("") || `<tr><td colspan="7" class="fine">Aucune demande.</td></tr>`}</tbody>
    </table></div></section>`;
  body.querySelectorAll("[data-f]").forEach((b) => b.onclick = () => { body.dataset.rfilter = b.dataset.f; requestsPage(body, k); });
  body.querySelectorAll("tr[data-id]").forEach((tr) => tr.onclick = () => { history.pushState(null, "", `/bo/demandes?id=${tr.dataset.id}`); requestsPage(body, k); });
}

async function requestDetail(body, k, id) {
  const { api, head, pill, esc, day, toast } = k;
  const [r, users, msgs] = await Promise.all([api("GET", `/admin/requests/${id}`), api("GET", "/admin/users"), api("GET", "/admin/messages?pending=false")]);
  const ops = users.filter((u) => u.role === "operator" && u.active);
  const [sl, tone] = REQ_STATUS[r.status];
  const canPlan = ["submitted", "scheduled"].includes(r.status);
  const mine = msgs.filter((m) => m.ref === r.ref);
  body.innerHTML = head(`Demande <span class="mono">${esc(r.ref)}</span>`, `Reçue le ${esc(day(r.created_at))} · ${r.channel === "web" ? "formulaire web" : "téléphone"}`,
      `<button class="btn sm ghost" id="rBack">← Toutes les demandes</button>`) + `
    <div class="cgrid">
      <section class="card sec">
        <div class="sec-head"><h2>${esc(r.customer)} ${pill(sl, tone)}</h2>
          <p>${esc(r.phone)} ${r.phone_verified ? pill("vérifié", "ok") : pill("à rappeler", "warn")} · messages en ${r.lang === "ar" ? "arabe" : "français"}</p></div>
        <dl class="kv">
          <dt>Besoin</dt><dd>${PURPOSE[r.purpose] || esc(r.purpose)}</dd>
          <dt>Date limite</dt><dd>${r.deadline ? esc(day(r.deadline)) : "—"}</dd>
          <dt>Jour souhaité</dt><dd>${r.wished_day ? esc(day(r.wished_day)) : "—"} · ${PERIOD[r.wished_period]}${r.tour ? ` · tournée ${esc(r.tour)}` : ""}</dd>
          <dt>Quelqu'un sur place</dt><dd>${r.someone_present ? "Oui" : "Non"}</dd>
          <dt>Prix estimé</dt><dd>${r.price_estimate_dt} DT · ${r.duration_min} min</dd>
          <dt>Propriétaire</dt><dd>${r.owner ? `${esc(r.owner.name)} · ${esc(r.owner.phone)}` : "le demandeur"}</dd>
          <dt>Accord</dt><dd>${r.consents.length ? r.consents.map((c) => `${esc(c.given_by)} (${c.method === "web_form" ? "formulaire" : c.method === "owner_link" ? "lien SMS" : c.method === "phone_call" ? "téléphone" : "sur place"}, ${esc(day(c.given_at))})`).join("<br>") : `<b style="color:var(--warn)">pas encore</b>`}</dd>
        </dl>
        ${r.notes ? `<p class="bo-quote">« ${esc(r.notes)} »</p>` : ""}
        ${r.team_note ? `<p class="fine" style="white-space:pre-line">Note équipe : ${esc(r.team_note)}</p>` : ""}
        <p class="fine">Lien de suivi du client : <a href="${esc(r.track_url)}" target="_blank" rel="noopener">${esc(r.track_url)}</a></p>
      </section>
      <section class="card sec">
        <div class="sec-head"><h2>Vergers</h2><p>Contour tracé par le client (orange) ou simple position. L'opérateur vérifie sur place.</p></div>
        <div class="dm-map small" id="rMap"></div>
        ${r.orchards_detail.map((o) => `<div class="dm-orch"><b>${esc(o.code)} · ${esc(o.name)}</b>
          <span>${esc(o.village)} · ${esc(o.variety)} · ${o.trees} arbres${o.declared?.trees ? "" : " (estimé)"}${o.area_ha ? ` · ${String(o.area_ha).replace(".", ",")} ha` : ""}${o.access_note ? ` · accès : ${esc(o.access_note)}` : ""}</span>
          ${pill(o.layout_status === "verified" ? "Vérifié sur place" : o.layout_status === "declared" ? "Tracé client" : "Sans contour", o.layout_status === "verified" ? "ok" : "muted")}</div>`).join("")}
      </section>
    </div>

    ${r.status === "awaiting_consent" ? `<form class="card bo-form" id="rConsent"><h2>Enregistrer l'accord du propriétaire</h2>
      <p class="fine">Si le propriétaire a donné son accord au téléphone plutôt que par le lien SMS.</p>
      <div class="bo-grid"><label>Nom du propriétaire<input name="given_by" value="${esc(r.owner?.name || "")}" required></label>
        <label>Comment<select name="method"><option value="phone_call">Au téléphone</option><option value="on_site">Sur place</option></select></label></div>
      <div class="bo-actions"><button class="btn" type="submit">Enregistrer l'accord</button></div></form>` : ""}

    ${canPlan ? `<form class="card bo-form" id="rPlan"><h2>${r.status === "scheduled" ? "Modifier le rendez-vous" : "Planifier"}</h2>
      ${r.days.length ? `<p class="fine">Jours proposés (les tournées proches d'abord) :</p>
      <div class="dm-days">${r.days.slice(0, 14).map((d) => `<button type="button" class="dm-day ${d.kind}" data-day="${d.day}" aria-pressed="${d.day === (r.scheduled_for || r.wished_day)}">
        <b>${new Date(d.day + "T12:00").toLocaleDateString("fr-FR", { weekday: "short" })}</b><span class="n">${+d.day.slice(8)}</span><span>${new Date(d.day + "T12:00").toLocaleDateString("fr-FR", { month: "short" })}</span></button>`).join("")}</div>` : ""}
      <div class="bo-grid">
        <label>Date<input type="date" name="day" value="${esc(r.scheduled_for || r.wished_day || "")}" required></label>
        <label>Moment<select name="period">${Object.entries(PERIOD).map(([key, l]) => `<option value="${key}" ${key === r.wished_period ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label>Opérateur<select name="operator_id" required>${ops.map((u) => `<option value="${u.id}" ${u.id === r.operator_id ? "selected" : ""}>${esc(u.full_name)}</option>`).join("")}</select></label>
      </div>
      <div class="bo-actions"><button class="btn" type="submit">${r.status === "scheduled" ? "Mettre à jour" : "Planifier et prévenir le client"}</button></div>
    </form>` : ""}

    ${r.visits.length ? `<section class="card sec"><div class="sec-head"><h2>Visites créées</h2></div>
      <div class="tbl-wrap"><table class="members bo-table"><thead><tr><th>Date</th><th>Verger</th><th>Opérateur</th><th>Prix</th><th>Statut</th></tr></thead><tbody>
      ${r.visits.map((v) => `<tr><td>${esc(day(v.day))} · ${PERIOD[v.period]}</td><td>${esc(r.orchards_detail.find((o) => o.id === v.orchard_id)?.code || "")}</td><td>${esc(v.operator || "—")}</td><td class="n">${v.price_dt} DT</td><td>${pill(v.status, v.status === "done" ? "ok" : v.status === "cancelled" ? "bad" : "muted")}</td></tr>`).join("")}
      </tbody></table></div></section>` : ""}

    <section class="card sec"><div class="sec-head"><h2>Messages au client</h2></div>${msgList(mine, k)}</section>

    ${["awaiting_consent", "submitted", "scheduled"].includes(r.status) ? `<form class="card bo-form" id="rReject"><h2>Refuser la demande</h2>
      <div class="bo-grid"><label>Raison (envoyée au client)<input name="reason" placeholder="Ex. : verger hors de notre zone pour cette saison" required minlength="3"></label></div>
      <div class="bo-actions"><button class="btn ghost" type="submit">Refuser</button></div></form>` : ""}`;

  body.querySelector("#rBack").onclick = () => { history.pushState(null, "", "/bo/demandes"); requestsPage(body, k); };
  satelliteMap(body.querySelector("#rMap")).then((map) => {
    const b = r.orchards_detail.map((o) => drawOrchard(map, { ...o, outline: o.outline })).filter(Boolean);
    if (b.length) map.fitBounds(b.reduce((a, c) => a.extend(c)), { padding: [24, 24], maxZoom: 18 });
  }).catch(() => {});
  wireMsgList(body, k, () => requestDetail(body, k, id));
  const act = async (path, payload, msg) => {
    try { await api("POST", path, payload); toast(msg); requestDetail(body, k, id); } catch (e) { toast(e.message, true); }
  };
  const plan = body.querySelector("#rPlan");
  plan?.querySelectorAll("[data-day]").forEach((b) => b.onclick = () => {
    plan.querySelector("[name=day]").value = b.dataset.day;
    plan.querySelectorAll("[data-day]").forEach((x) => x.setAttribute("aria-pressed", x === b));
  });
  plan?.addEventListener("submit", (e) => { e.preventDefault(); const f = new FormData(plan);
    act(`/admin/requests/${id}/schedule`, { day: f.get("day"), period: f.get("period"), operator_id: f.get("operator_id") }, "Rendez-vous enregistré, message prêt à envoyer"); });
  const cons = body.querySelector("#rConsent");
  cons?.addEventListener("submit", (e) => { e.preventDefault(); const f = new FormData(cons);
    act(`/admin/requests/${id}/consent`, { given_by: f.get("given_by"), method: f.get("method") }, "Accord enregistré"); });
  const rej = body.querySelector("#rReject");
  rej?.addEventListener("submit", (e) => { e.preventDefault(); if (!confirm("Refuser cette demande ? Le client sera prévenu.")) return;
    act(`/admin/requests/${id}/reject`, { reason: new FormData(rej).get("reason") }, "Demande refusée"); });
}

// ---------------------------------------------------------------- tours
export async function toursPage(body, k) {
  const { api, head, esc, day, toast } = k;
  const [tours, users] = await Promise.all([api("GET", "/admin/tours"), api("GET", "/admin/users")]);
  const ops = users.filter((u) => u.role === "operator" && u.active);
  const AREAS = { "Béni Khalled": [36.6487, 10.5952], "Menzel Bouzelfa": [36.681, 10.584], "Bou Argoub": [36.53, 10.552], "Soliman": [36.696, 10.49], "Grombalia": [36.6, 10.5], "Takelsa": [36.79, 10.63] };
  body.innerHTML = head("Tournées", "Un jour où un opérateur reste dans un secteur. Les producteurs dans le rayon voient ce jour en premier, 15 DT moins cher.",
      `<button class="btn sm" id="tNew">Nouvelle tournée</button>`) + `
    <form class="card bo-form" id="tForm" hidden><h2>Nouvelle tournée</h2>
      <div class="bo-grid">
        <label>Date<input type="date" name="day" required></label>
        <label>Secteur<select name="area">${Object.keys(AREAS).map((a) => `<option>${a}</option>`).join("")}</select></label>
        <label>Rayon (km)<input type="number" name="radius_km" value="12" min="2" max="40"></label>
        <label>Opérateur<select name="operator_id"><option value="">— à attribuer —</option>${ops.map((u) => `<option value="${u.id}">${esc(u.full_name)}</option>`).join("")}</select></label>
        <label>Visites maximum<input type="number" name="capacity_visits" value="5" min="1" max="20"></label>
      </div>
      <div class="bo-actions"><button class="btn" type="submit">Créer</button><button class="btn ghost" type="button" id="tCancel">Annuler</button></div></form>
    <section class="card sec"><div class="tbl-wrap"><table class="members bo-table">
      <thead><tr><th>Date</th><th>Secteur</th><th>Opérateur</th><th>Remplissage</th><th></th></tr></thead>
      <tbody>${tours.map((t) => `<tr data-id="${t.id}"><td><b>${esc(day(t.day))}</b></td><td>${esc(t.area)} <span class="fine">· ${t.radius_km} km</span></td>
        <td>${esc(t.operator || "—")}</td>
        <td><div class="fill"><i style="width:${Math.min(100, 100 * t.booked / t.capacity_visits)}%"></i></div><span class="fine">${t.booked} / ${t.capacity_visits}</span></td>
        <td class="bo-row-actions">${t.booked ? "" : `<button class="btn sm ghost" data-del>Supprimer</button>`}</td></tr>`).join("") || `<tr><td colspan="5" class="fine">Aucune tournée à venir.</td></tr>`}</tbody>
    </table></div></section>`;
  const form = body.querySelector("#tForm");
  body.querySelector("#tNew").onclick = () => { form.hidden = false; };
  body.querySelector("#tCancel").onclick = () => { form.hidden = true; };
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form), [lat, lon] = AREAS[f.get("area")];
    try {
      await api("POST", "/admin/tours", { day: f.get("day"), area: f.get("area"), lat, lon, radius_km: +f.get("radius_km"),
        operator_id: f.get("operator_id") || null, capacity_visits: +f.get("capacity_visits") });
      toast("Tournée créée"); toursPage(body, k);
    } catch (err) { toast(err.message, true); }
  });
  body.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
    try { await api("DELETE", `/admin/tours/${b.closest("tr").dataset.id}`); toast("Tournée supprimée"); toursPage(body, k); } catch (err) { toast(err.message, true); }
  });
}

// ---------------------------------------------------------------- outbox
export async function messagesPage(body, k) {
  const { api, head } = k;
  const pending = body.dataset.mall !== "1";
  const msgs = await api("GET", `/admin/messages?pending=${pending}`);
  body.innerHTML = head("Messages à envoyer", "Pas encore de passerelle SMS : ouvrez WhatsApp avec le message prêt, envoyez, puis marquez comme envoyé.") + `
    <div class="chips"><button class="chip" data-m="0" aria-pressed="${pending}">À envoyer</button><button class="chip" data-m="1" aria-pressed="${!pending}">Tous</button></div>
    <section class="card sec">${msgList(msgs, k)}</section>`;
  body.querySelectorAll("[data-m]").forEach((b) => b.onclick = () => { body.dataset.mall = b.dataset.m; messagesPage(body, k); });
  wireMsgList(body, k, () => messagesPage(body, k));
}

function msgList(msgs, { esc, day }) {
  if (!msgs.length) return `<p class="fine">Aucun message.</p>`;
  return `<div class="msgs">${msgs.map((m) => `<div class="msg ${m.sent_at ? "sent" : ""}" data-id="${m.id}">
    <div class="msg-head"><b>${MSG_KIND[m.kind] || esc(m.kind)}</b><span class="mono">${esc(m.to)}</span>${m.ref ? `<span class="fine mono">${esc(m.ref)}</span>` : ""}
      <span class="fine">${esc(day(m.created_at))}</span></div>
    <p dir="auto">${esc(m.body)}</p>
    <div class="bo-actions">${m.sent_at ? `<span class="pill ok">Envoyé le ${esc(day(m.sent_at))}</span>` :
      `<a class="btn sm" href="${esc(m.whatsapp)}" target="_blank" rel="noopener">Ouvrir WhatsApp</a><button class="btn sm ghost" data-sent>Marquer envoyé</button>`}</div>
  </div>`).join("")}</div>`;
}

function wireMsgList(body, { api, toast }, reload) {
  body.querySelectorAll(".msg [data-sent]").forEach((b) => b.onclick = async () => {
    try { await api("POST", `/admin/messages/${b.closest(".msg").dataset.id}/sent`); toast("Message marqué envoyé"); reload(); } catch (e) { toast(e.message, true); }
  });
}
