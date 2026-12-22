#!/usr/bin/env bash
# scripts/bootstrap-remote.sh -- Install bpsai-pair into a fresh CC cloud session
#
# Called by the SessionStart hook in .claude/settings.json. CC fires
# SessionStart on EVERY session (local interactive, local headless via
# `claude -p`, cloud / Ultra Plan online sessions), so this script gates
# on CLAUDE_CODE_REMOTE (set automatically by CC in cloud sessions, per
# https://code.claude.com/docs/en/env-vars) to ensure it only runs where
# bpsai-pair is genuinely missing.
#
# Local sessions already have bpsai-pair installed on the operator's
# machine -- running an install over a fresh dev venv was the v2.25.6
# incident pattern. Cloud sessions start from a fresh remote env that
# does not have bpsai-pair, so installing it there preserves enforcement
# semantics when the operator hands off from local CC to Ultra Plan.
#
# Why --no-deps + a hashed requirements file:
#   Full `pip install bpsai-pair` fails in containerized environments
#   because transitive deps (toggl, slumber) can't build wheels due to
#   setuptools install_layout incompatibility. The CLI only needs a
#   subset of deps for enforcement, task lifecycle, and telemetry. The
#   subset is listed, with its full transitive closure, in
#   bootstrap-remote-requirements.txt next to this script; every entry
#   carries sha256 hashes and is installed with `pip install --require-hashes`.
#   The file is generated (tools/cli/scripts/gen_bootstrap_requirements.py)
#   with every release; tests/core/test_bootstrap_remote_hashes.py pins it
#   to PINNED_VERSION and CORE_DEPS below.
#
# Behavior on failure:
#   - Loud banner on stderr (CC SessionStart shows stderr to the user)
#   - Append a structured audit entry to .paircoder/telemetry/bootstrap_audit.jsonl
#   - exit 1 (non-blocking per CC's SessionStart contract; the session
#     continues, but subsequent bpsai-pair-aware operations will fail
#     naturally and the banner tells the operator why)

set -euo pipefail

# Gate: only run in CC cloud sessions.
# CC sets CLAUDE_CODE_REMOTE=true automatically in cloud / Ultra Plan
# sessions but not in local sessions (interactive or headless `claude -p`
# for background agents). Canonical signal per the CC env-vars docs.
# Operators can force the bootstrap manually by setting
# PAIRCODER_BOOTSTRAP_FORCE=1 (e.g. for diagnostics, or to prime a CI
# runner that wasn't otherwise set up).
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ] \
        && [ -z "${PAIRCODER_BOOTSTRAP_FORCE:-}" ]; then
    # Local session -- bpsai-pair is the operator's responsibility.
    exit 0
fi

# Pin to exact version — prevents supply chain attacks from auto-installing
# compromised future releases. Maintained by the paircoder release/upgrade
# payload -- do not hand-edit; `bpsai-pair upgrade` overwrites this value
# from the current payload template.
PINNED_VERSION="3.0.14"

# The instant the hashed lock resolves as of (uv --exclude-newer): transitive
# dependencies are taken as they were on PyPI then, so regenerating the lock
# later reproduces the committed file. Bumped with PINNED_VERSION.
# shellcheck disable=SC2034
LOCK_RESOLVED_AS_OF="2026-11-30T15:00:00Z"

# Core runtime deps — the minimum set CLI startup needs to import without
# crashing. `bpsai_pair.commands.__init__` imports every subcommand module
# at load time, which transitively requires:
#   typer click rich   — Typer CLI framework (click is a typer dep but kept explicit)
#   pyyaml tiktoken    — config + token counting at startup
#   pydantic           — licensing.schema models loaded via commands/orchestrate
#   httpx              — commands/subscription module-level import
#   packaging          — telemetry/auto_archive.py + commands/upgrade_prompt.py,
#                        both run on EVERY mutating command via cli_startup.py's
#                        hooks (missing here previously meant a CC cloud-session
#                        bootstrap still lacked it even after pyproject declared it,
#                        and the pre-T1 hook's ImportError quieting then hid the gap)
#   platformdirs       — commands/doctor_editable_ack.py module-level import
#   tenacity           — gitops/retry.py, re-exported by gitops/__init__.py
# Verified empirically: a venv with just these can run `bpsai-pair --version`,
# `status`, and every hook command wired in `.claude/settings.json`.
# Drift guard: maintained by the paircoder release process against the
# CLI's own import graph -- do not hand-edit; kept in sync automatically
# by `bpsai-pair upgrade`.
#
# CORE_DEPS is the root set the generator expands into the hashed file; it is
# not passed to pip directly.
#
# Exact-pinned (== not a range) -- same supply-chain rationale as
# PINNED_VERSION above: an unpinned array let every cloud session
# auto-install the LATEST release of each dep, undermining that
# rationale for everything BUT the wheel itself. Each pin must also
# Maintained by the paircoder release/upgrade payload alongside
# PINNED_VERSION above -- do not hand-edit.
# shellcheck disable=SC2034
CORE_DEPS=(typer==0.27.1 click==8.4.2 rich==15.0.0 tiktoken==0.13.0 pyyaml==6.0.3 pydantic==2.13.4 httpx==0.28.1 packaging==26.3 platformdirs==4.11.1 tenacity==9.1.4)

# Resolve the project root from THIS SCRIPT's location, never from the cwd.
# A cloud session with several repos selected starts with its working
# directory at the workspace parent, so a cwd-relative audit log is written
# outside the repo (or not at all) -- and the audit log is the only durable
# signal that a bootstrap ran and failed. Script-relative also keeps a manual
# `bash /path/to/repo/scripts/bootstrap-remote.sh` writing to that repo.
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "${_SCRIPT_DIR}/.." && pwd)"

AUDIT_LOG="${PROJECT_ROOT}/.paircoder/telemetry/bootstrap_audit.jsonl"
# pip's stderr from the install steps, kept next to the audit log.
PIP_LOG="${PROJECT_ROOT}/.paircoder/telemetry/bootstrap_pip.log"
REQUIREMENTS_FILE="${_SCRIPT_DIR}/bootstrap-remote-requirements.txt"

# -- Helpers ------------------------------------------------------------------

_json_escape() {
    # Print "$1" escaped for use inside a JSON string (no surrounding quotes).
    # Pure bash so it works without python3: backslash and quote first, then
    # the common control characters; any other control character becomes a
    # space.
    local s="$1"
    s="${s//\\/\\\\}"
    s="${s//\"/\\\"}"
    s="${s//$'\n'/\\n}"
    s="${s//$'\r'/\\r}"
    s="${s//$'\t'/\\t}"
    s="${s//[[:cntrl:]]/ }"
    printf '%s' "${s}"
}

_audit_entry() {
    # Append a JSONL entry to the audit log without banner/exit.
    # Used for non-fatal events (context prime failure) and reused by
    # _log_failure for the install-failure path. Always valid JSON: values
    # containing quotes, backslashes or newlines are escaped (python3's json
    # module when present, the shell escape otherwise).
    local event="$1"
    local reason="$2"
    local timestamp line
    timestamp="$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo "unknown")"
    mkdir -p "$(dirname "${AUDIT_LOG}")" 2>/dev/null || true
    line="$(python3 -c 'import json,sys; print(json.dumps({"event":sys.argv[1],"reason":sys.argv[2],"timestamp":sys.argv[3]},separators=(",",":")))' \
        "${event}" "${reason}" "${timestamp}" 2>/dev/null)" || line=""
    if [ -z "${line}" ]; then
        line="$(printf '{"event":"%s","reason":"%s","timestamp":"%s"}' \
            "$(_json_escape "${event}")" "$(_json_escape "${reason}")" \
            "$(_json_escape "${timestamp}")")"
    fi
    printf '%s\n' "${line}" >> "${AUDIT_LOG}" 2>/dev/null || true
}

# Strip URL userinfo (an index token in https://user:token@host) from the
# pip log in place, before anything reads it into a banner or audit row.
_redact_pip_log() {
    [ -s "${PIP_LOG}" ] || return 0
    # Everything between the scheme and the first '@' is userinfo, '/' in a
    # token included; over-redacting a path is the safe side.
    sed -i.bak 's#://[^@[:space:]]*@#://***@#g' "${PIP_LOG}" 2>/dev/null || true
    chmod 600 "${PIP_LOG}" 2>/dev/null || true
    rm -f "${PIP_LOG}.bak" 2>/dev/null || true
}

_pip_tail() {
    # Last lines of pip's captured stderr (empty when there is none).
    [ -s "${PIP_LOG}" ] || return 0
    tail -n 10 "${PIP_LOG}" 2>/dev/null | cut -c1-300 || true
}

_log_failure() {
    local reason="$1"
    local pip_tail
    _redact_pip_log
    pip_tail="$(_pip_tail)"

    # Loud banner on stderr. CC SessionStart hooks cannot block
    # the session (exit 1 is non-blocking), so stderr is the only
    # operator-visible signal in the moment. The audit log entry below
    # persists for later triage. Banner deliberately verbose -- the
    # previous single-line WARNING was lost in noise during the
    # multi-month bootstrap-stale window before v2.25.6.
    {
        echo ""
        echo "========================================"
        echo "[bootstrap] BOOTSTRAP FAILED: ${reason}"
        echo "========================================"
        echo "[bootstrap] Session will continue, but bpsai-pair may be"
        echo "[bootstrap] unavailable. See ${AUDIT_LOG} for details."
        if [ -n "${pip_tail}" ]; then
            echo "[bootstrap] Last pip output (full log: ${PIP_LOG}):"
            printf '%s\n' "${pip_tail}" | sed 's/^/[bootstrap]   /'
        fi
    } >&2

    if [ -n "${pip_tail}" ]; then
        reason="${reason} -- pip: ${pip_tail}"
    fi
    _audit_entry "bootstrap_failure" "${reason}"
    exit 1
}

_public_version() {
    # Print the complete public version (numeric core plus any rc/post/dev
    # suffix) found in the text on stdin, ignoring a +local segment. Prints
    # nothing when no version with at least two components is present.
    grep -oE '[0-9]+(\.[0-9]+)+[A-Za-z0-9.]*' | head -n 1 || true
}

# -- 1. Check if the pinned version is already available ----------------------

if command -v bpsai-pair >/dev/null 2>&1; then
    if _installed_out="$(bpsai-pair --version 2>/dev/null)"; then
        # Functional is not enough: it must be the pinned release. Compare the
        # complete public version (numeric core plus any rc/post/dev suffix),
        # ignoring only a +local segment; a mismatch or an unparseable report
        # falls through to the install.
        _installed_version="$(printf '%s' "${_installed_out}" | _public_version)"
        # Normalize the pin the same way (drop any +local segment). The
        # extraction above needs at least two components, so a pin it cannot
        # match (e.g. a bare "3") never equals it and always installs.
        if [ "${_installed_version}" = "${PINNED_VERSION%%+*}" ]; then
            exit 0
        fi
        echo "[bootstrap] bpsai-pair ${_installed_version:-unknown} found; pin is ${PINNED_VERSION} -- installing."
    fi
fi

# -- 2. Install bpsai-pair + core deps ---------------------------------------

echo "[bootstrap] Installing bpsai-pair for remote session enforcement..."

mkdir -p "$(dirname "${PIP_LOG}")" 2>/dev/null || true
: > "${PIP_LOG}" 2>/dev/null || true
chmod 600 "${PIP_LOG}" 2>/dev/null || true

if [ ! -f "${REQUIREMENTS_FILE}" ]; then
    _log_failure "hashed requirements file missing: ${REQUIREMENTS_FILE}"
fi

# The lock must carry the pinned CLI with its PyPI hashes; never fall back to
# an unhashed install of it.
if ! grep -q "^bpsai-pair==${PINNED_VERSION} " "${REQUIREMENTS_FILE}"; then
    _log_failure "bpsai-pair==${PINNED_VERSION} has no hashed entry in ${REQUIREMENTS_FILE##*/}; regenerate the lock"
fi

# PairCoder requires Python 3.11+. Refuse up front, before anything is
# installed, when pip's interpreter is older (pip --version ends with
# "(python X.Y)"); an unparseable answer falls through to the install.
_pip_python="$(pip --version 2>/dev/null | sed -n 's/.*(python \([0-9][0-9]*\)\.\([0-9][0-9]*\).*/\1 \2/p')" || _pip_python=""
if [ -n "${_pip_python}" ]; then
    _py_major="${_pip_python%% *}"
    _py_minor="${_pip_python##* }"
    if [ "${_py_major}" -lt 3 ] || { [ "${_py_major}" -eq 3 ] && [ "${_py_minor}" -lt 11 ]; }; then
        _log_failure "PairCoder requires Python 3.11 or later; this session's pip runs Python ${_py_major}.${_py_minor}"
    fi
fi

# Install the wheel and its full dependency closure from the hashed file.
# --require-hashes makes pip refuse any entry whose download does not match
# a listed sha256 and any package the file does not pin; --no-deps keeps pip
# from resolving past the file (avoids toggl/slumber build failures).
pip install --require-hashes --no-deps --quiet -r "${REQUIREMENTS_FILE}" 2>>"${PIP_LOG}" || {
    _log_failure "pip install --require-hashes failed"
}
_redact_pip_log

# -- 3. Verify it works ------------------------------------------------------

if _post_out="$(bpsai-pair --version 2>&1)"; then
    # The CLI that PATH resolves to must be the pinned release; an install
    # that landed elsewhere would otherwise report ready on a stale CLI.
    _post_version="$(printf '%s' "${_post_out}" | _public_version)"
    if [ "${_post_version}" != "${PINNED_VERSION%%+*}" ]; then
        _log_failure "installed bpsai-pair ${_post_version:-unknown} does not match pin ${PINNED_VERSION}"
    fi
    echo "[bootstrap] bpsai-pair ${_post_out} ready."
else
    _log_failure "bpsai-pair installed but not functional"
fi

# -- 4. Prime context --------------------------------------------------------

# Run status to load .paircoder context. A failure here is not fatal --
# install succeeded, the CLI is functional, this command just primes
# cached state. Audit it quietly so future triage can correlate prime
# failures with downstream weirdness.
# Run from PROJECT_ROOT, not the cwd: in a multi-repo cloud session the cwd is
# the workspace parent, which has no .paircoder/ to prime -- `status` would fail
# there for a reason that has nothing to do with this repo's state.
(cd "${PROJECT_ROOT}" && bpsai-pair status >/dev/null 2>&1) \
    || _audit_entry "context_prime_failed" "bpsai-pair status returned non-zero"
