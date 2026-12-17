"""Local source evidence. No downloaded libraries or inferred target pins."""
import re

from ..core import GAME
from .metadata import version_matches
from .models import Diagnostic

RUNTIMES = {"fabricloader", "fabric-loader", "forge", "neoforge", "quilt_loader",
            "quiltloader", "quilt-loader", "java", "javafml"}


def match(loader, version, expression):
    if isinstance(expression, list):
        results = [match(loader, version, part) for part in expression]
        return True if True in results else None if None in results else False
    if not expression or len(expression) > 2048 or len(version) > 2048:
        return None
    expression = expression.strip()
    if not expression:
        return None
    if expression == "*":
        return True
    if loader in ("forge", "neoforge"):
        if not expression.startswith(("[", "(")):
            return None
        parts = re.split(r"(?<=[)\]])\s*,\s*(?=[\[(])", expression)
        if len(parts) > 1:
            return match(loader, version, parts)
        # Maven treats + as part of the version, not disposable build metadata.
        if re.fullmatch(r"[0-9.]+\+[0-9.]+", version):
            suffix = "+" + version.split("+")[1]
            bounds = [v.strip() for v in expression[1:-1].split(",") if v.strip()]
            if bounds and all(v.endswith(suffix) for v in bounds):
                return version_matches(version.removesuffix(suffix), expression.replace(suffix, ""))
        if expression == f"[{version}]":
            return True
        return version_matches(version, expression)
    if loader == "fabric":
        # SemVer build metadata has no precedence.
        if "||" in expression:
            return match(loader, version, expression.split("||"))
        version = version.split("+")[0]
        tests = []
        for token in re.sub(r"([<>=~^])\s+", r"\1", expression).split():
            if token == version or token == "=" + version:
                tests.append(True)
                continue
            token = token.split("+")[0]
            compatible = re.fullmatch(r"([~^])(\d+(?:\.\d+)*)", token)
            if compatible:
                parts = compatible[2].split(".")
                count = 1 if compatible[1] == "^" else 2
                tests.append(version_matches(version, f">={compatible[2]}"))
                token = ".".join(parts[:count]) + ".*"
            if token.startswith(("[", "(")) or not token:
                return None
            if re.fullmatch(r"(?:[<>]=?|=)?[0-9]+(?:\.[0-9]+)*", token) and "-" in version:
                # A numeric release sorts after its prerelease.
                base = version.partition("-")[0]
                release = token.lstrip("<>=")
                if version_matches(base, release) is True:
                    tests.append(token.startswith("<"))
                    continue
                tests.append(version_matches(base, token))
            else:
                tests.append(version_matches(version, token))
        return False if False in tests else None if not tests or None in tests else True
    return None


def resolve(root, available, side, *, missing=None, runtime=None):
    """Return grouped evidence plus blocking diagnostics for one source side."""
    if side not in ("client", "server"):
        raise ValueError("Expected client or server")
    runtime = {"minecraft": GAME, **(runtime or {})}
    nodes = {**available, root.mod_id: root}
    pending = list(nodes.values())
    while pending:
        for child in pending.pop().nested:
            if not child.mod_id:
                continue
            if child.mod_id in nodes:
                raise ValueError(f"Duplicate nested dependency ID: {child.mod_id}")
            nodes[child.mod_id] = child
            pending.append(child)
    providers = {}
    for node in nodes.values():
        if node.side not in ("both", side):
            continue
        for alias in [node.mod_id, *node.raw.get("provides", [])]:
            providers.setdefault(alias, {})[node.mod_id] = node
    groups = {key: [] for key in ("missing", "conflicting", "cyclic", "optional",
                                    "unresolved", "recommended", "resolved", "excluded", "ambiguous")}
    diagnostics = []

    def record(group, message, code=None):
        groups[group].append(message)
        if code:
            diagnostics.append(Diagnostic(code, f"{side}: {message}"))

    if root.side not in ("both", side):
        record("excluded", f"{root.mod_id} is {root.side} only")
        return groups, diagnostics

    visited, active = set(), set()
    stack = [(root, False)]
    while stack:
        node, leaving = stack.pop()
        key = node.mod_id
        if leaving:
            active.remove(key)
            continue
        if key in visited:
            continue
        visited.add(key)
        active.add(key)
        stack.append((node, True))
        if node is not root:
            diagnostics.extend(Diagnostic(d.code, f"Dependency {key}: {d.message}") for d in node.diagnostics)
            if node.class_count:
                record("unresolved", f"{key} requires Java code", "unsupported_feature")
        if not node.plugin and "minecraft" not in node.required_dependencies:
            record("unresolved", f"{key}: No required Minecraft version constraint was provided", "insufficient_evidence")
        if node.plugin:
            for library in node.plugin.get("libraries", []):
                record("unresolved", f"{key} → Maven library {library} requires Java", "unsupported_feature")
        for child in node.nested:
            if child.mod_id and child.side in ("both", side):
                stack.append((child, False))
            elif not child.mod_id:
                record("unresolved", f"{key}: unreadable nested archive {child.sha256}", "insufficient_evidence")
        for rule in node.rules:
            dep, kind, spec = rule["id"], rule["kind"], rule["version"]
            label = f"{key} → {dep} {spec} ({kind})"
            if rule["side"] not in ("both", side):
                record("excluded", label)
                continue
            negative = kind in ("incompatible", "breaks", "discouraged", "conflicts")
            soft = kind in ("suggests", "recommends", "discouraged", "conflicts")
            if kind != "required" and not negative:
                record("optional", label)
            if dep in RUNTIMES and dep not in runtime and not node.plugin:
                record("unresolved", label + " has no working Java bridge",
                       "unsupported_feature" if kind == "required" else None)
                continue
            choices = providers.get(dep, {})
            candidate = next(iter(choices.values()), nodes.get(dep))
            if dep in runtime and not node.plugin:
                version = runtime[dep]
            elif len(choices) > 1:
                record("ambiguous", label + " · providers " + ", ".join(sorted(choices)),
                       "ambiguous_provider" if not soft else None)
                continue
            elif not candidate or candidate.side not in ("both", side):
                if kind == "required":
                    if candidate:
                        record("conflicting", label + f" is {candidate.side} only", "wrong_side")
                    else:
                        if missing is not None:
                            missing.add(dep)
                        record("missing", label + " is absent", "missing_dependency")
                continue
            else:
                version = candidate.version
                if candidate.loader != node.loader and not (candidate.plugin and node.plugin):
                    record("conflicting", label + f" uses {candidate.loader}", "loader_conflict" if kind == "required" else None)
                    continue
                if not negative:
                    if candidate.mod_id in active:
                        record("cyclic", label + " creates a dependency cycle", "dependency_cycle")
                    else:
                        stack.append((candidate, False))
            label += f" · found {version}"
            if (node.loader in ("forge", "neoforge") and isinstance(spec, str)
                    and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+_.-]*", spec)):
                record("recommended", label + " · bare Maven version")
                if not negative:
                    continue
            result = match(node.loader, version, spec)
            if result is None:
                record("unresolved", label, None if soft else "insufficient_evidence")
            elif result == negative:
                record("conflicting", label, None if soft else "dependency_conflict" if negative else "version_mismatch")
            else:
                record("resolved", label)
    return groups, diagnostics
