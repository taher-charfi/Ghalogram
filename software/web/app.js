// Ghalogram client pages: / is the home page, /r/{share_token} shows a sealed report, /v/{code} verifies one,
// /demande, /suivi/{token}, /accord/{token} are the grower's request (./demande/).
import { T, VARIETY_AR } from "./i18n.js";
import { isLoggedIn, logout, renderCoop } from "./coop.js";
import { boLoggedIn, boLogout, renderBackoffice } from "./bo.js";
import { renderDemande } from "./demande/demande.js";
import { renderAccord, renderSuivi } from "./demande/suivi.js";
import { renderHome } from "./home/home.js";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let lang = (() => {
  try { const saved = localStorage.getItem("ghalo-lang"); if (saved) return saved; } catch { /* storage blocked */ }
  return (navigator.language || "fr").toLowerCase().startsWith("ar") ? "ar" : "fr";
})();
const t = (k) => T[lang][k] ?? T.fr[k] ?? k;
const nf0 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
// non-breaking space instead of the narrow one Intl uses for fr-FR (missing from some display fonts)
const sp = (s) => s.replace(/ /g, " ");
const fInt = (n) => sp(nf0.format(Math.round(n)));
const fT = (kg) => sp(nf1.format(kg / 1000));
const pct = (x, d = 0) => `${(100 * x).toFixed(d).replace(".", ",")} %`;
const fDate = (iso, time = false) => {
  const loc = lang === "ar" ? "ar-TN" : "fr-FR", d = new Date(iso);
  return time ? d.toLocaleString(loc, { dateStyle: "long", timeStyle: "short" })
              : d.toLocaleDateString(loc, { day: "numeric", month: "long", year: "numeric" });
};
const variety = (v) => (lang === "ar" ? VARIETY_AR[v] || v : v);

// ---------------------------------------------------------------- routing
const route = () => {
  const p = location.pathname.split("/").filter(Boolean);
  if (p[0] === "r" && p[1]) return { page: "report", token: p[1] };
  if (p[0] === "c") return { page: "coop" };
  if (p[0] === "bo") return { page: "bo" };
  if (p[0] === "demande") return { page: "demande" };
  if (p[0] === "suivi" && p[1]) return { page: "suivi", token: p[1] };
  if (p[0] === "accord" && p[1]) return { page: "accord", token: p[1] };
  if (!p.length) return { page: "home" };
  return { page: "verify", code: p[0] === "v" ? p[1] : null };
};

function applyLang() {
  document.documentElement.lang = lang;
  document.body.dir = lang === "ar" ? "rtl" : "ltr";
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $("#langBtn").textContent = t("lang_other");
  syncThemeLabel();
}

// light by default; dark only when the visitor turns it on (remembered on this device)
function syncThemeLabel() {
  const dark = document.documentElement.dataset.theme === "dark";
  const label = dark ? t("theme_light") : t("theme_dark");
  $("#themeBtn").setAttribute("aria-label", label);
  $("#themeBtn").title = label;
}
$("#themeBtn").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme !== "dark";
  if (dark) document.documentElement.dataset.theme = "dark"; else delete document.documentElement.dataset.theme;
  try { localStorage.setItem("ghalo-theme", dark ? "dark" : "light"); } catch { /* ignore */ }
  syncThemeLabel();
});
$("#langBtn").addEventListener("click", () => {
  lang = lang === "ar" ? "fr" : "ar";
  try { localStorage.setItem("ghalo-lang", lang); } catch { /* ignore */ }
  applyLang();
  render();
});

function syncHeader(r) {
  let btn = $("#logoutBtn");
  const inBo = r.page === "bo";
  $("#langBtn").hidden = inBo;                       // the back-office is French only
  document.body.classList.toggle("is-bo", inBo);
  if ((r.page === "coop" && isLoggedIn()) || (inBo && boLoggedIn())) {
    if (!btn) {
      btn = Object.assign(document.createElement("button"), { id: "logoutBtn", type: "button", className: "logout" });
      $("#themeBtn").after(btn);
    }
    btn.onclick = () => { if (route().page === "bo") boLogout(); else logout(); render(); };
    btn.textContent = inBo ? "Se déconnecter" : t("logout");
  } else if (btn) btn.remove();
}
window.addEventListener("popstate", () => render());

let cache = null;   // last loaded report document
async function api(path, opts) {
  const r = await fetch(path, opts);
  if (r.status === 404) return { notFound: true };
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

function stateView(title, body, retry) {
  $("#main").innerHTML = `<div class="card state"><h1>${esc(title)}</h1><p>${esc(body)}</p>${retry ? `<button class="btn" id="retry">${t("retry")}</button>` : ""}</div>`;
  if (retry) $("#retry").onclick = retry;
}

async function render() {
  const r = route();
  syncHeader(r);
  if (r.page === "bo") {
    return renderBackoffice($("#main"), { onAuth: render });
  }
  const grower = { lang: () => lang, onNavigate: render };
  if (r.page === "home") return renderHome($("#main"), grower);
  if (r.page === "demande") return renderDemande($("#main"), grower);
  if (r.page === "suivi") return renderSuivi($("#main"), grower, r.token);
  if (r.page === "accord") return renderAccord($("#main"), grower, r.token);
  if (r.page === "coop") {
    return renderCoop($("#main"), { t, esc, fT, fInt, nf1, pct, fDate, variety, lang: () => lang, onAuth: render });
  }
  if (r.page === "report") {
    if (!cache || cache.token !== r.token) {
      $("#main").innerHTML = `<div class="skeleton" aria-label="${esc(t("loading"))}"><div style="height:30px;width:40%"></div><div style="height:320px"></div><div style="height:110px"></div><div style="height:260px"></div></div>`;
      try {
        const doc = await api(`/public/reports/${encodeURIComponent(r.token)}`);
        if (doc.notFound) return stateView(t("nf_t"), t("nf_p"));
        cache = { token: r.token, doc };
      } catch {
        return stateView(t("err_t"), t("err_p"), render);
      }
    }
    renderReport(cache.doc);
  } else {
    renderVerify(r.code);
  }
}

// ---------------------------------------------------------------- report
// show all photos / back to the first two rows
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest(".photos-toggle");
  if (!btn) return;
  const gallery = btn.previousElementSibling;
  const open = gallery.hasAttribute("data-collapsed");
  gallery.toggleAttribute("data-collapsed", !open);
  btn.textContent = open ? btn.dataset.less : btn.dataset.more;
  if (!open) gallery.closest("section").scrollIntoView({ behavior: "smooth", block: "start" });
});

function photosSection(doc) {
  const ph = doc.photos || [];
  if (!ph.length || !cache) return "";
  const src = (p, original) => `/public/reports/${encodeURIComponent(cache.token)}/photos/${encodeURIComponent(p.photo_id)}${original ? "?original=true" : ""}`;
  const trees = ph.filter((p) => p.kind === "tree").length, sweeps = ph.length - trees;
  return `<section class="card sec">
      <div class="sec-head"><h2>${t("photos_t")}</h2><p>${t("photos_p")}</p></div>
      <div class="chips"><span class="pill ok">${trees} ${t("photos_trees")}</span><span class="pill citrus">${sweeps} ${t("photos_close")}</span></div>
      <div class="gallery"${ph.length > 12 ? " data-collapsed" : ""}>${ph.map((p) => `<a class="shot" href="${src(p, true)}" target="_blank" rel="noopener">
        <img src="${src(p)}" alt="" loading="lazy">
        <span class="cnt ${p.kind}">${fInt(p.count)}</span>
        <span class="cap"><b>${t("tree")} ${p.tree_id}</b>${p.kind === "sweep" ? ` · ${t(p.part.face)}, ${t(p.part.level)}` : ""}</span></a>`).join("")}</div>
      ${ph.length > 12 ? `<button class="btn ghost photos-toggle" type="button" style="justify-self:center" data-more="${esc(t("photos_all"))} (${ph.length})" data-less="${esc(t("photos_less"))}">${t("photos_all")} (${ph.length})</button>` : ""}
      <p class="fine">${t("photos_seal")}</p>
    </section>`;
}

function rangeSVG(kg, lo, hi, width) {
  // soft track, orange gradient band for the 90 % range, white knob ringed in green on the estimate
  const RW = Math.max(300, Math.min(600, width)), step = RW < 460 ? 4000 : 2000;
  const a = lo * 0.86, b = hi * 1.1, X = (k) => 12 + ((k - a) / (b - a)) * (RW - 24);
  const ticks = []; for (let k = Math.ceil(a / step) * step; k <= b; k += step) ticks.push(k);
  const txt = (x, y, s, extra = "") => `<text x="${x}" y="${y}" font-size="11.5" text-anchor="middle" fill="var(--ink-2)" font-family="Poppins, sans-serif" ${extra}>${s}</text>`;
  return `<svg viewBox="0 0 ${RW} 72" role="img" aria-label="${fT(lo)}–${fT(hi)} t">
    <defs><linearGradient id="rg" x1="0" x2="1"><stop offset="0" stop-color="var(--citrus-2)"/><stop offset="1" stop-color="var(--citrus-deep)"/></linearGradient></defs>
    <rect x="12" y="24" width="${RW - 24}" height="12" rx="6" fill="var(--surface-2)"/>
    <rect x="${X(lo)}" y="24" width="${X(hi) - X(lo)}" height="12" rx="6" fill="url(#rg)"/>
    ${ticks.map((k) => txt(X(k), 62, `${k / 1000} t`, 'fill="var(--ink-3)" font-size="10.5"')).join("")}
    <circle cx="${X(kg)}" cy="30" r="12" fill="#fff" stroke="var(--brand)" stroke-width="5" style="filter: drop-shadow(0 3px 5px rgba(0,0,0,.2))"/>
    ${txt(X(lo), 14, fT(lo), 'font-weight="600"')}${txt(X(hi), 14, fT(hi), 'font-weight="600"')}
  </svg>`;
}

function mapSVG(doc) {
  const tm = doc.tree_map || [];
  if (!tm.length) return "";
  const walked = tm.filter((x) => x.walked && x.kg != null).map((x) => x.kg);
  const lo = Math.min(...walked), hi = Math.max(...walked);
  const xs = tm.map((p) => p.x), ys = tm.map((p) => p.y);
  const x0 = Math.min(...xs) - 6, x1 = Math.max(...xs) + 12, y0 = Math.min(...ys) - 5, y1 = Math.max(...ys) + 5;
  const heat = (kg) => `color-mix(in oklab, var(--heat-hi) ${Math.round(100 * Math.min(1, Math.max(0, (kg - lo) / ((hi - lo) || 1))))}%, var(--heat-lo))`;
  let s = `<svg viewBox="${x0} ${y0} ${x1 - x0} ${y1 - y0}" role="img" aria-label="${esc(t("map_t"))}">`;
  (doc.orchard.zones || []).forEach((z, i) => {
    const r0 = z.rows[0] * 5 - 2.5, h = (z.rows[1] - z.rows[0] + 1) * 5;
    s += `<rect x="${x0 + 1.5}" y="${r0}" width="${x1 - x0 - 9}" height="${h}" rx="2.5" fill="var(--surface-2)" opacity="${i % 2 ? 0.55 : 1}"/>`;
    s += `<text x="${x1 - 3.5}" y="${r0 + h / 2 + 1.3}" font-size="3.6" font-weight="700" text-anchor="middle" fill="var(--ink-3)" font-family="Poppins, sans-serif">${esc(z.id)}</text>`;
  });
  for (const tr of tm) {
    s += `<circle cx="${tr.x}" cy="${tr.y}" r="1.45" fill="${tr.walked && tr.kg != null ? heat(tr.kg) : "var(--tree-idle)"}"><title>${tr.walked && tr.kg != null ? `${fInt(tr.kg)} kg` : esc(t("not_walked"))}</title></circle>`;
    if (tr.stop != null) s += `<circle cx="${tr.x}" cy="${tr.y}" r="2.3" fill="none" stroke="var(--ink)" stroke-width=".45"/>`;
  }
  return s + "</svg>";
}

function convergenceSVG(C, width) {
  if (!C || C.length < 2) return "";
  const cw = Math.max(320, Math.min(1000, width)), ch = cw < 600 ? 240 : 280, pl = 46, pr = 12, pt = 18, pb = 34;
  const cmax = Math.ceil(Math.max(...C.map((c) => c.hi)) / 10000) * 10000, cmin = Math.floor(Math.min(...C.map((c) => c.lo)) / 10000) * 10000;
  const X = (k) => pl + ((k - C[0].stops) / (C.at(-1).stops - C[0].stops)) * (cw - pl - pr);
  const Y = (v) => pt + (1 - (v - cmin) / (cmax - cmin)) * (ch - pt - pb);
  const band = C.map((c) => `${X(c.stops)},${Y(c.hi)}`).join(" ") + " " + [...C].reverse().map((c) => `${X(c.stops)},${Y(c.lo)}`).join(" ");
  const yt = []; for (let k = cmin; k <= cmax; k += 10000) yt.push(k);
  const every = cw < 600 ? 8 : 4, last = C.at(-1);
  const lbl = (x, y, s, a = "middle", extra = "") => `<text x="${x}" y="${y}" font-size="11" text-anchor="${a}" fill="var(--ink-3)" font-family="Poppins, sans-serif" ${extra}>${s}</text>`;
  return `<svg viewBox="0 0 ${cw} ${ch}">
    ${yt.map((k) => `<line x1="${pl}" x2="${cw - pr}" y1="${Y(k)}" y2="${Y(k)}" stroke="var(--line)"/>${lbl(pl - 8, Y(k) + 4, `${k / 1000} t`, "end")}`).join("")}
    ${C.filter((c) => c.stops % every === 0 || c === last).map((c) => lbl(X(c.stops), ch - 12, c.stops)).join("")}
    ${lbl(cw - pr, ch, esc(t("stops")), "end")}
    <polygon points="${band}" fill="var(--citrus)" opacity=".18"/>
    <polyline points="${C.map((c) => `${X(c.stops)},${Y(c.kg)}`).join(" ")}" fill="none" stroke="var(--citrus)" stroke-width="2.4" stroke-linejoin="round"/>
    <circle cx="${X(last.stops)}" cy="${Y(last.kg)}" r="6" fill="var(--citrus)" stroke="var(--surface)" stroke-width="2.5"/>
    ${lbl(X(last.stops) - 8, Y(last.hi) - 8, `${fT(last.lo)}–${fT(last.hi)} t`, "end", 'fill="var(--ink)" font-weight="600"')}
  </svg>`;
}

function renderReport(doc) {
  const e = doc.estimate, v = doc.value, pr = v.price_ref, fs = doc.fruit_state, q = doc.quality, seal = doc.seal;
  const sellLo = v.on_tree_low_dt, sellHi = v.on_tree_high_dt, pick = v.pick_and_sell;   // same rounding as the headline
  const w = Math.min(window.innerWidth, 1120);
  const zoneTot = Object.values(e.by_zone_kg).reduce((s, x) => s + x, 0) || 1;
  const maxGrade = Math.max(...fs.size_grades.map((g) => g.share)) || 1;
  const ripeCols = { green: "var(--leaf)", turning: "var(--citrus-2)", ripe: "var(--citrus)" };
  const gradeTone = q.grade === "A" ? "ok" : q.grade === "B" ? "warn" : "citrus";
  const grade = (g) => (g.max_mm ? `${g.min_mm}–${g.max_mm}` : `≥ ${g.min_mm}`) + " mm";
  const zoneLabel = (z) => t("zone" + z.id) !== "zone" + z.id ? t("zone" + z.id) : z.label;
  document.title = `${doc.orchard.name} · ${fT(e.kg)} t · Ghalogram`;

  $("#main").innerHTML = `<div class="report">
    ${seal.revoked ? `<div class="banner" role="alert">⚠ ${esc(t("revoked"))}</div>` : ""}
    <div class="r-top">
      <span class="id">${esc(doc.report_id)}</span><span>·</span>
      <span>${t("measured_on")} ${esc(fDate(doc.measured.started_at || doc.measured.ended_at))}</span><span>·</span>
      <span>${t("operator")} ${esc(doc.operator || "")} · ${t("duration")} ${nf1.format(doc.measured.duration_min)} min</span>
      <span class="end"><span class="pill ${seal.revoked ? "bad" : "ok"}">${seal.revoked ? esc(t("v_revoked")) : esc(t("sealed"))}</span></span>
    </div>

    <section class="card hero">
      <div class="main">
        <div class="orch">
          <span class="eyebrow">${t("estimate_t")}</span>
          <h1>${esc(doc.orchard.name)}</h1>
          <p>${esc(variety(doc.orchard.variety))} · ${doc.orchard.trees_declared} ${t("trees")}${doc.orchard.area_ha ? ` · ${String(doc.orchard.area_ha).replace(".", ",")} ha` : ""}</p>
        </div>
        <div class="figure">
          <span class="kg">${fT(e.kg)}</span><span class="unit">${t("tonnes")}</span>
          <span class="of">${t("between")} <b class="num">${fT(e.kg_low)}</b> ${t("and")} <b class="num">${fT(e.kg_high)} ${t("t")}</b> · ${t("conf")}</span>
        </div>
        <div class="svgbox">${rangeSVG(e.kg, e.kg_low, e.kg_high, w > 860 ? w * 0.55 - 70 : w - 70)}</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <span class="pill ${gradeTone}">${t("grade")} ${esc(q.grade)}</span>
          <span class="pill muted">${doc.stops.length} ${t("spots")}</span>
          <span class="pill muted">${fInt(e.fruit_count)} ${t("fruit_n")}</span>
        </div>
      </div>
      <div class="aside">
        <span class="eyebrow">${t("fair")}</span>
        <div class="price num">${fInt(v.on_tree_low_dt)} – ${fInt(v.on_tree_high_dt)} <span style="font-size:.55em;opacity:.8">${t("dt")}</span></div>
        <p>${t("fair_p")}</p>
        <div class="row2">
          <div class="mini"><b>${nf1.format(pr.on_tree_low)}–${nf1.format(pr.on_tree_high)}</b><span>${t("per_kg_tree")}</span></div>
          <div class="mini"><b>${pr.wholesale_dt_kg.toFixed(2).replace(".", ",")}</b><span>${t("wholesale")} · ${t("dt")}/${t("kg")}</span></div>
        </div>
      </div>
    </section>

    <section class="kpis">
      <div class="card kpi"><div class="v">${fInt(e.fruit_count)}</div><div class="l">${t("k_fruit")}</div></div>
      <div class="card kpi"><div class="v">${fInt(e.mean_fruit_g)} ${t("g")}</div><div class="l">${t("k_avg")}</div></div>
      <div class="card kpi"><div class="v">${fInt(e.kg_per_tree)} ${t("kg")}</div><div class="l">${t("k_tree")}</div></div>
      <div class="card kpi"><div class="v">${doc.stops.length}</div><div class="l">${t("k_spots")}</div></div>
    </section>

    <section class="card sec">
      <div class="sec-head"><h2>${t("choice_t")}</h2><p>${t("choice_p")}</p></div>
      <div class="grid2">
        <div class="choice rec">
          <h3>${t("sell")} <span class="pill ok">${t("lower_risk")}</span></h3>
          <div class="amt">${fInt(sellLo)} – ${fInt(sellHi)} <span style="font-size:.5em;color:var(--ink-3)">${t("dt")}</span></div>
          <ul>${t("sell_l").map((x) => `<li>${x}</li>`).join("")}</ul>
        </div>
        <div class="choice">
          <h3>${t("pick")} <span class="pill citrus">${t("more_work")}</span></h3>
          <div class="wf">
            <div class="ln"><span>${t("gross")} · ${fT(e.kg)} t × ${pr.wholesale_dt_kg.toFixed(2).replace(".", ",")}</span><span>${fInt(pick.gross_dt)} ${t("dt")}</span></div>
            <div class="ln neg"><span>${t("picking")} · ${pr.picking_dt_kg.toFixed(2).replace(".", ",")} ${t("dt")}/${t("kg")}</span><span>−${fInt(pick.picking_dt)}</span></div>
            <div class="ln neg"><span>${t("transport")}</span><span>−${fInt(pick.transport_dt)}</span></div>
            <div class="ln neg"><span>${t("fees")} · ${pr.market_fee_pct} %</span><span>−${fInt(pick.fees_dt)}</span></div>
            <div class="ln tot"><span>${t("net")}</span><span>${fInt(pick.net_dt)} ${t("dt")}</span></div>
          </div>
          <ul><li>~${pick.workers_days} ${t("pick_l")}</li></ul>
        </div>
      </div>
      <p class="fine">${t("prices_note")} ${esc(pr.as_of)} · ${esc(pr.source)}</p>
    </section>

    ${doc.tree_map?.length ? `<section class="card sec">
      <div class="sec-head"><h2>${t("map_t")}</h2><p>${t("map_p")}</p></div>
      <div class="grid-map">
        <div>
          <div class="mapbox svgbox">${mapSVG(doc)}</div>
          <div class="maplegend"><span>${t("less")}</span><span class="grad"></span><span>${t("more")}</span>
            <span><span class="idle"></span>${t("not_walked")}</span><span><span class="stopm"></span>${t("swept")}</span></div>
        </div>
        <div>
          <span class="eyebrow">${t("by_zone")}</span>
          <div class="zonelist">${doc.orchard.zones.map((z) => `<div class="zone"><span class="badge">${esc(z.id)}</span>
            <div><div class="t"><span>${esc(zoneLabel(z))} · ${z.trees} ${t("trees")}</span><b class="num">${fT(e.by_zone_kg[z.id] || 0)} t</b></div>
            <div class="bar2"><i style="width:${((100 * (e.by_zone_kg[z.id] || 0)) / zoneTot).toFixed(1)}%"></i></div></div></div>`).join("")}</div>
        </div>
      </div>
    </section>` : ""}

    ${photosSection(doc)}

    <section class="card sec">
      <div class="sec-head"><h2>${t("state_t")}</h2><p>${t("state_p")}</p></div>
      <div class="grid2">
        <div style="display:grid;gap:10px;align-content:start">
          <span class="eyebrow">${t("sizes")}</span>
          ${fs.size_grades.map((g) => `<div class="hbar"><span class="g">${g.grade}<small>${grade(g)}</small></span>
            <div class="tr"><i style="width:${((100 * g.share) / maxGrade).toFixed(1)}%"></i></div><span class="p">${pct(g.share)}</span></div>`).join("")}
        </div>
        <div style="display:grid;gap:18px;align-content:start">
          <div><span class="eyebrow">${t("ripeness")}</span>
            <div class="stack">${["green", "turning", "ripe"].map((k) => `<i style="width:${(100 * (fs.ripeness[k] || 0)).toFixed(1)}%;background:${ripeCols[k]}"></i>`).join("")}</div>
            <div class="stack-legend">${["green", "turning", "ripe"].map((k) => `<span><i style="background:${ripeCols[k]}"></i>${t(k)} <b class="num">${pct(fs.ripeness[k] || 0)}</b></span>`).join("")}</div>
          </div>
          <div><span class="eyebrow">${t("damage")}</span>
            <div class="dmg">${["scar", "rot", "pest", "sunburn"].map((k) => `<div><b>${pct(fs.damage[k] || 0, 1)}</b><span>${t(k)}</span></div>`).join("")}</div>
          </div>
          <p class="fine">${fInt(fs.radar.flags)} ${t("radar1")} ${fInt(fs.radar.confirmed)} ${t("radar2")}.</p>
        </div>
      </div>
    </section>

    <section class="card sec">
      <div class="sec-head"><h2>${t("spots_t")}</h2><p>${t("spots_p")}</p></div>
      <div class="spots">${doc.stops.map((s) => `<div class="spot"><span class="n">${s.stop_id + 1}</span>
        <span><b>${t("tree")} n° ${s.tree_id}</b><br><span class="s">${t(s.part.face)} · ${t(s.part.level)}</span></span>
        <span style="text-align:end"><b class="num">${s.close_count}</b><br><span class="s">p ${pct(s.pi_tree * s.pi_part, 1)}</span></span></div>`).join("")}</div>
    </section>

    <section class="card sec">
      <div class="sec-head"><h2>${t("sure_t")}</h2><p>${t("sure_p")}</p></div>
      ${doc.convergence?.length ? `<div class="chart">${convergenceSVG(doc.convergence, w - 90)}</div>` : ""}
      <div><span class="eyebrow">${t("checks")}</span>
        <div class="qc" style="margin-top:6px">${q.checks.map((c) => `<div class="check ${c.ok ? "" : "fail"}"><span class="tick">${c.ok ? "✓" : "!"}</span>
          <span>${esc(t("qc_" + c.id) !== "qc_" + c.id ? t("qc_" + c.id) : c.label)}<small>${t("target")} ${esc(c.target.replace("of orchard", t("of_orchard")).replace(/^all$/, t("all")))}</small></span>
          <span class="val">${esc(c.value)}${c.unit ? " " + esc(c.unit) : ""}</span></div>`).join("")}</div>
      </div>
    </section>

    <section class="card sec">
      <div class="seal">
        <div class="qr" id="qr" aria-label="QR code"></div>
        <div style="display:grid;gap:10px;min-width:0">
          <span class="eyebrow">${t("seal_t")}</span>
          <div class="code">${esc(seal.verify_code)}</div>
          <p style="color:var(--ink-2);font-size:14px;max-width:62ch">${t("seal_p")}</p>
          <div class="hash">SHA-256 ${esc(seal.sha256)}<br>Ed25519 · ${esc(seal.key_id)}</div>
          <div style="display:flex;gap:10px;flex-wrap:wrap">
            <a class="btn sm" href="/v/${esc(seal.verify_code)}">${t("verify_btn")}</a>
            <a class="btn sm ghost" href="/public/reports/${encodeURIComponent(cache.token)}/pdf" download>${t("download")}</a>
          </div>
        </div>
      </div>
      <p class="fine">${t("fine")}</p>
    </section>
  </div>`;

  const qrEl = $("#qr");
  try {
    new window.QRCode(qrEl, { text: seal.verify_url, width: 136, height: 136, colorDark: "#0F241B", colorLight: "#ffffff" });
  } catch { qrEl.textContent = seal.verify_code; }
}

// ---------------------------------------------------------------- verify
function renderVerify(code) {
  document.title = `${t("v_title")} · Ghalogram`;
  $("#main").innerHTML = `<div class="verify">
    <h1>${t("v_title")}</h1>
    <p class="lead">${t("v_lead")}</p>
    <form class="vform" id="vform" autocomplete="off">
      <input id="vcode" value="${esc(code || "")}" placeholder="GH-XXXX-XXXX" aria-label="Code" spellcheck="false">
      <button class="btn" type="submit">${t("v_btn")}</button>
    </form>
    <div id="vres"></div>
    <section class="card vresult">
      <div><h3 style="font-size:17px">${t("v_file_t")}</h3><p style="color:var(--ink-2);font-size:14px;margin-top:4px">${t("v_file_p")}</p></div>
      <label class="drop" id="drop"><input type="file" id="vfile" accept="application/pdf,.pdf,application/json,.json">
        <span class="btn sm ghost">${t("v_choose")}</span><span class="fine" id="fname"></span></label>
      <div id="fres"></div>
    </section>
  </div>`;
  $("#vform").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const c = $("#vcode").value.trim();
    if (c) { history.replaceState(null, "", `/v/${encodeURIComponent(c)}`); lookup(c); }
  });
  const drop = $("#drop");
  ["dragover", "dragenter"].forEach((n) => drop.addEventListener(n, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((n) => drop.addEventListener(n, () => drop.classList.remove("over")));
  drop.addEventListener("drop", (e) => { e.preventDefault(); if (e.dataTransfer.files[0]) checkFile(e.dataTransfer.files[0]); });
  $("#vfile").addEventListener("change", (e) => { if (e.target.files[0]) checkFile(e.target.files[0]); });
  if (code) lookup(code);
}

async function lookup(code) {
  const res = $("#vres");
  try {
    const d = await api(`/verify/${encodeURIComponent(code)}`);
    if (d.notFound) {
      res.innerHTML = `<div class="card vresult"><div class="vstate bad"><span class="ic">?</span><div><h3>${t("v_nf")}</h3><p>${t("v_nf_p")}</p></div></div></div>`;
      return;
    }
    const ok = !d.revoked;
    res.innerHTML = `<div class="card vresult">
      <div class="vstate ${ok ? "ok" : "bad"}"><span class="ic">${ok ? "✓" : "!"}</span>
        <div><h3>${ok ? t("v_found") : t("v_revoked")}</h3><p>${ok ? t("v_found_p") : t("v_revoked_p")}</p></div></div>
      <dl class="kv">
        <dt>${t("v_orchard")}</dt><dd>${esc(d.orchard.code)}${d.orchard.village ? " · " + esc(d.orchard.village) : ""}</dd>
        <dt>${t("v_variety")}</dt><dd>${esc(variety(d.orchard.variety))} · ${d.orchard.trees} ${t("trees")}</dd>
        <dt>${t("v_estimate")}</dt><dd class="num">${fT(d.estimate.kg)} ${t("t")} (${fT(d.estimate.kg_low)}–${fT(d.estimate.kg_high)}) · ${t("grade")} ${esc(d.estimate.grade)}</dd>
        <dt>${t("v_issued")}</dt><dd>${esc(fDate(d.issued_at, true))}</dd>
      </dl>
      <div><span class="eyebrow">${t("v_fp")}</span><div class="hash" style="margin-top:6px">${esc(d.sha256)}</div></div>
    </div>`;
  } catch {
    res.innerHTML = `<div class="card vresult"><div class="vstate bad"><span class="ic">!</span><div><h3>${t("err_t")}</h3><p>${t("err_p")}</p></div></div></div>`;
  }
}

async function checkFile(file) {
  // the Ghalogram PDF (signed report attached inside) or the report's JSON file
  const out = $("#fres");
  $("#fname").textContent = file.name;
  const form = new FormData();
  form.append("file", file);
  let r;
  try {
    const res = await fetch("/verify/file", { method: "POST", body: form });
    if (res.status === 422) {
      out.innerHTML = `<div class="vstate bad"><span class="ic">!</span><div><p>${t("v_unreadable")}</p></div></div>`;
      return;
    }
    r = res.status === 404 ? { notFound: true } : await res.json();
  } catch {
    out.innerHTML = `<div class="vstate bad"><span class="ic">!</span><div><h3>${t("err_t")}</h3><p>${t("err_p")}</p></div></div>`;
    return;
  }
  const code = r.verify_code;
  try {
    if (r.notFound) { out.innerHTML = `<div class="vstate bad"><span class="ic">?</span><div><h3>${t("v_nf")}</h3></div></div>`; return; }
    out.innerHTML = `<div class="vstate ${r.authentic ? "ok" : "bad"}"><span class="ic">${r.authentic ? "✓" : "✗"}</span>
        <div><h3>${r.authentic ? t("v_ok") : r.revoked ? t("v_revoked") : t("v_bad")}</h3><p>${r.authentic ? t("v_ok_p") : r.revoked ? t("v_revoked_p") : t("v_bad_p")}</p></div></div>
      <div><span class="eyebrow">${t("v_fp")}</span><div class="hash" style="margin-top:6px">${esc(r.registered_sha256)}</div></div>
      <div><span class="eyebrow">${t("v_file_fp")}</span><div class="hash" style="margin-top:6px;${r.matches_registered ? "" : "color:var(--bad)"}">${esc(r.file_sha256)}</div></div>`;
    if (!$("#vcode").value) { $("#vcode").value = code; lookup(code); }
  } catch {
    out.innerHTML = `<div class="vstate bad"><span class="ic">!</span><div><h3>${t("err_t")}</h3><p>${t("err_p")}</p></div></div>`;
  }
}

let rz;
window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => {
  if (cache && route().page === "report") renderReport(cache.doc);
  else if (route().page === "coop" && isLoggedIn()) render();
}, 250); });
applyLang();
render();
