# Changelog

All notable changes to tlc-closure are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) · [SemVer](https://semver.org/spec/v2.0.0.html).

## [0.1.0] — 2026-05-03

### Added — initial public release

- **SKILL.md** — entry point describing the 5-phase pipeline (Specify → Design → Tasks → Closure → Execute) with auto-RalphLoop wrapping Execute.
- **Forked references/** — full vendored copy of tlc-spec-driven (CC-BY-4.0): project-init, roadmap, brownfield-mapping, concerns, specify, discuss, design, tasks, implement, validate, quick-mode, session-handoff, state-management, coding-principles, context-limits, code-analysis. Unmodified at v0.1.
- **New references** — closure-scan.md, closure-plan.md, closure-verify.md, ralph-loop.md.
- **scripts/bootstrap.sh** — auto-detects Dart, resolves Python interpreter, installs `graphifyy` via pip, persists `.tlc-closure/env.json`, refuses to operate when preconditions fail.
- **scripts/verify.sh** + **scripts/dart_scanner/verify.py** — Dart rule catalog: file_exists, type_match, import_resolved, exception_mapping, backendconfig_switch, datasource_wired, freezed_generated, test_exists, test_passes, route_registered, preview_registered, graph_edge_present, no_dead_call, parallel_impl_consistent.
- **scripts/dart_scanner/scan.py** — graphify BFS depth=2 traversal + layering synthesis from `templates/dart-layering.yaml`.
- **scripts/ralph/loop.py** — status / prompt / record / decide subcommands; cap=5; zero-progress stall detection; per-task transcripts at `.tlc-closure/ralph/<task>.json`.
- **templates/** — dart-layering.yaml (forward touchpoint synthesis), closure-block.md (closure.md schema), ralph-prompt.md (re-prompt template).
- **.specs/features/skill-bootstrap/spec.md** — dogfood spec: 28 acceptance criteria across BOOT, SCAN, VERIFY, RALPH, LANG epics.
- **Licensing** — LICENSE (Apache-2.0), LICENSE-tlc (CC-BY-4.0 vendored attribution), LICENSE-graphify (MIT integrated dependency notice).
- **README.md** — bilingual EN / PT-BR with badges, install instructions, lineage, v0.2 roadmap.

### Scope (v0.1)

- Dart / Flutter only.
- Self-bootstrap with no degraded modes — refuses to operate on stale graph or missing pubspec.yaml.

### Known limitations

- v0.1 supports a single project at a time per `.tlc-closure/env.json`.
- Closure scan requires `graphify` to have been run; bootstrap defers the first build to the agent loop because graphify uses subagents.
- The fallback closure parser (when PyYAML is missing) loses fidelity on subtask metadata. Recommend `pip install pyyaml` for full feature parity.

## Roadmap (v0.2 candidates)

- TypeScript / Python / Go scanners.
- Per-project `.tlc-closure/layering.yaml` override.
- MCP server exposing scan/verify/ralph_status as tools.
- Parallel RalphLoop across multiple tasks (with shared graph lock).
- Token cost integration with Anthropic billing API.
