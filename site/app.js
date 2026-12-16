// Подбор тарифа: берём тарифы выбранных операторов, где интернета и минут
// не меньше нужного, и сортируем по цене.

function amount(v) {
  if (v === "inf") return Infinity;
  return v == null ? 0 : Number(v);
}

function pick(tariffs, need) {
  return tariffs
    .filter((t) => need.special || !t.special)
    .filter((t) => !need.ops || need.ops.includes(t.operator))
    .filter((t) => !need.onnet || t.onnet_unlimited)
    .filter((t) => amount(t.gb) >= need.gb && amount(t.minutes) >= need.min)
    .sort((a, b) => a.price - b.price || amount(b.gb) - amount(a.gb));
}

function price(n) {
  return n.toLocaleString("ru-RU").replace(/\s/g, " ") + " ₸";
}

function vol(v, unit) {
  if (v === "inf") return "безлимит";
  if (v == null) return null;
  return `${v} ${unit}`;
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

function badge(op) {
  return `<span class="badge op-${esc(op.toLowerCase())}">${esc(op)}</span>`;
}

// Что входит в тариф, короткими фразами.
function facts(t) {
  const gb = vol(t.gb, "ГБ");
  const min = vol(t.minutes, "мин");
  const out = [gb ? `${gb} интернета` : "без интернета", min ? `${min} на другие сети` : "без минут на другие сети"];
  if (t.onnet_unlimited) out.push("безлимит внутри сети");
  return out;
}

function render(list, need) {
  if (!need.ops.length) {
    return `<p class="empty">Отметьте хотя бы одного оператора в шаге 3.</p>`;
  }
  if (!list.length) {
    const tips = ["уменьшите гигабайты или минуты"];
    if (need.onnet) tips.push("уберите безлимит внутри сети");
    if (need.ops.length < 6) tips.push("добавьте операторов");
    if (!need.special) tips.push("включите льготные тарифы");
    return `<p class="empty">Под такие условия тарифа нет. Попробуйте: ${tips.join(", ")}.</p>`;
  }
  const [best, ...rest] = list;
  const notes = best.notes.length ? `<ul class="notes">${best.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : "";
  let html = `<p class="count">Подходит тарифов: ${list.length}</p>
  <article class="best">
    <p class="label">Дешевле всего</p>
    <div class="head">${badge(best.operator)}<h2>${esc(best.name)}</h2></div>
    <p class="price">${price(best.price)} <small>в месяц</small></p>
    <ul class="facts">${facts(best).map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
    ${notes}
    <a class="go" href="${esc(best.url)}" target="_blank" rel="nofollow noopener">Открыть тариф на сайте ${esc(best.operator)}</a>
  </article>`;
  if (rest.length) {
    html += `<div class="others"><h3>Ещё подходят</h3><ol>${rest.slice(0, 8).map((t) => `<li>
      ${badge(t.operator)}
      <span class="n"><a href="${esc(t.url)}" target="_blank" rel="nofollow noopener">${esc(t.name)}</a>
        <span class="d">${esc(facts(t).join(", "))}</span></span>
      <span class="p">${price(t.price)}<span>+${price(t.price - best.price)}</span></span>
    </li>`).join("")}</ol></div>`;
  }
  return html;
}

function readNeed(form) {
  const f = new FormData(form);
  const gb = f.get("gb");
  return {
    gb: gb === "inf" ? Infinity : Number(gb),
    min: Number(f.get("min")),
    special: f.get("special") === "on",
    onnet: f.get("onnet") === "on",
    ops: f.getAll("op"),
  };
}

async function main() {
  const form = document.getElementById("pick");
  const out = document.getElementById("result");
  const data = await fetch("data.json", { cache: "no-cache" }).then((r) => r.json());
  const update = () => {
    const need = readNeed(form);
    out.innerHTML = render(pick(data.tariffs, need), need);
  };
  form.addEventListener("change", update);
  update();
}

if (typeof module !== "undefined") {
  module.exports = { pick, amount };
} else {
  main().catch(() => {
    document.getElementById("result").innerHTML = '<p class="empty">Не удалось загрузить тарифы. Обновите страницу. Таблица всех тарифов ниже.</p>';
  });
}
