#!/usr/bin/env bash
# tlc-closure verify — runs all closure rules for a single task and writes
# verify.md iteration block. Exits 0 if all touchpoints closed, 1 if PARTIAL,
# 2 if RED (toolchain / graph failure).

set -euo pipefail

TASK_ID="${1:-}"
[ -n "$TASK_ID" ] || { echo "usage: verify.sh <task-id>"; exit 2; }

REPO_ROOT="${TLC_CLOSURE_REPO:-$(pwd)}"
ENV_FILE="$REPO_ROOT/.tlc-closure/env.json"
[ -f "$ENV_FILE" ] || { echo "FATAL: bootstrap not run. Execute scripts/bootstrap.sh first."; exit 2; }

PYTHON="$(grep -oP '"python"\s*:\s*"\K[^"]+' "$ENV_FILE")"
SKILL_DIR="$(grep -oP '"skill_dir"\s*:\s*"\K[^"]+' "$ENV_FILE")"

# Hand off to Python verifier — bash is too weak for the rule catalog.
"$PYTHON" "$SKILL_DIR/scripts/dart_scanner/verify.py" \
    --task "$TASK_ID" \
    --repo "$REPO_ROOT" \
    --env  "$ENV_FILE"
