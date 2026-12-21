"""Resolve a source file's direct imports to files in the repo, statically.

* ``py_imports``: ``import`` / ``from ... import`` of ``pursue_index`` (under
  ``src/``), ``tests`` and ``scripts`` modules, relative imports, and a bare
  name that is a sibling file of a ``scripts/`` file. Anything else (the
  standard library, third-party packages) resolves to nothing.
* ``js_imports``: relative ``import``/``export ... from``, ``import()`` and
  ``require()`` specifiers.
* ``module_file``: the file of a dotted module name, as ``python -m`` would
  find it in the repo.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

__all__ = ["js_imports", "module_file", "py_imports"]

_JS_SPEC = re.compile(r"""(?:\bfrom|\bimport|\brequire\s*\()\s*\(?\s*['"](\.\.?/[^'"]+)['"]""")
_JS_EXT = ("", ".mjs", ".js", ".ts", ".cjs")


def module_file(root: Path, module: str) -> Path | None:
    """``pursue_index.x`` under ``src/``, ``tests.x`` / ``scripts.x`` at the root."""
    parts = module.split(".")
    if parts[0] not in ("pursue_index", "tests", "scripts"):
        return None
    base = root / "src" if parts[0] == "pursue_index" else root
    stem = base.joinpath(*parts)
    for candidate in (stem.with_suffix(".py"), stem / "__init__.py"):
        if candidate.is_file():
            return candidate
    return None


def _relative(path: Path, level: int, module: str | None) -> str | None:
    pkg = path.parent
    for _ in range(level - 1):
        pkg = pkg.parent
    parts = list(pkg.parts)
    for anchor in ("pursue_index", "tests", "scripts"):
        if anchor in parts:
            dotted = ".".join(parts[len(parts) - parts[::-1].index(anchor) - 1:])
            return f"{dotted}.{module}" if module else dotted
    return None


def _names(node: ast.AST, path: Path) -> list[str]:
    if isinstance(node, ast.Import):
        return [a.name for a in node.names]
    if not isinstance(node, ast.ImportFrom):
        return []
    base = _relative(path, node.level, node.module) if node.level else node.module
    if not base:
        return []
    return [base] + [f"{base}.{a.name}" for a in node.names]


def py_imports(root: Path, path: Path, text: str) -> list[Path]:
    """Repo files ``path`` imports directly, in source order, each once."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    out: list[Path] = []
    for node in ast.walk(tree):
        for name in _names(node, path):
            found = module_file(root, name)
            if found is None and path.parent.name == "scripts" and "." not in name:
                sibling = path.parent / f"{name}.py"
                found = sibling if sibling.is_file() else None
            if found is not None and found not in out:
                out.append(found)
    return out


def js_imports(path: Path, text: str) -> list[Path]:
    """Files ``path`` imports by a relative specifier, in source order, each once."""
    out: list[Path] = []
    for spec in _JS_SPEC.findall(text):
        for ext in _JS_EXT:
            candidate = (path.parent / f"{spec}{ext}").resolve()
            if candidate.is_file():
                if candidate not in out:
                    out.append(candidate)
                break
    return out
