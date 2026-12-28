"""The environment each autopilot child step gets: an allowlist, never the
whole parent environment.

Every child gets the base allowlist below plus ``NO_PURSUE_DOTENV=1``, so a
child that loads settings does not read the checkout's ``.env`` either.
``PATH`` and ``HOME`` are passed per step (``step_env``), only to the steps
that use them. Only the storage-verify step's gate-runner call (which runs
``pursue storage verify``) also gets the storage names, which it checks for
presence: a set secret is passed as a fixed marker and the account IDs as they
are, so no secret value reaches any child. ``step_env`` drops the storage names
from every other step. The scheduler must export every variable a step needs;
see ``EXPORTED_BY_SCHEDULER``. Apart from that marker, this module never logs
or transforms a value.
"""

from __future__ import annotations

from collections.abc import Mapping

# Process basics and locale. No GIT_*, PYTHON*, LD_*, SSH agent or tokens:
# those change what a child runs or who it acts as.
_BASE_KEYS = (
    "PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "TERM", "TZ",
    "LANG", "LC_ALL", "LC_CTYPE",
)
# The pipeline settings a child may need: an explicit allowlist, not a prefix.
# tests/unit/test_tranche_autopilot_child_env.py fails if a PURSUE_* name
# appears in the code without being listed here or in PURSUE_EXCLUDED.
PURSUE_ALLOWED = (
    "PURSUE_ALLOW_NO_EXCLUSIONS", "PURSUE_API_HOST", "PURSUE_API_PORT",
    "PURSUE_AUGMENT_SKIP_HASH_CHECK", "PURSUE_CF_ACCOUNT_ID", "PURSUE_CSV_URL",
    "PURSUE_DATA_ROOT", "PURSUE_DOTS_MODEL", "PURSUE_DOTS_PYTHON", "PURSUE_DOTS_WORKER",
    "PURSUE_DOWNLOAD_CONCURRENCY", "PURSUE_DOWNLOAD_RETRIES", "PURSUE_DOWNLOAD_VIDEOS",
    "PURSUE_EMBED_MODEL", "PURSUE_EMBED_PROVIDER",
    "PURSUE_INGEST_AUTO_APPROVE_METADATA_RESAVES", "PURSUE_LOG_FORMAT", "PURSUE_LOG_LEVEL",
    "PURSUE_MANIFESTS_DIR", "PURSUE_OCR_DPI", "PURSUE_OCR_ENGINE",
    "PURSUE_OCR_LLM_CONCURRENCY", "PURSUE_OCR_LLM_MODEL", "PURSUE_OCR_LLM_PROVIDER",
    "PURSUE_OCR_LLM_THRESHOLD", "PURSUE_PAGE_CONCURRENCY", "PURSUE_REPO_ROOT",
    "PURSUE_SCRAPE_USER_AGENT", "PURSUE_SPEND_LEDGER_PATH", "PURSUE_STRICT_INVARIANTS",
    "PURSUE_TESSERACT_BIN",
)
# Never passed: a credential, a URL that can carry one, or a dotenv path.
PURSUE_EXCLUDED = ("PURSUE_CF_API_TOKEN", "PURSUE_DB_URL", "PURSUE_DOTENV")

# Checked by `pursue storage verify` (pursue_index.storage.contract); only that
# step receives them.
STORAGE_SECRET_KEYS = (
    "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY",
    "BACKUP_R2_ACCESS_KEY_ID", "BACKUP_R2_SECRET_ACCESS_KEY",
)
# Not secret; the same-account warning compares them, so they pass as they are.
STORAGE_ACCOUNT_KEYS = ("R2_ACCOUNT_ID", "BACKUP_R2_ACCOUNT_ID")
STORAGE_KEYS = (*STORAGE_SECRET_KEYS, *STORAGE_ACCOUNT_KEYS)
# What a set secret key is passed as: the check only reads presence.
# The storage contract tests only non-emptiness, so any non-empty string counts.
STORAGE_PRESENT = "<set:presence-marker>"

# What the scheduled autopilot's environment must export (names only).
EXPORTED_BY_SCHEDULER = ("PATH", "HOME", "PURSUE_DATA_ROOT", *STORAGE_KEYS)


def base_env(environ: Mapping[str, str], pythonpath: str) -> dict[str, str]:
    """The allowlisted environment every child step gets."""
    env = {k: environ[k] for k in _BASE_KEYS if k in environ}
    env.update({k: environ[k] for k in PURSUE_ALLOWED if k in environ})
    env["NO_PURSUE_DOTENV"] = "1"
    env["PYTHONPATH"] = pythonpath
    return env


# Which of PATH and HOME each step's command uses. The ingest commands find
# git (and the media tools the builders call) on PATH and read nothing from
# HOME; the storage check needs neither (the gate runner puts its own shim
# directory on PATH); the release build and its web tests run node, make and
# the like, which need both. web-tests runs no command of its own (its rows
# run in ship-ready). A step not listed gets neither.
_PATH_ONLY = ("PATH",)
STEP_PATH_HOME: dict[str, tuple[str, ...]] = {
    "approve": _PATH_ONLY, "dry-run-scope": _PATH_ONLY, "promote": _PATH_ONLY,
    "storage-verify": (), "ship-ready": ("PATH", "HOME"),
}


def step_env(env: Mapping[str, str], step_name: str) -> dict[str, str]:
    """``env`` without the ``PATH`` / ``HOME`` the named step does not use, and
    never a storage credential (the storage-verify step adds ``storage_env``)."""
    keep = STEP_PATH_HOME.get(step_name, ())
    return {k: v for k, v in env.items()
            if (k not in ("PATH", "HOME") or k in keep) and k not in STORAGE_KEYS}


# Each makes an interpreter import code other than the checkout's own;
# scripts/check_ship_env.py (ship-ready's first row) refuses every one of them.
IMPORT_VARS = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE")


def ship_env(env: Mapping[str, str]) -> dict[str, str]:
    """The ship-ready call's environment (and the ship interpreter's probe):
    ``step_env(env, "ship-ready")`` without ``IMPORT_VARS``. Ship-ready runs
    under the ship interpreter, whose own install is the checkout's package."""
    return {k: v for k, v in step_env(env, "ship-ready").items() if k not in IMPORT_VARS}


def git_env(env: Mapping[str, str]) -> dict[str, str]:
    """The environment a git child gets: the given child env (``PATH`` and
    ``HOME`` kept) minus every storage name and every ``IMPORT_VARS`` name, so
    a git hook sees no storage value even if the caller's env holds one."""
    return {k: v for k, v in env.items() if k not in STORAGE_KEYS and k not in IMPORT_VARS}


def storage_env(environ: Mapping[str, str]) -> dict[str, str]:
    """What `pursue storage verify` reads, and no secret value.

    Each secret key that is set and non-empty maps to ``STORAGE_PRESENT``; an
    unset or empty one is left out (the check tests only for presence). The
    account IDs pass unchanged. No secret value reaches any child."""
    env = {k: STORAGE_PRESENT for k in STORAGE_SECRET_KEYS if environ.get(k)}
    env.update({k: environ[k] for k in STORAGE_ACCOUNT_KEYS if k in environ})
    return env


# The repo the freshness recheck fetches: the public index, pinned here and
# overridable only by the autopilot's own config or CLI, never by git config.
INDEX_SLUG = "BPSAI/pursue-index"

# The checkout's own config must not run code during the fetch, and FETCH_ENV
# ignores system and global git config. Only the https transport is allowed:
# a url.*.insteadOf in the checkout that rewrites the URL to ssh, file or
# ext:: makes the fetch fail closed instead of running core.sshCommand or a
# helper, and core.sshCommand is set to false as a second stop. The fetch
# goes to the pinned repo over anonymous HTTPS (pursue-index is public) and
# updates the origin/main ref the comparison reads; the engine refuses a
# checkout whose origin, or a local rewrite, names another repo. TLS
# verification is forced on and extra headers cleared, but a URL-scoped
# http.<url>.* key in the checkout beats these, so the engine also refuses any
# local http.* key that applies to the fetch URL (fetch_target). Likewise a
# local credential.* key that applies to it, since a URL-scoped helper can run
# code; core.askPass is cleared here too.
_FETCH_CONFIG = ("-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
                 "-c", "credential.helper=", "-c", "core.askPass=",
                 "-c", "core.sshCommand=false",
                 "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
                 "-c", "core.alternateRefsCommand=", "-c", "gc.auto=0", "-c", "http.proxy=",
                 "-c", "http.sslVerify=true", "-c", "http.extraHeader=")


def fetch_url(slug: str) -> str:
    return f"https://github.com/{slug}.git"


def fetch_argv(slug: str) -> list[str]:
    return ["git", *_FETCH_CONFIG, "fetch", "--quiet", fetch_url(slug),
            "+refs/heads/main:refs/remotes/origin/main"]

# For the fetch only: ignore system and global git config.
FETCH_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}


def fetch_env(base: Mapping[str, str], home: str) -> dict[str, str]:
    """The fetch's environment: an allowlist, never ``base`` minus known-bad names.

    Only the process basics and locale in the base allowlist are taken from
    ``base``; ``HOME`` is replaced by an empty directory the caller created (so
    git and curl find no ``~/.netrc`` or other home config), FETCH_ENV is
    applied and the terminal prompt for credentials is off. Everything else is
    dropped, whatever ``base`` holds: ``GIT_*`` (which can inject config the
    local-config guard never sees), proxy, CA and askpass variables, and the
    ones a deny-list misses, such as ``OPENSSL_CONF``, ``LD_PRELOAD`` and
    ``SSLKEYLOGFILE``.
    """
    kept = {k: base[k] for k in _BASE_KEYS if k in base}
    return {**kept, **FETCH_ENV, "HOME": home, "GIT_TERMINAL_PROMPT": "0"}
