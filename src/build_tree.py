#!/usr/bin/env python3
"""Build the passive plan from GGG's official tree export.

Usage: python3 src/build_tree.py /path/to/data.json [--build ed-lich] [--commit SHA]

Writes:
  data/tree/tree.json        compact tree for drawing (main tree only, no ascendancies)
  data/tree/<build>-plan.json ordered list of nodes to allocate

Method (docs/design.md): from the class start, multi-source BFS from everything
allocated so far to the next milestone notable, in guide order. The guide gives
no PoB code, so the route is the shortest connection, not the guide author's
exact small nodes. Ties break toward the following milestone.
"""
import argparse
import json
from collections import deque
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def clean(stat):
    """GGG markup: [Spell] -> Spell, [EnergyShield|Energy Shield] -> Energy Shield."""
    return re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", stat)


def load_graph(data):
    nodes = data["nodes"]
    starts = {k for k, v in nodes.items() if "classStartIndex" in v}
    usable = {
        k for k, v in nodes.items()
        if k != "root" and "x" in v and not v.get("ascendancyId")
        and not v.get("isMastery") and not v.get("isMultipleChoiceOption")
    }
    adj = {k: set() for k in usable}
    for k in usable:
        for o in nodes[k].get("out", []) + nodes[k].get("in", []):
            if o in usable:
                adj[k].add(o)
                adj[o].add(k)
    return nodes, starts, usable, adj


def bfs_path(adj, sources, target, blocked):
    """Shortest path from any source to target, not passing through blocked nodes."""
    prev = {s: None for s in sources}
    q = deque(sources)
    while q:
        cur = q.popleft()
        if cur == target:
            path = []
            while prev[cur] is not None:
                path.append(cur)
                cur = prev[cur]
            return path[::-1]
        for nb in sorted(adj[cur]):
            if nb not in prev and (nb not in blocked or nb == target):
                prev[nb] = cur
                q.append(nb)
    return None


def dist_from(adj, src, blocked):
    d = {src: 0}
    q = deque([src])
    while q:
        cur = q.popleft()
        for nb in adj[cur]:
            if nb not in d and nb not in blocked:
                d[nb] = d[cur] + 1
                q.append(nb)
    return d


def plan(data, class_name, milestones):
    nodes, starts, usable, adj = load_graph(data)
    cls_index = next(i for i, c in enumerate(data["classes"]) if c["name"] == class_name)
    start = next(k for k in starts if cls_index in nodes[k]["classStartIndex"])
    blocked = starts - {start}  # cannot path through other classes' starts
    by_name = {}
    for k in usable:
        by_name.setdefault(nodes[k].get("name"), []).append(k)

    allocated, order, problems = {start}, [], []
    targets = []
    for m in milestones:
        ids = [k for k in by_name.get(m, []) if nodes[k].get("isNotable")]
        if len(ids) != 1:
            problems.append(f"{m}: found {len(ids)} notables with that name")
            continue
        targets.append((m, ids[0]))

    for i, (name, tid) in enumerate(targets):
        if tid in allocated:
            continue
        path = bfs_path(adj, sorted(allocated), tid, blocked)
        if path is None:
            problems.append(f"{name}: unreachable")
            continue
        # Tie-break: prefer an equally short path that ends nearer the next milestone.
        if i + 1 < len(targets):
            nxt = dist_from(adj, targets[i + 1][1], blocked)
            best = path
            for alt_src in sorted(allocated):
                alt = bfs_path(adj, [alt_src], tid, blocked)
                if alt and len(alt) == len(best) and \
                        sum(nxt.get(n, 999) for n in alt) < sum(nxt.get(n, 999) for n in best):
                    best = alt
            path = best
        for n in path:
            allocated.add(n)
            v = nodes[n]
            order.append({
                "id": n, "name": v.get("name", ""), "stats": [clean(x) for x in v.get("stats", [])],
                "notable": bool(v.get("isNotable")), "keystone": bool(v.get("isKeystone")),
                "attribute": bool(v.get("isGenericAttribute")), "toward": name,
            })
    return start, order, problems


def compact_tree(data):
    nodes, starts, usable, adj = load_graph(data)
    out = {}
    for k in usable:
        v = nodes[k]
        out[k] = {"x": round(v["x"]), "y": round(v["y"]), "n": v.get("name", ""),
                  "t": "k" if v.get("isKeystone") else "n" if v.get("isNotable") else
                       "s" if k in starts else "j" if v.get("isJewelSocket") else
                       "a" if v.get("isGenericAttribute") else "",
                  "st": [clean(x) for x in v.get("stats", [])]}
    edges = sorted({tuple(sorted((a, b))) for a in adj for b in adj[a]})
    return {"nodes": out, "edges": edges}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_json")
    ap.add_argument("--build", default="ed-lich")
    ap.add_argument("--commit", default="unknown")
    a = ap.parse_args()
    data = json.loads(Path(a.data_json).read_text())
    build = yaml.safe_load((ROOT / "data/builds" / f"{a.build}.yaml").read_text())
    milestones = [m["notable"] for m in build["passives"]["milestones"]]
    start, order, problems = plan(data, build["class"], milestones)

    outdir = ROOT / "data/tree"
    outdir.mkdir(parents=True, exist_ok=True)
    tree = compact_tree(data)
    tree["source"] = {"repo": "grindinggear/poe2-skilltree-export", "commit": a.commit}
    (outdir / "tree.json").write_text(json.dumps(tree, separators=(",", ":")))
    (outdir / f"{a.build}-plan.json").write_text(json.dumps({
        "source": tree["source"], "class": build["class"], "start": start,
        "method": "shortest path between guide notables (no guide PoB available)",
        "problems": problems, "order": order}, indent=1))
    print(f"{len(order)} points planned, problems: {problems or 'none'}")
    for i, o in enumerate(order, 1):
        if o["notable"]:
            print(f"  point {i}: {o['name']}")


if __name__ == "__main__":
    main()
