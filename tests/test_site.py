import json
import subprocess
import unittest
from pathlib import Path

import build_site

ROOT = Path(__file__).parent.parent


class SiteTest(unittest.TestCase):
    def test_render_table_groups_and_sorts(self):
        rows = [
            {"operator": "Kcell", "name": "B", "price": 7999, "gb": 50, "minutes": 250, "url": "u", "notes": []},
            {"operator": "Kcell", "name": "A", "price": 5999, "gb": "inf", "minutes": None, "url": "u", "notes": ["x"]},
        ]
        html = build_site.render_table(rows)
        self.assertLess(html.index(">A<"), html.index(">B<"))
        self.assertIn("безлимит", html)
        self.assertIn("5 999 ₸", html)

    def test_js_pick_family(self):
        tariffs = [
            {"price": 4490, "gb": 25, "minutes": 100, "special": False, "operator": "Altel"},
            {"price": 12690, "gb": "inf", "minutes": 300, "special": False, "operator": "activ", "people": 3},
            {"price": 17999, "gb": "inf", "minutes": 200, "special": False, "operator": "Beeline", "people": 2},
        ]
        js = f"""
        const {{pick}} = require({json.dumps(str(ROOT / 'site' / 'app.js'))});
        const t = {json.dumps(tariffs)};
        const r = (need) => pick(t, need).map(x => [x.total, x.count || 0, x.people || 1]);
        console.log(JSON.stringify([
          r({{people: 1, gb: 20, min: 100, special: false}}),
          r({{people: 2, gb: 20, min: 100, special: false}}),
          r({{people: 3, gb: 20, min: 100, special: false}}),
          r({{people: 3, gb: 20, min: 150, special: false}}),
        ]));
        """
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [
            [[4490, 0, 1]],                                     # одному семейные не показываем
            [[8980, 2, 1], [12690, 0, 3], [17999, 0, 2]],       # 2 × Еркін дешевле семейных
            [[12690, 0, 3], [13470, 3, 1]],                     # семья на 2 человек не подходит троим
            [],                                                 # 3 × 150 мин = 450 > 300 общих, а Еркін даёт 100
        ])

    def test_fill_keeps_markers(self):
        out = build_site.fill("a<!--X-->old<!--/X-->b", "X", "new")
        self.assertEqual(out, "a<!--X-->new<!--/X-->b")

    def test_js_pick(self):
        tariffs = [
            {"price": 5990, "gb": "inf", "minutes": 100, "special": False, "operator": "Tele2", "onnet_unlimited": True},
            {"price": 4490, "gb": 25, "minutes": 100, "special": False, "operator": "Altel", "onnet_unlimited": False},
            {"price": 2990, "gb": 25, "minutes": 250, "special": True},
            {"price": 990, "gb": 1, "minutes": None, "special": False},
            {"price": 3490, "gb": 25, "minutes": 100, "special": False, "operator": "izi", "addons": {"social": 1290}},
        ]
        js = f"""
        const {{pick}} = require({json.dumps(str(ROOT / 'site' / 'app.js'))});
        const t = {json.dumps(tariffs)};
        console.log(JSON.stringify([
          pick(t, {{gb: 20, min: 100, special: false}}).map(x => x.price),
          pick(t, {{gb: 20, min: 100, special: true}}).map(x => x.price),
          pick(t, {{gb: Infinity, min: 0, special: false}}).map(x => x.price),
          pick(t, {{gb: 20, min: 100, special: false, ops: ["Altel"]}}).map(x => x.price),
          pick(t, {{gb: 20, min: 100, special: false, needs: ["onnet"]}}).map(x => x.price),
          pick(t, {{gb: 20, min: 100, special: false, needs: ["social"]}}).map(x => x.total),
        ]));
        """
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [[3490, 4490, 5990], [2990, 3490, 4490, 5990], [5990], [4490], [5990], [4780]])


if __name__ == "__main__":
    unittest.main()
