"""Домашний интернет: провод (оптика, ADSL) и роутер с SIM-картой.

Каждый парсер возвращает список HomeOffer. Цена — обычная ежемесячная;
акции первых месяцев и контракты идут в notes, чтобы сравнение было честным.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

from operators import http, page_text, skip

KT_API = "https://telecom.kz/ru/api/v1.0/main/single_services/get_by_slug/{}?filial_id=0&account_id=0&account_local_id=0"
KT_CHECK = "https://telecom.kz/ru/common/internet"
BEELINE_HOME = "https://beeline.kz/ru/internet-home-tv-mobile"
ACTIV_TARIFFS = "https://www.activ.kz/ru/tariffs"
ALTEL_ROUTERS = "https://altel.kz/new/tariffs/routers"
ALMA_URL = "https://alma.plus/tariffs/combo/"
TTC_URL = "https://ttc.kz/ru/b2c/"


@dataclass
class HomeOffer:
    provider: str
    name: str
    price: int                       # ₸ в месяц, обычная цена
    kind: str                        # fiber — оптика, adsl — телефонный провод, router — роутер с SIM
    speed: int | None                # Мбит/с, если указана
    url: str
    tv: bool = False
    sims: int = 0                    # сколько мобильных номеров входит
    traffic_gb: int | None = None    # лимит трафика в месяц, None — без лимита
    notes: list[str] = field(default_factory=list)
    special: bool = False            # льготный: подключить может не каждый

    def __post_init__(self):
        self.name = re.sub(r"\s+", " ", self.name.replace(" ", " ")).strip()

    def to_json(self) -> dict:
        return asdict(self)


def _clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "").replace("&nbsp;", " ")).strip()


def _speed(text: str) -> int | None:
    m = re.search(r"(\d+)\s*Мб(?:ит)?/?[сc]", text, re.I)
    return int(m.group(1)) if m else None


def _money(n: float) -> str:
    return f"{int(n):,}".replace(",", " ") + " ₸"


# ---------------- Казахтелеком ----------------
# «Только интернет» и беспроводной Alem: цена прямо в API.
# Пакеты (интернет + ТВ + связь): API отдаёт старую цену, а настоящие цены по
# контрактам лежат в коде страницы (customPackages в app.js).

def kt_custom_prices(app_js: str) -> dict[int, dict]:
    i = app_js.find("customPackages:{")
    if i < 0:
        return {}
    depth, j = 0, i + len("customPackages:")
    for k in range(j, len(app_js)):
        depth += {"{": 1, "}": -1}.get(app_js[k], 0)
        if depth == 0:
            break
    lit = app_js[j:k + 1]
    lit = re.sub(r"([{,])(\w+):", r'\1"\2":', lit)
    lit = re.sub(r"(?<=[:\[,])(\d+)e(\d+)", lambda m: str(int(m.group(1)) * 10 ** int(m.group(2))), lit)
    packages = json.loads(lit)
    out = {}
    for p in packages.values():
        for pid in p["id"]:
            out.setdefault(pid, p)
    return out


def _kt_prices(p: dict) -> tuple[int, int | None, int | None]:
    """(без контракта, с контрактом на 3 года, первый месяц) для 2 SIM, если SIM-ки есть."""
    def pick(term):
        v = p["prices"].get(term) or {}
        return v.get("sim_2", v)
    t3, t0 = pick("term_3"), pick("term_0")
    return int(t0["price"]), (int(t3["old_price"]) if t3.get("old_price") else None), (int(t3["price"]) if t3.get("price") else None)


def parse_kt(packages: dict, idnet: dict, wireless: dict, custom: dict[int, dict]) -> list[HomeOffer]:
    out: list[HomeOffer] = []
    for s in packages["main_services"]:
        name, details = s["block_title"], s["rate_details"]
        text = " ".join(_clean(f"{r.get('text_1')} {r.get('text_2')}") for r in details)
        kind = "adsl" if s.get("tab") == "adsl" else "fiber"
        p = custom.get(s["id"])
        if not p:
            skip("Казахтелеком", name, "нет цены по контрактам — сайт мог измениться")
            continue
        price, contract, first = _kt_prices(p)
        notes = []
        if contract:
            notes.append(f"С контрактом на 3 года — {_money(contract)}/мес" + (f", первый месяц {_money(first)}" if first else ""))
        sims = 2 if "мобильная связь" in text.lower() else 0
        if sims:
            m = re.search(r"(\d+)\s*мин,\s*(\d+)\s*Гб", text)
            notes.append(f"2 SIM-карты activ" + (f": {m.group(1)} мин и {m.group(2)} ГБ" if m else ""))
        if kind == "adsl":
            notes.append("ADSL: скорость зависит от линии")
        notes.append("Аренда оборудования оплачивается отдельно")
        out.append(HomeOffer("Казахтелеком", name, price, kind, _speed(text), KT_CHECK,
                             tv="телевидение" in text.lower(), sims=sims, notes=notes))
    for s in idnet["main_services"]:
        name = s["block_title"]
        text = " ".join(_clean(f"{r.get('text_1')} {r.get('text_2')}") for r in s["rate_details"])
        special = "льгот" in (s.get("contract") or "").lower() or "социальн" in name.lower()
        no_contract = re.search(r"Без контракта\s*-?\s*([\d\s]+)\s*тг", text)
        price = int(re.sub(r"\s", "", no_contract.group(1))) if no_contract else int(s["price"])
        notes = []
        year = re.search(r"1 год\s*-?\s*([\d\s]+)\s*тг", text)
        if year:
            notes.append(f"С контрактом на 1 год — {_money(int(re.sub(r'[^0-9]', '', year.group(1))))}/мес")
        if special:
            notes.append("Только для льготных категорий")
        notes.append("Аренда оборудования оплачивается отдельно")
        kind = "adsl" if "ADSL" in text and "FTTH" not in text else "fiber"
        if kind == "adsl":
            notes.append("ADSL: скорость зависит от линии")
        out.append(HomeOffer("Казахтелеком", name, price, kind, _speed(text), "https://telecom.kz/ru/common/idnet",
                             tv=False, notes=notes, special=special))
    for s in wireless["main_services"]:
        name = s["block_title"]
        text = " ".join(_clean(f"{r.get('text_1')} {r.get('text_2')}") for r in s["rate_details"])
        gb = re.search(r"до (\d+)\s*Гб", text)
        notes = ["Беспроводной интернет LTE через роутер"]
        if "аренда роутера" in text.lower():
            notes.append("Аренда роутера оплачивается отдельно")
        out.append(HomeOffer("Казахтелеком", name, int(s["price"]), "router", None,
                             "https://telecom.kz/ru/common/wireless", tv="телевидение" in text.lower(),
                             sims=1 if "мобильная связь" in text.lower() else 0,
                             traffic_gb=int(gb.group(1)) if gb else None, notes=notes))
    return out


def fetch_kt() -> list[HomeOffer]:
    get = lambda slug: json.loads(http(KT_API.format(slug), headers={"Accept": "application/json"}))["data"]
    page = http(KT_CHECK)
    src = re.search(r'src="(/js/main/app\.js[^"]*)"', page)
    custom = kt_custom_prices(http("https://telecom.kz" + src.group(1))) if src else {}
    return parse_kt(get("internet"), get("idnet"), get("wireless"), custom)


# ---------------- Beeline «Интернет Дома» ----------------

def parse_beeline_home(html: str) -> list[HomeOffer]:
    lines = page_text(html)
    out, block = [], []
    for s in lines:
        if s == "Подключить":
            o = _beeline_block(block)
            if o:
                out.append(o)
            block = []
        elif s == "Подробнее" or s.startswith("–"):
            continue
        else:
            block.append(s)
    return out


def _beeline_block(b: list[str]) -> HomeOffer | None:
    prices = [int(m.group(1)) for s in b if (m := re.match(r"^(\d[\d,\s]*)\s*₸/мес", s.replace(",", "")))]
    if not prices or "Домашний интернет" not in b:
        return None
    start = max((i for i, s in enumerate(b) if re.fullmatch(r"Интернет и ТВ|Интернет, моб\. связь и TВ|Мобильный интернет для Дома", s)), default=-1)
    name = b[start + 1] if start + 1 < len(b) else b[0]
    text = " ".join(b)
    regular, promo = max(prices), min(prices)
    notes = []
    if promo < regular:
        months = re.search(r"Первые (\d+) месяц|с (\d+)-го месяца", text)
        n = (months.group(1) or str(int(months.group(2)) - 1)) if months else None
        notes.append(f"Первые {n} мес. — {_money(promo)}" if n else f"По акции — {_money(promo)}")
    sims = 0
    m = re.search(r"до (\d+) номер", text)
    if m:
        sims = int(m.group(1))
    elif "Тариф для 1 номера" in text:
        sims = 1
    if "Роутер включен в тариф" in text:
        notes.append("Роутер включён в тариф")
    if sims:
        notes.append(f"Мобильная связь Beeline: {sims} ном., безлимитный интернет")
    name = re.sub(r"\bC(?=емья)", "С", name)  # в названии бывает латинская C
    return HomeOffer("Beeline", name, regular, "fiber", _speed(text), BEELINE_HOME,
                     tv="каналов" in text, sims=sims, notes=notes)


# ---------------- activ: «activ Дома» (провод) и Dala (роутер) ----------------

def parse_activ_home(data: dict, operator: str = "activ", url: str = ACTIV_TARIFFS) -> list[HomeOffer]:
    out = []
    for t in data["data"]["tariffs_2"]:
        p = t["param"]
        filt = ((p.get("category") or {}).get("tariff_filter_type") or {}).get("name")
        details = [d for w in p["widgets"] if w["widget_type"]["code"] == "details_list" for d in w["widget_detail"]]
        text = " ".join(_clean(f"{d.get('title')} {d.get('amount') or ''} {(d.get('unit') or {}).get('name') or ''} {d.get('description')}") for d in details)
        is_router = bool(re.search(r"роутер", text, re.I)) and filt != "activ Дома" and bool(p.get("cost"))
        is_rural = p["name"] == "Кен дала" or "для села" in text.lower()
        if filt != "activ Дома" and not is_router and not is_rural:
            continue
        price = int(p.get("discounted_price") or p["cost"])
        notes = []
        if p.get("discounted_price") and p["cost"] > p["discounted_price"]:
            notes.append(f"Цена со скидкой, без скидки — {_money(p['cost'])}")
        sims = 0
        m = re.search(r"Количество SIM (\d+)", text)
        if m:
            sims = int(m.group(1))
            mob = re.search(r"Мобильный интернет (\d+) ГБ", text)
            notes.append(f"Мобильная связь activ: {sims} ном." + (f", {mob.group(1)} ГБ на всех" if mob else ""))
        gb = re.search(r"(\d[\d\s]*) ГБ интернет", text)
        rent = re.search(r"Аренда за (\d+) ₸", text)
        if rent:
            notes.append(f"Аренда роутера {rent.group(1)} ₸/мес")
        if "Роутер включен в тариф" in text:
            notes.append("Роутер включён в тариф")
        if is_rural:
            notes.append("Только для сельской местности")
        if "снижение скорости отсутствует" in text.lower():
            notes.append("SIM-карта для роутера или модема, скорость не снижается")
        kind = "fiber" if filt == "activ Дома" else "router"
        speed = _speed(text)
        out.append(HomeOffer(operator, p["name"], price, kind, speed, url,
                             tv="телевидение" in text.lower(), sims=sims,
                             traffic_gb=int(re.sub(r"\D", "", gb.group(1))) if gb else None, notes=notes, special=is_rural))
    return out


# ---------------- Altel: тарифы для роутера ----------------

def parse_altel_routers(html: str) -> list[HomeOffer]:
    lines = page_text(html)
    out = []
    for i, s in enumerate(lines):
        if "для роутера" not in s.lower() or not re.match(r"\d+ номер", s) or i < 2:
            continue
        name = lines[i - 2]
        window = lines[i + 1:i + 9]
        prices = [int(re.sub(r"\D", "", m.group(1))) for x in window if (m := re.match(r"^(\d[\d\s ]*)₸", x))]
        if not prices:
            continue
        text = " ".join(lines[i - 2:i + 9])
        later = re.search(r"([\d\s ]+)₸ — с (\d+)-го месяца", text)
        regular = int(re.sub(r"\D", "", later.group(1))) if later else max(prices)
        notes = []
        if min(prices) < regular:
            n = int(later.group(2)) - 1 if later else None
            notes.append((f"Первые {n} мес. — " if n else "По акции — ") + _money(min(prices)) + " (для новых клиентов)")
        rent = re.search(r"Аренда роутера оплачивается отдельно — ([\d\s ]+)₸", text)
        if rent:
            notes.append(f"Аренда роутера {_money(int(re.sub(r'[^0-9]', '', rent.group(1))))}/мес")
        notes.append(lines[i - 1] if lines[i - 1].lower().startswith("безлимит") else "Безлимитный интернет")
        out.append(HomeOffer("Altel", name, regular, "router", None, ALTEL_ROUTERS, notes=notes))
    return out


# ---------------- almaPLUS (бывший AlmaTV) ----------------
# Цены на странице — для Алматы (город по умолчанию).

ALMA_TYPES = {"inet": "", "combo": "", "home": "Умный дом AlmaHome в комплекте"}


def parse_alma(next_data: dict) -> list[HomeOffer]:
    out = []
    for t in next_data["props"]["pageProps"]["data"]:
        if t.get("type") not in ALMA_TYPES:
            continue
        price = re.sub(r"\D", "", str(t.get("price") or ""))
        if not t.get("speed"):
            continue  # дополнительные услуги: видеонаблюдение, домофон
        if not price:
            skip("almaPLUS", t["name"], "нет цены на сайте")
            continue
        notes = []
        if ALMA_TYPES[t["type"]]:
            notes.append(ALMA_TYPES[t["type"]])
        if t.get("cinemas") or "кинотеатр" in (t.get("more_tv") or ""):
            notes.append("Онлайн-кинотеатры в комплекте")
        if t.get("old_price"):
            notes.append(f"Без скидки — {_money(int(re.sub(r'[^0-9]', '', str(t['old_price']))))}")
        notes.append("Роутер — в аренду или в рассрочку")
        out.append(HomeOffer("almaPLUS", t["name"], int(price), "fiber", t.get("speed"), ALMA_URL,
                             tv=bool(t.get("tv")), notes=notes))
    return out


# ---------------- Transtelecom ----------------
# Вкладки FTTB / ADSL / GPON; у каждого тарифа цена без контракта и цены с контрактом на 1–3 года.

TTC_TECH = {"FTTB": "fiber", "GPON": "fiber", "ADSL": "adsl"}


def parse_ttc(html: str) -> list[HomeOffer]:
    out = []
    for main in (2, 3):  # пакеты и «только интернет»
        for sub, tech in ((2, "FTTB"), (3, "ADSL"), (4, "GPON")):
            i = html.find(f'id="tariffs-tab-{main}-{sub}"')
            if i < 0:
                continue
            j = html.find('id="tariffs-tab-', i + 20)
            lines = page_text(html[i:j if j > 0 else None])
            block = []
            for s in lines:
                if s != "Подключить":
                    block.append(s)
                    continue
                o = _ttc_block(block, tech)
                if o:
                    out.append(o)
                block = []
    return out


def _ttc_block(b: list[str], tech: str) -> HomeOffer | None:
    text = " ".join(b)
    m = re.search(r"(\d[\d\s]*)\s*тенге месяц", text)
    if not m or not re.search(r"Интернет", text):
        return None
    price = int(re.sub(r"\D", "", m.group(1)))
    title = next((s for s in b if s.startswith("TTC BOX")), None)
    speed = _speed(text)
    if title:
        name = title.replace("В1", "в1") + (f", {speed} Мбит/с" if speed else "")
    else:
        name = f"Интернет {speed} Мбит/с" if speed else "Интернет"
    name = f"{name} ({tech})"
    notes = []
    best = re.search(r"На 3 года - (\d+) тг", text)
    if best:
        notes.append(f"С контрактом на 3 года — {_money(int(best.group(1)))}/мес")
    if "Телефон" in text:
        notes.append("Домашний телефон в комплекте")
    if tech == "ADSL":
        notes.append("ADSL: скорость зависит от линии")
    notes.append("Аренда роутера и ТВ-приставки — по 500 ₸/мес" if "TV" in text else "Аренда роутера 500 ₸/мес")
    notes.append("Цена и способ подключения зависят от адреса")
    slow = bool(speed and speed < 10)
    if slow:
        notes.insert(0, "Очень низкая скорость — подойдёт только для почты и мессенджеров")
    return HomeOffer("Transtelecom", name, price, TTC_TECH[tech], speed, TTC_URL,
                     tv="TV" in text, traffic_gb=None, notes=notes, special=slow)


HOME_SOURCES = {
    "Казахтелеком": fetch_kt,
    "Beeline": lambda: parse_beeline_home(http(BEELINE_HOME)),
    "activ": None,   # заполняется в collect_home: берём тот же ответ GraphQL, что и для мобильных
    "Altel": lambda: parse_altel_routers(http(ALTEL_ROUTERS)),
    "almaPLUS": lambda: parse_alma(json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', http(ALMA_URL), re.S).group(1))),
    "Transtelecom": lambda: parse_ttc(http(TTC_URL)),
}


def collect_home() -> tuple[list[HomeOffer], dict[str, str]]:
    from operators import fetch_kcell_like
    sources = dict(HOME_SOURCES)
    sources["activ"] = lambda: parse_activ_home(fetch_kcell_like("www.activ.kz", "activ"))
    sources["Kcell"] = lambda: parse_activ_home(fetch_kcell_like("www.kcell.kz", "kcell"), "Kcell", "https://www.kcell.kz/ru/tariffs")
    offers, errors = [], {}
    for name, fn in sources.items():
        try:
            got = fn()
            if not got:
                raise ValueError("не найдено ни одного тарифа — сайт мог измениться")
            offers.extend(got)
        except Exception as e:
            errors[name] = f"{type(e).__name__}: {e}"
    return offers, errors
