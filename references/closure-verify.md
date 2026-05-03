# Closure Verify

Run after every Execute attempt. Determines whether each touchpoint flipped from `open` → `closed`.

## When this runs

1. Automatically after `tlc.implement(task)` in Execute.
2. After every iteration of RalphLoop.
3. On demand: `Verify closure T3` or `Is the task fully closed`.

## Algorithm

```
for each touchpoint in closure.md[task].touchpoints:
    rules = touchpoint.must
    results = [run_rule(r, touchpoint) for r in rules]
    touchpoint.state = "closed" if all(r.passed for r in results) else "open"
    touchpoint.evidence = results

write verify report to .specs/features/<feature>/verify.md (append iter block)
return { closed_count, open_count, new_closures_this_iter }
```

## Rule catalog (Dart v0.1)

Implemented in `scripts/verify.sh` + `scripts/dart_scanner/`.

### `file_exists`
- `test -f <touchpoint.source_file>` returns 0.

### `type_match`
- Run `dart analyze --fatal-infos --fatal-warnings <source_file>`.
- Pass if zero diagnostics of severity `error` or `warning`.
- Info-level diagnostics (e.g. `prefer_const`) do NOT block.

### `exception_mapping`
- Heuristic: file imports `mapToAppException` (Fitio convention) OR every `try { ... } catch` in the file rethrows via a known `AppException` factory.
- Catalog of valid factories is configurable in `.tlc-closure/env.json` (`exception_mapping.factories`).

### `import_resolved`
- `dart analyze` for the file produces zero `uri_does_not_exist` AND zero `unused_import`.

### `backendconfig_switch`
- Source contains a `switch (BackendConfig.current.<domain>)` expression with cases for every member of the `Backend` enum.
- The list of domains and enum members is parsed from `lib/core/config/backend_config.dart` at bootstrap time.
- If the project does not have `BackendConfig`, this rule is a no-op (inferred from Self-Bootstrap detection).

### `datasource_wired`
- For each `Backend.x` case in the switch, the read provider exists and is reachable.
- Implemented by re-running `graphify --update` and checking that `provides` edges from provider → datasource impl exist for every backend.

### `freezed_generated`
- For files annotated with `@freezed` or `@JsonSerializable`:
  - Companion `.freezed.dart` / `.g.dart` exists in the same directory.
  - Companion `mtime >= source mtime` (build_runner has run after edit).

### `test_exists` / `test_passes`
- `test_exists`: file `test/<mirror_path>_test.dart` exists OR a sibling `_test.dart` file imports the source under test.
- `test_passes`: `flutter test <path> --reporter compact` exits 0.

### `route_registered`
- Source path inside `lib/router/app_routes.dart` contains the new route name AND `lib/router/app_router.dart` declares a matching `GoRoute`.

### `preview_registered`
- `lib/core/theme/preview/design_system_preview.dart` references the new widget by import. (Fitio-specific, configurable via `templates/dart-layering.yaml`.)

### `graph_edge_present`
- After `graphify --update`, the expected edge appears in the new graph. This is the strongest rule — it confirms not just structural compile but actual call/import wiring.

### `no_dead_call`
- Every public symbol declared in the touchpoint file has at least one inbound edge in the graph (excluding test files). Symbols marked `@visibleForTesting` are exempt.

### `parallel_impl_consistent`
- For touchpoints derived from `semantically_similar_to`: the sibling implementation is checked to ensure no method signature drift. If the user changed one but not the other, this fails with a diff.

## Output: `verify.md`

```yaml
- task: T3
  iteration: 2
  ran_at: 2026-05-03T17:18:00Z
  graph_timestamp: 2026-05-03T17:17:42Z
  result: PARTIAL
  summary:
    total: 4
    closed: 3
    open: 1
    new_closures: 2
  touchpoints:
    - id: domain_running_splits_repo_abstract
      state: closed
      evidence:
        type_match: pass
        exception_mapping: pass
    - id: providers_running_splits_repo_provider
      state: closed
      evidence:
        file_exists: pass
        backendconfig_switch: pass
        datasource_wired: pass
        graph_edge_present: pass
    - id: presentation_running_finished_splits_card
      state: closed
      evidence:
        import_resolved: pass
    - id: test_running_splits_repo_test
      state: open
      evidence:
        test_exists: fail   # file missing
      next_prompt: |
        Create test/features/running/data/repositories/supabase_running_splits_repo_test.dart.
        Cover happy path + AppException mapping for network and unauthorized.
        Reuse pattern from test/features/running/data/repositories/firebase_running_splits_repo_test.dart.
```

## Block / unblock commit

- `result: GREEN` (all closed) → tlc Execute proceeds to commit.
- `result: PARTIAL` → RalphLoop kicks in (see ralph-loop.md). Commit blocked.
- `result: RED` (failure that cannot be auto-fixed: graph corruption, build_runner crash, dart analyze error in unrelated file) → abort, hand back to user.

## Honesty

- A touchpoint is `closed` only when ALL its rules pass. No partial credit.
- If `graphify --update` fails mid-verify, treat the verify as `RED` and surface the graph error to the user. Do not pretend graph-dependent rules passed.
- Never use the previous iteration's evidence as the current iteration's evidence — re-run every rule each iteration.
