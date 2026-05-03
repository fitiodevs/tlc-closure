#!/usr/bin/env bash
# tlc-closure bootstrap — runs once per project, idempotent.
# Self-installs graphify, verifies Dart toolchain, builds initial graph,
# writes .tlc-closure/env.json. Aborts loudly if any step fails.

set -euo pipefail

REPO_ROOT="${TLC_CLOSURE_REPO:-$(pwd)}"
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_DIR="$REPO_ROOT/.tlc-closure"
ENV_FILE="$ENV_DIR/env.json"

mkdir -p "$ENV_DIR"

log()  { printf '[tlc-closure] %s\n' "$*"; }
fail() { printf '[tlc-closure] FATAL: %s\n' "$*" >&2; exit 1; }

# ───────────────────────────────────────────────────────────────
# Step 1 — Detect stack (v0.1 = Dart only)
# ───────────────────────────────────────────────────────────────
log "step 1/6 — detect stack"
[ -f "$REPO_ROOT/pubspec.yaml" ] || fail "tlc-closure v0.1 requires Dart. No pubspec.yaml at $REPO_ROOT. Other languages on the v0.2 roadmap."

DART_BIN="$(command -v dart || true)"
FLUTTER_BIN="$(command -v flutter || true)"
[ -n "$DART_BIN" ] || fail "dart not on PATH. Install Dart/Flutter first."

DART_VERSION="$("$DART_BIN" --version 2>&1 | head -1)"
log "  dart: $DART_VERSION"
[ -n "$FLUTTER_BIN" ] && log "  flutter: $("$FLUTTER_BIN" --version 2>&1 | head -1)"

# ───────────────────────────────────────────────────────────────
# Step 2 — Resolve Python interpreter (graphify-compatible)
# ───────────────────────────────────────────────────────────────
log "step 2/6 — resolve python"
PYTHON=""

# 2a. uv tool
if [ -z "$PYTHON" ] && command -v uv >/dev/null 2>&1; then
    _UV_PY="$(uv tool run graphifyy python -c 'import sys; print(sys.executable)' 2>/dev/null || true)"
    [ -n "$_UV_PY" ] && PYTHON="$_UV_PY"
fi

# 2b. graphify shebang
if [ -z "$PYTHON" ]; then
    GRAPHIFY_BIN="$(command -v graphify 2>/dev/null || true)"
    if [ -n "$GRAPHIFY_BIN" ]; then
        _SHEBANG="$(head -1 "$GRAPHIFY_BIN" | tr -d '#!' | awk '{print $1}')"
        if [ -x "$_SHEBANG" ]; then
            "$_SHEBANG" -c "import graphify" 2>/dev/null && PYTHON="$_SHEBANG"
        fi
    fi
fi

# 2c. fallback
[ -z "$PYTHON" ] && PYTHON="$(command -v python3 || true)"
[ -n "$PYTHON" ] || fail "no python3 on PATH"

log "  python: $PYTHON"

# ───────────────────────────────────────────────────────────────
# Step 3 — Install graphify (idempotent)
# ───────────────────────────────────────────────────────────────
log "step 3/6 — ensure graphify"
if "$PYTHON" -c "import graphify" 2>/dev/null; then
    log "  graphify already installed"
else
    log "  installing graphifyy via $PYTHON -m pip"
    if ! "$PYTHON" -m pip install graphifyy -q 2>/dev/null; then
        log "  retry with --break-system-packages"
        "$PYTHON" -m pip install graphifyy -q --break-system-packages \
            || fail "graphify install failed; install manually with: $PYTHON -m pip install graphifyy"
    fi
    "$PYTHON" -c "import graphify" 2>/dev/null || fail "graphify install reported success but import still fails"
fi

# ───────────────────────────────────────────────────────────────
# Step 4 — tlc references already vendored (forked, not symlinked)
# ───────────────────────────────────────────────────────────────
log "step 4/6 — verify vendored tlc references"
[ -d "$SKILL_DIR/references" ] || fail "skill references missing at $SKILL_DIR/references"
TLC_REF_COUNT="$(find "$SKILL_DIR/references" -maxdepth 1 -name '*.md' | wc -l)"
[ "$TLC_REF_COUNT" -ge 16 ] || fail "expected ≥16 vendored tlc reference files, found $TLC_REF_COUNT"
log "  $TLC_REF_COUNT reference docs vendored"

# ───────────────────────────────────────────────────────────────
# Step 5 — Build / refresh graph
# ───────────────────────────────────────────────────────────────
log "step 5/6 — graph"
mkdir -p "$REPO_ROOT/graphify-out"
"$PYTHON" -c "import sys; open('$REPO_ROOT/graphify-out/.graphify_python','w').write(sys.executable)"

if [ -f "$REPO_ROOT/graphify-out/graph.json" ]; then
    GRAPH_AGE_SECONDS=$(( $(date +%s) - $(stat -c %Y "$REPO_ROOT/graphify-out/graph.json") ))
    GRAPH_AGE_HOURS=$(( GRAPH_AGE_SECONDS / 3600 ))
    log "  existing graph age: ${GRAPH_AGE_HOURS}h"
    if [ "$GRAPH_AGE_HOURS" -gt 24 ]; then
        log "  graph stale (>24h) — incremental update"
        log "  NOTE: graphify --update needs to be invoked from the agent loop (uses subagents)"
        touch "$REPO_ROOT/graphify-out/.needs_update"
    fi
else
    log "  no graph yet — first build must be invoked from the agent loop (uses subagents)"
    touch "$REPO_ROOT/graphify-out/.needs_initial_build"
fi

# ───────────────────────────────────────────────────────────────
# Step 6 — Persist env.json
# ───────────────────────────────────────────────────────────────
log "step 6/6 — write env.json"
cat > "$ENV_FILE" <<JSON
{
  "version": "0.1.0",
  "stack": "dart",
  "repo_root": "$REPO_ROOT",
  "skill_dir": "$SKILL_DIR",
  "python": "$PYTHON",
  "dart": "$DART_BIN",
  "flutter": "${FLUTTER_BIN:-}",
  "dart_version": "$DART_VERSION",
  "bootstrapped_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "graph_path": "$REPO_ROOT/graphify-out/graph.json",
  "needs_initial_build": $([ -f "$REPO_ROOT/graphify-out/.needs_initial_build" ] && echo true || echo false),
  "needs_update": $([ -f "$REPO_ROOT/graphify-out/.needs_update" ] && echo true || echo false),
  "ralph_default_max": 5,
  "exception_mapping": {
    "factories": ["mapToAppException", "AppException.network", "AppException.timeout", "AppException.unauthorized", "AppException.forbidden", "AppException.notFound", "AppException.validation", "AppException.auth", "AppException.storage", "AppException.cancelled", "AppException.unknown"]
  }
}
JSON

log "ready. env.json → $ENV_FILE"
log ""
log "next: agent runs graphify if needs_initial_build=true or needs_update=true,"
log "      then proceeds with the user's tlc command (specify/design/tasks/implement/quick)."
