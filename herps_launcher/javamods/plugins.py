"""Read only the scalar, mapping and sequence subset of plugin YAML."""
import re

import yaml

from .models import Diagnostic


class DescriptorLoader(yaml.BaseLoader):
    depth = nodes = 0

    def compose_node(self, parent, index):
        event = self.peek_event()
        self.nodes += 1
        if (self.depth >= 32 or self.nodes > 10000 or event.anchor or
                getattr(event, "tag", None) or isinstance(event, yaml.AliasEvent)):
            raise ValueError("Unsupported YAML tag, alias, anchor or complexity")
        self.depth += 1
        node = super().compose_node(parent, index)
        self.depth -= 1
        return node

    def construct_mapping(self, node, deep=False):
        result = {}
        seen = set()
        for key, value in node.value:
            if not isinstance(key, yaml.ScalarNode) or key.value in ("", "<<") or key.value.casefold() in seen:
                raise ValueError("Invalid or duplicate YAML key")
            seen.add(key.value.casefold())
            result[key.value] = self.construct_object(value, deep=True)
        return result


def identifier(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name):
        raise ValueError("Invalid plugin identifier")
    return name.casefold()


def read_plugin(data, key, result):
    if len(data) > 1 << 20:
        raise ValueError("Plugin descriptor exceeds 1 MiB")
    try:
        doc = yaml.load(data.decode("utf-8-sig"), Loader=DescriptorLoader)
    except yaml.YAMLError as exc:
        raise ValueError(f"Malformed plugin YAML: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValueError("Expected plugin mapping")
    result.loader = "paper" if key == "paper-plugin.yml" else "bukkit"
    result.side = "server"
    result.name = doc.get("name")
    result.mod_id = identifier(result.name)
    for field in ("version", "main"):
        if not isinstance(doc.get(field), str) or not doc[field].strip():
            raise ValueError(f"Missing plugin {field}")
    result.version = doc["version"]
    result.raw[key] = doc
    result.plugin = {k: doc.get(k, {}) for k in ("commands", "permissions")}
    if not all(isinstance(v, dict) for v in result.plugin.values()):
        raise ValueError("Commands and permissions must be mappings")
    for field in ("api-version", "load", "main", "bootstrapper", "loader"):
        value = doc.get(field, "")
        if not isinstance(value, str):
            raise ValueError(f"Invalid {field}")
        result.plugin[field] = value

    seen = set()

    def add(name, required, phase, order):
        dep = identifier(name)
        if (phase, dep) in seen:
            raise ValueError(f"Duplicate plugin dependency {name}")
        seen.add((phase, dep))
        result.rules.append(dict(id=dep, kind="required" if required else "optional",
                                 version="*", side="server", phase=phase, order=order))
        if required:
            result.required_dependencies[dep] = "*"

    for field in ("depend", "softdepend", "loadbefore"):
        values = doc.get(field, [])
        if not isinstance(values, list):
            raise ValueError(f"Invalid {field}")
        for name in values:
            add(name, field == "depend", "server", "BEFORE" if field == "loadbefore" else "AFTER")
    phases = doc.get("dependencies", {})
    if not isinstance(phases, dict):
        raise ValueError("Invalid plugin dependencies")
    for phase, entries in phases.items():
        if phase not in ("bootstrap", "server") or not isinstance(entries, dict):
            raise ValueError("Invalid Paper dependency phase")
        for name, options in entries.items():
            if not isinstance(options, dict):
                raise ValueError("Expected Paper dependency options")
            required = options.get("required", "true")
            order = options.get("load", "OMIT")
            if required not in ("true", "false") or order not in ("OMIT", "BEFORE", "AFTER"):
                raise ValueError("Invalid Paper dependency flags")
            add(name, required == "true", phase, order)
    result.diagnostics.append(Diagnostic("unsupported_feature", "Analysis only. No plugin adapter for Java events, commands or permissions."))
