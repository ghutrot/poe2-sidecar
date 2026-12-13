# poe2-companion design

Decided 2026-12-13 by claude after consulting codex, grok and antigravity (each given the same data, no web access).
All three agreed on the simple stack below; codex's first proposal (FastAPI, Svelte, PixiJS, SQLite) was dropped as too heavy.

## Constraints
- Observational only: read `Client.txt`, the clipboard (user presses Ctrl+C on an item), and screenshots the user asks for. Never send input to the game or read its memory.
- Game on DP-1 (4K). The companion window lives on DP-2 (1440p).
- PoE2 1.0 gets daily hotfixes: data must be cheap to update, and every fact records its source and whether it was verified in 1.0.

## Stack
- One Python 3.14 process (`src/companion.py`), stdlib `ThreadingHTTPServer` on 127.0.0.1:8765. PyYAML for data files.
- One static page (`src/web/`: plain HTML, CSS, JS). It polls `GET /state` every 500 ms and sends actions with `POST /action`.
- Opened as a Chromium `--app` window that a Hyprland rule places on DP-2.
- Passive tree (MVP 2): Canvas 2D drawn from GGG's official `data.json` (grindinggear/poe2-skilltree-export, commit "1.0.0 preview"). Plain circles and lines, no sprites.

## Inputs
| Input | Gives | Notes |
|---|---|---|
| `Client.txt` | zone (`[SCENE] Set Source [X]`), level (`: Name (Class) is now level N`), deaths | Ignore `(null)`/`(unknown)` scenes and all chat (`#`, `$`, `&`, `%`, `@`, `name:` lines). Handle truncation and restarts. |
| Clipboard (MVP 4) | full text of an item | `wl-paste --watch`; only parse text that looks like a PoE item. Never store anything else. |
| User clicks | rewards taken, build steps done, point corrections | The game is the source of truth; the panel offers Undo and Resync. |

## Data files (`data/`)
- `campaign.yaml`: zones by act, what to do there, permanent rewards (+2 point books, spirit, resists, life). Shared by any build. Each fact carries `src` and `verified_1_0`.
- `builds/ed-lich.yaml`: the build plan. Gem steps, passive milestones, gear priorities. A step fires only when **all** its conditions hold (e.g. level 6 **and** Rust King zone reached), never on any one of them (codex).
- `tree/` (MVP 2): pinned GGG `data.json` plus the generated passive order.
- Character state is runtime data in `~/.local/state/poe2-companion/`, not in git.

## Passive order (MVP 2)
1. Decode the guide's Act 4 PoB (base64url + zlib, then XML) to get the allocated node hashes.
2. Restrict GGG's graph to those nodes plus the Witch start (antigravity and codex; grok's weighted routing could add silent refunds).
3. Multi-source BFS from the allocated set to each milestone notable in guide order (Raw Power, Potent Incantation, Practiced Signs, Pure Energy, Heavy Buffer, Principal Infusion, Lingering Horror, Melding, Mana Blessing, Dampening Shield, Void). Break ties toward the next targets.
4. Check that each prefix stays connected. Flag unreachable notables for a manual override.
5. Save the ordered hash list as a reviewable artifact. The page highlights the next 3.

## Passive points
Level gives `level - 1` points. +2 books come from quests, so they are a checklist: entering the zone shows a reminder and the user ticks it. Never infer that a book was used just from entering the zone (codex). Sources disagree on whether some books give normal or weapon-set points; the checklist shows what the source says and flags it.

## Item verdicts (MVP 4)
Deterministic rules, no DPS simulation, no LLM math. Compare against the equipped item pasted once per slot (or a slot marked empty). Weights in the build YAML: +levels to chaos/spell skills > chaos DoT/spell damage > ES and recharge.

Resistances are scored per element on what the swap does to the user's totals (entered from the Character screen, else estimated from saved gear + quest rewards): change below the 75% cap is worth `res_uncapped`, above it `res_overcap`. The panel lists gains and losses separately.

Each slot also has an endgame target (`targets` in the build YAML, from the guide's gear priorities). The panel shows which target mods the new and worn items each have. Items whose level requirement is too high but that fit the target become KEEP FOR LATER; guide endgame picks (Prism of Belief, Chiming Staff base) are always flagged to keep.

Verdicts: UPGRADE / SIDEGRADE / KEEP CURRENT / KEEP FOR LATER / NO BASELINE / NOT SCORED. No "vendor it" advice.

## Who does what
- local-llm (Qwen via Strata): drafts YAML diffs from pasted guide or patch text.
- Frontier model (claude/codex): checks references, tree connectivity, and fixtures before merging.
- human: settles guide conflicts (e.g. Lich ascendancy order: Soulless Form vs Eldritch Empowerment first).

## First-hour risk tests
1. Clipboard: copy five items in game and check `wl-paste --watch` sees them (XWayland bridge).
2. Log: change zones, relog, restart the game, and replay captured lines through the parser.
3. Tree: every Act 4 PoB hash resolves in `data.json`; every generated prefix is connected.
4. Points: compare the panel with the in-game count before and after a level-up and a book.
5. Route: record the real 1.0 Act 1 zone order and rewards from the log as the user plays.

## MVP order
1. Log watcher + zone/quest panel + gem steps by level and zone + book checklist + recent events. **(building now)**
2. Passive tree with next nodes.
3. Fuller gem/support plan.
4. Ctrl+C item verdicts.
