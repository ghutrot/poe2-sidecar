# poe2-sidecar

**Built for one build: Essence Drain + Contagion Lich (Witch), Path of Exile 2 patch 1.0**, following the [ConquestCapped 1.0 guide](https://conquestcapped.com/guides/path-of-exile-2/essence-drain-lich-build/) with support gems from the [Mobalytics 1.0 starter guide](https://mobalytics.gg/poe-2/builds/chaos-dot-lich-starter-deadrabbit). The passive tree path, gem steps, item scoring, endgame gear targets and loot filter highlights are all for that build. Playing something else? The zone notes, log tracking and item comparison still work, but you'd need your own build file (see "Other builds" below).

> **Made entirely by AI.** All code, data files and docs here were written by AI (Anthropic's Claude, in Claude Code, with design advice from OpenAI Codex, xAI Grok and Google Antigravity). The repo owner takes no credit for it; they asked for it and shared it. Review it before you rely on it.
>
> **Not a fork, but not an original idea either.** No code was copied from another project, but the ideas come from existing community tools (see "Ideas borrowed from" below). It *uses data* from the sources listed under Credits.

A second-monitor helper for **Path of Exile 2 (1.0)** on Linux. It watches the game's own log file and your clipboard, and shows live, on a page you keep open next to the game:

- **Where you are** (zone, act, level) and what to do in that zone
- **Build steps**: which gems and supports to get, unlocked by your level and the zones you've reached
- **Passive tree**: the real 1.0 tree with your next points highlighted (attribute points in blue)
- **+2 passive point books** to pick up, with a reminder in the right zone
- **Item checker**: hover an item in game, press **Ctrl+C**, and get UPGRADE / SIDEGRADE / KEEP CURRENT / KEEP FOR LATER against what you're wearing, with every stat you gain and lose, resistances counted against your totals and the 75% cap, and how close the item is to the build's endgame target
- An optional **loot filter**: NeverSink's filter with build highlights on top

It is **observational only**: it reads `Client.txt` and text you copy. It never sends input to the game and never reads game memory. Not affiliated with or endorsed by Grinding Gear Games.


## Requirements
- Linux with Wayland (developed on Arch/Omarchy + Hyprland), PoE2 through Steam/Proton
- Python 3.11+ and PyYAML (`sudo pacman -S python-yaml`, or `pip install pyyaml`)
- Chromium (the panel opens as an app window) and `wl-clipboard` (for the item checker)

## Run
```
git clone https://github.com/ghutrot/poe2-sidecar.git
cd poe2-sidecar
bin/poe2-sidecar              # start the server and open the panel
bin/poe2-sidecar restart      # after updating
bin/poe2-sidecar stop
```
The server listens on `127.0.0.1:8765` only. If your game log isn't at the default Steam path, run the server yourself:
`python3 src/companion.py --log "/path/to/Path of Exile 2/logs/Client.txt"`.

Your ticks, saved gear and resistances are stored per character in `~/.local/state/poe2-companion/` (the tool's original working name).

### Put the panel on your second monitor (Hyprland, optional)
Chromium app windows for 127.0.0.1 get the class `chrome-127.0.0.1__-Default`. With Omarchy's Lua config:
```lua
o.window("^chrome-127\\.0\\.0\\.1__-Default$", { workspace = "11 silent" })  -- your second monitor's workspace
```

## Using it
- **Build steps** can't be seen in the log (it has no gem or item events), so click **Done** or click a step when you've done it.
- **Item checker**: copy each item you're wearing once and click **I'm wearing this** (or **slot is empty**). Then Ctrl+C anything you find. Enter your real resistances from the Character screen for exact verdicts.
- **Passive points**: level − 1, plus books you tick. If it doesn't match the game, use **+/−**.

## Updating data
- **Passive tree** (after a GGG tree update): download `data.json` from [grindinggear/poe2-skilltree-export](https://github.com/grindinggear/poe2-skilltree-export), then `python3 src/build_tree.py data.json --commit <sha>`.
- **Loot filter**: download a filter from [NeverSink's PoE2 filter](https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2), then
  `python3 src/make_filter.py "NeverSink's filter 2 - 1-REGULAR.filter"`. It is written to the game's filter folder in the Proton prefix; pick it in Options → UI.
- Facts in `data/campaign.yaml` carry a source and `verified_1_0`; unverified ones show a warning on the panel.

## Other builds
Everything build-specific lives in `data/builds/ed-lich.yaml`: gem steps (`steps`), passive notables in order (`passives.milestones`), item stat weights (`item_weights`) and endgame targets per slot (`targets`). Copy it, edit it for your build, then run `python3 src/companion.py --build <your-file-name>` and `python3 src/build_tree.py data.json --build <your-file-name>` to plan its tree. The loot filter highlights are in `data/filter/lich-leveling.filter`.

## Tests
`python3 -m unittest tests/test_companion.py`

## Ideas borrowed from
This project copies no code, but every main idea already existed in community tools, which were studied while designing it:
- **Leveling guides that follow you by reading `Client.txt`**: [Exile Leveling](https://github.com/HeartofPhos/exile-leveling) (PoE1), [Piety](https://github.com/sethryder/piety), [XileHUD](https://github.com/XileHUD/poe_overlay), [Lechkolion's poe2-leveling-overlay](https://github.com/Lechkolion/poe2-leveling-overlay), [fb3k's poe2-leveling-companion](https://github.com/fb3k/poe2-leveling-companion) and [Lailloken's Exile-UI](https://github.com/Lailloken/Exile-UI).
- **Passive tree progression from a build plan**: [Path of Building](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) and Piety's tree view.
- **Checking items with Ctrl+C**: price checkers such as [Exiled Exchange 2](https://github.com/Kvan7/Exiled-Exchange-2) and Awakened PoE Trade before it.
- **Build-specific loot filter highlights**: [NeverSink's filter](https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2) and FilterBlade.

If you want a polished, maintained tool, use those. This is a small AI-made experiment.

## Credits
- Passive tree data: Grinding Gear Games' official [poe2-skilltree-export](https://github.com/grindinggear/poe2-skilltree-export) (1.0.0 preview).
- Build and leveling plan: [ConquestCapped](https://conquestcapped.com/guides/path-of-exile-2/essence-drain-lich-build/) and [Mobalytics](https://mobalytics.gg/poe-2/builds/chaos-dot-lich-starter-deadrabbit) 1.0 guides. The passive path is a shortest route through the guide's notables, not the author's exact tree.
- Loot filter base: [NeverSink](https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2) (not included; downloaded by you).

Path of Exile is a trademark of Grinding Gear Games. This project is unofficial.

## License
MIT. See `LICENSE`.
