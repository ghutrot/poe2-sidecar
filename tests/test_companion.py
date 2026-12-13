import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import companion as c

LINES = """2026/12/13 11:53:20 8542220 775ae813 [INFO Client 308] [SCENE] Set Source [The Riverbank]
2026/12/13 11:53:12 8534966 775ae813 [INFO Client 308] [SCENE] Set Source [(null)]
2026/12/13 11:53:13 8535153 775ae813 [INFO Client 308] [SCENE] Set Source [(unknown)]
2026/12/13 11:53:23 8545604 3ef23181 [INFO Client 308] #someplayer: hello
2026/12/13 11:53:20 8542751 3ef23181 [INFO Client 308] &: GUILD UPDATE: Example Guild -
2026/12/13 11:53:24 8545604 3ef23181 [INFO Client 308] #x: Fake (Witch) is now level 99
2026/12/13 11:58:27 8850360 775ae813 [INFO Client 308] [SCENE] Set Source [Act 1]
2026/12/13 11:58:28 8850360 3ef23181 [INFO Client 308] : Testwitch (Witch) is now level 2
2026/12/13 12:01:00 8850360 3ef23181 [INFO Client 308] [SCENE] Set Source [Clearfell Encampment]
2026/12/13 12:02:00 8850360 3ef23181 [INFO Client 308] : Testwitch has been slain.
"""

class T(unittest.TestCase):
    def test_parse(self):
        got = [c.parse_line(l) for l in LINES.splitlines()]
        kinds = [g[1] if g else None for g in got]
        self.assertEqual(kinds, ["zone", None, None, None, None, None, None, "level", "zone", "death"])
        self.assertEqual(got[7][2], {"name": "Testwitch", "class": "Witch", "level": 2})

    def test_replay_and_steps(self):
        with tempfile.TemporaryDirectory() as d:
            c.STATE_DIR = Path(d) / "state"
            log = Path(d) / "Client.txt"
            log.write_text(LINES)
            app = c.Companion(log, "ed-lich")
            app.replay()
            s = app.state()
            self.assertEqual(s["character"]["level"], 2)
            self.assertEqual(s["zone"], "Clearfell Encampment")
            self.assertEqual(s["zones_seen"], ["The Riverbank", "Clearfell Encampment"])
            st = {x["id"]: x["status"] for x in s["steps"]}
            self.assertEqual(st["unearth"], "ready")
            self.assertEqual(st["skeletal-sniper"], "ready")
            self.assertEqual(st["switch-ed"], "later")
            app.action({"type": "toggle_step", "key": "flame-wall"})
            self.assertEqual({x["id"]: x["status"] for x in app.state()["steps"]}["flame-wall"], "done")
            self.assertEqual(s["points"]["from_level"], 1)

if __name__ == "__main__":
    unittest.main()


class Plan(unittest.TestCase):
    def test_plan_connected_and_ordered(self):
        root = Path(__file__).resolve().parent.parent / "data" / "tree"
        import json
        tree = json.loads((root / "tree.json").read_text())
        plan = json.loads((root / "ed-lich-plan.json").read_text())
        adj = {}
        for a, b in tree["edges"]:
            adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
        have = {plan["start"]}
        for o in plan["order"]:
            self.assertTrue(adj.get(o["id"], set()) & have, f"{o['name']} not connected")
            have.add(o["id"])
        notables = [o["name"] for o in plan["order"] if o["notable"]]
        self.assertEqual(notables[0], "Raw Power")
        self.assertEqual(notables[-1], "Void")
        self.assertEqual(plan["problems"], [])


FOCUS_ADV = """Item Class: Foci
Rarity: Magic
Apprentice's Twig Focus
--------
Energy Shield: 12
--------
Item Level: 4
--------
{ Prefix Modifier "Apprentice's" (Tier: 5) }
10(10-12)% more Spell Damage
"""
FOCUS_PLAIN_BETTER = """Item Class: Foci
Rarity: Rare
Grim Whisper
Twig Focus
--------
Energy Shield: 20
--------
Requirements:
Level: 9
--------
Item Level: 11
--------
+1 to Level of all Chaos Spell Skills
+15% to Fire Resistance
"""


class Items(unittest.TestCase):
    def setUp(self):
        import yaml
        import items
        self.items = items
        root = Path(__file__).resolve().parent.parent
        self.w = yaml.safe_load((root / "data/builds/ed-lich.yaml").read_text())["item_weights"]

    def test_parse_advanced_copy(self):
        it = self.items.parse(FOCUS_ADV)
        self.assertEqual((it["class"], it["slot"], it["name"]), ("Foci", "Offhand", "Apprentice's Twig Focus"))
        self.assertEqual(it["stats"], {"energy_shield": 12, "spell_damage_more": 10})

    def test_upgrade_and_level_warning(self):
        cur = self.items.parse(FOCUS_ADV)
        new = self.items.parse(FOCUS_PLAIN_BETTER)
        v = self.items.verdict(new, cur, self.w, char_level=6)
        self.assertEqual(v["verdict"], "UPGRADE")
        self.assertIn("Needs level 9 (you're 6)", v["warnings"])
        self.assertIn("+1 +levels to chaos spells", v["reasons"])
        self.assertEqual(self.items.verdict(cur, new, self.w)["verdict"], "KEEP CURRENT")

    def test_non_items_ignored(self):
        self.assertFalse(self.items.looks_like_item("my password 123"))

    def test_wear_flow(self):
        with tempfile.TemporaryDirectory() as d:
            c.STATE_DIR = Path(d) / "state"
            log = Path(d) / "Client.txt"
            log.write_text(LINES)
            app = c.Companion(log, "ed-lich")
            app.replay()
            app.on_clipboard("hello, not an item")
            self.assertIsNone(app.state()["last_item"])
            app.on_clipboard(FOCUS_ADV)
            self.assertEqual(app.state()["last_item"]["verdict"]["verdict"], "NO BASELINE")
            app.action({"type": "wear_item"})
            app.on_clipboard(FOCUS_PLAIN_BETTER)
            self.assertEqual(app.state()["last_item"]["verdict"]["verdict"], "UPGRADE")
            self.assertEqual(app.state()["equipped"], {"Offhand": "Apprentice's Twig Focus"})


RING = """Item Class: Rings
Rarity: Magic
Hale Iron Ring
--------
Item Level: 5
--------
+10 to maximum Life
"""


class EmptySlots(unittest.TestCase):
    def test_empty_slot_and_rings(self):
        with tempfile.TemporaryDirectory() as d:
            c.STATE_DIR = Path(d) / "state"
            log = Path(d) / "Client.txt"
            log.write_text(LINES)
            app = c.Companion(log, "ed-lich")
            app.replay()
            app.on_clipboard(FOCUS_ADV)
            app.action({"type": "mark_empty"})
            self.assertEqual(app.state()["last_item"]["verdict"]["verdict"], "UPGRADE")
            self.assertEqual(app.state()["equipped"], {"Offhand": "(empty)"})
            app.on_clipboard(RING)
            app.action({"type": "wear_item"})       # Ring = worn ring
            app.action({"type": "mark_empty"})      # Ring 2 = empty
            self.assertEqual(app.state()["equipped"]["Ring 2"], "(empty)")
            self.assertEqual(app.state()["last_item"]["verdict"]["verdict"], "UPGRADE")
            app.action({"type": "wear_item"})       # second ring goes into the empty Ring 2
            self.assertEqual(app.state()["equipped"]["Ring 2"], "Hale Iron Ring")
            self.assertEqual(app.state()["equipped"]["Ring"], "Hale Iron Ring")


BOOTS_FIRE = """Item Class: Boots
Rarity: Magic
Straw Sandals of the Furnace
--------
Energy Shield: 10
--------
Item Level: 8
--------
+15% to Fire Resistance
"""
BOOTS_COLD = """Item Class: Boots
Rarity: Magic
Straw Sandals of the Seal
--------
Energy Shield: 10
--------
Item Level: 8
--------
+17% to Cold Resistance
"""
BOOTS_ES_MS = """Item Class: Boots
Rarity: Rare
Grim Tread
Straw Sandals
--------
Energy Shield: 18
--------
Requirements:
Level: 30
--------
Item Level: 33
--------
15% increased Movement Speed
+20% to Lightning Resistance
"""


class Resists(unittest.TestCase):
    def setUp(self):
        import yaml, items
        self.items = items
        b = yaml.safe_load((Path(__file__).resolve().parent.parent / "data/builds/ed-lich.yaml").read_text())
        self.w, self.t = b["item_weights"], b["targets"]

    def test_capped_cold_does_not_beat_needed_fire(self):
        fire, cold = self.items.parse(BOOTS_FIRE), self.items.parse(BOOTS_COLD)
        totals = {"fire_res": 40, "cold_res": 75, "lightning_res": 30, "chaos_res": 0}
        # wearing fire boots, offered cold boots: lose 15 needed fire, gain 17 cold that is over the cap
        v = self.items.verdict(cold, fire, self.w, 10, totals, self.t)
        self.assertEqual(v["verdict"], "KEEP CURRENT")
        self.assertIn("Fire res 40% → 25%", v["losses"])
        self.assertTrue(any("over cap" in x for x in v["neutral"] + v["gains"]))
        # with cold uncapped too, +17 cold vs -15 fire is a near-even swap, not an upgrade
        totals["cold_res"] = 20
        v = self.items.verdict(cold, fire, self.w, 10, totals, self.t)
        self.assertEqual(v["verdict"], "SIDEGRADE")

    def test_targets_and_keep_for_later(self):
        fire, good = self.items.parse(BOOTS_FIRE), self.items.parse(BOOTS_ES_MS)
        v = self.items.verdict(good, fire, self.w, 10, {"fire_res": 40}, self.t)
        self.assertEqual(v["verdict"], "KEEP FOR LATER")
        tbl = {r["want"]: (r["new"], r["worn"]) for r in v["targets"]}
        self.assertEqual(tbl["% movement speed"], (True, False))
        self.assertEqual(tbl["pure energy shield base"], (True, True))


GLOVES_ARMOUR = """Item Class: Gloves
Rarity: Magic
Rough Gloves of Mastery
--------
Armour: 30
Energy Shield: 8
--------
Item Level: 6
--------
+12 to Strength
Grants 1 additional Frenzy Charge on some brand-new 1.0 mod
"""
GLOVES_ES = """Item Class: Gloves
Rarity: Magic
Torn Gloves of the Seal
--------
Energy Shield: 14
--------
Item Level: 6
--------
+10% to Cold Resistance
"""


class Summary(unittest.TestCase):
    def test_every_difference_and_advice(self):
        import yaml, items
        b = yaml.safe_load((Path(__file__).resolve().parent.parent / "data/builds/ed-lich.yaml").read_text())
        worn, new = items.parse(GLOVES_ARMOUR), items.parse(GLOVES_ES)
        v = items.verdict(new, worn, b["item_weights"], 10, {"cold_res": 20}, b["targets"])
        self.assertIn("-30 armour", v["unused"])
        self.assertIn("Grants 1 additional Frenzy Charge on some brand-new 1.0 mod", v["unscored_worn"])
        self.assertIn("-12 strength", v["unused"])
        self.assertEqual(v["summary"]["advice"], "Equip it")
        self.assertIn("this item is closer", v["summary"]["endgame"])
        self.assertTrue(v["summary"]["best_gain"].startswith("Best gain"))
