"""Default multi-language plugin backed by lizard.

lizard gives per-function cyclomatic complexity, NLOC and line ranges across many
languages, and class-qualifies method names as ``Class::method`` where it can. We use
that qualifier as the cohesion container; free functions fall back to file scope
(container == "").

Java records are read as classes first (`java_records_as_classes`). lizard 1.23.0 returns
NO functions for a record that declares a method returning the record's own type
(`Person with(...)`, `static Range of(...)`) and drops a compact constructor, without an
error, so every change to such a file scored 0 and could never fail the gate. lizard 1.26
reads records itself; the rewrite is harmless there and keeps every version measuring the
same thing.
"""
from __future__ import annotations

import re

import lizard

from .cognitive import cognitive_complexity
from .units import LanguagePlugin, Unit, register


def _container(name: str) -> tuple[str, str]:
    """"Owner::addOwner" -> ("Owner", "addOwner"); "helper" -> ("", "helper")."""
    if "::" in name:
        head, _, tail = name.rpartition("::")
        return head, tail
    return "", name


_RECORD = re.compile(r"\brecord\s+(\w+)\s*(<[^>{]*>)?\s*\(")


def java_records_as_classes(src: str) -> str:
    """Each `record Name<T>(components)` header as `class Name<T>`, the components blanked
    to spaces with their newlines kept, so lizard parses the record's body and no line
    number moves. A parenthesis inside a component (an annotation's arguments) is balanced
    over. A source with no record comes back unchanged."""
    if "record" not in src:
        return src
    out, pos = [], 0
    for m in _RECORD.finditer(src):
        if m.start() < pos:
            continue
        depth, i = 1, m.end()
        while i < len(src) and depth:
            depth += {"(": 1, ")": -1}.get(src[i], 0)
            i += 1
        out.append(src[pos:m.start()])
        out.append(f"class {m.group(1)}{m.group(2) or ''} " + re.sub(r"[^\n]", " ", src[m.end():i]) + " ")
        pos = i
    out.append(src[pos:])
    return "".join(out)


class LizardPlugin(LanguagePlugin):
    name = "lizard"
    extensions = ()      # registered as the default fallback for every known extension

    def parse(self, blob: bytes, path: str) -> list[Unit]:
        src = blob.decode("utf-8", errors="replace")
        parsed = java_records_as_classes(src) if path.lower().endswith(".java") else src
        try:
            info = lizard.analyze_file.analyze_source_code(path, parsed)
        except Exception:
            return []
        lines = src.split("\n")
        ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
        units: list[Unit] = []
        for f in info.function_list:
            container, _short = _container(f.name)
            body = "\n".join(lines[f.start_line - 1:f.end_line])   # signature + body span
            units.append(Unit(
                name=f.name,
                container=container,
                start_line=f.start_line,
                end_line=f.end_line,
                cc=f.cyclomatic_complexity,
                nloc=f.nloc,
                cognitive=cognitive_complexity(body, ext),
            ))
        return units


register(LizardPlugin(), default=True)
