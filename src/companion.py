#!/usr/bin/env python3
"""poe2-companion: watch PoE2's Client.txt and serve a live panel on 127.0.0.1.

Observational only: reads the game's log file, never touches the game.
See docs/design.md.
"""
import argparse
import json
import os
import re
import threading
import time
from collections import deque
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

import subprocess

import yaml

import items as itemlib

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "src" / "web"
DATA = ROOT / "data"
DEFAULT_LOG = Path.home() / ".local/share/Steam/steamapps/common/Path of Exile 2/logs/Client.txt"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "poe2-companion"

# "2026/12/13 11:58:28 8850360 3ef23181 [INFO Client 308] <message>"
LINE = re.compile(r"^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \S+ \S+ \[[^\]]*\] (.*)$")
SCENE = re.compile(r"^\[SCENE\] Set Source \[(.+)\]$")
LEVEL = re.compile(r"^: (\S+) \(([^)]+)\) is now level (\d+)$")
SLAIN = re.compile(r"^: (\S+) has been slain\.?$")
IGNORED_SCENES = {"(null)", "(unknown)"}
MAP_SCENE = re.compile(r"^Act \d+$")  # opening the world map logs "Act 1" etc.


def parse_line(raw):
    """Return (time, kind, data) for lines we care about, else None. Chat never matches."""
    m = LINE.match(raw.rstrip("\r\n"))
    if not m:
        return None
    ts, msg = m.groups()
    if (s := SCENE.match(msg)):
        zone = s.group(1)
        return None if zone in IGNORED_SCENES or MAP_SCENE.match(zone) else (ts, "zone", {"zone": zone})
    if (s := LEVEL.match(msg)):
        return ts, "level", {"name": s.group(1), "class": s.group(2), "level": int(s.group(3))}
    if (s := SLAIN.match(msg)):
        return ts, "death", {"name": s.group(1)}
    return None


class Companion:
    def __init__(self, log_path, build):
        self.log_path = Path(log_path)
        self.lock = threading.Lock()
        self.campaign = yaml.safe_load((DATA / "campaign.yaml").read_text())
        self.build_id = build
        self.build = yaml.safe_load((DATA / "builds" / f"{build}.yaml").read_text())
        self.zone_info = {}
        for act in self.campaign["acts"]:
            for z in act["zones"]:
                self.zone_info[z["name"]] = {**z, "act": act["act"]}
        self.character = None  # {"name", "class", "level"}
        self.zone = None
        self.zones_seen = []   # in order of first visit, for the current character
        self.events = deque(maxlen=12)
        self.last_item = None   # most recent Ctrl+C'd item and its verdict (memory only)
        self.prefs = {}        # per character: done steps, ticked rewards, point adjust
        STATE_DIR.mkdir(parents=True, exist_ok=True)

    # ---- persistence (only user clicks; log state is rebuilt from the log) ----
    def _prefs_path(self):
        name = self.character["name"] if self.character else "_unknown"
        return STATE_DIR / f"{re.sub(r'[^A-Za-z0-9_-]', '_', name)}.json"

    def _load_prefs(self):
        p = self._prefs_path()
        self.prefs = json.loads(p.read_text()) if p.exists() else {}
        self.prefs.setdefault("done", [])
        self.prefs.setdefault("rewards", [])
        self.prefs.setdefault("points_adjust", 0)
        self.prefs.setdefault("equipped", {})  # slot -> item text the user said they wear

    def _save_prefs(self):
        p = self._prefs_path()
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.prefs, indent=1))
        tmp.replace(p)

    # ---- log handling ----
    def apply(self, ts, kind, d, live=True):
        if kind == "level":
            new_char = not self.character or self.character["name"] != d["name"]
            self.character = d
            if new_char:
                self.zones_seen = [self.zone] if self.zone else []
                self._load_prefs()
            self.events.appendleft({"t": ts, "text": f"{d['name']} reached level {d['level']}"})
        elif kind == "zone":
            self.zone = d["zone"]
            if d["zone"] not in self.zones_seen:
                self.zones_seen.append(d["zone"])
            self.events.appendleft({"t": ts, "text": f"Entered {d['zone']}"})
        elif kind == "death":
            if not self.character or d["name"] == self.character["name"]:
                self.events.appendleft({"t": ts, "text": "Died"})

    def replay(self):
        """Rebuild state from the existing log, quietly. Returns the end offset."""
        if not self.log_path.exists():
            return 0
        with open(self.log_path, "rb") as f:
            data = f.read()
        end = data.rfind(b"\n") + 1
        for raw in data[:end].decode("utf-8", errors="replace").splitlines():
            if (p := parse_line(raw)):
                self.apply(*p, live=False)
        if self.character:
            self._rebuild_zone_history()
        else:
            self._load_prefs()
        return end

    def _rebuild_zone_history(self):
        name = self.character["name"]
        seen, active = [], False
        with open(self.log_path, "r", encoding="utf-8", errors="replace") as f:
            for raw in f:
                p = parse_line(raw)
                if not p:
                    continue
                _, kind, d = p
                if kind == "level":
                    if d["name"] == name and not active:
                        active, seen = True, ([seen[-1]] if seen else [])
                    elif d["name"] != name:
                        active, seen = False, []
                if kind == "zone" and d["zone"] not in seen:
                    seen.append(d["zone"])
        self.zones_seen = seen

    def tail_forever(self):
        with self.lock:
            pos = self.replay()
        while True:
            try:
                size = self.log_path.stat().st_size
                if size < pos:  # truncated or rotated
                    pos = 0
                if size > pos:
                    with open(self.log_path, "rb") as f:
                        f.seek(pos)
                        chunk = f.read()
                    cut = chunk.rfind(b"\n") + 1  # only consume complete lines
                    pos += cut
                    with self.lock:
                        for raw in chunk[:cut].decode("utf-8", errors="replace").splitlines():
                            if (p := parse_line(raw)):
                                self.apply(*p)
            except FileNotFoundError:
                pass
            time.sleep(0.3)

    # ---- clipboard (only PoE item text is ever kept) ----
    def on_clipboard(self, text):
        if not itemlib.looks_like_item(text):
            return
        with self.lock:
            item = itemlib.parse(text)
            self.last_item = {"item": item, "verdict": self._verdict(item), "t": time.strftime("%H:%M:%S")}

    def _equipped(self, slot):
        eq = self.prefs.get("equipped", {})
        # "" means the user said the slot is empty
        if slot == "Ring":  # compare against the weaker of two rings
            if eq.get("Ring") == "" or eq.get("Ring 2") == "":
                return "EMPTY"
            rings = [itemlib.parse(eq[k]) for k in ("Ring", "Ring 2") if k in eq]
            if len(rings) < 2:
                return None
            w = self.build.get("item_weights", {})
            return min(rings, key=lambda r: itemlib.score(r["stats"], w))
        if slot not in eq:
            return None
        return "EMPTY" if eq[slot] == "" else itemlib.parse(eq[slot])

    def res_totals(self):
        """Your resistance totals: the numbers you typed from the Character screen if any,
        else an estimate from saved gear plus campaign resistance rewards in zones you've reached."""
        entered = self.prefs.get("resists")
        if entered:
            return dict(entered), "entered"
        tot = {k: 0 for k in itemlib.RES}
        for v in self.prefs.get("equipped", {}).values():
            if v:
                for k, n in itemlib.parse(v)["stats"].items():
                    if k in tot:
                        tot[k] += n
        for z in self.zones_seen:
            for r in self.zone_info.get(z, {}).get("rewards", []):
                for k, n in (r.get("res") or {}).items():
                    tot[k] = tot.get(k, 0) + n
        return tot, "estimated"

    def _verdict(self, item):
        lvl = self.character["level"] if self.character else None
        totals, _ = self.res_totals()
        return itemlib.verdict(item, self._equipped(item["slot"]), self.build.get("item_weights", {}), lvl, totals,
                               self.build.get("targets", {}))

    def clipboard_forever(self):
        """wl-paste --watch prints each new clipboard; a NUL byte ends each entry."""
        while True:
            try:
                p = subprocess.Popen(["wl-paste", "--type", "text", "--watch", "sh", "-c", "cat; printf '\\0'"],
                                     stdout=subprocess.PIPE)
                buf = b""
                while (chunk := p.stdout.read1(65536)):
                    buf += chunk
                    while b"\0" in buf:
                        entry, buf = buf.split(b"\0", 1)
                        self.on_clipboard(entry.decode("utf-8", errors="replace"))
                        entry = None  # nothing but item text is kept
            except FileNotFoundError:
                return  # wl-paste not installed
            except Exception:
                pass
            time.sleep(2)

    # ---- view model ----
    def _step_ready(self, s, level):
        if s.get("min_level") and level < s["min_level"]:
            return False
        if s.get("after_zone") and s["after_zone"] not in self.zones_seen:
            return False
        return True

    def state(self):
        with self.lock:
            level = self.character["level"] if self.character else 1
            done = set(self.prefs.get("done", []))
            steps = []
            for s in self.build["steps"]:
                status = "done" if s["id"] in done else ("ready" if self._step_ready(s, level) else "later")
                steps.append({"id": s["id"], "text": s["text"], "status": status,
                              "when": " · ".join(x for x in [
                                  f"level {s['min_level']}" if s.get("min_level") else "",
                                  f"after {s['after_zone']}" if s.get("after_zone") else ""] if x)})
            books = []
            for z in self.zone_info.values():
                for r in z.get("rewards", []):
                    if r.get("book"):
                        key = f"{z['name']}|{r['what']}"
                        books.append({"key": key, "zone": z["name"], "act": z["act"], "what": r["what"],
                                      "weapon_set": bool(r.get("weapon_set")),
                                      "taken": key in self.prefs.get("rewards", []),
                                      "here": z["name"] == self.zone})
            # Weapon-set points go to a separate pool in game, so they don't advance the main plan.
            taken_books = sum(1 for b in books if b["taken"] and not b["weapon_set"])
            taken_ws = sum(1 for b in books if b["taken"] and b["weapon_set"])
            info = self.zone_info.get(self.zone)
            return {
                "character": self.character,
                "zone": self.zone,
                "zone_info": info,
                "zone_known": info is not None,
                "zones_seen": self.zones_seen,
                "steps": steps,
                "books": books,
                "later_books": self.campaign.get("later_books", []),
                "passives": self.build.get("passives", {}),
                "gear": self.build.get("gear", []),
                "points": {"from_level": max(level - 1, 0), "from_books": 2 * taken_books, "weapon_set": 2 * taken_ws,
                           "adjust": self.prefs.get("points_adjust", 0)},
                "events": list(self.events),
                "build_name": self.build.get("name"),
                "log_found": self.log_path.exists(),
                "last_item": self._item_view(),
                "resists": dict(zip(("values", "source"), self.res_totals())),
                "equipped": {k: (itemlib.parse(v)["name"] if v else "(empty)") for k, v in self.prefs.get("equipped", {}).items()},
            }

    def _item_view(self):
        if not self.last_item:
            return None
        it = self.last_item["item"]
        # re-score each time so a newly saved baseline shows immediately
        return {"name": it["name"], "base": it["base"], "rarity": it["rarity"], "class": it["class"],
                "slot": it["slot"], "level_req": it["level_req"], "t": self.last_item["t"],
                "verdict": self._verdict(it)}

    def action(self, a):
        with self.lock:
            kind, key = a.get("type"), a.get("key")
            if kind == "toggle_step":
                lst = self.prefs["done"]
            elif kind == "toggle_reward":
                lst = self.prefs["rewards"]
            elif kind == "wear_item":
                if not self.last_item or not self.last_item["item"]["slot"]:
                    raise ValueError("no item to wear")
                it = self.last_item["item"]
                slot = it["slot"]
                eq = self.prefs["equipped"]
                if slot == "Ring":  # fill an unsaved/empty ring slot first, else replace the weaker ring
                    free = [k for k in ("Ring", "Ring 2") if not eq.get(k)]
                    if free:
                        slot = free[0]
                    else:
                        w = self.build.get("item_weights", {})
                        slot = min(("Ring", "Ring 2"), key=lambda k: itemlib.score(itemlib.parse(eq[k])["stats"], w))
                eq[slot] = it["text"]
                self._save_prefs()
                return
            elif kind == "mark_empty":
                if not self.last_item or not self.last_item["item"]["slot"]:
                    raise ValueError("no item")
                slot = self.last_item["item"]["slot"]
                eq = self.prefs["equipped"]
                if slot == "Ring":  # the empty one is whichever ring slot isn't holding a ring
                    slot = "Ring 2" if eq.get("Ring") else "Ring"
                eq[slot] = ""
                self._save_prefs()
                return
            elif kind == "forget_slot":
                self.prefs["equipped"].pop(key, None)
                self._save_prefs()
                return
            elif kind == "set_resists":
                vals = a.get("values") or {}
                if vals:
                    self.prefs["resists"] = {k: int(vals.get(k, 0)) for k in itemlib.RES}
                else:
                    self.prefs.pop("resists", None)  # back to the estimate
                self._save_prefs()
                return
            elif kind == "adjust_points":
                self.prefs["points_adjust"] = int(self.prefs.get("points_adjust", 0)) + int(a.get("delta", 0))
                self._save_prefs()
                return
            else:
                raise ValueError("unknown action")
            lst.remove(key) if key in lst else lst.append(key)
            self._save_prefs()


def make_handler(app):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(WEB), **kw)

        def log_message(self, *a):
            pass

        def end_headers(self):
            # Never let the browser keep an old copy of the page after an update.
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def _json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/state":
                return self._json(app.state())
            if self.path in ("/tree.json", "/plan.json"):
                f = DATA / "tree" / ("tree.json" if self.path == "/tree.json" else f"{app.build_id}-plan.json")
                if not f.exists():
                    return self._json({"error": "run src/build_tree.py first"}, 404)
                body = f.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                return self.wfile.write(body)
            return super().do_GET()

        def do_POST(self):
            if self.path != "/action":
                return self._json({"error": "not found"}, 404)
            try:
                n = int(self.headers.get("Content-Length", 0))
                app.action(json.loads(self.rfile.read(n) or b"{}"))
                return self._json({"ok": True})
            except Exception as e:  # bad input from the page
                return self._json({"error": str(e)}, 400)
    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--log", default=str(DEFAULT_LOG))
    ap.add_argument("--build", default="ed-lich")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    app = Companion(args.log, args.build)
    threading.Thread(target=app.tail_forever, daemon=True).start()
    threading.Thread(target=app.clipboard_forever, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(app))
    print(f"poe2-companion on http://127.0.0.1:{args.port}  (log: {args.log})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
