import json
import math
import unittest
from pathlib import Path

import operators as o

F = Path(__file__).parent / "fixtures"


def read(name):
    return (F / name).read_text(encoding="utf-8")


def by_name(tariffs):
    return {t.name: t for t in tariffs}


class ParseTest(unittest.TestCase):
    def test_kcell(self):
        t = by_name(o.parse_kcell_like(json.loads(read("kcell.json")), "Kcell", "www.kcell.kz"))
        self.assertEqual(set(t), {"Samgau 5999", "Samgau 7999", "Samgau 12999"})
        s = t["Samgau 5999"]
        self.assertEqual((s.price, s.gb, s.minutes, s.onnet_unlimited), (5999, 20, 100, True))
        self.assertEqual(t["Samgau 12999"].gb, math.inf)

    def test_activ_family_and_skips(self):
        o.SKIPPED.clear()
        t = by_name(o.parse_kcell_like(json.loads(read("activ.json")), "activ", "www.activ.kz"))
        self.assertIn("Лучше за 4990", t)
        self.assertFalse(any(n.startswith(("Оптимальн", "M2M", "Aulet", "Dala")) for n in t))
        f = t["Семейный 3"]
        self.assertEqual((f.people, f.price, f.gb, f.minutes, f.onnet_unlimited), (3, 12690, math.inf, 300, True))
        self.assertIn("С 05.01.27 цена станет 15 390 ₸", f.notes)
        self.assertEqual(t["Семейный 7+"].people, 7)
        skipped = {n: r for _, n, r in o.SKIPPED}
        self.assertEqual(skipped["Dala Ultra"], "для роутера или дома — в разделе «Домашний интернет»")
        self.assertEqual(skipped["Простой"], "без абонплаты")
        self.assertTrue(t["Студент"].special)
        self.assertFalse(t["Лучше за 6990"].special)
        self.assertEqual(t["Лучше за 6990"].gb, math.inf)

    def test_tele2(self):
        t = by_name(o.parse_tele2(read("tele2.html")))
        self.assertEqual(t["Безлимит для всех"].price, 5990)
        self.assertEqual(t["Безлимит по полной"].minutes, 250)
        self.assertIn("Только для новых пользователей", t["Безлимит для всех"].notes)

    def test_altel(self):
        t = by_name(o.parse_altel(read("altel.html")))
        self.assertEqual(set(t), {"Еркін", "Еркін+", "Еркін Бар", "Білім", "Льготный"})
        e = t["Еркін"]
        self.assertEqual((e.price, e.gb, e.minutes), (4490, 25, 100))
        self.assertEqual(t["Еркін Бар"].gb, math.inf)
        self.assertEqual(t["Еркін+"].apps, ["messengers", "social"])   # безлимит на Instagram, TikTok, WhatsApp, Telegram
        self.assertEqual(e.apps, [])

    def test_beeline(self):
        t = by_name(o.parse_beeline(read("beeline.html")))
        f = t["Starlink Семья х4"]
        self.assertEqual((f.people, f.price, f.gb, f.minutes), (4, 21999, math.inf, 400))
        self.assertEqual(t["Мега за 5999"].gb, 25)
        self.assertEqual(t["Мега за 7999"].gb, 30)          # 15 ГБ + 15 ГБ по акции
        self.assertEqual(t["Мега за 9999"].gb, math.inf)
        self.assertTrue(t["Мега+ Социальный"].special)

    def test_izi_combines_packages(self):
        t = by_name(o.parse_izi(read("izi.html")))
        self.assertEqual(len(t), 17)                       # ULTRA BOOST + 4 пакета интернета × (без минут + 3 пакета)
        u = t["ULTRA BOOST"]
        self.assertEqual((u.price, u.gb, u.minutes, u.onnet_unlimited, u.in_table), (3690, 35, 200, True, True))
        self.assertEqual(u.apps, ["messengers", "social", "video"])
        c = t["Конструктор 25 ГБ + 100 мин"]
        self.assertEqual((c.price, c.gb, c.minutes, c.in_table), (4690 + 990, 25, 100, False))
        self.assertTrue(t["Конструктор 12 ГБ"].in_table)
        self.assertEqual(t["Конструктор 12 ГБ"].price, 3490)
        self.assertEqual(c.addons, {"onnet": 300, "messengers": 490, "social": 1290, "video": 1590})

    def test_json_has_no_infinity(self):
        t = o.parse_tele2(read("tele2.html"))[0]
        json.dumps(t.to_json(), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
