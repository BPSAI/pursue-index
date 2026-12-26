#!/usr/bin/env bash
# scripts/install-bpsai-pair.sh -- Install the bpsai-pair release this repo's
# PairCoder payload names, from that release's published hashed lock.
#
# Usage: bash scripts/install-bpsai-pair.sh [PROJECT_ROOT]
#   PROJECT_ROOT defaults to the directory above this script.
#
# 1. Reads the top-level `version` from PROJECT_ROOT/.paircoder/config.yaml
#    (config.yml when there is no config.yaml) -- the payload version
#    `bpsai-pair upgrade` stamps.
# 2. Stops there when the bpsai-pair on PATH already reports that version.
# 3. Downloads that release's hashed lock from the public locks repo (no
#    token; BPSAI/paircoder itself is private):
#    ${LOCK_URL_BASE}v<version>/bpsai-pair-<version>-requirements.lock.txt
#    The release workflow generates it after the release is published,
#    because only then does PyPI serve the wheel and sdist digests it pins.
#    Then downloads <lock>.sig and refuses the lock unless the release key
#    signed its exact bytes: `ssh-keygen -Y verify` against
#    bpsai-pair-release.allowed_signers beside this script (the pinned release
#    public key), principal bpsai-pair-release, namespace bpsai-pair-lock.
#    The signature comes from `bpsai-pair release sign-lock`, a human,
#    hardware-key step after publish. Needs OpenSSH 8.2+ (sk keys); there is
#    no fallback.
#    Warn period: when the server answers 404 for the lock or the .sig (not
#    published), and today (UTC) is on or before `bootstrap.lock_warn_until`
#    in the config (YYYY-MM-DD; default, and ceiling, LOCK_WARN_UNTIL_DEFAULT
#    below: a later config date is clamped to it, with a note), it
#    prints one "[install] WARNING: ..." line and goes on without the
#    signature check: a missing .sig uses the published lock, and a missing
#    lock uses bootstrap-remote-requirements.txt beside this script (the
#    in-repo fallback lock, a temporary bridge), but only under a project
#    root holding PAIRCODER_ROOT_MARKER below, which no repo but paircoder
#    has; anywhere else, or with no such file, a missing lock refuses. The
#    fallback lock gets every check in steps 4-6. After that date, or when
#    either date does not parse, a 404 refuses. A .sig that is present but
#    does not verify refuses on any date, and so does any download failure
#    that is not a 404. PAIRCODER_INSTALL_TODAY=YYYY-MM-DD stands in for
#    today only while PYTEST_CURRENT_TEST is set (pytest sets it for the
#    test that is running); anywhere else it is ignored, with one
#    "[install] note: ..." line, so no environment can stretch the period.
# 4. Then refuses the lock unless every entry is an exact, sha256-hashed pin with
#    no pip option, it pins exactly one bpsai-pair==<version>, every package
#    is in LOCK_PACKAGES and every CORE_DEPS root is pinned as declared (both
#    read from bootstrap-remote.sh beside this script, which ships with it).
# 5. Refuses it unless each bpsai-pair hash is a digest PyPI's own JSON API
#    serves for <version> -- an anchor outside the locks repo.
# 6. `pip install --require-hashes --no-deps -r <lock>`, then checks that the
#    bpsai-pair on PATH reports <version>.
#
# Fails closed: one "[install] ..." line on stderr and exit 1. Every refusal
# before step 6 installs nothing; it never falls back to an unhashed install
# or to any other version. The warn period above skips only the signature;
# every other check in steps 4-6 still applies. It needs bash, curl, pip and ssh-keygen 8.2+ --
# never bpsai-pair itself -- so it can run before the CLI exists.
#
# Why --no-deps: a full `pip install bpsai-pair` fails in containers (toggl and
# slumber cannot build wheels there). The lock holds the CLI plus the closure
# of the startup dependencies (CORE_DEPS in bootstrap-remote.sh), so pip never
# resolves past it.

set -euo pipefail

LOCK_URL_BASE="https://github.com/BPSAI/bpsai-pair-locks/releases/download/"
PYPI_JSON_URL="https://pypi.org/pypi/bpsai-pair"
# A lock is a few dozen kilobytes; anything far larger is not one.
LOCK_MAX_BYTES=1048576
# The last day (inclusive, UTC) a release with no published lock or .sig
# only warns: the default, and the ceiling. bootstrap.lock_warn_until may
# only shorten the period; a later date is clamped to this one, with a note.
LOCK_WARN_UNTIL_DEFAULT="2027-01-15"
# Only the paircoder repo has this directory (the template's own source); the
# in-repo fallback lock applies only under a project root that holds it.
PAIRCODER_ROOT_MARKER="tools/cli/bpsai_pair/data/cookiecutter-paircoder"

_fail() {
    echo "[install] $*" >&2
    exit 1
}

_public_version() {
    # The complete public version (numeric core plus any rc/post/dev suffix)
    # in the text on stdin, ignoring a +local segment; nothing when there is
    # no version with at least two components.
    grep -oE '[0-9]+(\.[0-9]+)+[A-Za-z0-9.]*' | head -n 1 || true
}

_installed_version() {
    # The public version the bpsai-pair on PATH reports, or nothing.
    local out
    command -v bpsai-pair >/dev/null 2>&1 || return 0
    out="$(bpsai-pair --version 2>/dev/null)" || return 0
    printf '%s' "${out}" | _public_version
}

_fetch() {
    # Download https URL $1 to file $2, at most LOCK_MAX_BYTES, refusing any
    # redirect off https. Streams through `head` so a body with no
    # Content-Length is capped too. Prints why on failure; returns 2 when
    # the server's final answer was 404 (not published), 1 for any other
    # failure (no answer, another status, too large).
    local url="$1" dest="$2" err="$2.err" status=0
    curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 \
        --max-filesize "${LOCK_MAX_BYTES}" -D "${dest}.hdr" -o - "${url}" 2>"${err}" \
        | head -c "$((LOCK_MAX_BYTES + 1))" > "${dest}" || status=$?
    # The size decides first: head cutting the stream off makes curl fail too.
    if [ "$(wc -c < "${dest}" | tr -d ' ')" -gt "${LOCK_MAX_BYTES}" ]; then
        echo "it is larger than ${LOCK_MAX_BYTES} bytes"
        return 1
    fi
    if [ "${status}" -ne 0 ]; then
        tail -n 1 "${err}" | cut -c1-200
        # The last status line is the final response's, after any redirect.
        if [ "$(grep -oE '^HTTP/[0-9.]+ [0-9]{3}' "${dest}.hdr" 2>/dev/null | tail -n 1 | cut -d' ' -f2)" = 404 ]; then
            return 2
        fi
        return 1
    fi
}

_valid_date() {
    # True when $1 is a real calendar date written YYYY-MM-DD.
    local y m d max
    [[ "$1" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || return 1
    y=$((10#${1:0:4})); m=$((10#${1:5:2})); d=$((10#${1:8:2}))
    case "${m}" in
        1|3|5|7|8|10|12) max=31 ;;
        4|6|9|11) max=30 ;;
        2) max=28
           if [ $((y % 4)) -eq 0 ] && { [ $((y % 100)) -ne 0 ] || [ $((y % 400)) -eq 0 ]; }; then max=29; fi ;;
        *) return 1 ;;
    esac
    [ "${d}" -ge 1 ] && [ "${d}" -le "${max}" ]
}

_config_warn_until() {
    # Every `lock_warn_until:` value under the top-level `bootstrap:` block
    # of CONFIG, one per line after a "=" (so an empty value still counts),
    # quotes and a trailing comment removed.
    awk '
        /^[^ \t#]/ { in_block = ($0 ~ /^bootstrap:[ \t]*(#.*)?$/); next }
        in_block && /^[ \t]+lock_warn_until:/ {
            v = $0
            sub(/^[ \t]+lock_warn_until:[ \t]*/, "", v); sub(/[ \t]+#.*$/, "", v); sub(/[ \t]+$/, "", v)
            if (v ~ /^".*"$/ || v ~ /^\047.*\047$/) v = substr(v, 2, length(v) - 2)
            print "=" v
        }' "${CONFIG}"
}

_warn_period_until() {
    # The last day a missing signed lock only warns, printed; refuses (with
    # $1, what is missing) once it has passed or when a date does not parse.
    local found until today
    found="$(_config_warn_until)" || found=""
    case "$(printf '%s' "${found}" | grep -c '' || true)" in
        0) until="${LOCK_WARN_UNTIL_DEFAULT}" ;;
        1) until="${found#=}" ;;
        *) _fail "$1, and ${CONFIG} sets bootstrap.lock_warn_until more than once; nothing installed" ;;
    esac
    _valid_date "${until}" \
        || _fail "$1, and bootstrap.lock_warn_until '${until}' in ${CONFIG} is not a YYYY-MM-DD date, so the warn period cannot be judged; nothing installed"
    if [[ "${until}" > "${LOCK_WARN_UNTIL_DEFAULT}" ]]; then
        echo "[install] note: bootstrap.lock_warn_until ${until} in ${CONFIG} is after the built-in ceiling ${LOCK_WARN_UNTIL_DEFAULT}; the config may only shorten the warn period, so ${LOCK_WARN_UNTIL_DEFAULT} applies" >&2
        until="${LOCK_WARN_UNTIL_DEFAULT}"
    fi
    today="${PAIRCODER_INSTALL_TODAY:-$(date -u +%Y-%m-%d)}"
    _valid_date "${today}" \
        || _fail "$1, and today's date '${today}' (PAIRCODER_INSTALL_TODAY, or date -u) is not a YYYY-MM-DD date; nothing installed"
    if [[ "${today}" > "${until}" ]]; then
        _fail "$1, and the warn period for an unsigned lock ended on ${until} (bootstrap.lock_warn_until in ${CONFIG}); nothing installed"
    fi
    printf '%s' "${until}"
}

_warn_unsigned() {
    # One loud line: $1 is what is missing, $2 the lock used instead, $3 the
    # warn period's last day.
    echo "[install] WARNING: $1; installing bpsai-pair ${VERSION} from $2 WITHOUT the release-key signature check, allowed through $3 (bootstrap.lock_warn_until), after which this refuses." >&2
}

_ssh_keygen_problem() {
    # Print what is wrong with this machine's ssh-keygen for verifying an sk
    # signature (OpenSSH 8.2+), or nothing. ssh-keygen has no version flag;
    # it ships with ssh in the same OpenSSH build, whose -V names it.
    local found major minor
    command -v ssh-keygen >/dev/null 2>&1 || { echo none; return 0; }
    found="$(ssh -V 2>&1 | grep -oE 'OpenSSH_[0-9]+\.[0-9]+[A-Za-z0-9.]*' | head -n 1)" || found=""
    [ -n "${found}" ] || { echo unknown; return 0; }
    major="${found#OpenSSH_}"; major="${major%%.*}"
    minor="${found#OpenSSH_*.}"; minor="${minor%%[!0-9]*}"
    if [ "${major}" -lt 8 ] || { [ "${major}" -eq 8 ] && [ "${minor:-0}" -lt 2 ]; }; then
        echo "${found}"
    fi
}

_script_array() {
    # Print the words of bash array $1=( ... ) in bootstrap-remote.sh.
    sed -n -E "s/^$1=\\(([^)]*)\\)\$/\\1/p" "${_SCRIPT_DIR}/bootstrap-remote.sh" 2>/dev/null | head -n 1
}

_lock_check() {
    # Line 1: why lock $1 is refused for bpsai-pair==$2 (empty when it is
    # accepted). Line 2: the bpsai-pair entry's sha256 hashes. A comment
    # line never continues (pip's rule), so it cannot hide the next line.
    awk -v want="bpsai-pair==$2" -v allowed="$3" -v core="$4" '
        function norm(name) { name = tolower(name); gsub(/[-_.]+/, "-", name); return name }
        BEGIN {
            hex = ""
            for (i = 0; i < 64; i++) hex = hex "[0-9a-f]"
            hash_re = "[ \t]+--hash=sha256:" hex
            n = split(allowed, a, " "); for (i = 1; i <= n; i++) ok[norm(a[i])] = 1
            ok["bpsai-pair"] = 1
            ncore = split(core, c, " ")
            for (i = 1; i <= ncore; i++) { split(c[i], kv, "=="); root[norm(kv[1])] = kv[2]; pin[norm(kv[1])] = c[i] }
        }
        /^[ \t]*#/ { if (buf != "") check(buf); buf = ""; next }
        /\\[ \t]*$/ { sub(/\\[ \t]*$/, ""); buf = buf $0 " "; next }
        { check(buf $0); buf = "" }
        END {
            if (buf != "") check(buf)
            for (r in root) if (problem == "" && !(r in seen))
                problem = pin[r] " is not pinned as CORE_DEPS declares"
            if (problem == "" && found != 1) problem = "it has no single hashed entry for " want
            print problem
            print cli
        }
        function check(line,    n, h, name, ver) {
            gsub(/^[ \t]+|[ \t]+$/, "", line)
            if (line == "" || problem != "") return
            line = " " line; n = 0; h = ""
            while (match(line, hash_re)) {
                h = h " " substr(line, RSTART + RLENGTH - 64, 64)
                line = substr(line, 1, RSTART - 1) substr(line, RSTART + RLENGTH); n++
            }
            sub(/^ /, "", line)
            # Any token starting with "-" is a pip option, short (-i, -f) or
            # long, at the start or after an environment marker.
            if (line ~ /(^|[ \t])-/ || index(line, "--") > 0) {
                problem = "it carries a pip option (" substr(line, 1, 60) ")"; return
            }
            if (line !~ /^[A-Za-z0-9][A-Za-z0-9._-]*==[^ \t;]+([ \t]*;.*)?$/) {
                problem = "it holds a line that is not an exact pin (" substr(line, 1, 60) ")"; return
            }
            if (n == 0) { problem = "an entry has no sha256 hash (" substr(line, 1, 60) ")"; return }
            name = line; sub(/==.*/, "", name); name = norm(name)
            ver = line; sub(/^[^=]*==/, "", ver); sub(/[ \t;].*/, "", ver)
            if (!(name in ok)) { problem = "it pins a package outside this release'"'"'s CORE_DEPS closure (" name ")"; return }
            if (name in root) {
                seen[name] = 1
                if (ver != root[name]) { problem = pin[name] " is not pinned as CORE_DEPS declares"; return }
            }
            if (line == want) { found++; cli = h }
        }
    ' "$1"
}

_pip_python_too_old() {
    # Print "X.Y" when the Python pip runs on is older than 3.11 (pip
    # --version ends with "(python X.Y)"); an unparseable answer prints nothing.
    local py major minor
    py="$(pip --version 2>/dev/null | sed -n 's/.*(python \([0-9][0-9]*\)\.\([0-9][0-9]*\).*/\1 \2/p')" || py=""
    [ -n "${py}" ] || return 0
    major="${py%% *}"
    minor="${py##* }"
    if [ "${major}" -lt 3 ] || { [ "${major}" -eq 3 ] && [ "${minor}" -lt 11 ]; }; then
        printf '%s.%s' "${major}" "${minor}"
    fi
}

_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="${1:-${_SCRIPT_DIR}/..}"
CONFIG="${PROJECT_ROOT}/.paircoder/config.yaml"
[ -f "${CONFIG}" ] || CONFIG="${PROJECT_ROOT}/.paircoder/config.yml"

# The date override is for tests only: outside one it cannot move the warn
# period, whoever sets it.
if [ -n "${PAIRCODER_INSTALL_TODAY:-}" ] && [ -z "${PYTEST_CURRENT_TEST:-}" ]; then
    echo "[install] note: PAIRCODER_INSTALL_TODAY ignored outside tests" >&2
    unset PAIRCODER_INSTALL_TODAY
fi

# -- 1. The payload version ----------------------------------------------------

[ -f "${CONFIG}" ] || _fail "no .paircoder/config.yaml (or config.yml) in ${PROJECT_ROOT}; cannot tell which bpsai-pair release this repo needs"
_versions="$(sed -n -E "s/^version:[[:space:]]*[\"']?([^\"'[:space:]#]*)[\"']?[[:space:]]*(#.*)?\$/\\1/p" "${CONFIG}")"
case "$(printf '%s' "${_versions}" | grep -c '' || true)" in
    0) _fail "no top-level version in ${CONFIG}; run \`bpsai-pair upgrade\` locally and commit it" ;;
    1) ;;
    *) _fail "more than one top-level version in ${CONFIG}" ;;
esac
VERSION="${_versions}"
if ! printf '%s' "${VERSION}" | grep -qE '^[0-9]+\.[0-9]+\.[0-9]+((a|b|rc)[0-9]+)?$'; then
    _fail "version '${VERSION}' in ${CONFIG} is not a release version; this installer installs published releases only (stamp it with a released bpsai-pair's \`upgrade\`, or install bpsai-pair yourself)"
fi

# -- 2. Already installed? -----------------------------------------------------

if [ "$(_installed_version)" = "${VERSION}" ]; then
    echo "[install] bpsai-pair ${VERSION} already installed."
    exit 0
fi

# -- 3. Python floor -----------------------------------------------------------

_old="$(_pip_python_too_old)"
if [ -n "${_old}" ]; then
    _fail "PairCoder requires Python 3.11 or later; this session's pip runs Python ${_old}"
fi

# -- 4. Download and check the release lock ------------------------------------

command -v curl >/dev/null 2>&1 || _fail "curl is not installed; cannot fetch the bpsai-pair ${VERSION} lock"
_keygen="$(_ssh_keygen_problem)"
if [ -n "${_keygen}" ]; then
    _fail "ssh-keygen >= 8.2 is required to verify the release lock signature (found ${_keygen}); nothing installed"
fi
SIGNERS="${_SCRIPT_DIR}/bpsai-pair-release.allowed_signers"
[ -s "${SIGNERS}" ] || _fail "no pinned release key: ${SIGNERS} is missing; nothing installed"
CORE_DEPS="$(_script_array CORE_DEPS)"
LOCK_PACKAGES="$(_script_array LOCK_PACKAGES)"
if [ -z "${CORE_DEPS}" ] || [ -z "${LOCK_PACKAGES}" ]; then
    _fail "cannot read CORE_DEPS and LOCK_PACKAGES from ${_SCRIPT_DIR}/bootstrap-remote.sh; nothing installed"
fi
ASSET="bpsai-pair-${VERSION}-requirements.lock.txt"
URL="${LOCK_URL_BASE}v${VERSION}/${ASSET}"
_tmp="$(mktemp -d)"
trap 'rm -rf "${_tmp}"' EXIT
LOCK="${_tmp}/${ASSET}"
# Where the lock in use came from, for the refusal messages below.
SOURCE="${URL}"
BAKED="${_SCRIPT_DIR}/bootstrap-remote-requirements.txt"

# A 404 (rc 2) is MISSING: within the warn period it warns and goes on
# without the signature. Any other failure is UNAVAILABLE and refuses: a
# network error must never count as "not published".
_rc=0; _why="$(_fetch "${URL}" "${LOCK}")" || _rc=$?
if [ "${_rc}" -eq 2 ]; then
    _missing="the bpsai-pair ${VERSION} lock is not published at ${URL}"
    _until="$(_warn_period_until "${_missing}")" || exit 1
    # The in-repo fallback lock is a temporary bridge for the paircoder repo
    # alone. The template ships this script byte for byte, so the bytes
    # cannot tell where they run; the project root can: only paircoder holds
    # the template's own source directory.
    [ -d "${PROJECT_ROOT}/${PAIRCODER_ROOT_MARKER}" ] \
        || _fail "${_missing}, and the in-repo fallback lock applies only in the paircoder repo; nothing installed"
    [ -s "${BAKED}" ] || _fail "${_missing}, and there is no in-repo fallback lock at ${BAKED}; nothing installed"
    cp "${BAKED}" "${LOCK}"
    SOURCE="${BAKED}"
    _warn_unsigned "${_missing}" "the in-repo fallback lock scripts/${BAKED##*/} (temporary bridge)" "${_until}"
elif [ "${_rc}" -ne 0 ]; then
    _fail "could not download the bpsai-pair ${VERSION} lock from ${URL} (${_why}); nothing installed"
else
    _rc=0; _why="$(_fetch "${URL}.sig" "${LOCK}.sig")" || _rc=$?
    if [ "${_rc}" -eq 2 ]; then
        _missing="the bpsai-pair ${VERSION} lock signature is not published at ${URL}.sig"
        _until="$(_warn_period_until "${_missing}")" || exit 1
        _warn_unsigned "${_missing}" "the published lock" "${_until}"
    elif [ "${_rc}" -ne 0 ]; then
        _fail "could not download the bpsai-pair ${VERSION} lock signature from ${URL}.sig (${_why}); nothing installed"
    # Nothing in a signed lock is believed until the signature verifies.
    elif ! _verdict="$(ssh-keygen -Y verify -f "${SIGNERS}" -I bpsai-pair-release -n bpsai-pair-lock \
            -s "${LOCK}.sig" < "${LOCK}" 2>&1)"; then
        _fail "the bpsai-pair ${VERSION} lock's signature does not verify against the pinned release key ($(printf '%s' "${_verdict}" | tail -n 1 | cut -c1-160)); nothing installed"
    fi
fi
{ IFS= read -r _problem; IFS= read -r _cli_hashes; } < <(_lock_check "${LOCK}" "${VERSION}" "${LOCK_PACKAGES}" "${CORE_DEPS}")
if [ -n "${_problem}" ]; then
    _fail "the bpsai-pair ${VERSION} lock from ${SOURCE} is refused: ${_problem}; nothing installed"
fi

# -- 5. Cross-check the bpsai-pair hashes against PyPI -------------------------

if ! _why="$(_fetch "${PYPI_JSON_URL}/${VERSION}/json" "${_tmp}/pypi.json")"; then
    _fail "could not read PyPI's digests for bpsai-pair ${VERSION} (${_why}); nothing installed"
fi
_pypi="$(grep -oE '"sha256": *"[0-9a-f]{64}"' "${_tmp}/pypi.json" | grep -oE '[0-9a-f]{64}' || true)"
[ -n "${_pypi}" ] || _fail "PyPI lists no files for bpsai-pair ${VERSION}; nothing installed"
for _h in ${_cli_hashes}; do
    printf '%s\n' "${_pypi}" | grep -qxF "${_h}" \
        || _fail "the lock's bpsai-pair hash ${_h} is not a digest PyPI serves for bpsai-pair ${VERSION}; nothing installed"
done

# -- 6. Install and verify -----------------------------------------------------

echo "[install] Installing bpsai-pair ${VERSION} from its release lock..."
# pip's stderr is left on stderr for the caller to keep.
pip install --require-hashes --no-deps --quiet -r "${LOCK}" \
    || _fail "pip install --require-hashes failed for bpsai-pair ${VERSION}"

_now="$(_installed_version)"
if [ "${_now}" != "${VERSION}" ]; then
    _fail "installed bpsai-pair ${_now:-unknown} does not match ${VERSION} after pip ran; the bpsai-pair on PATH is not the one pip installed"
fi
echo "[install] bpsai-pair ${VERSION} ready."
