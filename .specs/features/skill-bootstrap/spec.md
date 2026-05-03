# Feature: skill-bootstrap

> Dogfood: this skill specifies its own v0.1 boundaries using its own tlc spec format.

## Vision

Make tlc-closure usable in any Dart/Flutter project with zero manual setup, zero "would you like to install" prompts, and zero degraded modes. The skill must be self-sufficient: install its own dependencies, verify its toolchain, and refuse to operate when preconditions are unmet.

## P1: Self-bootstrap on first invocation ⭐ MVP

**User Story:** As a Flutter dev opening tlc-closure for the first time in my project, I want the skill to make itself ready without asking me to install graphify or set anything up.

| ID | Acceptance Criteria |
|---|---|
| BOOT-01 | WHEN scripts/bootstrap.sh runs in a project with pubspec.yaml THEN it SHALL detect Dart, resolve a Python interpreter, and install graphifyy via pip |
| BOOT-02 | WHEN pubspec.yaml is missing THEN bootstrap SHALL abort with "tlc-closure v0.1 requires Dart" |
| BOOT-03 | WHEN graphify is already importable THEN bootstrap SHALL skip the install step |
| BOOT-04 | WHEN a graph already exists AND is ≤24h old AND no git diff in tracked code THEN bootstrap SHALL reuse it |
| BOOT-05 | WHEN bootstrap completes THEN .tlc-closure/env.json SHALL contain stack, python path, dart path, graph timestamp, exception_mapping factories |
| BOOT-06 | WHEN any bootstrap step fails THEN the skill SHALL abort with a step-numbered error pointing at the failure (no degraded modes) |

## P1: Closure scan walks graph for one task ⭐ MVP

**User Story:** As a dev running `Implement T3`, I want the skill to list every node that must move with T3, so I see touchpoints up front instead of discovering them post-commit.

| ID | Acceptance Criteria |
|---|---|
| SCAN-01 | WHEN closure-scan runs for a task with a graphify-known anchor THEN it SHALL emit BFS depth=2 neighbors as touchpoints in closure.md |
| SCAN-02 | WHEN a task adds a new symbol with no graph node THEN scan SHALL synthesise touchpoints from templates/dart-layering.yaml |
| SCAN-03 | WHEN graph confidence < 0.6 AND relation != EXTRACTED THEN the touchpoint SHALL be marked weak_link / advisory, not blocking |
| SCAN-04 | WHEN anchor resolution is ambiguous (>3 candidates) THEN scan SHALL ask the user before proceeding |
| SCAN-05 | WHEN graph timestamp > 24h THEN scan SHALL trigger graphify --update before proceeding |

## P2: Closure verify runs Dart rule catalog

**User Story:** As a dev finishing T3, I want every touchpoint validated by automated rules so I know what's still open before I commit.

| ID | Acceptance Criteria |
|---|---|
| VERIFY-01 | WHEN verify runs for T3 THEN it SHALL execute every rule listed in each touchpoint's `must` field |
| VERIFY-02 | WHEN any rule fails for a touchpoint THEN that touchpoint state SHALL remain `open` |
| VERIFY-03 | WHEN dart analyze produces error or warning diagnostics in a touchpoint file THEN type_match SHALL fail |
| VERIFY-04 | WHEN a @freezed file's .freezed.dart is missing or older than the source THEN freezed_generated SHALL fail |
| VERIFY-05 | WHEN a touchpoint completes all rules THEN it SHALL be marked closed with a `pass` evidence record per rule |
| VERIFY-06 | WHEN all touchpoints close THEN verify SHALL report GREEN and exit 0 |
| VERIFY-07 | WHEN any toolchain failure occurs (dart not on PATH, graph corrupt) THEN verify SHALL report RED and exit 2 |

## P2: RalphLoop iterates until clean or stalled

**User Story:** As a dev who got `PARTIAL` from verify, I want the skill to re-prompt Execute automatically with the open touchpoints, until clean or capped.

| ID | Acceptance Criteria |
|---|---|
| RALPH-01 | WHEN verify returns PARTIAL THEN RalphLoop SHALL re-prompt Execute with open touchpoints injected |
| RALPH-02 | WHEN iter reaches default cap of 5 THEN RalphLoop SHALL exit with reason=max_iter |
| RALPH-03 | WHEN iter N closes the same count and same open ids as iter N-1 THEN RalphLoop SHALL exit with reason=stalled |
| RALPH-04 | WHEN RalphLoop exits via any path THEN it SHALL append telemetry (iter count, tokens, walltime) to STATE.md |
| RALPH-05 | WHEN RalphLoop completes cleanly (all closed) THEN it SHALL allow tlc Execute to proceed to commit |
| RALPH-06 | WHEN RalphLoop is interrupted by user THEN it SHALL persist iteration log so resume work can pick up state |

## P3: v0.2 multi-language roadmap

| ID | Acceptance Criteria |
|---|---|
| LANG-01 | TypeScript: tsc --noEmit + eslint as type_match equivalent; jest/vitest as test_passes |
| LANG-02 | Python: pyright --outputjson + pytest --collect-only |
| LANG-03 | Go: go list -deps + go vet |
| LANG-04 | Per-project layering.yaml override at .tlc-closure/layering.yaml |
| LANG-05 | MCP server exposing tlc_closure_scan, tlc_closure_verify, ralph_status tools |

## Out of scope (v0.1)

- Multi-stack auto-detection beyond Dart
- Web UI / dashboard
- Parallel RalphLoop across multiple tasks
- Token cost tracking that integrates with Anthropic billing API
- Automatic PR description generation from closure logs
