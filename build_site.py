"""Собирает тарифы и готовит сайт в папке site/.

Запуск: py build_site.py
- site/data.json — все тарифы для поиска на странице;
- в site/index.html вписывается таблица всех тарифов обычным текстом (для Google);
- site/sitemap.xml.
Если какой-то оператор не ответил, его тарифы берутся из прошлой сборки,
чтобы на сайте не пропадал целый оператор.
"""
from __future__ import annotations

import json
import os
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

import home as hm
import operators as op

SITE = Path(__file__).parent / "site"
SITE_URL = "https://abyl26.github.io/tarif/"
ALMATY = timezone(timedelta(hours=5))
ORDER = ["Beeline", "Kcell", "activ", "Tele2", "Altel", "izi"]


def fmt_price(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " ₸"


def fmt_amount(v, unit: str) -> str:
    if v in (None, "inf") or (isinstance(v, float) and math.isinf(v)):
        return "безлимит" if v not in (None,) else "—"
    v = float(v)
    return (f"{int(v)}" if v.is_integer() else f"{v:g}") + f" {unit}"


def render_table(tariffs: list[dict]) -> str:
    rows = []
    for operator in ORDER:
        group = sorted((t for t in tariffs if t["operator"] == operator and t.get("in_table", True)),
                       key=lambda t: t["price"])
        if not group:
            continue
        rows.append(f'<tr class="op"><th colspan="4" scope="rowgroup">'
                    f'<span class="badge op-{operator.lower()}">{escape(operator)}</span></th></tr>')
        for t in group:
            note = f'<span class="note">{escape("; ".join(t["notes"]))}</span>' if t["notes"] else ""
            rows.append(
                "<tr>"
                f'<th scope="row"><a href="{escape(t["url"])}" rel="nofollow noopener" target="_blank">{escape(t["name"])}</a>{note}</th>'
                f'<td>{fmt_amount(t["gb"], "ГБ")}</td>'
                f'<td>{fmt_amount(t["minutes"], "мин")}</td>'
                f'<td class="num">{fmt_price(t["price"])}</td>'
                "</tr>"
            )
    return "\n".join(rows)


HOME_ORDER = ["Казахтелеком", "Beeline", "activ", "Kcell", "Altel", "almaPLUS", "Transtelecom"]
KIND = {"fiber": "Оптика", "adsl": "ADSL, телефонный провод", "router": "Роутер с SIM"}
NOTE_KIND = [  # как в app.js: группы примечаний на карточке
    ("save", "Можно дешевле", r"^(Первые|По акции|Цена со скидкой|С контрактом|Без скидки)"),
    ("pay", "Доплата", r"^(Аренда|Роутер —)"),
    ("warn", "Важно", r"^(Только|ADSL|Беспроводной|Цена и способ|Очень низкая)"),
    ("inc", "Входит", r""),
]


def home_card(o: dict) -> str:
    facts = [KIND[o["kind"]]]
    if o["speed"]:
        facts.append(f"до {o['speed']} Мбит/с")
    elif o["kind"] != "adsl":
        facts.append("скорость не указана")
    if o.get("traffic_gb"):
        facts.append(f"до {o['traffic_gb']} ГБ в месяц")
    elif o["kind"] == "router":
        facts.append("Без лимита трафика")
    if o["tv"]:
        facts.append("Телевидение")
    if o["sims"]:
        facts.append(f"Мобильная связь: {o['sims']} ном.")
    groups = {k: [] for k, _, _ in NOTE_KIND}
    for n in o["notes"]:
        k = next(k for k, _, rx in NOTE_KIND if re.search(rx, n))
        groups[k].append(n)
    notes = "".join(
        f'<div class="{k}"><dt>{label}</dt><dd>{"<br>".join(escape(n) for n in groups[k])}</dd></div>'
        for k, label, _ in NOTE_KIND if groups[k])
    return (f'<li class="hcard k-{o["kind"]}"><div class="hc-top">'
            f'<a class="hc-name" href="{escape(o["url"])}" rel="nofollow noopener" target="_blank">{escape(o["name"])}</a>'
            f'<p class="hc-price">{fmt_price(o["price"])}<small>в месяц</small></p></div>'
            f'<ul class="hc-facts">{"".join(f"<li>{escape(f)}</li>" for f in facts)}</ul>'
            + (f'<dl class="hc-notes">{notes}</dl>' if notes else "") + "</li>")


def render_home_table(offers: list[dict]) -> str:
    out = []
    for provider in HOME_ORDER:
        group = sorted((o for o in offers if o["provider"] == provider), key=lambda o: o["price"])
        if not group:
            continue
        out.append(f'<li class="hgroup"><h3><span class="badge op-{provider.lower()}">{escape(provider)}</span>'
                   f'<span class="hg-n">{len(group)}</span></h3><ul>' + "".join(home_card(o) for o in group) + "</ul></li>")
    return "\n".join(out)


def bust(html: str) -> str:
    """Добавляет к app.js, i18n.js и style.css метку версии: после обновления
    браузер не возьмёт старый файл из кэша."""
    import hashlib
    def ver(m):
        name = m.group(2)
        h = hashlib.sha1((SITE / name).read_bytes()).hexdigest()[:8]
        return f'{m.group(1)}="{name}?v={h}"'
    return re.sub(r'(src|href)="(app\.js|i18n\.js|style\.css)(?:\?v=\w+)?"', ver, html)


def fill(html: str, marker: str, content: str) -> str:
    return re.sub(rf"(<!--{marker}-->).*?(<!--/{marker}-->)",
                  lambda m: m.group(1) + content + m.group(2), html, flags=re.S)


def merge_with_old(new: list[dict], errors: dict[str, str], file: str = "data.json",
                   key: str = "tariffs", who: str = "operator") -> list[dict]:
    old_file = SITE / file
    if not errors or not old_file.exists():
        return new
    old = json.loads(old_file.read_text(encoding="utf-8")).get(key, [])
    return new + [t for t in old if t[who] in errors]


def report(data: list[dict], errors: dict[str, str]) -> None:
    """Отчёт о полноте: что появилось, что пропало и что сознательно не сравниваем.
    На GitHub он попадает в сводку запуска (Actions → запуск → Summary)."""
    old_file = SITE / "data.json"
    old = json.loads(old_file.read_text(encoding="utf-8")).get("tariffs", []) if old_file.exists() else []
    key = lambda t: f"{t['operator']}: {t['name']}"
    new_names, old_names = {key(t) for t in data}, {key(t) for t in old}
    lines = ["## Отчёт о тарифах", "", f"Собрано: {len(data)}"]
    if errors:
        lines += ["", "**Не удалось собрать (взяты прошлые данные):**"] + [f"- {k}: {v}" for k, v in errors.items()]
    if old and new_names - old_names:
        lines += ["", "**Новые тарифы:**"] + [f"- {n}" for n in sorted(new_names - old_names)]
    if old and old_names - new_names:
        lines += ["", "**Пропали с сайтов операторов:**"] + [f"- {n}" for n in sorted(old_names - new_names)]
    lines += ["", "**Не сравниваем (с причиной):**"] + [f"- {o}: {n} — {r}" for o, n, r in op.SKIPPED]
    text = "\n".join(lines)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def main() -> int:
    tariffs, errors = op.collect()
    data = merge_with_old([t.to_json() for t in tariffs], errors)
    for name, err in errors.items():
        print(f"ВНИМАНИЕ: {name} — {err}", file=sys.stderr)
    if not data:
        print("Не собрано ни одного тарифа — сайт не обновляю", file=sys.stderr)
        return 1

    report(data, errors)
    offers, home_errors = hm.collect_home()
    home = merge_with_old([o.to_json() for o in offers], home_errors, "home.json", "offers", "provider")
    for name, err in home_errors.items():
        print(f"ВНИМАНИЕ (домашний интернет): {name} — {err}", file=sys.stderr)
    now = datetime.now(ALMATY)
    updated = now.strftime("%d.%m.%Y %H:%M")
    skipped = [{"operator": o, "name": n, "reason": r} for o, n, r in op.SKIPPED]
    (SITE / "data.json").write_text(json.dumps(
        {"updated": updated, "tariffs": data, "stale": sorted(errors), "skipped": skipped},
        ensure_ascii=False, allow_nan=False, indent=1), encoding="utf-8")

    (SITE / "home.json").write_text(json.dumps(
        {"updated": updated, "offers": home, "stale": sorted(home_errors)},
        ensure_ascii=False, allow_nan=False, indent=1), encoding="utf-8")

    index = SITE / "index.html"
    html = index.read_text(encoding="utf-8")
    html = fill(html, "TABLE", "\n" + render_table(data) + "\n")
    html = fill(html, "UPDATED", updated)
    html = bust(html)
    html = fill(html, "HOMETABLE", "\n" + render_home_table(home) + "\n")
    html = fill(html, "COUNT", str(sum(1 for t in data if t.get("in_table", True))))
    index.write_text(html, encoding="utf-8")

    (SITE / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{SITE_URL}</loc><lastmod>{now.date().isoformat()}</lastmod>"
        "<changefreq>daily</changefreq></url>\n</urlset>\n", encoding="utf-8")
    print(f"Готово: {len(data)} тарифов, обновлено {updated}" + (f", из прошлой сборки: {', '.join(errors)}" if errors else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
