// / — home page for growers: what Ghalogram does, how a visit goes, the price, and the way to ask for one.
// Professionals (cooperative, back-office) and report checking are linked, not featured.
// Prices mirror backend/app/booking/pricing.py (illustrative tariff).

const H = {
  fr: {
    title: "Mesure de récolte avant la vente sur pied",
    eyebrow: "Agrumes · Cap Bon",
    h1: "Sachez combien pèse votre récolte avant de la vendre sur pied",
    lead: "Un opérateur Ghalogram vient dans votre verger, le parcourt en suivant un tracé tiré au hasard et vous remet un rapport scellé : les kilos sur les arbres, une fourchette honnête et un prix juste pour négocier.",
    cta: "Demander une mesure", cta_note: "2 minutes, sans compte : votre numéro de téléphone suffit.",
    verify: "Vérifier un rapport",
    img_alt: "Image satellite d'un verger avec chaque arbre repéré et le contour en orange",
    img_cap: "Votre verger vu du satellite : chaque point est un arbre repéré avant la visite.",
    how_t: "Comment ça se passe",
    how: [
      ["Vous demandez", "Placez votre verger sur la carte, dites pourquoi vous voulez la mesure et choisissez un jour."],
      ["Nous confirmons", "Vous recevez un SMS avec le jour, l'opérateur et un lien pour suivre ou déplacer le rendez-vous."],
      ["L'opérateur mesure", "Il vérifie les limites avec vous, puis parcourt des tronçons tirés au hasard et photographie les arbres. Environ une heure."],
      ["Vous recevez le rapport", "Le jour même, un rapport scellé que l'acheteur peut vérifier lui-même avec son code."],
    ],
    rep_t: "Ce que contient le rapport",
    rep: [
      ["Les kilos sur les arbres", "Avec une fourchette à 90 % : vous savez à quel point le chiffre est sûr."],
      ["Un prix juste", "Kilos mesurés × prix actuel sur pied pour votre variété : une base commune avec l'acheteur."],
      ["Vendre ou récolter ?", "Les deux options calculées sur les mêmes kilos, cueillette et transport compris."],
      ["Des preuves", "Les photos des arbres et le tracé parcouru, signés : rien ne peut être changé après coup."],
    ],
    price_t: "Combien ça coûte",
    price_main: "60 DT", price_unit: "le premier hectare",
    price_l: ["+ 15 DT par hectare en plus", "15 DT de moins un jour de tournée dans votre secteur", "Payé sur place, après la mesure"],
    price_note: "Le prix dépend de la taille du verger, jamais du résultat : nous ne gagnons rien à un chiffre haut ou bas. Tarif indicatif, confirmé avant la visite.",
    neutral_t: "Pourquoi l'acheteur peut nous croire",
    neutral_p: "Ce n'est ni vous ni l'acheteur qui choisit les arbres mesurés : le tracé est tiré au hasard par l'application. Le rapport est signé et son code se vérifie en ligne.",
    track_t: "Vous avez déjà fait une demande ?",
    track_p: "Ouvrez le lien de suivi reçu par SMS : vous y voyez le rendez-vous, vous pouvez le déplacer ou l'annuler, et le rapport y apparaît une fois prêt.",
    pro_t: "Professionnels", coop: "Espace coopérative", bo: "Back-office Ghalogram",
  },
  ar: {
    title: "قياس الصابة قبل البيع على الشجر",
    eyebrow: "القوارص · الوطن القبلي",
    h1: "اعرف وزن صابتك قبل ما تبيعها على الشجر",
    lead: "يجي عون غلوغرام لغابتك، يمشي فيها حسب مسار مختار بالصدفة، ويعطيك تقرير مختوم: الكيلوات على الشجر، مجال صادق، وسوم عادل باش تتفاوض.",
    cta: "اطلب قياس", cta_note: "دقيقتين، بلا حساب: يكفي رقم هاتفك.",
    verify: "تحقّق من تقرير",
    img_alt: "صورة بالقمر الصناعي لغابة، كل شجرة معلّمة والحدود باللون البرتقالي",
    img_cap: "غابتك من القمر الصناعي: كل نقطة شجرة معلّمة قبل الزيارة.",
    how_t: "كيفاش تصير الحكاية",
    how: [
      ["تطلب", "حطّ غابتك على الخريطة، قول علاش تحب القياس واختار نهار."],
      ["نأكّدولك", "توصلك رسالة فيها النهار والعون ورابط باش تتابع ولا تبدّل الموعد."],
      ["العون يقيس", "يثبّت الحدود معاك، ثم يمشي في مقاطع مختارة بالصدفة ويصوّر الشجر. قريب ساعة."],
      ["يوصلك التقرير", "في نفس النهار، تقرير مختوم ينجم الشاري يتحقّق منه وحدو بالرمز متاعو."],
    ],
    rep_t: "شنوّة فيه التقرير",
    rep: [
      ["الكيلوات على الشجر", "مع مجال ثقة 90 %: تعرف قدّاش الرقم مضمون."],
      ["سوم عادل", "الكيلوات المقاسة × سوم البيع على الشجر توّا للصنف متاعك: قاعدة مشتركة مع الشاري."],
      ["تبيع ولا تجني؟", "الزوز اختيارات محسوبة على نفس الكيلوات، بالجني والنقل."],
      ["إثباتات", "صور الشجر والمسار اللي تمشى، ممضيين: حتى شي ما يتبدّل من بعد."],
    ],
    price_t: "قدّاش يكلّف",
    price_main: "60 د", price_unit: "الهكتار الأول",
    price_l: ["+ 15 د على كل هكتار زايد", "15 د أقل نهار الجولة في منطقتك", "يتخلّص في البلاصة، بعد القياس"],
    price_note: "السوم حسب كبر الغابة، موش حسب النتيجة: ما نربحو شي من رقم عالي ولا هابط. تعريفة تقريبية، تتأكّد قبل الزيارة.",
    neutral_t: "علاش الشاري ينجم يثق فينا",
    neutral_p: "لا إنت لا الشاري تختارو الشجر المقاس: المسار يختارو التطبيق بالصدفة. التقرير ممضي والرمز متاعو يتثبّت على الإنترنت.",
    track_t: "عملت طلب قبل؟",
    track_p: "حلّ رابط المتابعة اللي وصلك في رسالة: تشوف الموعد، تنجم تبدّلو ولا تلغيه، والتقرير يظهر غادي كي يكون حاضر.",
    pro_t: "المهنيين", coop: "فضاء التعاضدية", bo: "إدارة غلوغرام",
  },
};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function renderHome(main, { lang }) {
  const L = H[lang()] || H.fr;
  document.title = `Ghalogram · ${L.title}`;
  const tick = `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`;
  main.innerHTML = `<div class="home">
    <section class="hm-hero">
      <div class="hm-hero-text">
        <span class="hm-eyebrow">${esc(L.eyebrow)}</span>
        <h1>${esc(L.h1)}</h1>
        <p class="hm-lead">${esc(L.lead)}</p>
        <div class="hm-cta">
          <a class="btn hm-btn" href="/demande">${esc(L.cta)}</a>
          <a class="btn ghost" href="/v">${esc(L.verify)}</a>
        </div>
        <p class="hm-note">${esc(L.cta_note)}</p>
      </div>
      <figure class="hm-figure">
        <img src="/web/home/verger.jpg" alt="${esc(L.img_alt)}" width="900" height="760">
        <figcaption>${esc(L.img_cap)}</figcaption>
      </figure>
    </section>

    <section class="hm-sec">
      <h2>${esc(L.how_t)}</h2>
      <ol class="hm-steps">${L.how.map(([h, p], i) =>
        `<li class="card"><b>${i + 1}</b><h3>${esc(h)}</h3><p>${esc(p)}</p></li>`).join("")}</ol>
    </section>

    <section class="hm-sec hm-two">
      <div class="card hm-report">
        <h2>${esc(L.rep_t)}</h2>
        <ul>${L.rep.map(([h, p]) => `<li><span class="hm-tick">${tick}</span><div><h3>${esc(h)}</h3><p>${esc(p)}</p></div></li>`).join("")}</ul>
      </div>
      <div class="card hm-price">
        <h2>${esc(L.price_t)}</h2>
        <p class="hm-amount"><span class="num">${esc(L.price_main)}</span> <small>${esc(L.price_unit)}</small></p>
        <ul>${L.price_l.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
        <p class="fine">${esc(L.price_note)}</p>
        <a class="btn hm-btn" href="/demande">${esc(L.cta)}</a>
      </div>
    </section>

    <section class="hm-sec hm-two">
      <div class="card hm-plain"><h2>${esc(L.neutral_t)}</h2><p>${esc(L.neutral_p)}</p></div>
      <div class="card hm-plain"><h2>${esc(L.track_t)}</h2><p>${esc(L.track_p)}</p></div>
    </section>

    <nav class="hm-pro" aria-label="${esc(L.pro_t)}">
      <span class="eyebrow">${esc(L.pro_t)}</span>
      <a href="/c">${esc(L.coop)}</a>
      <a href="/bo">${esc(L.bo)}</a>
    </nav>
  </div>`;
}
