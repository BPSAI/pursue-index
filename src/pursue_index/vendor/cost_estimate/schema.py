"""A small interpreter for ``cost-record.schema.json``: the schema *is* the validator (EST.1c).

Stdlib only; vendored byte-identical with the rest of this package (see
``docs/cost-estimate/spec.md``). It implements exactly the JSON Schema keywords the record schema
uses and **refuses to load a schema that uses any other**, so the schema cannot grow past the
interpreter silently. :func:`packaged` loads the schema that ships beside this file, once.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from functools import lru_cache
from importlib import resources
from typing import Any

SCHEMA_FILE = "cost-record.schema.json"
# Annotations: carry no constraint, so ignoring them cannot change a verdict.
_ANNOTATIONS = frozenset({"$schema", "$id", "title", "description"})
_KEYWORDS = _ANNOTATIONS | {
    "type",
    "const",
    "enum",
    "pattern",
    "minimum",
    "required",
    "properties",
    "additionalProperties",
    "if",
    "then",
}
_TYPES = frozenset({"string", "number", "integer", "object", "null", "boolean"})


class SchemaError(ValueError):
    """A schema this interpreter cannot honour; the message says what, why, fix and bypass."""


def _refuse(what: str, why: str, fix: str) -> SchemaError:
    return SchemaError(
        f"{what}. Why: {why}. Fix: {fix}. Bypass: none -- a schema that is only partly "
        "enforced would let a consumer accept a record another rejects; do not skip the check."
    )


def _check_keywords(node: Any, path: str) -> None:
    if not isinstance(node, dict):
        raise _refuse(
            f"schema node {path} is {type(node).__name__}, not an object",
            "every subschema here is a JSON object",
            "repair the schema file",
        )
    for key, value in node.items():
        if key not in _KEYWORDS:
            raise _refuse(
                f"schema keyword {key!r} at {path} is not implemented",
                "the interpreter would ignore it, so validate() would accept records the "
                "schema rejects",
                f"implement {key!r} in cost_estimate/schema.py (with parity tests) before "
                "using it in the schema, or remove it",
            )
        if key == "additionalProperties" and value is not False:
            raise _refuse(
                f"`additionalProperties` at {path} is {value!r}; only false is implemented",
                "any other value needs a subschema walk the interpreter does not have",
                "use false, or implement the other forms (with parity tests)",
            )
        if key == "type":
            names = value if isinstance(value, list) else [value]
            if not names or any(n not in _TYPES for n in names):
                raise _refuse(
                    f"`type` at {path} is {value!r}",
                    f"only {sorted(_TYPES)} are implemented",
                    "use one of those names, or a list of them",
                )
        if key == "properties":
            if not isinstance(value, dict):
                raise _refuse(f"`properties` at {path} is not an object", "it maps names", "fix it")
            for name, sub in value.items():  # names are data, not keywords
                _check_keywords(sub, f"{path}.properties.{name}")
        elif key in ("if", "then"):
            _check_keywords(value, f"{path}.{key}")


def _is_type(value: Any, name: str) -> bool:
    if name == "null":
        return value is None
    if name == "boolean":
        return isinstance(value, bool)
    if isinstance(value, bool):  # JSON: a boolean is neither an integer nor a number
        return False
    if name == "integer":
        return isinstance(value, int) or (isinstance(value, float) and value.is_integer())
    if name == "number":
        return isinstance(value, (int, float))
    if name == "string":
        return isinstance(value, str)
    return isinstance(value, dict)  # object


def _errors(value: Any, node: Mapping[str, Any], path: str) -> list[str]:
    out: list[str] = []
    if "type" in node:
        t = node["type"]
        names = t if isinstance(t, list) else [t]
        if not any(_is_type(value, n) for n in names):
            return [f"{path}: {value!r} is not of type {t}"]
    if "const" in node and not (
        value == node["const"] and isinstance(value, bool) == isinstance(node["const"], bool)
    ):
        out.append(f"{path}: must be {node['const']!r}, not {value!r}")
    if "enum" in node and not any(
        value == e and isinstance(value, bool) == isinstance(e, bool) for e in node["enum"]
    ):
        out.append(f"{path}: {value!r} is not one of {node['enum']}")
    if "pattern" in node and isinstance(value, str) and not re.search(node["pattern"], value):
        out.append(f"{path}: {value!r} does not match {node['pattern']!r}")
    if (
        "minimum" in node
        and isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value < node["minimum"]
    ):
        out.append(f"{path}: {value!r} is below the minimum {node['minimum']}")
    if isinstance(value, dict):
        out += [f"{path}.{k}: is required" for k in node.get("required", ()) if k not in value]
        props = node.get("properties", {})
        if node.get("additionalProperties") is False:
            out += [f"{path}.{k}: is not a known field" for k in value if k not in props]
        for k, sub in props.items():
            if k in value:
                out += _errors(value[k], sub, f"{path}.{k}")
    if "if" in node and not _errors(value, node["if"], path):
        out += _errors(value, node.get("then", {}), path)
    return out


class Schema:
    """A checked schema document. Construction refuses an unimplemented keyword."""

    def __init__(self, doc: dict[str, Any]) -> None:
        _check_keywords(doc, "$")
        self.doc = doc

    def errors(self, value: Any) -> list[str]:
        """Why ``value`` does not conform; empty means it does."""
        return _errors(value, self.doc, "$")


@lru_cache(maxsize=1)
def packaged() -> Schema:
    """The schema shipped beside this module, loaded and keyword-checked once."""
    text = (resources.files(__package__) / SCHEMA_FILE).read_text(encoding="utf-8")
    return Schema(json.loads(text))
