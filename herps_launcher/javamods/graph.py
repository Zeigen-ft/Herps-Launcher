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
    if expression == "*":
        return True
    if loader in ("forge", "neoforge"):
        if not expression.startswith(("[", "(")):
            return None
        parts = re.split(r"(?<=[)\]])\s*,\s*(?=[\[(])", expression)
        if len(parts) > 1:
            return match(loader, version, parts)
        if expression == f"[{version}]":
            return True
        return version_matches(version, expression)
    if loader == "fabric":
        # SemVer build metadata has no precedence.
        if "||" in expression:
            return match(loader, version, expression.split("||"))
        version = version.split("+")[0]
        tests = []
        for token in expression.split():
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
            tests.append(version_matches(version, token))
        return False if False in tests else None if not tests or None in tests else True
    return None


def resolve(root, available, side):
    """Return grouped evidence plus blocking diagnostics for one source side."""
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
    groups = {key: [] for key in ("missing", "conflicting", "cyclic", "optional",
                                    "unresolved", "recommended", "resolved", "excluded")}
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
            if dep in RUNTIMES and not node.plugin:
                record("unresolved", label + " has no working Java bridge",
                       "unsupported_feature" if kind == "required" else None)
                continue
            candidate = nodes.get(dep)
            if dep == "minecraft" and not node.plugin:
                version = GAME
            elif not candidate or candidate.side not in ("both", side):
                if kind == "required":
                    if candidate:
                        record("conflicting", label + f" is {candidate.side} only", "wrong_side")
                    else:
                        record("missing", label + " is absent", "missing_dependency")
                continue
            else:
                version = candidate.version
                if candidate.loader != node.loader and not (candidate.plugin and node.plugin):
                    record("unresolved", label + f" uses {candidate.loader}", "insufficient_evidence" if kind == "required" else None)
                    continue
                if not negative:
                    if dep in active:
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
