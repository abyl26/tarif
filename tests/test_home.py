import json
import subprocess
import unittest
from pathlib import Path

import home as h

ROOT = Path(__file__).parent.parent
F = Path(__file__).parent / "fixtures"
FH = F / "home"


def load(name):
    return json.loads((FH / name).read_text(encoding="utf-8"))


def by_name(offers):
    return {o.name: o for o in offers}


class HomeParseTest(unittest.TestCase):
    def test_kazakhtelecom(self):
        custom = h.kt_custom_prices((FH / "kt_custom.js").read_text(encoding="utf-8"))
        got = by_name(h.parse_kt(load("kt_internet.json"), load("kt_idnet.json"), load("kt_wireless.json"), custom))
        # пакет: цена без контракта, а контракт и первый месяц — в примечании
        b = got["Bereket"]
        self.assertEqual((b.price, b.kind, b.speed, b.tv, b.sims), (13999, "fiber", 500, True, 2))
        self.assertIn("С контрактом на 3 года — 12 999 ₸/мес, первый месяц 6 500 ₸", b.notes)
        self.assertEqual(got["Keremet TV"].price, 9999)
        self.assertEqual(got["Shanyraq TV"].kind, "adsl")
        # только интернет
        self.assertEqual((got["Интернет 1000"].price, got["Интернет 1000"].speed), (20611, 1000))
        self.assertEqual((got["Интернет 100"].price, got["Интернет 100"].speed), (5799, 100))
        self.assertEqual(got["Домашний"].price, 5696)  # без контракта, а не 4 142 с контрактом
        self.assertTrue(got["Социальный"].special)
        # беспроводной Alem — роутер с лимитом трафика
        self.assertEqual((got["Alem"].price, got["Alem"].kind, got["Alem"].traffic_gb), (6213, "router", 200))

    def test_beeline(self):
        got = by_name(h.parse_beeline_home((FH / "beeline_home.html").read_text(encoding="utf-8")))
        self.assertEqual((got["BeeHome Plus"].price, got["BeeHome Plus"].speed), (7499, 300))
        self.assertIn("Первые 3 мес. — 3 750 ₸", got["BeeHome Plus"].notes)
        self.assertEqual((got["Starlink Семья х4"].price, got["Starlink Семья х4"].sims), (21999, 4))
        self.assertEqual(got["Мега за 12999"].sims, 1)

    def test_activ(self):
        got = by_name(h.parse_activ_home(json.loads((F / "activ.json").read_text(encoding="utf-8"))))
        self.assertEqual((got["Оптимальный +3"].price, got["Оптимальный +3"].kind, got["Оптимальный +3"].sims), (5990, "fiber", 3))
        self.assertEqual((got["Dala Ultra"].kind, got["Dala Ultra"].traffic_gb), ("router", 1000))
        self.assertIn("Аренда роутера 500 ₸/мес", got["Dala Ultra"].notes)
        self.assertTrue(got["Кен дала"].special)

    def test_altel(self):
        got = h.parse_altel_routers((FH / "altel_routers.html").read_text(encoding="utf-8"))
        self.assertEqual([(o.name, o.price) for o in got], [("Шаңырақ", 5490)])
        self.assertIn("Первые 2 мес. — 2 990 ₸ (для новых клиентов)", got[0].notes)
        self.assertIn("Аренда роутера 2 000 ₸/мес", got[0].notes)

    def test_alma(self):
        got = by_name(h.parse_alma(load("alma_combo.json")))
        self.assertEqual((got["jet 100"].price, got["jet 100"].speed, got["jet 100"].tv), (5490, 100, False))
        self.assertEqual((got["asyl 300"].price, got["asyl 300"].tv), (8190, True))
        self.assertEqual(got["jaylı 100"].price, 7100)            # «7 100» с пробелом
        self.assertNotIn("Видеонаблюдение", got)                  # доп. услуга, не интернет
        self.assertNotIn("baylan 100", got)                       # без цены на сайте

    def test_ttc(self):
        got = by_name(h.parse_ttc((FH / "ttc.html").read_text(encoding="utf-8")))
        o = got["Интернет 100 Мбит/с (GPON)"]
        self.assertEqual((o.price, o.kind, o.speed), (6000, "fiber", 100))
        self.assertIn("С контрактом на 3 года — 4 500 ₸/мес", o.notes)
        self.assertEqual(got["TTC BOX 3в1, 700 Мбит/с (GPON)"].price, 10450)
        self.assertTrue(got["TTC BOX 2в1, 100 Мбит/с (FTTB)"].tv)
        self.assertEqual(got["Интернет (ADSL)"].kind, "adsl")
        self.assertTrue(got["Интернет 1 Мбит/с (ADSL)"].special)  # 1 Мбит/с скрыт по умолчанию

    def test_js_pick_home(self):
        offers = [
            {"provider": "Казахтелеком", "price": 5799, "kind": "fiber", "speed": 100, "tv": False, "sims": 0, "special": False},
            {"provider": "Beeline", "price": 7499, "kind": "fiber", "speed": 300, "tv": True, "sims": 0, "special": False},
            {"provider": "Altel", "price": 5490, "kind": "router", "speed": None, "tv": False, "sims": 0, "special": False},
            {"provider": "activ", "price": 5990, "kind": "fiber", "speed": 300, "tv": False, "sims": 3, "special": False},
            {"provider": "Казахтелеком", "price": 3624, "kind": "fiber", "speed": 100, "tv": False, "sims": 0, "special": True},
        ]
        js = f"""
        const {{pickHome}} = require({json.dumps(str(ROOT / 'site' / 'app.js'))});
        const o = {json.dumps(offers)};
        const r = (n) => pickHome(o, {{kind: "any", speed: 0, with: [], special: false, ...n}}).map(x => x.price);
        console.log(JSON.stringify([
          r({{}}),
          r({{kind: "wire"}}),
          r({{kind: "router"}}),
          r({{speed: 300}}),
          r({{with: ["tv"]}}),
          r({{with: ["mobile"]}}),
          r({{special: true, provs: ["Казахтелеком"]}}),
        ]));
        """
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [
            [5490, 5799, 5990, 7499],   # льготный скрыт
            [5799, 5990, 7499],
            [5490],
            [5990, 7499],               # роутер без указанной скорости не проходит
            [7499],
            [5990],
            [3624, 5799],
        ])


if __name__ == "__main__":
    unittest.main()
