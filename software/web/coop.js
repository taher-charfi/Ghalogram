// Cooperative space (/c): login for coop managers, then the volume dashboard fed by /coops/{id}/dashboard.

const VKEY = { "Maltaise demi-sanguine": "mal", "Thomson navel": "tho", "Clementine": "cle" };
const VCOL = { mal: "var(--v-mal)", tho: "var(--v-tho)", cle: "var(--v-cle)" };
const TOKEN_KEY = "ghalo-coop-token";

const store = {
  get() { try { return localStorage.getItem(TOKEN_KEY); } catch { return null; } },
  set(v) { try { v ? localStorage.setItem(TOKEN_KEY, v) : localStorage.removeItem(TOKEN_KEY); } catch { /* storage blocked */ } },
};

let H;                 // helpers from app.js: t, esc, fT, fInt, nf1, pct, fDate, variety, lang(), onAuth()
let data = null;       // dashboard payload
let state = { mode: "measured", variety: "all", commitKg: null, price: null, sort: { key: "kg", dir: -1 } };

async function authed(path) {
  const r = await fetch(path, { headers: { Authorization: `Bearer ${store.get()}` } });
  if (r.status === 401) { store.set(null); throw Object.assign(new Error("auth"), { auth: true }); }
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function renderCoop(main, helpers) {
  H = helpers;
  if (!store.get()) return renderLogin(main);
  if (!data) {
    main.innerHTML = `<div class="skeleton"><div style="height:40px;width:45%"></div><div style="height:340px"></div><div style="height:110px"></div><div style="height:380px"></div></div>`;
    try {
      const mine = await authed("/coops/mine");
      data = await authed(`/coops/${mine.id}/dashboard`);
    } catch (e) {
      if (e.auth || e.message === "HTTP 404") { store.set(null); return renderLogin(main, e.auth ? null : H.t("l_role")); }
      main.innerHTML = `<div class="card state"><h1>${H.t("err_t")}</h1><p>${H.t("err_p")}</p><button class="btn" id="retry">${H.t("retry")}</button></div>`;
      main.querySelector("#retry").onclick = () => renderCoop(main, H);
      return;
    }
  }
  renderDashboard(main);
}

// ---------------------------------------------------------------- login
function renderLogin(main, error = null) {
  const { t, esc } = H;
  document.title = `${t("l_title")} · Ghalogram`;
  main.innerHTML = `<div class="card login">
    <span class="eyebrow">SMSA</span>
    <h1>${t("l_title")}</h1>
    <p class="lead">${t("l_lead")}</p>
    <form id="lform" autocomplete="on">
      <label>${t("l_email")}<input id="lemail" type="email" autocomplete="username" required></label>
      <label>${t("l_password")}<input id="lpass" type="password" autocomplete="current-password" required></label>
      <p class="err" id="lerr" role="alert">${error ? esc(error) : ""}</p>
      <button class="btn" type="submit">${t("l_btn")}</button>
    </form>
  </div>`;
  main.querySelector("#lform").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const err = main.querySelector("#lerr");
    err.textContent = "";
    try {
      const r = await fetch("/auth/token", { method: "POST", body: new URLSearchParams({
        username: main.querySelector("#lemail").value.trim(), password: main.querySelector("#lpass").value }) });
      if (r.status === 401) { err.textContent = t("l_bad"); return; }
      if (!r.ok) throw new Error();
      const j = await r.json();
      if (j.role !== "coop_manager" && j.role !== "admin") { err.textContent = t("l_role"); return; }
      store.set(j.access_token);
      data = null;
      H.onAuth();          // lets the page refresh its header (logout button) and render the dashboard
    } catch { err.textContent = t("err_p"); }
  });
}

export function logout() { store.set(null); data = null; }
export const isLoggedIn = () => !!store.get();

// ---------------------------------------------------------------- dashboard
const group = () => {
  const g = data[state.mode];
  if (state.variety === "all") return g;
  const name = Object.keys(VKEY).find((k) => VKEY[k] === state.variety);
  return g.by_variety[name] || { kg: 0, draws: [], orchards: 0 };
};
const inVar = (m) => state.variety === "all" || VKEY[m.variety] === state.variety;
const PRICES = { mal: 2.4, tho: 2.0, cle: 2.8 };   // indicative wholesale DT/kg, editable in the planner
function defaultPrice() {
  if (state.variety !== "all") return PRICES[state.variety];
  let num = 0, den = 0;
  for (const [name, g] of Object.entries(data[state.mode].by_variety)) { num += g.kg * PRICES[VKEY[name]]; den += g.kg; }
  return den ? Math.round((num / den) * 100) / 100 : 2.4;
}

function renderDashboard(main) {
  const { t, esc, fT, fInt } = H;
  const g = group(), c = data.contract;
  document.title = `${data.coop.name} · Ghalogram`;
  if (!g.draws?.length) {
    main.innerHTML = `<div class="card state"><h1>${esc(data.coop.name)}</h1><p>${t("v_nf_p")}</p></div>`;
    return;
  }
  if (state.commitKg === null) state.commitKg = Math.round(g.safe_to_commit_kg / 1000) * 1000;
  if (state.price === null) state.price = defaultPrice();
  const sMin = Math.floor((g.p05 * 0.9) / 1000) * 1000, sMax = Math.ceil((g.p95 * 1.06) / 1000) * 1000;
  state.commitKg = Math.min(sMax, Math.max(sMin, state.commitKg));
  const measured = data.members.filter((m) => m.status === "measured");
  const varieties = ["mal", "tho", "cle"].filter((k) => Object.keys(data.measured.by_variety).some((n) => VKEY[n] === k));

  main.innerHTML = `<div class="coop">
    <div class="coop-head">
      <div><span class="eyebrow">${esc(data.coop.name)} · ${esc(data.coop.place)} · ${t("c_eyebrow")} ${esc(data.coop.season)}</span><h1>${t("c_title")}</h1></div>
      <div class="seg" role="group">
        <button data-mode="measured" aria-pressed="${state.mode === "measured"}">${t("c_measured")} · ${data.measured.orchards}</button>
        <button data-mode="projected" aria-pressed="${state.mode === "projected"}">${t("c_projected")} · ${data.projected.orchards}</button>
      </div>
    </div>
    <div class="chips" role="group">
      ${["all", ...varieties].map((k) => `<button class="chip" data-var="${k}" aria-pressed="${state.variety === k}">${k === "all" ? "" : `<i style="background:${VCOL[k]}"></i>`}${t(k === "all" ? "c_all" : k)}</button>`).join("")}
    </div>

    <section class="card chero">
      <div class="main">
        <span class="eyebrow">${t(state.mode === "measured" ? "c_vol_measured" : "c_vol_projected")}</span>
        <div class="vol num">${fT(g.kg)}<small>${t("tonnes")}</small></div>
        <div style="color:var(--ink-2);font-size:14px">${t("c_range")} <b class="num">${fT(g.p05)} – ${fT(g.p95)} ${t("t")}</b> · ${g.orchards} ${t("c_orch")}</div>
        <div class="svgbox" id="cRange"></div>
        <div class="safe"><svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true" style="flex:none"><path d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3Zm-1.2 14.2-3.5-3.5 1.4-1.4 2.1 2.1 4.9-4.9 1.4 1.4-6.3 6.3Z" fill="currentColor"/></svg>
          <div><b class="num">${fT(g.safe_to_commit_kg)} ${t("t")}</b> <span style="font-weight:600;color:var(--ok)">${t("c_safe")}</span><br><span>${t("c_safe_p")}</span></div></div>
      </div>
      <div class="planner">
        <span class="eyebrow">${t("c_planner")}</span>
        <h2>${t("c_planner_t")}</h2>
        <div class="row">
          <div><label for="cCommit">${t("c_commit")}</label><div class="commit num" id="cCommitV"></div></div>
          <div><label for="cPrice">${t("c_price")}</label><input type="number" id="cPrice" step="0.05" min="0" value="${state.price.toFixed(2)}"></div>
        </div>
        <input type="range" id="cCommit" min="${sMin}" max="${sMax}" step="500" value="${state.commitKg}">
        <div class="prob" id="cProb"></div>
        <div class="hist" id="cHist"></div>
        <span style="font-size:11.5px;opacity:.75">${t("c_hist")}</span>
      </div>
    </section>

    <section class="kpis">
      <div class="card kpi"><div class="v">${measured.length} <span style="font-size:.6em;color:var(--ink-3)">/ ${data.members.length}</span></div><div class="l">${t("c_k_orch")}</div></div>
      <div class="card kpi"><div class="v">${fInt(measured.reduce((s, m) => s + m.trees, 0))}</div><div class="l">${t("c_k_trees")}</div></div>
      <div class="card kpi"><div class="v">${new Set(data.members.map((m) => m.member)).size}</div><div class="l">${t("c_k_members")}</div></div>
      <div class="card kpi"><div class="v">${c.used} <span style="font-size:.6em;color:var(--ink-3)">/ ${c.reports_included}</span></div><div class="l">${t("c_k_reports")}</div></div>
    </section>

    <section class="vcards">${varieties.map((k) => {
      const name = Object.keys(VKEY).find((n) => VKEY[n] === k), gv = data[state.mode].by_variety[name];
      return gv ? `<button class="card vcard" data-var="${k}" aria-pressed="${state.variety === k}">
        <span class="h"><i style="background:${VCOL[k]}"></i>${t(k)}</span>
        <span class="v num">${fT(gv.kg)} ${t("t")}</span>
        <span class="s">${fT(gv.p05)} – ${fT(gv.p95)} ${t("t")} · ${gv.orchards} ${t("c_orch")}</span>
        <span class="s" style="color:var(--ok);font-weight:600">${t("c_safe")} ${fT(gv.safe_to_commit_kg)} ${t("t")}</span></button>` : "";
    }).join("")}</section>

    <section class="card sec">
      <div class="sec-head"><h2>${t("c_table")}</h2><p>${t("c_table_p")}</p></div>
      <div class="tbl-wrap"><table class="members" id="cTable"></table></div>
    </section>

    <section class="cgrid">
      <div class="card sec"><div class="sec-head"><h2>${t("c_map")}</h2><p>${t("c_map_p")}</p></div><div class="svgbox">${mapSVG()}</div></div>
      <div class="card sec"><div class="sec-head"><h2>${t("c_ready")}</h2><p>${t("c_ready_p")}</p></div>
        <div class="ready">${measured.filter(inVar).filter((m) => m.ripe != null).sort((a, b) => b.ripe - a.ripe).map((m) => `<div class="r"><span>${esc(m.member)}</span>
          <div class="tr"><i style="width:${(100 * m.ripe).toFixed(1)}%;background:${VCOL[VKEY[m.variety]]}"></i></div><span class="p num">${H.pct(m.ripe)}</span></div>`).join("")}</div>
      </div>
    </section>

    <section class="cgrid">
      <div class="card sec"><div class="sec-head"><h2>${t("c_visits")}</h2><p>${t("c_visits_p")}</p></div><div class="visits">${visitsHTML()}</div></div>
      <div class="card sec"><div class="sec-head"><h2>${t("c_usage")}</h2><p>${c.reports_included} ${t("c_usage_p")} ${fInt(c.price_dt)} ${t("dt")}</p></div>
        <div class="usage">
          <div class="bar3"><i style="width:${(100 * c.used) / c.reports_included}%;background:var(--brand-2)"></i><i style="width:${(100 * c.scheduled) / c.reports_included}%;background:var(--citrus)"></i></div>
          <div class="stack-legend">
            <span><i style="background:var(--brand-2)"></i>${c.used} ${t("c_used")}</span>
            <span><i style="background:var(--citrus)"></i>${c.scheduled} ${t("c_sched")}</span>
            <span><i style="background:var(--surface-3)"></i>${Math.max(0, c.reports_included - c.used - c.scheduled)} ${t("c_left")}</span>
          </div>
        </div>
      </div>
    </section>
    <p class="fine">${t("c_note")}</p>
  </div>`;

  // range bar with the safe-to-commit tick
  const box = main.querySelector("#cRange");
  const RW = Math.max(280, Math.min(560, box.clientWidth || 400)), a = g.p05 * 0.95, b = g.p95 * 1.03, X = (k) => 10 + ((k - a) / (b - a)) * (RW - 20);
  const lbl = (x, y, s, col = "var(--ink-3)", w = "") => `<text x="${x}" y="${y}" font-size="11" text-anchor="middle" fill="${col}" font-family="Poppins, sans-serif" ${w}>${s}</text>`;
  box.innerHTML = `<svg viewBox="0 0 ${RW} 50"><rect x="10" y="18" width="${RW - 20}" height="10" rx="5" fill="var(--surface-2)"/>
    <rect x="${X(g.p05)}" y="18" width="${X(g.p95) - X(g.p05)}" height="10" rx="5" fill="var(--citrus)"/>
    <line x1="${X(g.safe_to_commit_kg)}" x2="${X(g.safe_to_commit_kg)}" y1="12" y2="34" stroke="var(--ok)" stroke-width="2.5"/>
    <circle cx="${X(g.kg)}" cy="23" r="9" fill="#fff" stroke="var(--brand)" stroke-width="4"/>
    ${lbl(X(g.p05), 47, fT(g.p05))}${lbl(X(g.p95), 47, fT(g.p95))}${lbl(X(g.safe_to_commit_kg), 9, fT(g.safe_to_commit_kg), "var(--ok)", 'font-weight="600"')}</svg>`;

  main.querySelectorAll("[data-mode]").forEach((b2) => b2.onclick = () => { state.mode = b2.dataset.mode; state.commitKg = null; state.price = null; renderDashboard(main); });
  main.querySelectorAll("[data-var]").forEach((b2) => b2.onclick = () => {
    const v = b2.dataset.var; state.variety = state.variety === v && v !== "all" ? "all" : v; state.commitKg = null; state.price = null; renderDashboard(main);
  });
  main.querySelector("#cCommit").oninput = (e) => { state.commitKg = +e.target.value; updatePlanner(main); };
  main.querySelector("#cPrice").oninput = (e) => { state.price = Math.max(0, +e.target.value || 0); updatePlanner(main); };
  renderTable(main);
  updatePlanner(main);
}

function updatePlanner(main) {
  const { t, fT, fInt } = H;
  const g = group(), d = g.draws;
  const p = d.filter((x) => x >= state.commitKg).length / d.length;
  const cls = p >= 0.9 ? "good" : p >= 0.7 ? "mid" : "low";
  main.querySelector("#cCommitV").textContent = `${fT(state.commitKg)} ${t("t")}`;
  main.querySelector("#cProb").innerHTML = `<div class="pct ${cls}">${Math.round(p * 100)}%</div>
    <div><p><b>${t(cls === "good" ? "c_prob_good" : cls === "mid" ? "c_prob_mid" : "c_prob_low")}</b><br>${t("c_prob_p1")} ${fT(state.commitKg)} ${t("t")}</p>
    <p style="margin-top:6px">${t("c_value")} <b class="num">${fInt(state.commitKg * state.price)} ${t("dt")}</b></p></div>`;
  const lo = Math.min(...d), hi = Math.max(...d), nb = 34, w = (hi - lo) / nb || 1;
  const bins = new Array(nb).fill(0); d.forEach((x) => bins[Math.min(nb - 1, Math.floor((x - lo) / w))]++);
  const mx = Math.max(...bins), W = 520, Hh = 90, bw = W / nb, xm = Math.max(1, Math.min(W - 1, ((state.commitKg - lo) / (hi - lo || 1)) * W));
  main.querySelector("#cHist").innerHTML = `<svg viewBox="0 0 ${W} ${Hh + 16}">${bins.map((b, i) => {
      const ok = lo + (i + 0.5) * w >= state.commitKg;
      return `<rect x="${i * bw + 1}" y="${Hh - (b / mx) * Hh}" width="${bw - 2}" height="${(b / mx) * Hh}" rx="3" fill="${ok ? "var(--citrus)" : "currentColor"}" opacity="${ok ? 0.9 : 0.28}"/>`; }).join("")}
    <line x1="${xm}" x2="${xm}" y1="0" y2="${Hh}" stroke="#F5C451" stroke-width="2"/>
    <text x="2" y="${Hh + 13}" font-size="10.5" fill="currentColor" opacity=".75" font-family="Poppins, sans-serif">${fT(lo)} t</text>
    <text x="${W - 2}" y="${Hh + 13}" font-size="10.5" text-anchor="end" fill="currentColor" opacity=".75" font-family="Poppins, sans-serif">${fT(hi)} t</text></svg>`;
}

function renderTable(main) {
  const { t, esc, fT, fInt, nf1 } = H;
  const rows = data.members.filter(inVar).filter((m) => state.mode === "projected" || m.status === "measured")
    .map((m) => ({ ...m, _kgt: m.kg != null ? m.kg / m.trees : null }));
  const k = state.sort.key, dir = state.sort.dir;
  const val = (r) => ({ member: r.member, trees: r.trees, kg: r.kg ?? -1, kgt: r._kgt ?? -1, ripe: r.ripe ?? -1 })[k];
  rows.sort((a, b) => { const x = val(a), y = val(b); return (typeof x === "string" ? x.localeCompare(y) : x - y) * dir; });
  const maxHi = Math.max(1, ...rows.map((r) => r.kg_high || 0));
  const th = (key, label, cls = "") => `<th class="${cls}"><button data-sort="${key}" aria-sort="${state.sort.key === key ? (dir < 0 ? "descending" : "ascending") : "none"}">${label}</button></th>`;
  const date = (iso) => new Date(iso).toLocaleDateString(H.lang() === "ar" ? "ar-TN" : "fr-FR", { day: "numeric", month: "short" });
  main.querySelector("#cTable").innerHTML = `<thead><tr>${th("member", t("c_member"))}<th>${t("c_variety")}</th>${th("trees", t("c_trees_h"), "n")}${th("kg", t("c_estimate"))}${th("kgt", t("c_kgtree"), "n")}${th("ripe", t("c_ripe"), "n")}<th>${t("c_quality")}</th><th>${t("c_status")}</th><th>${t("c_report")}</th></tr></thead>
    <tbody>${rows.map((r) => {
      const m = r.status === "measured", X = (v) => 4 + (v / maxHi) * 112;
      const st = m ? `<span class="pill ok">${t("c_st_measured")} · ${esc(date(r.measured_at))}</span>`
        : r.status === "scheduled" ? `<span class="pill citrus">${t("c_st_scheduled")} · ${esc(date(r.visit_date))}</span>` : `<span class="pill muted">${t("c_st_to_schedule")}</span>`;
      const range = r.kg != null ? `<svg class="minirange" viewBox="0 0 120 14"><rect x="4" y="5" width="112" height="4" rx="2" fill="var(--surface-2)"/><rect x="${X(r.kg_low)}" y="5" width="${X(r.kg_high) - X(r.kg_low)}" height="4" rx="2" fill="${m ? "var(--citrus)" : "var(--ink-3)"}" opacity="${m ? 0.9 : 0.5}"/><circle cx="${X(r.kg)}" cy="7" r="3.4" fill="#fff" stroke="var(--brand)" stroke-width="1.8"/></svg>` : "";
      return `<tr class="${m ? "" : "pending"}">
        <td class="who"><b>${esc(r.member)}</b><span>${esc(r.village)}</span></td>
        <td style="white-space:nowrap"><span class="vdot" style="background:${VCOL[VKEY[r.variety]]}"></span>${t(VKEY[r.variety])}</td>
        <td class="n">${fInt(r.trees)}</td>
        <td class="est">${r.kg != null ? `<b>${m ? "" : "≈ "}${fT(r.kg)} ${t("t")}</b>${m ? "" : ` <span style="font-size:11.5px">${t("c_projected_s")}</span>`}${range}` : "—"}</td>
        <td class="n">${r._kgt != null ? nf1.format(r._kgt) : "—"}</td>
        <td class="n">${m && r.ripe != null ? H.pct(r.ripe) : "—"}</td>
        <td>${m ? `<span class="pill ${r.grade === "A" ? "ok" : r.grade === "B" ? "warn" : "citrus"}">${esc(r.grade)}</span>` : "—"}</td>
        <td>${st}</td>
        <td>${m ? `<a class="code-link" href="/r/${encodeURIComponent(r.share_token)}">${esc(r.verify_code)}</a>` : "—"}</td></tr>`;
    }).join("")}</tbody>`;
  main.querySelectorAll("#cTable [data-sort]").forEach((b) => b.onclick = () => {
    const key = b.dataset.sort;
    state.sort = { key, dir: state.sort.key === key ? -state.sort.dir : key === "member" ? 1 : -1 };
    renderTable(main);
  });
}

function mapSVG() {
  const { esc, fT } = H;
  const pts = data.members.filter((m) => m.lat != null);
  if (!pts.length) return "";
  const villages = {};
  pts.forEach((m) => { (villages[m.village] ??= []).push(m); });
  const centres = Object.entries(villages).map(([name, ms]) => ({ name, lat: ms.reduce((s, m) => s + m.lat, 0) / ms.length, lon: ms.reduce((s, m) => s + m.lon, 0) / ms.length }));
  const cosl = Math.cos((36.6 * Math.PI) / 180);
  let la0 = Math.min(...pts.map((p) => p.lat)) - 0.012, la1 = Math.max(...pts.map((p) => p.lat)) + 0.012;
  let lo0 = Math.min(...pts.map((p) => p.lon)) - 0.03, lo1 = Math.max(...pts.map((p) => p.lon)) + 0.03;
  const need = (la1 - la0) / cosl / 0.8, cur = lo1 - lo0;
  if (need > cur) { lo0 -= (need - cur) / 2; lo1 += (need - cur) / 2; }
  const W = 520, Hh = Math.round((W * (la1 - la0)) / ((lo1 - lo0) * cosl));
  const X = (lon) => ((lon - lo0) / (lo1 - lo0)) * W, Y = (lat) => (1 - (lat - la0) / (la1 - la0)) * Hh;
  const kmPx = W / ((lo1 - lo0) * 111.32 * cosl);
  let s = `<svg viewBox="0 0 ${W} ${Hh}" role="img"><rect width="${W}" height="${Hh}" rx="18" fill="var(--surface-2)"/>`;
  for (let i = 1; i < 6; i++) s += `<line x1="${(i * W) / 6}" x2="${(i * W) / 6}" y1="0" y2="${Hh}" stroke="var(--line)"/><line y1="${(i * Hh) / 6}" y2="${(i * Hh) / 6}" x1="0" x2="${W}" stroke="var(--line)"/>`;
  pts.filter(inVar).sort((a, b) => (b.kg || 0) - (a.kg || 0)).forEach((m) => {
    const r = 3 + Math.sqrt((m.kg || 15000) / 1000) * 1.9, col = VCOL[VKEY[m.variety]];
    s += m.status === "measured"
      ? `<circle cx="${X(m.lon)}" cy="${Y(m.lat)}" r="${r}" fill="${col}" fill-opacity=".82" stroke="var(--surface)" stroke-width="1.5"><title>${esc(m.member)} · ${fT(m.kg)} t</title></circle>`
      : `<circle cx="${X(m.lon)}" cy="${Y(m.lat)}" r="${r}" fill="none" stroke="${col}" stroke-width="1.6" stroke-dasharray="3 3"><title>${esc(m.member)}</title></circle>`;
  });
  centres.forEach((v) => { s += `<text x="${X(v.lon)}" y="${Y(v.lat) - 16}" font-size="12.5" font-weight="650" text-anchor="middle" fill="var(--ink)" paint-order="stroke" stroke="var(--surface-2)" stroke-width="3" font-family="Inter, 'IBM Plex Sans Arabic', sans-serif">${esc(v.name)}</text>`; });
  s += `<line x1="${W - 20 - 2 * kmPx}" x2="${W - 20}" y1="${Hh - 16}" y2="${Hh - 16}" stroke="var(--ink-2)" stroke-width="2"/><text x="${W - 20 - kmPx}" y="${Hh - 22}" font-size="11" text-anchor="middle" fill="var(--ink-2)" font-family="Poppins, sans-serif">2 km</text>`;
  return s + "</svg>";
}

function visitsHTML() {
  const { t, esc, fInt } = H;
  const items = data.upcoming_visits.map((v) => ({ ...v, d: new Date(v.date) }));
  const toSchedule = data.members.filter((m) => m.status === "to_schedule");
  const byVillage = {};
  toSchedule.forEach((m) => { (byVillage[m.village] ??= []).push(m); });
  const month = (d) => d.toLocaleDateString(H.lang() === "ar" ? "ar-TN" : "fr-FR", { month: "short" });
  return items.map((v) => `<div class="visit"><div class="d"><b>${v.d.getDate()}</b><span>${esc(month(v.d))}</span></div>
      <div class="who">${v.orchards.map((o) => esc(o.member)).join(", ")}<span>${esc(v.village)} · ${fInt(v.orchards.reduce((s, o) => s + o.trees, 0))} ${t("trees")}</span></div>
      <span class="pill ${v.grouped ? "ok" : "muted"}">${v.grouped ? `${t("c_grouped")} · ${fInt(v.orchards[0].price_dt)} ${t("dt")}` : `${fInt(v.orchards[0].price_dt)} ${t("dt")}`}</span></div>`).join("")
    + Object.entries(byVillage).map(([vil, ms]) => `<div class="visit"><div class="d"><b>?</b><span>—</span></div>
      <div class="who">${ms.map((m) => esc(m.member)).join(", ")}<span>${esc(vil)} · ${fInt(ms.reduce((s, m) => s + m.trees, 0))} ${t("trees")}</span></div>
      <span class="pill citrus">${t("c_suggest")}</span></div>`).join("");
}
