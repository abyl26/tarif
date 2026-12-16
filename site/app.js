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

if (typeof module !== "undefined") {
  module.exports = { pick, amount };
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
}
