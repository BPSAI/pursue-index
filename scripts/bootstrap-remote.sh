#!/usr/bin/env bash
# scripts/bootstrap-remote.sh -- Install bpsai-pair into a fresh CC cloud session
#
# Called by the SessionStart hook in .claude/settings.json. CC fires
# SessionStart on EVERY session (local interactive, local headless via
# `claude -p`, cloud sessions), so this script gates on CLAUDE_CODE_REMOTE
# (set automatically by CC in cloud sessions, per
# https://code.claude.com/docs/en/env-vars) to ensure it only runs where
# bpsai-pair is genuinely missing.
#
# Local sessions already have bpsai-pair installed on the operator's
# machine -- running an install over a fresh dev venv was the v2.25.6
# incident pattern. Cloud sessions start from a fresh remote env that
# does not have bpsai-pair, so installing it there preserves enforcement
# semantics when the operator sends a local session to the cloud
# (`claude --cloud`).
#
# Where this script does NOT run:
#   CC does not run a repository's .claude/settings.json hooks in
#   multi-repo cloud sessions or in project threads, so the SessionStart
#   entry that calls this script never fires there. In those sessions
#   bpsai-pair is present only if the cloud environment itself provides
#   it; provision it in that environment's setup script (configured per
#   environment at claude.ai/code).
#
# What it installs:
#   install-bpsai-pair.sh, next to this script, installs the bpsai-pair
#   release named by `version` in .paircoder/config.yaml -- the payload's
#   own version, so the cloud CLI matches the payload it enforces. It
#   downloads that release's hashed lock (a release asset, generated after
#   publish from CORE_DEPS below) and installs it with
#   `pip install --require-hashes --no-deps`. No version is baked in here.
#
#   --no-deps: a full `pip install bpsai-pair` fails in containerized
#   environments because transitive deps (toggl, slumber) can't build wheels
#   due to setuptools install_layout incompatibility. The CLI only needs a
#   subset of deps for enforcement, task lifecycle, and telemetry; the lock
#   holds that subset's full transitive closure, every entry hashed.
#
# Behavior on failure:
#   - Loud banner on stderr (CC SessionStart shows stderr to the user)
#   - Append a structured audit entry to .paircoder/telemetry/bootstrap_audit.jsonl
#   - exit 1 (non-blocking per CC's SessionStart contract; the session
#     continues, but subsequent bpsai-pair-aware operations will fail
#     naturally and the banner tells the operator why)

set -euo pipefail

# Gate: only run in CC cloud sessions.
# CC sets CLAUDE_CODE_REMOTE=true automatically in cloud sessions but
# not in local sessions (interactive or headless `claude -p`
# for background agents). Canonical signal per the CC env-vars docs.
# Operators can force the bootstrap manually by setting
# PAIRCODER_BOOTSTRAP_FORCE=1 (e.g. for diagnostics, or to prime a CI
# runner that wasn't otherwise set up).
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ] \
        && [ -z "${PAIRCODER_BOOTSTRAP_FORCE:-}" ]; then
    # Local session -- bpsai-pair is the operator's responsibility.
    exit 0
fi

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
# CORE_DEPS is the root set the release workflow expands into each release's
# hashed lock, read from that release's own copy of this script; it is not
# passed to pip directly.
#
# Exact-pinned (== not a range): an unpinned array let every cloud session
# auto-install the LATEST release of each dep, so a compromised future
# release of any of them would reach every session. Each pin must also
# Maintained by the paircoder release/upgrade payload -- do not
# hand-edit.
# shellcheck disable=SC2034
CORE_DEPS=(typer==0.27.1 click==8.4.2 rich==15.0.0 tiktoken==0.13.0 pyyaml==6.0.3 pydantic==2.13.4 httpx==0.28.1 packaging==26.3 platformdirs==4.11.1 tenacity==9.1.4)

# Every package name the CORE_DEPS closure may pin, on any supported platform
# and Python. The lock generator refuses a closure that reaches past it, and
# install-bpsai-pair.sh refuses a downloaded lock that pins anything else, so a
# swapped lock cannot smuggle in an arbitrary package. Extend it in the same
# change that bumps a CORE_DEPS pin into a new dependency.
# shellcheck disable=SC2034
LOCK_PACKAGES=(annotated-doc annotated-types anyio certifi charset-normalizer click colorama h11 httpcore httpx idna markdown-it-py mdurl packaging platformdirs pydantic pydantic-core pygments pyyaml regex requests rich shellingham tenacity tiktoken typer typing-extensions typing-inspection urllib3)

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
INSTALLER="${_SCRIPT_DIR}/install-bpsai-pair.sh"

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

# -- 1. Install the payload's bpsai-pair release -------------------------------

mkdir -p "$(dirname "${PIP_LOG}")" 2>/dev/null || true
: > "${PIP_LOG}" 2>/dev/null || true
chmod 600 "${PIP_LOG}" 2>/dev/null || true

if [ ! -f "${INSTALLER}" ]; then
    _log_failure "installer missing: ${INSTALLER}"
fi

# The installer reads the payload version, skips the install when the CLI on
# PATH already reports it, and otherwise installs that release from its hashed
# lock and verifies the result. Its stderr (its own "[install] ..." line and
# pip's output) goes to the pip log, which the failure banner quotes.
if ! bash "${INSTALLER}" "${PROJECT_ROOT}" 2>>"${PIP_LOG}"; then
    _redact_pip_log
    _reason="$(grep '^\[install\] ' "${PIP_LOG}" 2>/dev/null | tail -n 1 | cut -c1-300)" || _reason=""
    _reason="${_reason#\[install\] }"
    # When pip itself failed, lead with its own last error line too.
    _pip_err="$(grep -v '^\[install\] ' "${PIP_LOG}" 2>/dev/null | grep -iE 'error' | tail -n 1 | cut -c1-200)" || _pip_err=""
    if [ -n "${_pip_err}" ]; then
        _reason="${_reason}: ${_pip_err}"
    fi
    _log_failure "${_reason:-bpsai-pair install failed}"
fi
_redact_pip_log

# The install succeeded but the installer warned: no signed lock is published
# for this version, and the warn period lets it install without the signature.
# Say so loudly: stderr for the operator, stdout because SessionStart adds it
# to the session's context, and an audit row.
_warning="$(grep '^\[install\] WARNING: ' "${PIP_LOG}" 2>/dev/null | tail -n 1 | cut -c1-600)" || _warning=""
if [ -n "${_warning}" ]; then
    _warning="${_warning#\[install\] WARNING: }"
    _banner="$(printf '========================================\n[bootstrap] BOOTSTRAP WARNING: %s\n========================================' "${_warning}")"
    printf '\n%s\n' "${_banner}" >&2
    printf '\n%s\n' "${_banner}"
    _audit_entry "bootstrap_warning" "${_warning}"
fi

# -- 2. Prime context --------------------------------------------------------

# Run status to load .paircoder context. A failure here is not fatal --
# install succeeded, the CLI is functional, this command just primes
# cached state. Audit it quietly so future triage can correlate prime
# failures with downstream weirdness.
# Run from PROJECT_ROOT, not the cwd: in a multi-repo cloud session the cwd is
# the workspace parent, which has no .paircoder/ to prime -- `status` would fail
# there for a reason that has nothing to do with this repo's state.
(cd "${PROJECT_ROOT}" && bpsai-pair status >/dev/null 2>&1) \
    || _audit_entry "context_prime_failed" "bpsai-pair status returned non-zero"
