"""Parse PoE2 item text (Ctrl+C or Ctrl+Alt+C) and score it for the build.

Rule-based on purpose (docs/design.md): no DPS simulation, no LLM. Weights live in
the build YAML under `item_weights`, so tuning them is a data change.
"""
import re

SEP = "--------"

# Item Class -> slot(s). Rings fill two slots.
SLOTS = {
    "Wands": "Weapon", "Sceptres": "Weapon", "One Hand Maces": "Weapon", "Daggers": "Weapon",
    "Staves": "Weapon set 2", "Foci": "Offhand", "Body Armours": "Body", "Helmets": "Helmet",
    "Gloves": "Gloves", "Boots": "Boots", "Amulets": "Amulet", "Rings": "Ring", "Belts": "Belt",
}

# (regex, stat key, multiplier). First group is the number.
STAT_PATTERNS = [
    (r"\+(\d+) to Level of all Chaos Spell Skills", "chaos_spell_levels", 1),
    (r"\+(\d+) to Level of all Spell Skills", "spell_levels", 1),
    (r"\+(\d+) to Level of all Minion Skills", "minion_levels", 1),
    (r"\+(\d+) to Level of (?:all )?Essence Drain", "essence_drain_levels", 1),
    (r"(\d+)% increased Chaos Damage", "chaos_damage", 1),
    (r"(\d+)% increased Damage over Time", "dot_damage", 1),
    (r"(\d+)% increased Spell Damage", "spell_damage", 1),
    (r"(\d+)% more Spell Damage", "spell_damage_more", 1),
    (r"(\d+)% increased Cast Speed", "cast_speed", 1),
    (r"(\d+)% increased Skill Effect Duration", "duration", 1),
    (r"^Energy Shield: (\d+)", "energy_shield", 1),
    (r"^Armour: (\d+)", "armour", 1),
    (r"^Evasion Rating: (\d+)", "evasion", 1),
    (r"\+(\d+) to maximum Energy Shield", "flat_es", 1),
    (r"(\d+)% increased maximum Energy Shield", "pct_es", 1),
    (r"(\d+)% faster start of Energy Shield Recharge", "es_recharge_start", 1),
    (r"(\d+)% increased Energy Shield Recharge Rate", "es_recharge_rate", 1),
    (r"\+(\d+)% to all Elemental Resistances", ("fire_res", "cold_res", "lightning_res"), 1),
    (r"\+(\d+)% to Fire Resistance", "fire_res", 1),
    (r"\+(\d+)% to Cold Resistance", "cold_res", 1),
    (r"\+(\d+)% to Lightning Resistance", "lightning_res", 1),
    (r"\+(\d+)% to Fire and Cold Resistances", ("fire_res", "cold_res"), 1),
    (r"\+(\d+)% to Fire and Lightning Resistances", ("fire_res", "lightning_res"), 1),
    (r"\+(\d+)% to Cold and Lightning Resistances", ("cold_res", "lightning_res"), 1),
    (r"\+(\d+)% to Chaos Resistance", "chaos_res", 1),
    (r"\+(\d+) to maximum Life", "life", 1),
    (r"\+(\d+) to maximum Mana", "mana", 1),
    (r"\+(\d+) to Intelligence", "int", 1),
    (r"\+(\d+) to Strength", "str", 1),
    (r"\+(\d+) to Dexterity", "dex", 1),
    (r"\+(\d+) to all Attributes", "int", 1),
    (r"\+(\d+) to Spirit", "spirit", 1),
    (r"(\d+)% increased Movement Speed", "move_speed", 1),
]
LABELS = {
    "chaos_spell_levels": "+levels to chaos spells", "spell_levels": "+levels to all spells",
    "minion_levels": "+levels to minion skills", "essence_drain_levels": "+levels to Essence Drain",
    "chaos_damage": "% chaos damage", "dot_damage": "% damage over time", "spell_damage": "% spell damage",
    "spell_damage_more": "% more spell damage", "cast_speed": "% cast speed", "duration": "% skill duration",
    "energy_shield": "energy shield", "flat_es": "+ max energy shield", "pct_es": "% max energy shield",
    "es_recharge_start": "% faster ES recharge start", "es_recharge_rate": "% ES recharge rate",
    "fire_res": "% fire resistance", "cold_res": "% cold resistance", "lightning_res": "% lightning resistance",
    "chaos_res": "% chaos resistance", "life": "max life", "armour": "armour", "evasion": "evasion", "str": "strength", "dex": "dexterity",
    "pure_es": "pure energy shield base", "res": "resistance",
    "mana": "max mana", "int": "intelligence", "spirit": "spirit", "move_speed": "% movement speed",
}


def looks_like_item(text):
    return text.startswith("Item Class: ") and SEP in text


def _clean_mod(line):
    line = re.sub(r"\s*\((implicit|rune|enchant|crafted|fractured|desecrated)\)$", "", line)
    return re.sub(r"(\d+)\(\d+-\d+\)", r"\1", line)  # "10(10-12)%" -> "10%"


def parse(text):
    text = text.replace("\r\n", "\n").strip()
    sections = [[l.strip() for l in s.strip().split("\n") if l.strip()] for s in text.split(SEP)]
    head = sections[0]
    item = {"class": "", "rarity": "", "name": "", "base": "", "level_req": 0, "item_level": 0,
            "mods": [], "unidentified": False, "corrupted": False}
    names = []
    for l in head:
        if l.startswith("Item Class: "):
            item["class"] = l.split(": ", 1)[1]
        elif l.startswith("Rarity: "):
            item["rarity"] = l.split(": ", 1)[1]
        else:
            names.append(l)
    item["name"] = names[0] if names else ""
    item["base"] = names[-1] if names else ""
    for sec in sections[1:]:
        for l in sec:
            if l.startswith("{"):  # Ctrl+Alt+C tier line
                continue
            if l.startswith("Level: ") and "Requirements" in " ".join(sec):
                item["level_req"] = int(re.sub(r"\D", "", l) or 0)
            elif l.startswith("Requires: Level "):
                item["level_req"] = int(re.findall(r"\d+", l)[0])
            elif l.startswith("Item Level: "):
                item["item_level"] = int(re.sub(r"\D", "", l) or 0)
            elif l == "Unidentified":
                item["unidentified"] = True
            elif l == "Corrupted":
                item["corrupted"] = True
            item["mods"].append(_clean_mod(l))
    item["slot"] = SLOTS.get(item["class"])
    item["stats"] = stats_of(item["mods"])
    item["text"] = text
    return item


NOT_MODS = {"Corrupted", "Unidentified", "Requirements:", "Mirrored", "Split"}


def explicit_lines(item):
    """Mod-like lines: no 'Name: value' properties, no status words."""
    return [l for l in item["mods"] if ": " not in l and not l.endswith(":") and l not in NOT_MODS]


def unrecognized(item):
    return [l for l in explicit_lines(item) if not any(re.search(p, l) for p, _, _ in STAT_PATTERNS)]


def stats_of(lines):
    stats = {}
    for line in lines:
        for pat, key, mult in STAT_PATTERNS:
            m = re.search(pat, line)
            if m:
                for k in (key if isinstance(key, tuple) else (key,)):
                    stats[k] = stats.get(k, 0) + int(m.group(1)) * mult
    return stats


RES = ("fire_res", "cold_res", "lightning_res", "chaos_res")
RES_NAME = {"fire_res": "Fire", "cold_res": "Cold", "lightning_res": "Lightning", "chaos_res": "Chaos"}
RES_CAP = 75


def score(stats, weights):
    """Score of everything except resistances (those depend on your totals; see res_change)."""
    return sum(weights.get(k, 0) * v for k, v in stats.items() if k not in RES)


def res_change(new_stats, old_stats, totals, weights):
    """Points and per-element lines for swapping old -> new, given your current totals.
    Resistance below the cap is worth weights[res_uncapped] per %, above the cap weights[res_overcap]."""
    w_under, w_over = weights.get("res_uncapped", 0.9), weights.get("res_overcap", 0.05)
    w_chaos = weights.get("chaos_res_uncapped", 0.7)
    pts, lines = 0.0, []
    for k in RES:
        d = new_stats.get(k, 0) - old_stats.get(k, 0)
        if not d:
            continue
        before = totals.get(k, 0)
        after = before + d
        under = min(after, RES_CAP) - min(before, RES_CAP)  # change that counts below the cap
        over = (after - before) - under
        wu = w_chaos if k == "chaos_res" else w_under
        p = wu * under + w_over * over
        pts += p
        note = " (over cap, little value)" if under == 0 else ""
        lines.append((p, f"{RES_NAME[k]} res {before}% → {after}%{note}"))
    return pts, lines


ARMOUR_CLASSES = {"Body Armours", "Helmets", "Gloves", "Boots"}


def fit(item, targets):
    """How well an item matches the endgame target for its slot."""
    t = targets.get(item["slot"])
    if not t:
        return None
    st = item["stats"]
    def has(want):
        if want == "res":
            return any(st.get(k) for k in RES)
        if want == "pure_es":
            return item["class"] in ARMOUR_CLASSES and st.get("energy_shield") and not st.get("armour") and not st.get("evasion")
        return bool(st.get(want))
    have = [w for w in t["want"] if has(w)]
    missing = [w for w in t["want"] if w not in have]
    notes = []
    if t.get("unique") and item["name"] == t["unique"]:
        notes.append(f"{t['unique']}: the guide's endgame pick for this slot")
    if t.get("base") and item["base"] == t["base"]:
        notes.append(f"{t['base']}: the base the guide wants here")
    if t.get("class") and item["class"] != t["class"]:
        notes.append(f"Endgame uses {t['class'].lower()} here")
    if item["class"] in ARMOUR_CLASSES and (st.get("armour") or st.get("evasion")):
        notes.append("Not a pure energy shield base (the build wants pure ES)")
    return {"have": [LABELS.get(w, w) for w in have], "missing": [LABELS.get(w, w) for w in missing],
            "ratio": round(len(have) / len(t["want"]), 2), "notes": notes,
            "endgame_pick": any("endgame pick" in n or "the base the guide wants" in n for n in notes)}


def verdict(new, current, weights, char_level=None, totals=None, targets=None):
    """Compare a copied item against what's equipped in that slot.
    totals: your current resistance totals, e.g. {"fire_res": 40, ...}."""
    totals = totals or {}
    out = {"slot": new["slot"], "score": round(score(new["stats"], weights), 1), "reasons": [], "warnings": []}
    if not new["slot"]:
        out.update(verdict="NOT SCORED", reasons=[f"The checker only scores gear slots, not {new['class'].lower()}"])
        return out
    if new["unidentified"]:
        out["warnings"].append("Unidentified: identify it (Scroll of Wisdom) and copy again")
    if char_level and new["level_req"] > char_level:
        out["warnings"].append(f"Needs level {new['level_req']} (you're {char_level})")
    def plain(stats):
        return [f"{'+' if v > 0 else ''}{v} {LABELS[k]}" for k, v in stats.items() if weights.get(k) and k not in RES]
    if current == "EMPTY" or current is None:
        _, rl = res_change(new["stats"], {}, totals, weights)
        if current == "EMPTY":
            out.update(verdict="UPGRADE", reasons=[f"Your {new['slot'].lower()} slot is empty, so this is better than nothing"])
        else:
            out.update(verdict="NO BASELINE", reasons=[f"Nothing saved as worn in {new['slot']} yet. Copy your equipped "
                                                        f"{new['slot'].lower()} or click 'I'm wearing this'."])
        out["gains"] = plain(new["stats"]) + [t for p, t in rl if p > 0]
        out["neutral"] = [t for p, t in rl if p <= 0]
        out["losses"] = []
        out["unused"] = [f"+{v} {LABELS[k]}" for k, v in new["stats"].items() if not weights.get(k) and k not in RES]
        out["unscored_new"] = unrecognized(new)
        out["unscored_worn"] = []
        return _finish(out, new, targets, char_level)
    cur_score = score(current["stats"], weights)
    rpts, rlines = res_change(new["stats"], current["stats"], totals, weights)
    out["current_score"] = round(cur_score, 1)
    out["score"] = round(out["score"] + rpts, 1)
    diffs, unused = [], []
    for k in set(new["stats"]) | set(current["stats"]):
        if k in RES:
            continue
        d = new["stats"].get(k, 0) - current["stats"].get(k, 0)
        if not d:
            continue
        text = f"{'+' if d > 0 else ''}{d} {LABELS[k]}"
        if weights.get(k):
            diffs.append((weights[k] * d, text, k, d))
        else:
            unused.append(text)
    diffs += [(p, t, "res", 0) for p, t in rlines]
    diffs.sort(key=lambda x: -abs(x[0]))
    out["reasons"] = [t for _, t, _, _ in diffs[:6]]
    out["gains"] = [t for p, t, _, _ in diffs if p > 0]
    out["losses"] = [t for p, t, _, _ in diffs if p < 0]
    out["neutral"] = [t for p, t, _, _ in diffs if p == 0]
    out["unused"] = sorted(unused)
    out["unscored_new"] = [l for l in unrecognized(new) if l not in unrecognized(current)]
    out["unscored_worn"] = [l for l in unrecognized(current) if l not in unrecognized(new)]
    delta = out["score"] - cur_score
    level_gain = any(k.endswith("_levels") and d > 0 and k != "minion_levels" for _, _, k, d in diffs)
    level_loss = any(k.endswith("_levels") and d < 0 and k != "minion_levels" for _, _, k, d in diffs)
    if (level_gain and not level_loss) or delta > max(8, 0.15 * cur_score):
        v = "UPGRADE"
    elif delta >= -max(4, 0.05 * cur_score):
        v = "SIDEGRADE"
    else:
        v = "KEEP CURRENT"
    out["verdict"] = v
    out["delta"] = round(delta, 1)
    out["res_points"] = round(rpts, 1)
    if current not in (None, "EMPTY"):
        cf, nf = fit(current, targets or {}), fit(new, targets or {})
        if cf and nf and nf["ratio"] > cf["ratio"] and v == "KEEP CURRENT":
            out["warnings"].append("Weaker now, but closer to the endgame target than what you wear: worth stashing")
    return _finish(out, new, targets, char_level, current)


def target_table(new, current, targets):
    """Each endgame target mod for the slot: does the new item have it, does the worn one?"""
    t = (targets or {}).get(new["slot"])
    if not t:
        return []
    nf = fit(new, targets)
    cf = fit(current, targets) if isinstance(current, dict) else None
    return [{"want": LABELS.get(w, w), "new": LABELS.get(w, w) in nf["have"],
             "worn": bool(cf) and LABELS.get(w, w) in cf["have"]} for w in t["want"]]


def summarize(out, fit_new, fit_worn, current):
    """Plain answers: better now? closer to endgame? best gain / biggest loss, and one piece of advice."""
    sm = {}
    if isinstance(current, dict):
        d = out.get("delta", 0)
        sm["now"] = (f"Better for the build right now, by {abs(d)} points" if d > 0 else
                     f"Worse for the build right now, by {abs(d)} points" if d < 0 else "Same value right now")
    elif current == "EMPTY":
        sm["now"] = "Better right now: the slot is empty"
        d = 1
    else:
        sm["now"] = "Can't compare yet: save what you're wearing in this slot"
        d = None
    closer = None
    if fit_new:
        nh, tot = len(fit_new["have"]), len(fit_new["have"]) + len(fit_new["missing"])
        if fit_worn:
            wh = len(fit_worn["have"])
            closer = nh > wh if nh != wh else None
            sm["endgame"] = (f"Endgame target: this item {nh}/{tot}, worn {wh}/{tot}" +
                             (" (this item is closer)" if closer else " (worn is closer)" if closer is False else " (equal)"))
        else:
            sm["endgame"] = f"Endgame target: this item has {nh}/{tot}"
        if fit_new["missing"]:
            sm["still_missing"] = "Still missing for the endgame: " + ", ".join(fit_new["missing"])
    if out.get("gains"):
        sm["best_gain"] = "Best gain: " + out["gains"][0]
    if out.get("losses"):
        sm["biggest_loss"] = "Biggest loss: " + out["losses"][0]
    if d is None:
        advice = "Save your worn item first"
    elif d > 0 and closer is not False:
        advice = "Equip it"
    elif d > 0:
        advice = "Equip it for now, but your current item is closer to the endgame target: keep it or keep looking"
    elif closer:
        advice = "Stash it: weaker now, but closer to what the build needs"
    elif d == 0:
        advice = "Either is fine"
    else:
        advice = "Skip it"
    sm["advice"] = advice
    return sm


def _finish(out, new, targets, char_level, current=None):
    f = fit(new, targets or {})
    out["fit"] = f
    out["targets"] = target_table(new, current, targets)
    if isinstance(current, dict):
        out["fit_worn"] = fit(current, targets or {})
    out["summary"] = summarize(out, f, out.get("fit_worn"), current)
    too_high = char_level and new["level_req"] > char_level
    if f and too_high and (f["ratio"] >= 0.5 or f["endgame_pick"]):
        out["verdict"] = "KEEP FOR LATER"
    if f and f["endgame_pick"] and out["verdict"] in ("KEEP CURRENT", "SIDEGRADE"):
        out["warnings"].append("Endgame item for this build: keep it even if it isn't better yet")
    return out
