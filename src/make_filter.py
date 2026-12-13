#!/usr/bin/env python3
"""Combine our Lich leveling blocks with a NeverSink PoE2 filter and install it.

Usage: python3 src/make_filter.py "<path to NeverSink's filter 2 - 1-REGULAR.filter>" [--name NAME]
Writes "<NAME>.filter" into PoE2's Documents folder inside the Steam/Proton prefix.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILTER_DIR = (Path.home() / ".local/share/Steam/steamapps/compatdata/2694490/pfx/drive_c/users/steamuser"
              / "Documents/My Games/Path of Exile 2")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("neversink")
    ap.add_argument("--name", default="Lich - NeverSink Regular")
    a = ap.parse_args()
    base = Path(a.neversink).read_text(encoding="utf-8-sig")
    if "NeverSink" not in base[:500]:
        raise SystemExit("That doesn't look like a NeverSink filter")
    ours = (ROOT / "data/filter/lich-leveling.filter").read_text()
    out = FILTER_DIR / f"{a.name}.filter"
    out.write_text(ours + "\n" + base, encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
