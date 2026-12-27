"""Follow a command to the text it runs, statically: nothing is executed.

``follow(cmd, root)`` returns a ``Hit`` for each piece of text the command
reaches, with the route that reached it:

* ``make T`` (or ``$(MAKE) T``): T's recipe lines and each prerequisite's,
  recursively, every rule that names the target (``gate_surfaces.make_target``),
  with the Makefile's conditionals on ``RUNNER_DEFINES`` evaluated as the
  runner sets them;
* ``npm run N`` / ``npm test``: ``preN``, ``N`` and ``postN`` of the
  ``package.json`` in the current directory, each value followed in turn;
* ``python x.py`` / ``python -m pkg.mod`` (``$(PYTHON)`` too): the file, and the
  files of its direct imports inside the repo (one hop);
* ``pytest`` / ``python -m pytest``: the files and directories it names, and
  each file's direct imports (a bare ``pytest`` names none, so it reaches none);
* ``node [--test] f...``: the files, and their direct relative imports.

A ``cd D &&`` prefix moves the current directory for the rest of the line.
Anything else (``astro``, the ``pursue`` CLI, an in-process step) is not
followed.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from tests.support.gate_imports import js_imports, module_file, py_imports
from tests.support.gate_surfaces import make_target

__all__ = ["RUNNER_DEFINES", "Hit", "follow"]

# What scripts/run_gates.py sets for every row it runs; the Makefile's
# conditionals on these are evaluated (the rest keep both branches).
RUNNER_DEFINES = {"RUN_GATES": "1"}

_SEGMENTS = re.compile(r"&&|\|\||[;|\n]")
_PREFIX = re.compile(r"^(?:[@+\-{(\s]|[A-Z_][A-Z0-9_]*=\S*\s+)+")
_CD = re.compile(r"^cd\s+(\S+)$")
_NPM = re.compile(r"\bnpm\s+(?:run(?:-script)?\s+([\w:.-]+)|(test)\b)")
_MAKE = re.compile(r"(?:\bmake|\$\(MAKE\))\s+([^|;&>]*)")
_PYTHON = re.compile(r"(?:\bpython3?|\$\(PYTHON\))\s+(?:-m\s+([\w.]+)|(\S+\.py))([^|;&>]*)")
_PYTEST = re.compile(r"^(?:\S*/)?pytest\b([^|;&>]*)")
_NODE = re.compile(r"\bnode\s+([^|;&>]*)")
_CODE = (".mjs", ".js", ".cjs", ".ts")


@dataclass(frozen=True)
class Hit:
    where: str  # repo-relative file the text came from
    via: str    # the route: make targets, npm scripts, imports
    text: str


@dataclass
class _Walk:
    root: Path
    hits: list[Hit] = field(default_factory=list)
    seen: set[tuple[str, str]] = field(default_factory=set)

    def once(self, kind: str, key: str) -> bool:
        if (kind, key) in self.seen:
            return False
        self.seen.add((kind, key))
        return True

    def rel(self, path: Path) -> str:
        return path.resolve().relative_to(self.root.resolve()).as_posix()


def _chain(via: str, step: str) -> str:
    return f"{via} > {step}" if via else step


def follow(cmd: str, root: Path) -> list[Hit]:
    """Every text ``cmd`` reaches under ``root``, in the order reached."""
    walk = _Walk(root=Path(root))
    _command(walk, cmd, walk.root, "")
    return walk.hits


def _command(walk: _Walk, cmd: str, cwd: Path, via: str) -> None:
    for line in cmd.replace("\\\n", " ").splitlines():
        here = cwd
        for seg in _SEGMENTS.split(line):
            seg = _PREFIX.sub("", seg.strip())
            if m := _CD.match(seg):
                here = here / m.group(1)
            elif seg and not seg.startswith(("echo", "printf", "#")):
                _segment(walk, seg, here, via)


def _segment(walk: _Walk, seg: str, cwd: Path, via: str) -> None:
    if m := _NPM.search(seg):
        _npm(walk, cwd, m.group(1) or m.group(2), via)
    if m := _MAKE.search(seg):
        mk_dir, mk_file, targets = _make_args(m.group(1).split(), cwd)
        for target in targets:
            _make(walk, target, via, mk_dir, mk_file)
    if m := _PYTHON.search(seg):
        module, script, rest = m.groups()
        if module == "pytest":
            _pytest(walk, rest, cwd, via)
        elif module:
            _source(walk, module_file(walk.root, module), via)
        else:
            _source(walk, cwd / script, via)
    elif m := _PYTEST.match(seg):
        _pytest(walk, m.group(1), cwd, via)
    if m := _NODE.search(seg):
        for arg in m.group(1).split():
            if arg.endswith(_CODE):
                _source(walk, cwd / arg, via)


def _make_args(words: list[str], cwd: Path) -> tuple[Path, Path, list[str]]:
    """The directory make runs in, the Makefile it reads, and its targets.

    ``-C D`` / ``--directory=D`` change directory (each relative to the last);
    ``-f F`` / ``--file=F`` name the Makefile, read relative to that directory."""
    here, file, targets = cwd, None, []
    it = iter(words)
    for word in it:
        if word in ("-C", "--directory"):
            here = here / next(it, "")
        elif word.startswith(("-C", "--directory=")) and not word.startswith("--"):
            here = here / word[2:]
        elif word.startswith("--directory="):
            here = here / word.split("=", 1)[1]
        elif word in ("-f", "--file", "--makefile"):
            file = next(it, None)
        elif word.startswith("-f") and not word.startswith("--"):
            file = word[2:]
        elif word.startswith(("--file=", "--makefile=")):
            file = word.split("=", 1)[1]
        elif not word.startswith("-") and "=" not in word:
            targets.append(word)
    return here, here / (file or "Makefile"), targets


def _make(walk: _Walk, target: str, via: str, mk_dir: Path | None = None,
          makefile: Path | None = None) -> None:
    mk_dir = mk_dir or walk.root
    makefile = makefile or mk_dir / "Makefile"
    if not walk.once("make", f"{makefile}:{target}"):
        return
    try:
        prereqs, recipe = make_target(makefile, target, RUNNER_DEFINES)
    except (ValueError, OSError):
        return  # a file prerequisite, or no Makefile
    step = _chain(via, f"make target {target!r}")
    for prereq in prereqs:
        _make(walk, prereq, step, mk_dir, makefile)
    lines = [ln for ln in recipe if not ln.lstrip("@+- ").startswith("#")]
    walk.hits.append(Hit(walk.rel(makefile), step, "\n".join(lines)))
    _command(walk, "\n".join(lines), mk_dir, step)


def _npm(walk: _Walk, pkg_dir: Path, name: str, via: str) -> None:
    package = pkg_dir / "package.json"
    if not package.is_file():
        return
    scripts = json.loads(package.read_text(encoding="utf-8")).get("scripts") or {}
    for hook in (f"pre{name}", name, f"post{name}"):
        if hook in scripts and walk.once("npm", f"{package}:{hook}"):
            step = _chain(via, f"npm script {hook!r}")
            walk.hits.append(Hit(walk.rel(package), step, scripts[hook]))
            _command(walk, scripts[hook], pkg_dir, step)


def _pytest(walk: _Walk, args: str, cwd: Path, via: str) -> None:
    for arg in args.split():
        path = cwd / arg.split("::", 1)[0]
        if arg.startswith("-") or not path.exists():
            continue
        files = sorted(path.rglob("*.py")) if path.is_dir() else [path]
        for f in files:
            _source(walk, f, via)


def _source(walk: _Walk, path: Path | None, via: str, hop: bool = True) -> None:
    if path is None or not path.is_file() or not path.resolve().is_relative_to(
            walk.root.resolve()):
        return
    key = str(path.resolve())
    text = path.read_text(encoding="utf-8", errors="replace")
    rel = walk.rel(path)
    if walk.once("file", key):
        walk.hits.append(Hit(rel, via, text))
    # A file first reached as an import still has its own imports followed
    # when a command later runs it.
    if not hop or not walk.once("deps", key):
        return
    found = py_imports(walk.root, path, text) if path.suffix == ".py" else (
        js_imports(path, text) if path.suffix in _CODE else [])
    for dep in found:
        _source(walk, dep, _chain(via, f"import from {rel}"), hop=False)

