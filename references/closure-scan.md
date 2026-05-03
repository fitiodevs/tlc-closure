# Closure Scan

Walk the dependency graph for a single task and emit a list of *touchpoints* — graph nodes that must move with the task or it counts as a loose end.

## When this runs

Automatically, between `tlc.plan(task)` and `tlc.implement(task)` in Execute. Also runnable on demand: `Scan task closure T3` or `What does this task touch`.

## Inputs

- `task` — the task object from `tasks.md` (or the inline task list when Tasks was skipped).
- `.tlc-closure/env.json` — interpreter, stack, graph timestamp.
- `graphify-out/graph.json` — must be fresh (skill re-extracts via Self-Bootstrap if stale).

## Algorithm

```
1. Resolve graph anchor.
   - If task.title names a symbol (function, class, file): match it against G.nodes by label + source_file.
   - If task.title is descriptive (e.g. "Add login validation"):
       a) Pull "Where" path from task body (tlc tasks.md format).
       b) Match by source_file path.
   - If still ambiguous: ask the user before proceeding.
   Output: graph_anchor = node_id.

2. Expand neighborhood.
   - BFS depth=2 from graph_anchor.
   - Filter to nodes whose source_file is inside the project's tracked dirs.
   - Drop nodes with confidence < 0.6 unless the relation is EXTRACTED.

3. Classify each neighbor by relation type → touchpoint kind.
   See "Relation → touchpoint" table below.

4. For each touchpoint, infer required closure rules from the stack.
   See closure-verify.md for the rule catalog (Dart v0.1).

5. Write `.specs/features/<feature>/closure.md` (one block per task).
   See "Output schema" below.
```

## Relation → touchpoint (Dart v0.1)

| graphify edge relation | touchpoint kind | what must close |
|---|---|---|
| `imports`, `import` | import_resolved | file exists, no `uri_does_not_exist`, no `unused_import` |
| `calls` | caller_alive | call site still type-checks; no `undefined_method` |
| `implements` | impl_complete | all abstract members implemented; analyzer green |
| `extends` | extension_intact | no breaking signature change in subclass |
| `provides` (Riverpod) | provider_wired | provider exists, dependency injected, BackendConfig switch present if applicable |
| `consumes` | consumer_compiles | widget/controller using the symbol still compiles |
| `references` (doc/comment) | doc_link_valid | referenced symbol still exists |
| `cites` | spec_link_valid | spec or design doc still references existing IDs |
| `shares_data_with` | data_contract_intact | shared entity/DTO unchanged or both sides updated |
| `rationale_for` | rationale_still_applies | comment / doc explanation still matches code |
| `semantically_similar_to` (INFERRED, ≥0.7) | parallel_impl_consistent | sibling implementations stayed consistent |

For **NEW symbols** (task adds something that has no existing graph node yet), the scan also synthesises forward touchpoints from the project's standard layering rules:

- `domain/entities/X` → expects `data/mappers/X_mapper`, at least one consumer in `presentation/`
- `domain/repositories/X_repository` (abstract) → expects `data/repositories/X_repository_impl`, provider in `presentation/providers/`
- `data/datasources/X_datasource` → expects either Firebase or Supabase impl + BackendConfig switch
- `presentation/pages/X_page` → expects route in `router/app_routes.dart` + entry in `router/app_router.dart`
- Design system widget changed/added → expects entry in `lib/core/theme/preview/design_system_preview.dart` (Fitio rule, configurable)
- New `@freezed` class → expects `.freezed.dart` and (if `@JsonSerializable`) `.g.dart`
- Public function with branches → expects test under `test/<mirror_path>_test.dart`

These layering rules live in `templates/dart-layering.yaml` and are configurable per project (see Self-Bootstrap step 6).

## Output schema (`closure.md` per-task block)

```yaml
- task: T3
  title: Add SupabaseRunningSplitsDataSource
  graph_anchor: data_sources_supabase_running_splits
  generated_at: 2026-05-03T17:04:00Z
  graph_timestamp: 2026-05-03T16:51:00Z
  touchpoints:
    - id: domain_running_splits_repo_abstract
      kind: impl_complete
      relation: implemented_by
      source_file: lib/features/running/domain/repositories/running_splits_repository.dart
      must:
        - type_match
        - exception_mapping
      state: open
    - id: providers_running_splits_repo_provider
      kind: provider_wired
      synthetic: true   # not yet in graph; synthesised from layering rule
      source_file: lib/features/running/presentation/providers/running_splits_providers.dart
      must:
        - file_exists
        - backendconfig_switch
        - datasource_wired
      state: open
    - ...
  verify_cmd: bash scripts/verify.sh T3
  ralph_max_iter: 5
```

## Failure modes

| Symptom | Cause | Action |
|---|---|---|
| `graph_anchor` ambiguous | task title matches >3 nodes | Ask user to disambiguate by source_file |
| `graph_anchor` missing | new symbol with no existing reference | Use synthetic anchor + layering rules only |
| Graph stale | timestamp > 24h or git diff since last update | Bootstrap re-runs `graphify --update`; do not proceed silently |
| Empty neighborhood | task touches truly isolated code | Print warning, write closure.md with `touchpoints: []`, allow Execute without ralph |

## Cost & cache

- Pure graph traversal — no LLM tokens.
- Cached at `.tlc-closure/cache/closure-<feature>-<task-hash>.json` keyed by `(task content hash, graph timestamp)`.
- Cache is invalidated whenever `graphify --update` runs.

## Honesty

- Never count a touchpoint with `confidence < 0.6 AND confidence != EXTRACTED` as required. Mark it `kind: weak_link, state: advisory` so the user sees it but verify does not block on it.
- Never collapse two touchpoints to one because they share a parent. Each node closes independently.
