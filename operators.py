"""Сбор тарифов для смартфона у пяти операторов Казахстана.

Каждый оператор отдаёт данные по-своему:
- Kcell и activ — открытый GraphQL, которым пользуется их собственный сайт;
- Tele2 — данные карточек внутри страницы (__NEXT_DATA__);
- Altel и Beeline — текст страницы тарифов.
Семейные, домашние тарифы, тарифы для роутеров и без абонплаты не берём:
их нельзя честно сравнить с обычными тарифами для одного смартфона.
"""
from __future__ import annotations

import json
import math
import re
import urllib.request
from dataclasses import asdict, dataclass, field
from html import unescape

INF = math.inf
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"


def app_groups(text: str) -> list[str]:
    """Какие группы приложений упомянуты в тексте о безлимите."""
    t = text.lower()
    out = []
    if "whatsapp" in t or "telegram" in t:
        out.append("messengers")
    if "instagram" in t or "tiktok" in t:
        out.append("social")
    if "youtube" in t:
        out.append("video")
    return out


@dataclass
class Tariff:
    operator: str
    name: str
    price: int                      # ₸ за 30 дней / месяц
    gb: float | None                # ГБ в месяц; INF — безлимит; None — нет данных
    minutes: float | None           # минуты на других операторов; INF — безлимит
    onnet_unlimited: bool           # безлимит внутри своей сети
    url: str
    notes: list[str] = field(default_factory=list)
    in_table: bool = True           # False — вариант конструктора, только для подбора
    apps: list[str] = field(default_factory=list)          # безлимитные приложения: messengers, social, video
    addons: dict[str, int] = field(default_factory=dict)   # что можно докупить за ₸/мес: onnet, messengers, social, video
    people: int = 1                                         # на сколько человек тариф (семейный — больше 1)

    def __post_init__(self):
        self.name = re.sub(r"\s+", " ", self.name.replace("\u00a0", " ")).strip()
        self.notes = [re.sub(r"\s+", " ", n.replace("\u00a0", " ")).strip() for n in self.notes]
        if not self.apps:
            text = " ".join(n for n in self.notes if n.lower().startswith("безлимит:"))
            self.apps = app_groups(text)

    @property
    def special(self) -> bool:
        """Льготный, молодёжный, для школьников — подключить может не каждый."""
        return any(re.search(r"льгот|молод|школьник|студент|сельск", n, re.I) for n in self.notes)

    def to_json(self) -> dict:
        d = asdict(self)
        d["special"] = self.special
        for k in ("gb", "minutes"):
            if d[k] == INF:
                d[k] = "inf"
        return d


def http(url: str, data: dict | None = None, headers: dict | None = None) -> str:
    h = {"User-Agent": UA, "Accept-Language": "ru"}
    h.update(headers or {})
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=h)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def num(text: str) -> float | None:
    m = re.search(r"\d[\d\s ]*(?:[.,]\d+)?", text)
    if not m:
        return None
    return float(re.sub(r"[\s ]", "", m.group(0)).replace(",", "."))


def page_text(html: str) -> list[str]:
    """HTML → непустые строки видимого текста."""
    html = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<br\s*/?>|</(p|div|li|h\d|span|a|button|section)>", "\n", html, flags=re.I)
    text = unescape(re.sub(r"<[^>]+>", " ", html)).replace(" ", " ")
    return [re.sub(r"\s+", " ", s).strip() for s in text.split("\n") if s.strip()]


# ---------------- Kcell и activ (один движок) ----------------

GQL = """query TariffsV2($isactive: String!, $projects: String) { tariffs_2(is_active: $isactive, projects: $projects)
{ code param { name cost discounted_price unit { name } category { name tariff_filter_type { name } }
widgets(_sort: "sort", isshowtariffpage: "true") { widget_type { code }
widget_detail(_sort: "sort", isshowtariffpage: "true") { title description amount unit { name } } } } } }"""

SKIP_FILTERS = {"Для устройств", "activ Дома"}

# Что сайт оператора показывает, но мы сознательно не сравниваем: (оператор, тариф, причина).
# Попадает в отчёт сборки, чтобы новый тариф не потерялся незаметно.
SKIPPED: list[tuple[str, str, str]] = []


def skip(operator: str, name: str, reason: str) -> None:
    SKIPPED.append((operator, name, reason))


def price_notice(text: str) -> str | None:
    m = re.search(r"[CС]\s*(\d\d\.\d\d\.\d\d)\s*г?\.?\s*стоимость тарифа составит ([\d\s\u00a0]+₸)", text)
    return f"С {m.group(1)} цена станет {re.sub(r'\s+', ' ', m.group(2)).strip()}" if m else None


def family_note(people: int) -> str:
    return f"Семейный: на {people} чел., минуты и гигабайты общие"


def fetch_kcell_like(site: str, project: str) -> dict:
    return json.loads(http(f"https://{site}/graphql",
                           {"query": GQL, "variables": {"isactive": "true", "projects": project}},
                           {"Origin": f"https://{site}", "Referer": f"https://{site}/ru/tariffs"}))


def parse_kcell_like(data: dict, operator: str, site: str) -> list[Tariff]:
    out = []
    for t in data["data"]["tariffs_2"]:
        p = t["param"]
        filt = ((p.get("category") or {}).get("tariff_filter_type") or {}).get("name")
        unit = ((p.get("unit") or {}).get("name") or "").lower()
        details = [d for w in p["widgets"] if w["widget_type"]["code"] == "details_list" for d in w["widget_detail"]]
        alltext = " ".join(f"{d.get('title') or ''} {d.get('description') or ''}" for d in details)
        if filt == "activ Дома":
            skip(operator, p["name"], "домашний интернет — в разделе «Домашний интернет»")
            continue
        if filt in SKIP_FILTERS and not re.search(r"роутер", alltext, re.I):
            skip(operator, p["name"], filt)
            continue
        if not p.get("cost"):
            skip(operator, p["name"], "без абонплаты")
            continue
        if "год" in unit:
            skip(operator, p["name"], "оплата за год")
            continue
        if re.search(r"роутер|для села", alltext, re.I):
            skip(operator, p["name"], "для роутера или дома — в разделе «Домашний интернет»")
            continue
        gb_vals, minutes, onnet, notes, people = [], None, False, [], 1
        for w in p["widgets"]:
            code = w["widget_type"]["code"]
            for d in w["widget_detail"]:
                title = d.get("title") or ""
                if code == "card_notice_catalog" and price_notice(title):
                    notes.append(price_notice(title))
                elif code == "icon_toggle_list" and "домашний интернет" in title.lower():
                    notes.append("Домашний интернет без доплаты")
        for d in details:
            u = ((d.get("unit") or {}).get("name") or "")
            title, desc = d.get("title") or "", re.sub(r"<[^>]+>|\s+", " ", d.get("description") or "").strip()
            amount = d.get("amount")
            if re.match(r"\d+ номер", title):
                m = re.search(r"(\d+)\s+пользовател", desc)
                people = int(m.group(1)) if m else int(num(title))
                continue
            if title.lower() == "для села":
                notes.append("Только для сельской местности")
            if u == "ГБ":
                if "5G" in title and amount == "∞":
                    notes.append("Безлимит в 5G")
                elif "образоват" in title.lower() or "роуминг" in desc.lower():
                    continue
                else:
                    gb_vals.append(INF if amount == "∞" else num(amount or ""))
            elif u == "мин":
                if amount == "∞" and re.search(r"kcell|activ", desc, re.I):
                    onnet = True
                elif amount == "∞":
                    minutes = INF
                elif amount:
                    minutes = num(amount)
        if filt == "Молодежные":
            notes.append("Молодёжный: есть ограничения по возрасту")
        if "социальн" in p["name"].lower():
            notes.append("Только для льготных категорий")
        price = p.get("discounted_price") or p["cost"]
        gb = max((g for g in gb_vals if g is not None), default=None)
        if people > 1:
            notes.insert(0, family_note(people))
        out.append(Tariff(operator, p["name"], int(price), gb, minutes, onnet,
                          f"https://{site}/ru/tariffs", notes, people=people))
    return out


# ---------------- Tele2 ----------------

def parse_tele2(html: str) -> list[Tariff]:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    cards = json.loads(m.group(1))["props"]["pageProps"]["cards"]
    out = []
    for c in cards:
        mc = c["modalContent"]
        gb, minutes, onnet, notes = None, None, False, []
        for item in mc["items"]:
            caption = re.sub(r"<[^>]+>", "", item.get("caption") or "").replace("\u00a0", " ")
            for row in item.get("rowData", []):
                text, value = row["text"], row["value"].replace(" ", " ")
                if item["title"] == "Интернет":
                    gb = INF if "безлимит" in value.lower() else num(value)
                    cap = re.search(r"до\s(\d+)\sГБ", caption)
                    if gb == INF and cap:
                        notes.append(f"Полная скорость до {cap.group(1)} ГБ")
                elif item["title"] == "Звонки":
                    if "Tele2" in text and "безлимит" in value.lower():
                        onnet = True
                    elif "другие мобильные" in text:
                        minutes = INF if "безлимит" in value.lower() else num(value)
        for extra in (c.get("infoCaption"), c.get("priceGuarantee")):
            if extra:
                notes.append(extra)
        out.append(Tariff("Tele2", c["title"], int(num(mc["price"])), gb, minutes, onnet,
                          "https://tele2.kz/tariffs", notes))
    return out


# ---------------- Altel ----------------

def parse_altel(html: str) -> list[Tariff]:
    lines = page_text(html)
    out = []
    # Блок тарифа: название … «N ₸» … «Подробнее»
    start = max(i for i, s in enumerate(lines) if s.lower().startswith("тарифы для смартфонов"))
    block: list[str] = []
    for s in lines[start + 1:]:
        if s == "Подробнее":
            t = _altel_block(block)
            if t:
                out.append(t)
            block = []
        elif s in ("Подключить", "Новый", "Другие тарифы", "C переносом ресурсов"):
            continue
        else:
            block.append(s)
        if s.startswith("В семье"):
            skip("Altel", s, "семейная группа без своей цены: владелец делится своим тарифом")
            break
    return out


def _altel_block(b: list[str]) -> Tariff | None:
    price_line = next((s for s in b if "₸" in s), None)
    if not b or not price_line:
        return None
    name = b[0]
    body = [s for s in b[1:] if s is not price_line]
    pairs = dict(zip(body[0::2], body[1::2]))
    gb, minutes, notes = None, None, []
    for k, v in pairs.items():
        if k.startswith("Интернет"):
            if "безлимит" in v and "4G" not in k:
                gb = INF if gb is None else gb
            elif "безлимит" in v:
                gb = INF
            elif v.endswith("ГБ"):
                if "5G" in k and "4G" not in k:
                    continue
                gb = num(v)
            if k == "Интернет в 5G" and "безлимит" in v:
                notes.append("Безлимит в 5G")
        elif k.startswith("Звонки на другие"):
            minutes = INF if "безлимит" in v else num(v)
        elif "Instagram" in k and "безлимит" in v:
            notes.append(f"Безлимит: {k}")
    if gb == INF and "Безлимит в 5G" in notes:
        # «Интернет в 5G — безлимит» + отдельный объём в 4G: считаем объём 4G
        vol = [num(v) for k, v in pairs.items() if k.startswith("Интернет") and v.endswith("ГБ")]
        if vol:
            gb = vol[0]
    if name == "Льготный":
        notes.append("Только для льготных категорий")
    if name == "Білім":
        notes.append("Для школьников и студентов")
    return Tariff("Altel", name, int(num(price_line)), gb, minutes, True,
                  "https://altel.kz/new/tariffs/tariff_smart", notes)


# ---------------- Beeline ----------------
# Страница на Nuxt: данные лежат в __NUXT_DATA__ в формате devalue —
# плоский массив, где числа внутри объектов и списков — ссылки на другие элементы.

_NUXT_WRAPPERS = {"ShallowReactive", "Reactive", "Ref", "ShallowRef", "EmptyRef", "EmptyShallowRef"}


def nuxt_data(html: str):
    m = re.search(r'id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    raw = json.loads(m.group(1))
    memo: dict[int, object] = {}

    def get(i):
        if not isinstance(i, int) or isinstance(i, bool) or i < 0:
            return None
        if i in memo:
            return memo[i]
        v = raw[i]
        if isinstance(v, list):
            if v and isinstance(v[0], str) and v[0] in _NUXT_WRAPPERS:
                r = get(v[1]) if len(v) > 1 else None
            elif v and v[0] in ("Set", "Date", "Map", "BigInt", "null"):
                r = None
            else:
                r = []
                memo[i] = r
                r.extend(get(x) for x in v)
                return r
        elif isinstance(v, dict):
            r = {}
            memo[i] = r
            r.update({k: get(x) for k, x in v.items()})
            return r
        else:
            r = v
        memo[i] = r
        return r

    return get(0)


def _find_cards(o, out, seen):
    if id(o) in seen:
        return
    seen.add(id(o))
    if isinstance(o, dict):
        if "costBlock" in o and "title" in o:
            out.append(o)
        for v in o.values():
            _find_cards(v, out, seen)
    elif isinstance(o, list):
        for v in o:
            _find_cards(v, out, seen)


def parse_beeline(html: str) -> list[Tariff]:
    cards: list[dict] = []
    _find_cards(nuxt_data(html), cards, set())
    out, seen_names = [], set()
    for c in cards:
        name = (c.get("title") or "").lstrip("✦ ").strip()
        cost = (c.get("costBlock") or {}).get("newCost")
        if not name or name in seen_names:
            continue
        seen_names.add(name)
        if not cost:
            skip("Beeline", name, "без абонплаты")
            continue
        lines = page_text(c.get("topContent") or "")
        lines += [f"{i.get('value')} {i.get('label')}" for i in (c.get("items") or []) if i]
        gb, minutes, notes, people = None, None, [], 1
        for s in lines:
            low = s.lower()
            m = re.match(r"до (\d+) номер", low)
            if m:
                people = int(m.group(1))
            elif "дом.интернет" in low:
                notes.append("Домашний интернет без доплаты")
            elif "домашний интернет к тарифу" in low:
                notes.append("Можно добавить домашний интернет")
            elif "безлимитный интернет" in low:
                gb = INF
            elif re.match(r"\d+ ГБ (на всё|по тарифному)", s):
                gb = (gb or 0) + num(s)
            elif re.match(r"\d+ ГБ по акции", s):
                gb = (gb or 0) + num(s)
                notes.append(s)
            elif re.match(r"\d+ мин", s) and minutes is None:
                minutes = num(s)
            elif "starlink mobile" in low:
                notes.append("Starlink Mobile: связь там, где нет покрытия")
        if "социальн" in name.lower():
            notes.append("Только для льготных категорий")
        if people > 1:
            notes.insert(0, family_note(people))
        out.append(Tariff("Beeline", name, int(cost), gb, minutes, False,
                          "https://beeline.kz/ru/products/tariffs", notes, people=people))
    return out


# ---------------- izi ----------------
# Конструктор: пакеты интернета и минут покупаются отдельно и не сгорают.
# Данные лежат в потоке Next.js (self.__next_f.push) как JSON-объекты пакетов.

IZI_URL = "https://izi.me/kz/ru"


def _izi_flight(html: str) -> str:
    return "".join(json.loads(m.group(1)) for m in
                   re.finditer(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', html))


def izi_offers(html: str) -> list[Tariff]:
    """Готовые тарифы izi с абонплатой (например, ULTRA BOOST)."""
    flight = _izi_flight(html)
    i = flight.find('"standardOffers":')
    if i < 0:
        return []
    offers, _ = json.JSONDecoder().raw_decode(flight, i + len('"standardOffers":'))
    out = []
    for o in offers:
        if o.get("isArchive") or o.get("priceId") != "RegularFee" or not o.get("bundleCharge"):
            continue
        b = {x.get("type"): x.get("volume") for x in o.get("bundles", [])}
        services = " ".join((u.get("description") or {}).get("ru", "") for u in o.get("unlimServices", []))
        texts = [re.sub(r"<[^>]+>", " ", (a.get("content") or {}).get("ru", "")) for a in o.get("accordions", [])]
        notes = []
        apps = next((m.group(1) for t in texts if (m := re.search(r"входят безлимиты на (.+?)\.(?:\s+[А-ЯA-Z]|\s*$)", t))), "")
        if apps:
            notes.append(f"Безлимит: {apps.strip()}")
        fixed = next((m.group(1) for t in texts if (m := re.search(r"зафиксирована до (\d+ \w+ \d{4})", t))), "")
        if fixed:
            notes.append(f"Цена зафиксирована до {fixed}")
        out.append(Tariff("izi", o["name"]["ru"], int(o["bundleCharge"]),
                          float(b["DATA"]) if b.get("DATA") else None,
                          float(b["VOICE"]) if b.get("VOICE") else None,
                          "внутри сети" in services.lower(), IZI_URL, notes))
    return out


def izi_packages(html: str) -> list[dict]:
    flight = _izi_flight(html)
    dec, out, seen = json.JSONDecoder(), [], set()
    for m in re.finditer(r'\{"id":"[A-Z0-9_]+","name":\{"ru"', flight):
        try:
            o, _ = dec.raw_decode(flight, m.start())
        except ValueError:
            continue
        if "charge" in o and o["id"] not in seen:
            seen.add(o["id"])
            out.append(o)
    return out


def parse_izi(html: str) -> list[Tariff]:
    all_packs = izi_packages(html)
    packs = [p for p in all_packs if p.get("priceId") == "OneTimeCharge" and p.get("charge")]
    addons: dict[str, int] = {}
    for p in all_packs:
        if p.get("type") != "UNLIMITED" or not p.get("charge"):
            continue
        desc = (p.get("description") or {}).get("ru", "")
        if "внутри сети" in desc.lower():
            addons["onnet"] = p["charge"]
        for g in app_groups(desc):
            addons[g] = p["charge"]
    nets = [p for p in packs if p.get("volumeUnit") == "gb"]
    voices = [None] + [p for p in packs if p.get("volumeUnit") == "min"]
    out = []
    for n in sorted(nets, key=lambda p: p["volume"]):
        for v in voices:
            name = f"Конструктор {n['volume']} ГБ" + (f" + {v['volume']} мин" if v else "")
            notes = ["Пакеты не сгорают: докупаете, когда закончатся"]
            if not v:
                notes.append("Звонки без пакета — 18 ₸/мин")
            out.append(Tariff("izi", name, n["charge"] + (v["charge"] if v else 0), float(n["volume"]),
                              float(v["volume"]) if v else None, False, IZI_URL, notes, in_table=v is None,
                              addons=dict(addons)))
    return izi_offers(html) + out


# ---------------- всё вместе ----------------

SOURCES = {
    "Kcell": lambda: parse_kcell_like(fetch_kcell_like("www.kcell.kz", "kcell"), "Kcell", "www.kcell.kz"),
    "activ": lambda: parse_kcell_like(fetch_kcell_like("www.activ.kz", "activ"), "activ", "www.activ.kz"),
    "Tele2": lambda: parse_tele2(http("https://tele2.kz/tariffs")),
    "Altel": lambda: parse_altel(http("https://altel.kz/new/tariffs/tariff_smart")),
    "Beeline": lambda: parse_beeline(http("https://beeline.kz/ru/products/tariffs")),
    "izi": lambda: parse_izi(http(IZI_URL)),
}


def collect() -> tuple[list[Tariff], dict[str, str]]:
    """Все тарифы и ошибки по операторам (оператор → текст ошибки)."""
    tariffs, errors = [], {}
    for name, fn in SOURCES.items():
        try:
            got = fn()
            if not got:
                raise ValueError("не найдено ни одного тарифа — сайт мог измениться")
            tariffs.extend(got)
        except Exception as e:  # один оператор не должен ломать остальных
            errors[name] = f"{type(e).__name__}: {e}"
    return tariffs, errors
