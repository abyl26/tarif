// Подбор тарифа: берём все тарифы, где интернета и минут не меньше нужного,
// и сортируем по цене.

function amount(v) {
  if (v === "inf") return Infinity;
  return v == null ? 0 : Number(v);
}

function pick(tariffs, need) {
  return tariffs
    .filter((t) => need.special || !t.special)
    .filter((t) => amount(t.gb) >= need.gb && amount(t.minutes) >= need.min)
    .sort((a, b) => a.price - b.price || amount(b.gb) - amount(a.gb));
}

function price(n) {
  return n.toLocaleString("ru-RU").replace(/\s/g, " ") + " ₸";
}

function vol(v, unit) {
  if (v === "inf") return "безлимит";
  if (v == null) return null;
  return `${v} ${unit}`;
}

function describe(t) {
  const parts = [];
  const gb = vol(t.gb, "ГБ");
  const min = vol(t.minutes, "мин");
  parts.push(gb ? `интернет ${gb}` : "без пакета интернета");
  if (min) parts.push(`${min} на других операторов`);
  if (t.onnet_unlimited) parts.push(`безлимит внутри сети ${t.operator}`);
  return parts.join(", ");
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

function render(list, need) {
  if (!list.length) {
    return `<p class="empty">Под такие условия тарифа нет. Уменьшите гигабайты или минуты${need.special ? "" : " или включите льготные тарифы"}.</p>`;
  }
  const [best, ...rest] = list;
  const notes = best.notes.length ? `<ul class="notes">${best.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : "";
  let html = `<div class="best">
    <p class="label">Дешевле всего</p>
    <p class="price">${price(best.price)} <small>в месяц</small></p>
    <p class="who">${esc(best.operator)}, тариф «${esc(best.name)}»</p>
    <p class="what">${esc(describe(best))}</p>
    ${notes}
    <a href="${esc(best.url)}" target="_blank" rel="nofollow noopener">Открыть на сайте ${esc(best.operator)}</a>
  </div>`;
  if (rest.length) {
    html += `<div class="others"><h3>Ещё подходят</h3><ol>${rest.slice(0, 6).map((t) => `<li>
      <span class="n">${esc(t.operator)} · <a href="${esc(t.url)}" target="_blank" rel="nofollow noopener">${esc(t.name)}</a></span>
      <span class="d">${esc(describe(t))}</span>
      <span class="p">${price(t.price)}<span>+${price(t.price - best.price)}</span></span>
    </li>`).join("")}</ol></div>`;
  }
  return html;
}

function readNeed(form) {
  const f = new FormData(form);
  const gb = f.get("gb");
  return { gb: gb === "inf" ? Infinity : Number(gb), min: Number(f.get("min")), special: f.get("special") === "on" };
}

function markBars(form) {
  for (const group of form.querySelectorAll(".bars")) {
    const labels = [...group.querySelectorAll("label")];
    const idx = labels.findIndex((l) => l.querySelector("input").checked);
    labels.forEach((l, i) => l.classList.toggle("on", i <= idx));
  }
}

async function main() {
  const form = document.getElementById("pick");
  const out = document.getElementById("result");
  const data = await fetch("data.json", { cache: "no-cache" }).then((r) => r.json());
  const update = () => {
    markBars(form);
    out.innerHTML = render(pick(data.tariffs, readNeed(form)), readNeed(form));
  };
  form.addEventListener("change", update);
  update();
}

if (typeof module !== "undefined") {
  module.exports = { pick, amount };
} else {
  main().catch(() => {
    document.getElementById("result").innerHTML = '<p class="empty">Не удалось загрузить тарифы. Обновите страницу. Таблица всех тарифов — ниже.</p>';
  });
}
