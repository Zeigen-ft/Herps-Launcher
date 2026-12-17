"""Local immutable candidates, conservative rules, deterministic backtracking."""

import hashlib, json, os, re, tempfile
from pathlib import Path
from herps_launcher.javamods.graph import match

BRIDGES = {
    "cloth-config2": "Config",
    "fabric-api": "Registry + Events",
    "curios": "Slots",
    "lionfishapi": "Player + tick markers",
    "geckolib": "Rig",
    "player-animator": "Player",
    "architectury": "Events",
    "forge": "Registry",
    "neoforge": "Registry + Events",
    "cardinal-components-api": "Components",
}


def accepts(loader, v, rule):
    if isinstance(rule, list):
        return any(accepts(loader, v, r) for r in rule)
    if rule == "*":
        return True
    if re.fullmatch(r"=?[\w.+-]+", rule) and "*" not in rule:
        return v == rule.removeprefix("=")
    return match("fabric" if loader == "quilt" else loader, v, rule) is True


def resolve(roots, records, disabled=()):
    pool = {}
    for r in records:
        if r["id"] in disabled:
            continue
        versions = pool.setdefault(r["id"], {})
        if r["version"] in versions and r != versions[r["version"]]:
            raise ValueError("conflicting package " + r["id"])
        versions[r["version"]] = r
    budget = 10000

    def search(chosen):
        nonlocal budget
        budget -= 1
        if budget < 0 or len(chosen) > 256:
            raise RuntimeError("resolution budget")
        needs = {k: [] for k in roots}
        for k, r in chosen.items():
            for dep, rule in r.get("required", {}).items():
                needs.setdefault(dep, []).append((k, r.get("loader", "fabric"), rule))
        for k, r in chosen.items():
            if not all(
                accepts(loader, r["version"], rule) for _, loader, rule in needs[k]
            ):
                raise ValueError(f"conflict {k} {needs[k]}")
            for other, rule in r.get("breaks", {}).items():
                if other in chosen and accepts(
                    r.get("loader", "fabric"), chosen[other]["version"], rule
                ):
                    raise ValueError(f"{k} breaks {other}")
        for k, rules in needs.items():
            if k in chosen:
                continue
            why = f"missing or incompatible {k} {rules}"
            for v in sorted(
                pool.get(k, {}),
                key=lambda v: (tuple(map(int, re.findall(r"\d+", v))), v),
                reverse=True,
            ):
                if all(accepts(loader, v, rule) for _, loader, rule in rules):
                    try:
                        return search({**chosen, k: pool[k][v]})
                    except ValueError as e:
                        why = str(e)
            raise ValueError(why)
        order = []
        edges = []

        def visit(k, path):
            if k in path:
                raise ValueError("cycle " + " -> ".join(path + [k]))
            if k in order:
                return
            for child in sorted(chosen[k].get("required", {})):
                edges.append([k, child])
                visit(child, path + [k])
            order.append(k)

        for k in roots:
            visit(k, [])
        return dict(
            order=order,
            edges=edges,
            versions={k: v["version"] for k, v in chosen.items()},
            bridges={k: BRIDGES[k] for k in chosen if k in BRIDGES},
        )

    return search({})


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Store:
    """Single writer. Only changes the private cache's activation receipt."""

    def __init__(self, root):
        self.root = Path(root)

    def cache(self, data, expected):
        if digest(data) != expected:
            raise ValueError("checksum")
        atomic(self.root / expected, data)

    def activate(self, plan, pins):
        selected = {}
        for k in plan["order"]:
            v = plan["versions"][k]
            h = pins[k, v]
            if (
                not re.fullmatch("[0-9a-f]{64}", h)
                or digest((self.root / h).read_bytes()) != h
            ):
                raise ValueError("cache integrity")
            selected[k] = [v, h]
        path = self.root / "active.json"
        old = json.loads(path.read_bytes()) if path.exists() else {}
        atomic(path, json.dumps(selected, sort_keys=True).encode())
        return old

    def restore(self, receipt):
        return self.activate(
            dict(order=list(receipt), versions={k: v for k, (v, h) in receipt.items()}),
            {(k, v): h for k, (v, h) in receipt.items()},
        )
