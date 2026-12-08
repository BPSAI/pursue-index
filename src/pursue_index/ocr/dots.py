"""dots.mocr OCR engine — local, content-filter-backstop, via a subprocess bridge.

dots.mocr (rednote-hilab, MIT) runs locally on the GPU and has **no content
filter**, so it can transcribe the rare page Anthropic's output filter blocks
(the `llm` engine 400s with "Output blocked by content filtering policy" on
some sensitive declassified docs — e.g. the CIA U-2/OXCART history). It is a
layout parser, not a primary engine: it cannot honour the `[REDACTED]` /
`[ILLEGIBLE]` sentinel contract, so it is a backstop, not a replacement for
Sonnet 4.6.

dots needs a torch/transformers stack incompatible with pursue-index's venv, so
it runs in an **isolated venv** reached via a **persistent worker subprocess**:
the ~6 GB model loads ONCE per run, then this adapter streams page images to it
over a stdin/stdout line protocol (one temp-PNG path in, one JSON line out).

Operator config (env):
  PURSUE_DOTS_PYTHON  — python in the isolated dots venv (REQUIRED).
  PURSUE_DOTS_MODEL   — dots.mocr model dir, period-free path (REQUIRED).
  PURSUE_DOTS_WORKER  — worker script (default: repo ``scripts/dots_worker.py``).

The seam matches ``ocr.pipeline.ocr_image`` / ``ocr.llm.ocr_image``:
``ocr_image(img) -> (text, confidence)``.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import subprocess
import tempfile
import threading
from typing import Any

from PIL import Image

from pursue_index import get_logger
from pursue_index.paths import installed_scripts_dir

log = get_logger(__name__)

# dots has no self-rated confidence (layout parser). Emit a fixed nominal so the
# auto-mode threshold + provenance ledger see a stable value; the engine tag
# (``dots-mocr``) is what carries the "this was the backstop" signal.
_DOTS_CONFIDENCE = 70.0

_worker: _DotsWorker | None = None
# The persistent worker has a single stdin/stdout channel. Serialize all access
# so concurrent callers (e.g. several cards in the llm→dots fallback run hitting
# a content-filter page at once) can't interleave and corrupt the line protocol.
_lock = threading.Lock()

# How long one page may take. The worker stops a page at 8,192 new tokens, so
# this allows for about 14 tokens per second. The first answer also has to wait
# for the model to load.
PAGE_TIMEOUT_S = 600.0
LOAD_TIMEOUT_S = 300.0


class DotsTimeoutError(RuntimeError):
    """The dots worker did not answer in time."""


def _worker_script_default() -> str:
    """The worker ships with the installed package; it is never looked up
    through the working directory or ``PURSUE_REPO_ROOT``."""
    scripts = installed_scripts_dir()
    if scripts is None:
        raise RuntimeError(
            "dots worker script not found beside the installed pursue_index "
            "package; set PURSUE_DOTS_WORKER to its path."
        )
    return str(scripts / "dots_worker.py")


class _DotsWorker:
    """A persistent dots.mocr subprocess in the isolated venv.

    Spawns ``$PURSUE_DOTS_PYTHON scripts/dots_worker.py --model <dir>`` once;
    the worker loads the model, then serves one request per line: it reads a
    PNG path on stdin and writes ``{"text": ..., "confidence": ...}`` on stdout.
    """

    def __init__(self) -> None:
        py = os.environ.get("PURSUE_DOTS_PYTHON")
        if not py:
            raise RuntimeError(
                "dots engine requires PURSUE_DOTS_PYTHON (python in the isolated "
                "dots venv). It is unset. See src/pursue_index/ocr/dots.py."
            )
        model = os.environ.get("PURSUE_DOTS_MODEL")
        if not model:
            raise RuntimeError(
                "dots engine requires PURSUE_DOTS_MODEL (path to the dots.mocr "
                "model dir, period-free). It is unset. See src/pursue_index/ocr/dots.py."
            )
        worker = os.environ.get("PURSUE_DOTS_WORKER") or _worker_script_default()
        log.info("ocr.dots.worker.start", python=py, worker=worker, model=model)
        self.proc = subprocess.Popen(
            [py, worker, "--model", model],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,  # worker logs (model load, warnings) flow to our stderr
            text=True,
            bufsize=1,  # line-buffered
        )
        self.abandoned = False
        self._answered = False
        # A pipe read has no timeout of its own, so a thread does the reading.
        self._lines: queue.SimpleQueue[str] = queue.SimpleQueue()
        threading.Thread(target=self._read_lines, name="dots-reader", daemon=True).start()

    def _read_lines(self) -> None:
        """Queue the worker's lines, then ``""``. No page can be answered after
        that, so the worker is marked abandoned even if it is still running."""
        assert self.proc.stdout is not None
        try:
            for line in self.proc.stdout:
                self._lines.put(line)
        except (OSError, ValueError) as exc:  # ValueError: undecodable output
            log.error("ocr.dots.worker.unreadable", pid=self.proc.pid, error=str(exc))
        finally:
            self.abandoned = True
            self._lines.put("")

    def _next_line(self) -> str:
        """The worker's answer. ``DotsTimeoutError`` if it takes too long,
        ``RuntimeError`` if its output has ended; either way it is stopped."""
        timeout = PAGE_TIMEOUT_S + (0 if self._answered else LOAD_TIMEOUT_S)
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            log.error("ocr.dots.worker.timeout", pid=self.proc.pid)
            self.abandon()
            raise DotsTimeoutError(
                f"dots worker gave no answer within {timeout:g} s; it was stopped, "
                "and the next page starts a new one"
            ) from None
        if not line:
            self.abandon()
            raise RuntimeError("dots worker closed stdout without a response")
        self._answered = True
        return line

    def abandon(self) -> None:
        """Stop this worker and never use it again: a late answer would be
        taken for the next page's."""
        self.abandoned = True
        self.proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.proc.wait(timeout=10)

    def ocr(self, img: Image.Image) -> tuple[str, float]:
        if self.proc.poll() is not None:
            raise RuntimeError(
                f"dots worker exited (code {self.proc.returncode}) before request"
            )
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tmp_path = tf.name
        try:
            rgb = img if img.mode == "RGB" else img.convert("RGB")
            rgb.save(tmp_path, format="PNG")
            assert self.proc.stdin is not None
            self.proc.stdin.write(tmp_path + "\n")
            self.proc.stdin.flush()
            payload: dict[str, Any] = json.loads(self._next_line())
            if "error" in payload:
                raise RuntimeError(f"dots worker error: {payload['error']}")
            return str(payload.get("text", "")), float(
                payload.get("confidence", _DOTS_CONFIDENCE)
            )
        finally:
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)

    def close(self) -> None:
        if self.proc.poll() is None:
            try:
                if self.proc.stdin is not None:
                    self.proc.stdin.close()  # EOF → worker exits its read loop
                self.proc.wait(timeout=10)
            except Exception:
                self.proc.kill()


def _get_worker() -> _DotsWorker:
    global _worker
    if _worker is not None and _worker.abandoned:
        _worker.abandon()  # its output may have ended while it kept the GPU
        _worker = None
    if _worker is None or _worker.proc.poll() is not None:
        _worker = _DotsWorker()
    return _worker


def engine_version() -> str:
    """The dots.mocr build identifier recorded on every dots-produced row.

    The basename of ``PURSUE_DOTS_MODEL`` (the model directory an operator
    points the worker at) is the only thing in this adapter's config that
    changes between a dots.mocr upgrade and the next, so it is what a
    model-staleness check compares across runs.
    """
    model_path = os.environ.get("PURSUE_DOTS_MODEL", "")
    return os.path.basename(model_path.rstrip("/")) or "unknown"


def ocr_image(img: Image.Image) -> tuple[str, float]:
    """Return ``(text, confidence)`` for a single page image via dots.mocr.

    Lazily starts the persistent worker on first call (model loads once), then
    reuses it for every subsequent page in the run. Thread-safe: access to the
    single worker channel is serialized under ``_lock``.
    """
    with _lock:
        return _get_worker().ocr(img)


def shutdown() -> None:
    """Stop the persistent worker (idempotent). Optional; the process exits
    on its own when pursue-index exits."""
    global _worker
    if _worker is not None:
        _worker.close()
        _worker = None
