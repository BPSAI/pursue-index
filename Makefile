# Interpreter for repo scripts. Bare `python` resolves to whichever venv is
# active in the caller's shell; these targets depend on this repo's deps, so
# default to the repo venv. Override with `make PYTHON=... <target>`.
PYTHON ?= .venv/bin/python

# Fail closed: every recipe line runs under bash with errexit + pipefail, so a
# builder piped through `| tail` fails the target when the builder fails
# (plain /bin/sh reports only tail's status). A step whose failure is meant
# to be tolerated must say so explicitly in its recipe.
SHELL := /bin/bash
.SHELLFLAGS := -eo pipefail -c
# .SHELLFLAGS needs GNU make >= 3.82 (which also added the `oneshell`
# feature); older makes ignore it silently, so refuse to run there.
ifeq ($(filter oneshell,$(.FEATURES)),)
$(error GNU make >= 3.82 is required (.SHELLFLAGS); this is $(MAKE_VERSION))
endif

.PHONY: install install-dev scrape-inspect scrape download ocr ingest serve \
        test lint typecheck fmt db-up db-down clean

# ---- setup ----
install:
	uv venv && . .venv/bin/activate && uv pip install -e .

install-dev:
	uv venv && . .venv/bin/activate && uv pip install -e ".[dev]"

# ---- pipeline shortcuts ----
scrape-inspect:
	pursue scrape inspect --out data/inspect/

scrape:
	pursue scrape run --pages all --out data/manifests/release_01.json

download:
	pursue download run --manifest data/manifests/release_01.json

# Paid: make ocr OCR_BUDGET_USD=<cost cap>
ocr:
	pursue ocr run --manifest data/manifests/release_01.json --budget-usd "$(OCR_BUDGET_USD)"

ingest:
	pursue index ingest --manifest data/manifests/release_01.json

serve:
	pursue serve

# ---- dev quality ----
test:
	$(PYTHON) -m pytest

lint:
	ruff check src tests

typecheck:
	mypy src

fmt:
	ruff format src tests
	ruff check --fix src tests

# ---- infra ----
db-up:
	docker compose up -d postgres

db-down:
	docker compose down

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache build dist *.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} +

# ---- Sprint 4n: release runbook automation ----
# Codifies the site release checklist (docs/runbooks/ship-tranche.md).
# `make ship-ready` runs the full deterministic-AC chain pre-commit.

.PHONY: ship-ready
# Order matters: astro-build BEFORE test/gate-mirror so test_dist_dir_exists +
# test_card_page_coverage can see the freshly-built dist tree. `test` is here
# because no CI job runs the unit suite; gate-mirror then mirrors release-gate.
# (Caught 2026-05-22 on a clean rebuild — those integration tests
# rely on web/dist being current.)
#
# build-commit runs before any builder and records the commit whose code builds
# the release. stamp writes data/build-stamp.json after the last data write,
# naming that commit. That is after astro-build: its npm prebuild reruns the
# site generators, and build_csv_archive.mjs stamps a fresh generated_at into
# web/public/data/csv/index.json on every run. The stamp is then required, and its
# commit must be on the published branch, so every release cites code anyone
# can check out.
#
# INTERMEDIATES_LABEL=vX.Y.Z (optional) also packs the release's intermediates
# archive (docs/intermediates.md) after the derivatives are rebuilt and the data
# root is final, rebuild-checks it, and pins it in the stamp; the label is
# checked before any build time is spent. Both hang off the prerequisites
# below (see "Intermediates release asset"), so this line is the same either
# way. Unset, ship-ready is unchanged.
ship-ready: ship-env release-completeness ocr-input-freshness build-commit rebuild-derivatives registry-root snapshot-rotate astro-build stamp asset-budget test gate-mirror arch-check staleness
	@$(PYTHON) scripts/build_stamp.py verify --root . --require --public-ref '$(PUBLIC_REF)'$(INTERMEDIATES_STAMP_ARG)
	@echo ""
	@echo "ship-ready: ALL GATES PASSED. Safe to commit."
	@echo "  next: git add -A && git commit -m '...' && git push origin feature-branch && open PR to main"

# ---- build stamp ----
# The published branch. A release's builder commit must already be on it, so
# the stamp cites code that anyone can fetch and rebuild from.
# Fixed: `override` ignores a PUBLIC_REF given on the command line or in the
# environment, so the publication check cannot be pointed at another ref.
override PUBLIC_REF := origin/main
# Code paths: a change here, committed or not, is code the stamp would not cite.
# The builders, and the site code and build config. The JSON under web/src/data
# is excluded: it is stamped data that the build writes. The code beside it
# (manifest-loader.ts, types.ts) stays checked.
STAMP_CODE_PATHS := src scripts web/scripts web/src ':(exclude,glob)web/src/data/**/*.json' \
	web/package.json web/package-lock.json web/astro.config.mjs Makefile pyproject.toml
# Recorded inside .git (never tracked, never published).
BUILT_WITH = $$(git rev-parse --git-path pursue-build-commit)
# Shell checks that fail closed: if git itself fails, the check fails (an empty
# capture from a failed git must not read as "clean").
# No tracked change and no untracked file under the code paths:
STAMP_CODE_CLEAN = out=$$(git status --porcelain --untracked-files=all -- $(STAMP_CODE_PATHS)) \
	&& test -z "$$out"
# Gitignored files under the code paths can still be imported (a stray
# scripts/x.py shadows a real module). Only .pyc files inside __pycache__/ and
# the package's egg-info directly under src/ are allowed there.
STAMP_NO_IGNORED_CODE = ign=$$(git ls-files --others --ignored --exclude-standard -- $(STAMP_CODE_PATHS)) \
	&& test -z "$$(printf '%s\n' "$$ign" | grep -vE '^$$|(^|/)__pycache__/[^/]+\.pyc$$|^src/[^/]+\.egg-info/' || true)"

.PHONY: build-commit stamp
build-commit:
	@$(STAMP_CODE_CLEAN) \
		|| { echo "build-commit: uncommitted code under $(STAMP_CODE_PATHS)" >&2; exit 1; }
	@$(STAMP_NO_IGNORED_CODE) \
		|| { echo "build-commit: gitignored files under the code paths" >&2; exit 1; }
	@git merge-base --is-ancestor HEAD '$(PUBLIC_REF)' \
		|| { echo "build-commit: HEAD is not on $(PUBLIC_REF); build from published code" >&2; exit 1; }
	@git rev-parse HEAD > "$(BUILT_WITH)"
	@echo "build-commit: building with $$(git rev-parse --short HEAD)"

stamp:
	@test -f "$(BUILT_WITH)" || { echo "stamp: no build-commit recorded" >&2; exit 1; }
	@test "$$(cat "$(BUILT_WITH)")" = "$$(git rev-parse HEAD)" \
		|| { echo "stamp: HEAD moved since build-commit" >&2; exit 1; }
	@$(STAMP_CODE_CLEAN) \
		|| { echo "stamp: code changed during the build" >&2; exit 1; }
	@$(STAMP_NO_IGNORED_CODE) \
		|| { echo "stamp: gitignored files appeared under the code paths" >&2; exit 1; }
	@$(PYTHON) scripts/build_stamp.py write --root . --builder-commit "$$(cat "$(BUILT_WITH)")"$(INTERMEDIATES_STAMP_ARG)

# ---- finds-only change ----
# A finds pull request changes only finds entries, their OG images, the llms*.txt
# built from them and the stamp, on top of an already stamped build. ship-ready
# cannot run there: the finds live under web/src (a stamp code path), and
# build-commit needs HEAD on $(PUBLIC_REF). So:
#   1. check_finds_only_change.py: every path this branch changed since its
#      merge-base with $(PUBLIC_REF) is on the finds allowlist, and the stamp's
#      builder commit is an ancestor of $(PUBLIC_REF), so it is published code.
#   2. the finds builders (llms*.txt, finds OG images), astro-build (its prebuild
#      reruns the site generators) and asset-budget, the same steps ship-ready runs.
#   3. the finds gates ship-ready runs: gate-mirror (finds citations, finds
#      validator, card page coverage, alias destinations, derived payload
#      coverage, qc-coverage) and staleness (it greps the finds entries). A
#      failing gate stops the run before the stamp is rewritten.
#   4. build_stamp.py restamp in place of `stamp`: re-hash the bundle, keeping the
#      stamp's builder commit and intermediates pin (`stamp` needs build-commit).
#   5. the allowlist again, so a builder that wrote outside it fails here, then
#      the stamp is verified against $(PUBLIC_REF) as ship-ready does.
# Left out of ship-ready's prerequisites, none of which reads the finds:
# release-completeness, ocr-input-freshness, registry-root and snapshot-rotate
# check or rewrite the data root, OCR records and manifests, which a finds change
# cannot touch (the allowlist refuses it; the last two would also write outside
# it); build-commit and stamp need HEAD on $(PUBLIC_REF); arch-check is advisory
# and only reads .py files, which a finds change has none of; the full `test`
# suite runs in CI on the pull request, and its finds gates are in gate-mirror.
# Sub-makes keep the steps in this order under `make -j`.
.PHONY: finds-ready
finds-ready:
	@$(PYTHON) scripts/check_finds_only_change.py --root . --public-ref '$(PUBLIC_REF)'
	@$(BUILD_LLMS_TXT)
	@$(BUILD_FINDS_OG_IMAGES)
	@$(MAKE) --no-print-directory astro-build
	@$(MAKE) --no-print-directory gate-mirror
	@$(MAKE) --no-print-directory staleness
	@$(PYTHON) scripts/build_stamp.py restamp --root .
	@$(MAKE) --no-print-directory asset-budget
	@$(PYTHON) scripts/check_finds_only_change.py --root . --public-ref '$(PUBLIC_REF)'
	@$(PYTHON) scripts/build_stamp.py verify --root . --require --public-ref '$(PUBLIC_REF)'
	@echo ""
	@echo "finds-ready: ALL CHECKS PASSED. Safe to commit the finds change."

# Refuse a release before spending build time
# on it when an AUD card has no transcript, a VID/AUD card has no registered
# bytes, or a transcript is channel-duplicated. Repo + data root only.
.PHONY: release-completeness
release-completeness:
	@$(PYTHON) scripts/check_release_completeness.py

# First prerequisite of ship-ready: refuse a run whose interpreter imports another
# checkout's code, that sets PYTHONPATH, or that carries a placeholder label.
# Declared so no other target can run before it, even under `make -j`.
.PHONY: ship-env
# Under `make -j` the first gate must still wait for it.
release-completeness: ship-env
ship-env:
	@INTERMEDIATES_LABEL=$(call shq,$(INTERMEDIATES_LABEL)) $(PYTHON) scripts/check_ship_env.py --root .

# Third prerequisite of ship-ready (after ship-env and release-completeness): every published PDF card's OCR must have read
# the registry's latest bytes, or a verified-re-save disposition must cover the pair.
# Writes data/ocr-input-freshness.json (counts + unverifiable-provenance cards), the
# release record that ship-ready leaves for the commit.
# Ceiling on cards whose OCR input has no recorded sha: warned and counted at or below it,
# failing only above it. Measured on the real corpus 2026-11-21 (PURSUE_DATA_ROOT=
# <the mirror>) 0 unverifiable cards; the default is that count + 5, so a
# few unprovenanced cards warn instead of gating the release. 0 would make the class a
# gate. Lower it as cards are re-OCR'd (see docs/runbooks/ship-tranche.md, step 12).
OCR_MAX_UNVERIFIABLE ?= 5
# Same shape for a published PDF card still without a registry row more than 3 days after
# its release date (unregistered-stale). Measured 2026-11-21: 0 such cards; default 2.
OCR_MAX_UNREGISTERED_STALE ?= 2
# Optional: a file listing this tranche's own new PDF card ids, one per line, when its
# card pages publish before their OCR has run (visual first). Those cards are listed and
# recorded separately and kept out of OCR_MAX_UNVERIFIABLE; every other card counts as
# always, and a sha mismatch on a listed card still fails. Unset, the command is unchanged.
#   make ship-ready OCR_EXEMPT_UNVERIFIABLE_FILE=<file of card ids>
OCR_EXEMPT_UNVERIFIABLE_FILE ?=
.PHONY: ocr-input-freshness
# Under `make -j` it must still wait for the ship-env guard.
ocr-input-freshness: ship-env
ocr-input-freshness:
	@$(PYTHON) scripts/check_ocr_input_freshness.py --record data/ocr-input-freshness.json --max-unverifiable $(OCR_MAX_UNVERIFIABLE) --max-unregistered-stale $(OCR_MAX_UNREGISTERED_STALE)$(if $(OCR_EXEMPT_UNVERIFIABLE_FILE), --exempt-unverifiable-cards $(call shq,$(OCR_EXEMPT_UNVERIFIABLE_FILE)))

.PHONY: asset-budget
# Fail-closed static-asset size gate (mirrors release-gate steps 4d + 6c).
# Workers refuses any single static asset over 25 MiB; every file under
# web/public and the built web/dist must be <= 24 MiB, with chunk manifests
# matching their parts. Runs after astro-build so web/dist is current.
asset-budget:
	$(PYTHON) scripts/check_asset_budget.py

.PHONY: gate-mirror
# Local mirror of CI release-gate checks: snapshot mirror coverage, finds citations,
# finds validator, card page coverage, alias destinations, derived payload coverage.
gate-mirror:
	$(PYTHON) -m pytest tests/unit/test_snapshot_mirror_coverage.py \
	       tests/unit/test_finds_citations.py \
	       tests/unit/test_finds_validator.py \
	       tests/integration/test_card_page_coverage.py \
	       tests/integration/test_alias_destinations.py \
	       tests/integration/test_derived_payload_coverage.py
	@# Mirrors release-gate step 4h: fail-closed, no downgrade switch.
	$(PYTHON) scripts/build_qc_coverage.py --out "$$(mktemp -t qc-coverage.XXXXXX.json)"

.PHONY: staleness
staleness:
	@$(PYTHON) scripts/runbook_staleness_check.py

.PHONY: verify-deploy
verify-deploy:
	@$(PYTHON) scripts/runbook_verify_deploy.py

# Passed to the builders that guard against a shrinking corpus (pages.json,
# embed_index.json). Empty by default: a shrink fails the target. To accept one
# on purpose (audited in data/audit-log.jsonl):
#   make rebuild-derivatives SHRINK_ARGS='--allow-shrink --reason "why"'
SHRINK_ARGS ?=

# The two builders that read the finds; shared by rebuild-derivatives and finds-ready.
BUILD_LLMS_TXT = $(PYTHON) scripts/build_llms_txt.py 2>&1 | tail -1
BUILD_FINDS_OG_IMAGES = $(PYTHON) scripts/build_finds_og_images.py 2>&1 | tail -1

.PHONY: rebuild-derivatives
rebuild-derivatives:
	@echo "==> Rebuild derivatives (mirrors, byte-history, prior-release claims, card-provenance, cards-summary, csv-archive, pages.json, llms.txt, qc-coverage, OG images)"
	@cp data/manifests/latest.json web/src/data/manifest.json
	@# The Worker resolves /card/<old_id> renames from the ASSETS copy, not
	@# data/card-aliases.json (where the ingest gate appends them).
	@cp data/card-aliases.json web/public/data/card-aliases.json
	@cd web && node scripts/build_byte_history.mjs > /dev/null
# Notice only, never a gate: nothing it reports, and no error of its own, stops the rebuild.
	@$(PYTHON) scripts/check_byte_history_verdicts.py || true
	@cd web && node scripts/build_csv_archive.mjs > /dev/null
	@# build_search_data refuses a shrinking corpus (exit 1, ids on stderr). A
	@# bare `| tail -1` would report tail's status and hide the ids, so capture
	@# the output, fail on the builder's own status, and show only the summary
	@# line on success.
	@out=$$($(PYTHON) scripts/build_search_data.py $(SHRINK_ARGS) 2>&1) || { echo "$$out"; exit 1; }; echo "$$out" | tail -1
	@# LS1.4 superseded build_llms_txt.mjs with the Python generator, which is
	@# what release-gate step 4b checks (`build_llms_txt.py --check`). The .mjs
	@# emits no provenance line, so leaving it here silently reverted the
	@# gate-required output and reddened CI on every release that ran the
	@# generator before `make ship-ready`, exactly as the runbook said to.
	@# The `| tail -1` lines below fail the target when the builder fails
	@# (pipefail, see SHELL/.SHELLFLAGS at the top).
	@$(BUILD_LLMS_TXT)
	@$(PYTHON) scripts/build_pages_cleaned.py 2>&1 | tail -1
	@$(PYTHON) scripts/build_photo_card_index.py 2>&1 | tail -1
	@$(PYTHON) scripts/build_video_card_index.py 2>&1 | tail -1
	@$(BUILD_FINDS_OG_IMAGES)
	@# QC status for every distinct card, from the manifest, the clean-QC
	@# bundle, pages.json and the image-observations index. Runs after
	@# build_search_data so it reads the current pages.json. No `| tail`: a
	@# failing builder must fail the target.
	@$(PYTHON) scripts/build_qc_coverage.py
	@# Prior-release claims for this manifest, then the per-card provenance
	@# payload that joins them with the registry, byte history and pages.json.
	@# The claim stages are offline and deterministic. The NTRS search is not
	@# run here (it needs the network): ntrs_carry keeps the earlier results of
	@# unchanged cards, and says how many cards `pursue provenance ntrs` must search.
	@$(PYTHON) -m pursue_index.tier0_sweep
	@$(PYTHON) -m pursue_index.identifier_resolver
	@$(PYTHON) -m pursue_index.ntrs_carry
	@$(PYTHON) -m pursue_index.era_bucketing
	@cd web && node scripts/build_card_provenance.mjs
	@# Reads card-provenance.json for the homepage's prior-release filter.
	@cd web && node scripts/build_cards_summary.mjs > /dev/null
	@# Derived retrieval/browse payloads that feed /chat, /search, /atlas and
	@# the gallery. These generators worked but nothing invoked them, so the
	@# deployed embed_index.json / atlas-layout.json / video-posters tracked
	@# the manifest only when someone remembered to run them by hand.
	@#
	@# No `| tail` here: piping masks the exit code, and a builder that exits
	@# non-zero must fail the target rather than leave a stale payload behind.
	@# Their output is a line or two anyway.
	@#
	@# Order is load-bearing. atlas runs LAST because it is the one with
	@# optional imports (the projection stack) and so the one most likely to
	@# be missing a dependency; embed and posters must have already landed
	@# when it does, or an atlas that cannot import leaves them unbuilt too.
	@# embed precedes atlas because atlas projects the embed index.
	@#
	@# Requires the NAS embed root + r2-mirror (present in the operator ship
	@# env; same precondition as embed above).
	@echo "==> Propagate derived payloads (embed / posters / atlas)"
	@$(PYTHON) scripts/build_embed_data.py $(SHRINK_ARGS)
	@# The Worker's retrieval text (data/retrieve/): pages.json cut to what
	@# /api/retrieve reads, sharded in embed_index row order. Needs both of
	@# them current, so it runs right after embed; committed files only.
	@$(PYTHON) scripts/build_retrieve_rows.py
	@$(PYTHON) scripts/build_video_posters.py
	@$(PYTHON) scripts/build_atlas_layout.py
	@# Catch-all: split any web/public/data payload still over the 24 MiB
	@# static-asset budget (the builders above already write through the
	@# chunk writer; this covers any other generator). `asset-budget` is
	@# what fails an oversize tree.
	@$(PYTHON) scripts/chunk_public_assets.py

.PHONY: registry-root
registry-root:
	@echo "==> Recompute registry-root"
	@$(PYTHON) scripts/registry_root.py \
		--registry data/asset-bytes-registry.jsonl \
		--root data/registry-root.txt \
		--manifest data/registry-root-manifest.txt

.PHONY: snapshot-rotate
snapshot-rotate:
	@echo "==> Rotate manifest snapshot (only if csv_sha differs from latest indexed)"
	@$(PYTHON) scripts/runbook_snapshot_rotate.py

.PHONY: arch-check
arch-check:
	@echo "==> Arch check (modified .py source files)"
	@# Advisory by design: a finding is printed, not fatal. Under pipefail
	@# that has to be explicit, as does "no modified files" (grep exits 1).
	@modified=$$(git diff --name-only HEAD | { grep -E '^(src|scripts)/.*\.py$$' || true; } | sed -n '1,20p'); \
	if [ -n "$$modified" ]; then \
		for f in $$modified; do \
			bpsai-pair arch check "$$f" 2>&1 | tail -3 \
				|| echo "  arch check exited non-zero for $$f (advisory, not blocking)"; \
		done; \
	else \
		echo "  (no modified .py source files to check)"; \
	fi

.PHONY: astro-build
astro-build:
	@echo "==> Astro build"
	@# Fails the target when the build fails; prints the full build output
	@# in that case, only the summary tail on success.
	@cd web && { out=$$(npm run build 2>&1) || { echo "$$out"; exit 1; }; echo "$$out" | tail -3; }

.PHONY: hooks-install
hooks-install:
	@bash scripts/install-hooks.sh

# The operator's local display-date approval UI (port 5555 by default):
#   make dates-ui [DATES_UI_ARGS='--port 5556 --no-browser']
.PHONY: dates-ui
dates-ui:
	$(PYTHON) scripts/curate_dates_ui.py $(DATES_UI_ARGS)

# Pin /removed preservation copies into the integrity layer (operator-run,
# needs R2 credentials in the environment):
#   make pin-removed [PIN_REMOVED_ARGS=--dry-run]
.PHONY: pin-removed
pin-removed:
	$(PYTHON) scripts/r2_pin_removed.py $(PIN_REMOVED_ARGS)

# ---- Release artifacts ----
# Rebuild the published payloads from a release's intermediates asset alone
# (docs/intermediates.md):
#   make intermediates-check TARBALL=<path to .tar.gz> EXPECT=<sha256 from the release notes>
# (ALLOW_UNPINNED=1 in place of EXPECT accepts SHA256SUMS alone, which only
# catches corruption.)
.PHONY: intermediates-check
intermediates-check:
	@test -n "$(TARBALL)" || { echo "TARBALL=<intermediates-<tag>.tar.gz> is required" >&2; exit 2; }
	$(PYTHON) scripts/intermediates.py rebuild-check --tarball "$(TARBALL)" \
		$(if $(EXPECT),--expect-sha256 "$(EXPECT)") $(if $(ALLOW_UNPINNED),--allow-unpinned)

# ---- Intermediates release asset ----
# Packed outside the repository, under the data root, one directory per label.
# INTERMEDIATES_LABEL feeds ship-ready (above); TAG feeds release-intermediates.
INTERMEDIATES_LABEL ?=
RELEASE_ASSETS = $(PURSUE_DATA_ROOT)/release-assets
INTERMEDIATES_DIR = $(RELEASE_ASSETS)/$(INTERMEDIATES_LABEL)
INTERMEDIATES_TARBALL = $(INTERMEDIATES_DIR)/intermediates-$(INTERMEDIATES_LABEL).tar.gz
INTERMEDIATES_STAMP_ARG = $(if $(INTERMEDIATES_LABEL), --intermediates "$(INTERMEDIATES_TARBALL)")
# A value single-quoted for the shell, so a label is tested, never run.
shq = '$(subst ','\'',$(1))'
SEMVER_TAG_RE = ^v[0-9]+\.[0-9]+\.[0-9]+$$

.PHONY: intermediates-label intermediates-pack release-intermediates
# Only with a label: refuse a bad one before ship-ready's first gate, and pack
# before stamp, which pins the tarball. In ship-ready that is after
# rebuild-derivatives (astro-build's prebuild does not touch the payloads
# rebuild-check compares).
ifneq ($(INTERMEDIATES_LABEL),)
release-completeness: intermediates-label
# Declared, not left to ship-ready's prerequisite order, so `make -j` can't
# pack before the data root is final.
intermediates-pack: rebuild-derivatives
stamp: intermediates-pack
endif

intermediates-label:
	@[[ $(call shq,$(INTERMEDIATES_LABEL)) =~ $(SEMVER_TAG_RE) ]] \
		|| { printf 'intermediates-label: INTERMEDIATES_LABEL=%s is not vX.Y.Z\n' \
			$(call shq,$(INTERMEDIATES_LABEL)) >&2; exit 2; }
	@test -n $(call shq,$(PURSUE_DATA_ROOT)) \
		|| { echo "intermediates-label: INTERMEDIATES_LABEL needs PURSUE_DATA_ROOT, the data root to pack from" >&2; exit 2; }
	@repo=$$(realpath .); out=$$(realpath -m $(call shq,$(INTERMEDIATES_DIR))); \
	case "$$out/" in "$$repo"/*) \
		echo "intermediates-label: the out dir $$out must be outside the repository" >&2; exit 2;; esac

# Pack from the data root, then prove the payloads rebuild from the archive
# alone, pinned to the SHA256SUMS the pack just wrote.
intermediates-pack: intermediates-label
	@echo "==> Pack intermediates $(INTERMEDIATES_LABEL) into $(INTERMEDIATES_DIR)"
	@$(PYTHON) scripts/intermediates.py pack --data-root "$(PURSUE_DATA_ROOT)" \
		--out-dir "$(INTERMEDIATES_DIR)" --label "$(INTERMEDIATES_LABEL)"
	@$(PYTHON) scripts/intermediates.py rebuild-check --tarball "$(INTERMEDIATES_TARBALL)" \
		--expect-sha256 "$$(cut -d' ' -f1 "$(INTERMEDIATES_DIR)/SHA256SUMS")"

# Operator-run, after `gh release create <tag>` (docs/runbooks/ship-tranche.md):
#   make release-intermediates TAG=vX.Y.Z
# Checks the packed files against SHA256SUMS, then scripts/release_intermediates.py
# refuses unless the stamp at HEAD pins the tarball and no QC row carries a
# dropped field, and only then uploads both files to the existing Release. It
# never creates the Release, edits its notes, or replaces an asset.
release-intermediates:
	@[[ $(call shq,$(TAG)) =~ $(SEMVER_TAG_RE) ]] \
		|| { printf 'release-intermediates: TAG=vX.Y.Z is required (got %s)\n' \
			$(call shq,$(TAG)) >&2; exit 2; }
	@test -n $(call shq,$(PURSUE_DATA_ROOT)) \
		|| { echo "release-intermediates: PURSUE_DATA_ROOT is not set" >&2; exit 2; }
	cd "$(RELEASE_ASSETS)/$(TAG)" && sha256sum -c SHA256SUMS
	$(PYTHON) scripts/release_intermediates.py --tag "$(TAG)" --dir "$(RELEASE_ASSETS)/$(TAG)" --root .

.PHONY: bundle-copy
bundle-copy:
	@if [ -z "$$PURSUE_DATA_ROOT" ]; then \
		echo "bundle-copy: PURSUE_DATA_ROOT not set"; \
		exit 1; \
	fi
	@nas_root="$$PURSUE_DATA_ROOT"; \
	v_dir=""; best=-1; \
	for d in "$$nas_root/curate/published"/v[0-9]*; do \
		n="$${d##*/v}"; \
		case "$$n" in ""|*[!0-9]*) continue;; esac; \
		if [ -d "$$d" ] && [ "$$n" -gt "$$best" ]; then best="$$n"; v_dir="$$d"; fi; \
	done; \
	if [ -z "$$v_dir" ]; then \
		echo "bundle-copy: no published version directories found in $$nas_root/curate/published"; \
		exit 1; \
	fi; \
	bundle="$$v_dir/clean-qc-bundle.json"; \
	if [ -f "$$bundle" ]; then \
		dest="$${BUNDLE_DEST:-web/public/data/clean-qc-bundle.json}"; \
		mkdir -p "$$(dirname "$$dest")"; \
		src_bytes=$$(wc -c < "$$bundle"); \
		cp "$$bundle" "$$dest"; \
		dest_bytes=$$(wc -c < "$$dest"); \
		echo "bundle-copy: copied $$bundle"; \
		echo "  source: $$src_bytes bytes"; \
		echo "  dest: $$dest_bytes bytes"; \
		exit 0; \
	fi; \
	echo "bundle-copy: clean-qc-bundle.json not found in $$v_dir"; \
	exit 1
