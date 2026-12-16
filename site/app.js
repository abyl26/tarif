// Подбор тарифа: берём тарифы выбранных операторов, где интернета и минут
// не меньше нужного и есть нужные безлимиты (или их можно докупить),
// и сортируем по итоговой цене.

const ORDER = ["Beeline", "Kcell", "activ", "Tele2", "Altel", "izi"];

function amount(v) {
  if (v === "inf") return Infinity;
  return v == null ? 0 : Number(v);
}

// Итоговая цена с докупленными безлимитами или null, если нужного нет.
function withExtras(t, needs) {
  let total = t.price;
  const extras = [];
  for (const f of needs || []) {
    const has = f === "onnet" ? t.onnet_unlimited : (t.apps || []).includes(f);
    if (has) continue;
    const add = (t.addons || {})[f];
    if (!add) return null;
    total += add;
    extras.push([f, add]);
  }
  return { ...t, total, extras };
}

// Для нескольких человек: семейный тариф (минуты и гигабайты общие, поэтому
// нужно в n раз больше) или отдельный тариф каждому (цена × n).
function pick(tariffs, need) {
  const n = need.people || 1;
  const size = (t) => t.people || 1;
  return tariffs
    .filter((t) => need.special || !t.special)
    .filter((t) => !need.ops || need.ops.includes(t.operator))
    .filter((t) => (n === 1 ? size(t) === 1 : size(t) === 1 || size(t) >= n))
    .filter((t) => {
      const k = size(t) > 1 ? n : 1;
      return amount(t.gb) >= need.gb * k && amount(t.minutes) >= need.min * k;
    })
    .map((t) => withExtras(t, need.needs))
    .filter(Boolean)
    .map((t) => (n > 1 && size(t) === 1 ? { ...t, count: n, total: t.total * n } : t))
    .sort((a, b) => a.total - b.total || amount(b.gb) - amount(a.gb));
}

// Домашний интернет: способ подключения, скорость не ниже нужной, ТВ и
// мобильная связь, если отмечены. Без указанной скорости тариф подходит,
// только когда скорость не важна.
const HOME_ORDER = ["Казахтелеком", "Beeline", "activ", "Kcell", "Altel", "almaPLUS", "Transtelecom"];

function pickHome(offers, need) {
  return offers
    .filter((o) => need.special || !o.special)
    .filter((o) => !need.provs || need.provs.includes(o.provider))
    .filter((o) => need.kind === "any" || (need.kind === "router" ? o.kind === "router" : o.kind !== "router"))
    .filter((o) => !need.speed || (o.speed || 0) >= need.speed)
    .filter((o) => !need.with.includes("tv") || o.tv)
    .filter((o) => !need.with.includes("mobile") || o.sims > 0)
    .sort((a, b) => a.price - b.price || (b.speed || 0) - (a.speed || 0));
}

if (typeof module !== "undefined") {
  module.exports = { pick, amount, pickHome };
} else {
  let lang = "ru";
  let data = null;
  const T = (k, vars = {}) => (I18N[lang][k] ?? I18N.ru[k]).replace(/\{(\w+)\}/g, (_, v) => vars[v] ?? "");
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const price = (n) => n.toLocaleString("ru-RU").replace(/\s/g, " ") + " ₸";
  const badge = (op) => `<span class="badge op-${esc(op.toLowerCase())}">${esc(op)}</span>`;

  const vol = (v, unit) => (v === "inf" ? T("unlimited") : v == null ? null : `${v} ${T(unit)}`);
  const rawName = (s) => (lang === "en" ? s.replace("Конструктор", "Builder").replace(/ ГБ/g, " GB").replace(/ мин/g, " min").replace("Семья", "Family").replace("Семейный", "Family") : s);
  const name = (t) => (typeof t === "string" ? rawName(t) : t.count ? T("countName", { n: t.count, name: rawName(t.name) }) : rawName(t.name));
  const perPerson = (t, need) => (need.people > 1 ? T("perPerson", { p: price(Math.round(t.total / need.people)) }) : "");
  const note = (s) => {
    if (lang === "ru") return s;
    for (const [re, kk, en] of NOTE_RULES) if (re.test(s)) return s.replace(re, lang === "kk" ? kk : en);
    return s;
  };

  function facts(t) {
    const gb = vol(t.gb, "gb");
    const min = vol(t.minutes, "min");
    const out = [];
    if ((t.people || 1) > 1) out.push(T("fFamily", { n: t.people }));
    if (t.count) out.push(T("fEach"));
    out.push(gb ? T("fGb", { x: gb }) : T("fNoGb"), min ? T("fMin", { x: min }) : T("fNoMin"));
    if (t.onnet_unlimited) out.push(T("fOnnet"));
    for (const a of t.apps || []) out.push(T("fApp", { x: T(a) }));
    for (const [f, p] of t.extras || []) out.push(T("fAddon", { x: T(f), p: price(p) }));
    return out;
  }

  function render(list, need) {
    if (!need.ops.length) return `<p class="empty">${esc(T("noOps"))}</p>`;
    if (!list.length) {
      const tips = [T("tipLess")];
      if (need.needs.length) tips.push(T("tipUnl"));
      if (need.ops.length < ORDER.length) tips.push(T("tipOps"));
      if (!need.special) tips.push(T("tipSpecial"));
      return `<p class="empty">${esc(T("none0", { tips: tips.join(", ") }))}</p>`;
    }
    const [best, ...rest] = list;
    const bn = best.notes.filter((n) => !/^(Безлимит|Семейный):/.test(n));  // уже показано в «пилюлях»
    const notes = bn.length ? `<ul class="notes">${bn.map((n) => `<li>${esc(note(n))}</li>`).join("")}</ul>` : "";
    let html = `<p class="count">${esc(T("count", { n: list.length }))}</p>
    <article class="best">
      <p class="label">${esc(T("best"))}</p>
      <div class="head">${badge(best.operator)}<h2>${esc(name(best))}</h2></div>
      <p class="price">${price(best.total)} <small>${esc(T("month"))}</small></p>
      ${need.people > 1 ? `<p class="per">${esc(perPerson(best, need))}</p>` : ""}
      <ul class="facts">${facts(best).map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
      ${notes}
      <a class="go" href="${esc(best.url)}" target="_blank" rel="nofollow noopener">${esc(T("open", { op: best.operator }))}</a>
    </article>`;
    if (rest.length) {
      html += `<div class="others"><h3>${esc(T("others"))}</h3><ol>${rest.slice(0, 8).map((t) => `<li>
        ${badge(t.operator)}
        <span class="n"><a href="${esc(t.url)}" target="_blank" rel="nofollow noopener">${esc(name(t))}</a>
          <span class="d">${esc(facts(t).join(", "))}</span></span>
        <span class="p">${price(t.total)}<span>+${price(t.total - best.total)}</span>${need.people > 1 ? `<span>${esc(perPerson(t, need))}</span>` : ""}</span>
      </li>`).join("")}</ol></div>`;
    }
    return html;
  }

  function renderTable(tariffs) {
    const rows = [];
    for (const op of ORDER) {
      const group = tariffs.filter((t) => t.operator === op && t.in_table !== false).sort((a, b) => a.price - b.price);
      if (!group.length) continue;
      rows.push(`<tr class="op"><th colspan="4" scope="rowgroup">${badge(op)}</th></tr>`);
      for (const t of group) {
        const n = t.notes.length ? `<span class="note">${esc(t.notes.map(note).join("; "))}</span>` : "";
        rows.push(`<tr><th scope="row"><a href="${esc(t.url)}" rel="nofollow noopener" target="_blank">${esc(name(t.name))}</a>${n}</th>` +
          `<td>${esc(vol(t.gb, "gb") ?? "—")}</td><td>${esc(vol(t.minutes, "min") ?? "—")}</td><td class="num">${price(t.price)}</td></tr>`);
      }
    }
    return rows.join("\n");
  }

  function readNeed(form) {
    const f = new FormData(form);
    const gb = f.get("gb");
    return {
      people: Number(f.get("people") || 1),
      gb: gb === "inf" ? Infinity : Number(gb),
      min: Number(f.get("min")),
      special: f.get("special") === "on",
      needs: f.getAll("need"),
      ops: f.getAll("op"),
    };
  }

  let home = null;
  const kindName = (k) => T({ fiber: "kindFiber", adsl: "kindAdsl", router: "kindRouter" }[k]);
  const hName = (s) => (lang === "en" ? s.replace("Семья", "Family").replace("Оптимальный", "Optimal").replace("Премиальный", "Premium").replace("Интернет", "Internet").replace("Домашний", "Home").replace("Социальный", "Social").replace("Кен дала", "Ken dala") : s);

  function homeFacts(o) {
    const out = [kindName(o.kind)];
    if (o.speed) out.push(T("hSpeed", { x: o.speed }));
    else if (o.kind !== "adsl") out.push(T("hNoSpeed"));
    if (o.traffic_gb) out.push(T("hTraffic", { x: o.traffic_gb }));
    else if (o.kind === "router") out.push(T("hUnl"));
    if (o.tv) out.push(T("hTv"));
    if (o.sims) out.push(T("hSims", { n: o.sims }));
    return out;
  }

  function renderHome(list, need) {
    if (!need.provs.length) return `<p class="empty">${esc(T("noProv"))}</p>`;
    if (!list.length) {
      const tips = [];
      if (need.speed) tips.push(T("tipSpeed"));
      if (need.with.length) tips.push(T("tipWith"));
      if (need.kind !== "any") tips.push(T("tipKind"));
      if (need.provs.length < HOME_ORDER.length) tips.push(T("tipOps"));
      if (!need.special) tips.push(T("tipSpecial"));
      return `<p class="empty">${esc(T("noneHome", { tips: tips.join(", ") }))}</p>`;
    }
    const [best, ...rest] = list;
    const notes = homeNotes(best);
    let html = `<p class="count">${esc(T("count", { n: list.length }))}</p>
    <article class="best">
      <p class="label">${esc(T("best"))}</p>
      <div class="head">${badge(best.provider)}<h2>${esc(hName(best.name))}</h2></div>
      <p class="price">${price(best.price)} <small>${esc(T("month"))}</small></p>
      <ul class="facts">${homeFacts(best).map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
      ${notes}
      <a class="go" href="${esc(best.url)}" target="_blank" rel="nofollow noopener">${esc(T("checkAddr", { op: best.provider }))}</a>
    </article>`;
    if (rest.length) {
      html += `<div class="others"><h3>${esc(T("others"))}</h3><ol>${rest.slice(0, 8).map((o) => `<li>
        ${badge(o.provider)}
        <span class="n"><a href="${esc(o.url)}" target="_blank" rel="nofollow noopener">${esc(hName(o.name))}</a>
          <span class="d">${esc(homeFacts(o).join(", "))}</span></span>
        <span class="p">${price(o.price)}<span>+${price(o.price - best.price)}</span></span>
      </li>`).join("")}</ol></div>`;
    }
    return html;
  }

  // Примечания на карточке делим на группы, чтобы сразу было видно,
  // где можно сэкономить, а где придётся доплатить.
  const NOTE_KIND = [
    ["save", "lSave", /^(Первые|По акции|Цена со скидкой|С контрактом|Без скидки)/],
    ["pay", "lPay", /^(Аренда|Роутер —)/],
    ["warn", "lWarn", /^(Только|ADSL|Беспроводной|Цена и способ|Очень низкая)/],
    ["inc", "lInc", /(?:)/],
  ];
  function homeNotes(o) {
    const groups = Object.fromEntries(NOTE_KIND.map(([k]) => [k, []]));
    for (const n of o.notes) groups[NOTE_KIND.find(([, , re]) => re.test(n))[0]].push(note(n));
    const html = NOTE_KIND.filter(([k]) => groups[k].length)
      .map(([k, l]) => `<div class="${k}"><dt>${esc(T(l))}</dt><dd>${groups[k].map(esc).join("<br>")}</dd></div>`).join("");
    return html ? `<dl class="hc-notes">${html}</dl>` : "";
  }

  function homeCard(o) {
    return `<li class="hcard k-${esc(o.kind)}"><div class="hc-top">
      <a class="hc-name" href="${esc(o.url)}" rel="nofollow noopener" target="_blank">${esc(hName(o.name))}</a>
      <p class="hc-price">${price(o.price)}<small>${esc(T("month"))}</small></p></div>
      <ul class="hc-facts">${homeFacts(o).map((f) => `<li>${esc(f)}</li>`).join("")}</ul>${homeNotes(o)}</li>`;
  }

  function renderHomeTable(offers) {
    const out = [];
    for (const pr of HOME_ORDER) {
      const group = offers.filter((o) => o.provider === pr).sort((a, b) => a.price - b.price);
      if (!group.length) continue;
      const more = group.length > 4 ? `<button type="button" class="more" aria-expanded="false">${esc(T("showAll", { n: group.length }))}</button>` : "";
      out.push(`<li class="hgroup${more ? " short" : ""}"><h3>${badge(pr)}<span class="hg-n">${group.length}</span></h3><ul>${group.map(homeCard).join("")}</ul>${more}</li>`);
    }
    return out.join("\n");
  }

  function readHome(f0) {
    const f = new FormData(f0);
    return {
      kind: f.get("kind") || "any",
      speed: Number(f.get("speed") || 0),
      with: f.getAll("with"),
      provs: f.getAll("prov"),
      special: f.get("special") === "on",
    };
  }

  const formHome = document.getElementById("pickHome");
  const outHome = document.getElementById("homeResult");
  function updateHome() {
    if (!home) return;
    outHome.innerHTML = renderHome(pickHome(home.offers, readHome(formHome)), readHome(formHome));
  }
  formHome.addEventListener("change", updateHome);
  document.getElementById("homeTable").addEventListener("click", (e) => {
    const b = e.target.closest(".more");
    if (!b) return;
    const g = b.closest(".hgroup");
    const open = g.classList.toggle("short") === false;
    b.setAttribute("aria-expanded", String(open));
    b.textContent = open ? T("showLess") : T("showAll", { n: g.querySelectorAll(".hcard").length });
  });

  function showTab(tab) {
    for (const b of document.querySelectorAll("[data-tab]")) b.setAttribute("aria-selected", String(b.dataset.tab === tab));
    document.getElementById("tab-mobile").hidden = tab !== "mobile";
    document.getElementById("tab-home").hidden = tab !== "home";
  }
  for (const b of document.querySelectorAll("[data-tab]")) {
    b.addEventListener("click", () => {
      showTab(b.dataset.tab);
      const url = new URL(location.href);
      if (b.dataset.tab === "home") url.hash = "home"; else url.hash = "";
      history.replaceState(null, "", url);
    });
  }
  if (location.hash === "#home") showTab("home");

  const form = document.getElementById("pick");
  const out = document.getElementById("result");
  const count = document.getElementById("count").textContent;
  const updated = document.getElementById("updated").textContent;

  function update() {
    if (!data) return;
    const need = readNeed(form);
    out.innerHTML = render(pick(data.tariffs, need), need);
  }

  function applyLang(l) {
    lang = I18N[l] ? l : "ru";
    document.documentElement.lang = lang;
    document.title = T("title");
    for (const el of document.querySelectorAll("[data-i18n]")) {
      const k = el.dataset.i18n;
      if (k === "total") el.innerHTML = esc(T(k, { n: "\u0000" })).replace("\u0000", `<span id="count">${esc(count)}</span>`);
      else if (k === "foot1") el.innerHTML = esc(T(k, { date: "\u0000" })).replace("\u0000", `<span id="updated">${esc(updated)}</span>`);
      else el.textContent = T(k);
    }
    for (const el of document.querySelectorAll("[data-i18n-gb]")) el.textContent = `${el.dataset.i18nGb} ${T("gb")}`;
    for (const el of document.querySelectorAll("[data-i18n-min]")) el.textContent = `${el.dataset.i18nMin} ${T("min")}`;
    for (const el of document.querySelectorAll("[data-i18n-ppl]")) el.textContent = T("ppl", { n: el.dataset.i18nPpl });
    for (const el of document.querySelectorAll("[data-i18n-mb]")) el.textContent = `${el.dataset.i18nMb} ${T("mb")}`;
    if (home) document.getElementById("homeTable").innerHTML = renderHomeTable(home.offers);
    updateHome();
    for (const b of document.querySelectorAll("[data-lang]")) b.setAttribute("aria-pressed", String(b.dataset.lang === lang));
    if (data) document.getElementById("table").innerHTML = renderTable(data.tariffs);
    update();
  }

  for (const b of document.querySelectorAll("[data-lang]")) {
    b.addEventListener("click", () => {
      try { localStorage.setItem("lang", b.dataset.lang); } catch (e) {}
      const url = new URL(location.href);
      url.searchParams.set("lang", b.dataset.lang);
      history.replaceState(null, "", url);
      applyLang(b.dataset.lang);
    });
  }
  form.addEventListener("change", update);

  let saved = null;
  try { saved = localStorage.getItem("lang"); } catch (e) {}
  applyLang(new URLSearchParams(location.search).get("lang") || saved || "ru");

  fetch("data.json", { cache: "no-cache" })
    .then((r) => r.json())
    .then((d) => { data = d; applyLang(lang); })
    .catch(() => { out.innerHTML = `<p class="empty">${esc(T("loadErr"))}</p>`; });
  fetch("home.json", { cache: "no-cache" })
    .then((r) => r.json())
    .then((d) => { home = d; applyLang(lang); })
    .catch(() => { outHome.innerHTML = `<p class="empty">${esc(T("loadErr"))}</p>`; });
}
