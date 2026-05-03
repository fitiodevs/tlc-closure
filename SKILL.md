---
name: tlc-closure
description: "Fork augmented of tlc-spec-driven + graphify. Adds a Closure layer between Tasks and Execute that walks the dependency graph of every task, lists touchpoints (callers, mappers, providers, routes, tests, preview), converts each into a closure subtask, and runs an auto RalphLoop that re-verifies until zero loose ends remain. Self-bootstraps graphify and tlc-spec-driven on first run. v0.1 supports Dart only. Trigger: /tlc-closure, /closure, 'close the loose ends', 'verify nothing is left open', 'no pontas abertas'."
license: Apache-2.0
metadata:
  author: Fitio Devs
  version: 0.1.0
  language: dart
  upstream:
    - tlc-spec-driven (CC-BY-4.0, Felipe Rodrigues / Tech Lead's Club)
    - graphify (https://github.com/safishamsi/graphify)
---

# tlc-closure — No Loose Ends

A fork augmented of [tlc-spec-driven] + [graphify]. Plans like tlc, audits like graphify, and adds a **Closure phase** that turns every task into a graph-verified contract: a task is *done* only when every dependent node confirms it is closed.

```
┌──────────┐   ┌──────────┐   ┌─────────┐   ┌─────────┐   ┌─────────┐
│ SPECIFY  │ → │  DESIGN  │ → │  TASKS  │ → │ CLOSURE │ → │ EXECUTE │
└──────────┘   └──────────┘   └─────────┘   └─────────┘   └─────────┘
   required      optional       optional      injected     required
                                              by skill
                                                  ↓
                                              RalphLoop
                                              (auto, cap=5)
```

> **Closure is not a new ceremony.** It runs *inside* tlc's Execute phase, between "plan task" and "implement task". For every task, it reads the graph, lists every node that must move with it, and only allows commit when the graph confirms nothing was orphaned.

## What this skill is for

You finish features but the project keeps accumulating loose ends — function declared but never called, entity added but mapper missing, route created but no preview, controller wired but no test. tlc-closure exists to prevent that class of debt at the moment of implementation.

It does this by:

1. **Forking the entire tlc-spec-driven pipeline.** Specify, Design, Tasks, Execute, Quick mode, Brownfield mapping, STATE.md memory — all preserved, all in `references/`.
2. **Embedding graphify as a precondition.** The skill auto-installs graphify on first run and refuses to operate on a stale graph (>24h old or git-dirty since last `graphify update`).
3. **Adding a Closure phase.** Between Tasks and Execute, every task is expanded into closure subtasks derived from graph traversal. See [closure-scan.md](references/closure-scan.md), [closure-plan.md](references/closure-plan.md), [closure-verify.md](references/closure-verify.md).
4. **Wrapping Execute in a RalphLoop.** Verify fails → loop injects open-ends as next prompt → re-execute → re-verify. Caps at 5 iterations or zero-progress detection. See [ralph-loop.md](references/ralph-loop.md).

## Auto-Sizing (inherited from tlc)

| Scope       | What                     | Specify | Design | Tasks | **Closure** | Execute |
|-------------|--------------------------|---------|--------|-------|-------------|---------|
| **Small**   | ≤3 files, one sentence   | Quick mode | — | — | scan only (no loop) | inline |
| **Medium**  | Clear feature, <10 tasks | brief | inline | implicit | **on** | + verify |
| **Large**   | Multi-component feature  | full | full | full | **on** | per-task verify |
| **Complex** | Ambiguity, new domain    | full + discuss | + research | + parallel | **on + ralph** | + UAT |

**Closure is opt-out, not opt-in.** Any task that touches `lib/`, `domain/`, `data/`, `presentation/` (or stack-equivalent) gets closure unless the user says `--no-closure`. Pure config / docs / copy tasks skip closure automatically.

## Project Structure

Everything from tlc lives in `.specs/`. Closure adds three things:

```
.specs/
├── project/              ← from tlc (PROJECT, ROADMAP, STATE)
├── codebase/             ← from tlc (brownfield 7 docs)
├── features/<feature>/
│   ├── spec.md           ← from tlc
│   ├── design.md         ← from tlc
│   ├── tasks.md          ← from tlc
│   ├── closure.md        ← NEW: graph-derived subtasks per task
│   └── verify.md         ← NEW: closure verify reports per iteration
└── quick/                ← from tlc

graphify-out/             ← managed by graphify (auto-installed)
.tlc-closure/             ← skill-private state
├── env.json              ← detected stack, interpreter paths
├── ralph/                ← per-task loop transcripts
└── cache/                ← AST diff cache for fast re-verify
```

## Self-Bootstrap (mandatory first step)

On first invocation in any project, the skill installs its own dependencies. **It does not ask, recommend, or skip — it installs.**

```bash
bash scripts/bootstrap.sh
```

What `bootstrap.sh` does, in order:

1. **Detect stack.** v0.1 requires Dart. If `pubspec.yaml` is missing, abort with `tlc-closure v0.1 requires Dart. Other languages on the v0.2 roadmap.`
2. **Resolve Python interpreter** (same logic as graphify SKILL.md Step 1 — try `uv tool`, then graphify shebang, then `python3`). Persist to `.tlc-closure/env.json`.
3. **Install graphify** (`pip install graphifyy` via the resolved interpreter, with `--break-system-packages` fallback).
4. **Vendor tlc-spec-driven references** (already in `references/` of this skill — no install needed since it is forked, not symlinked).
5. **Run `graphify <repo> --update`** if `graphify-out/graph.json` exists, otherwise `graphify <repo>` (full pipeline).
6. **Write `.tlc-closure/env.json`** with detected stack, paths, graph timestamp.
7. **Print readiness banner** and continue with the user's request.

If any step fails, abort with a clear error pointing at the failing step. Do not proceed in degraded mode — closure without graph = false confidence.

## The Closure Phase

For each task in `tasks.md` (or the implicit task list when Tasks was skipped), Closure produces:

```yaml
task: T3
title: Add SupabaseRunningSplitsDataSource
graph_anchor: data_sources_supabase_running_splits   # node id from graphify
touchpoints:
  - id: domain_running_splits_repo_abstract
    relation: implemented_by
    must:    [type_match, exception_mapping]
    state:   open
  - id: providers_running_splits_repo_provider
    relation: provided_by
    must:    [backendconfig_switch, datasource_wired]
    state:   open
  - id: presentation_running_finished_splits_card
    relation: consumes
    must:    [import_resolved, no_dead_call]
    state:   open
  - id: test_running_splits_repo_test
    relation: covers
    must:    [exists, passes]
    state:   open
verify_cmd: bash scripts/verify.sh T3
ralph_max_iter: 5
```

**Closure subtasks block commit** until every `state: open` flips to `closed`. See [closure-verify.md](references/closure-verify.md) for the closure rules per stack.

For Dart (v0.1), a touchpoint is `closed` when:
- File exists at expected path
- `dart analyze --fatal-infos --fatal-warnings` reports zero issues for the file
- All imports resolve (no `unused_import` / `uri_does_not_exist`)
- If `@freezed` or `@JsonSerializable`: `.freezed.dart` / `.g.dart` exist and are newer than the source
- If a test was declared as touchpoint: it runs and passes (`flutter test <path>`)
- Graph re-extraction (`graphify --update`) shows the expected edge

## RalphLoop (auto)

After every Execute attempt, the skill runs `verify`. If any touchpoint is still `open`:

```
Iteration N (cap 5):
  open touchpoints: 2
    - providers_running_splits_repo_provider [missing BackendConfig switch]
    - test_running_splits_repo_test          [does not exist]
  → re-prompting Execute with these as next instructions
```

The loop:
- **Caps at 5 iterations** (configurable via `--ralph-max <n>`).
- **Stops on zero progress** — if iteration N closed the same number of touchpoints as N-1, abort with a `loop stalled` report and hand control back to the user.
- **Persists transcripts** in `.tlc-closure/ralph/<feature>/<task>/iter-NN.md` for audit.
- **Emits telemetry**: nodes_closed_per_iter, total_tokens, walltime. Appended to `STATE.md` so `Resume work` can see closure history.

Full algorithm in [ralph-loop.md](references/ralph-loop.md).

## Commands

**Inherited from tlc** (all reference files vendored under `references/`):

| Trigger | Reference |
|---------|-----------|
| Initialize project | [project-init.md](references/project-init.md) |
| Map codebase | [brownfield-mapping.md](references/brownfield-mapping.md) |
| Specify feature | [specify.md](references/specify.md) |
| Discuss gray areas | [discuss.md](references/discuss.md) |
| Design feature | [design.md](references/design.md) |
| Break into tasks | [tasks.md](references/tasks.md) |
| Implement task | [implement.md](references/implement.md) (overridden — see below) |
| Validate / UAT | [validate.md](references/validate.md) |
| Quick fix | [quick-mode.md](references/quick-mode.md) |
| Pause / resume | [session-handoff.md](references/session-handoff.md) |

**New in tlc-closure:**

| Trigger | Reference |
|---------|-----------|
| `Scan task closure`, `what does this task touch` | [closure-scan.md](references/closure-scan.md) |
| `Plan closure`, `expand task into closure subtasks` | [closure-plan.md](references/closure-plan.md) |
| `Verify closure`, `is the task fully closed` | [closure-verify.md](references/closure-verify.md) |
| `Run ralph`, `loop until clean`, `close the loose ends` | [ralph-loop.md](references/ralph-loop.md) |

## Override of `implement.md` (Execute)

The vendored `implement.md` is unchanged in content but the **execution wrapper** is different:

```
For each task:
  1. tlc.plan(task)              ← unchanged
  2. closure.scan(task)          ← NEW: graphify traversal
  3. closure.plan(task)          ← NEW: writes closure subtasks
  4. tlc.implement(task)         ← unchanged
  5. closure.verify(task)        ← NEW
  6. if open touchpoints:
       ralph.loop(task)          ← NEW: re-implement+verify ≤5x
  7. tlc.commit(task)            ← unchanged, but blocked if step 5/6 fail
```

When the user says `Implement T3`, the skill follows steps 1–7 silently for steps 2/3/5/6, surfacing only when ralph triggers or when verify fails terminally.

## Graph freshness rules

- The graph must be ≤24h old AND have no git diff in tracked code paths since the last `graphify update`.
- If stale: skill runs `graphify --update` automatically before Closure. Token cost is shown to the user.
- If the user is offline / no API key: AST-only mode (skip semantic edges). Closure still works — it just loses INFERRED edges, which is acceptable for v0.1.

## Honesty rules (inherited from graphify, extended)

- Never invent a touchpoint. If unsure, mark it `AMBIGUOUS` and ask the user before counting it as `closed`.
- Never declare `closure.verify` green when any touchpoint is `open` — even ones the user said to ignore. Use `--skip-touchpoint <id>` explicitly and log it in STATE.md.
- Never silently skip a stale graph. Re-extract or abort.
- Never run RalphLoop past `cap` or past zero-progress.
- The skill never guesses the user's intent on `loop stalled` — it always hands back control.

## Knowledge Verification Chain (inherited from tlc)

When researching, designing, or making any technical decision:

```
Step 1: Codebase + graph (graphify query)  ← graph-first, codebase second
Step 2: Project docs (.specs/, README, inline)
Step 3: Context7 MCP
Step 4: Web search (official docs)
Step 5: Flag as uncertain
```

Closure adds a hard constraint to Step 1: **always query the graph before grep**. The graph traverses INFERRED edges grep cannot see.

## License & lineage

Apache-2.0. Forked from tlc-spec-driven (CC-BY-4.0, Felipe Rodrigues — see [LICENSE-tlc](LICENSE-tlc)) and integrates graphify (MIT, Safi Shamsi — see [LICENSE-graphify](LICENSE-graphify)). Closure layer, RalphLoop integration, and Dart bootstrap are original work © Fitio Devs, Apache-2.0.
