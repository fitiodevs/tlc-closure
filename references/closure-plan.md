# Closure Plan

Convert the touchpoints from `closure-scan` into actionable subtasks the model will work through during Execute.

## When this runs

Automatically after `closure-scan`, before `tlc.implement(task)`. Also: `Plan closure for T3` or `Expand task into closure subtasks`.

## Inputs

- `closure.md` block for the current task (from closure-scan).
- `.specs/codebase/CONVENTIONS.md` (if exists, from tlc brownfield) — informs how to fill template files.
- `templates/dart-layering.yaml` — synthesis rules for missing layers.

## Output

Inline subtask list injected into Execute's prompt, AND persisted in `.specs/features/<feature>/closure.md` under each task block as `subtasks:`.

```yaml
- task: T3
  ...
  subtasks:
    - id: T3.c1
      from_touchpoint: providers_running_splits_repo_provider
      do: |
        Create lib/features/running/presentation/providers/running_splits_providers.dart
        - Provider<RunningSplitsRepository> via BackendConfig switch
        - Read firebaseRunningSplitsDsProvider OR supabaseRunningSplitsDsProvider
        Reuse: pattern from lib/features/running/presentation/providers/running_repository_providers.dart
      done_when:
        - File exists
        - dart analyze --fatal-infos green for the file
        - Edge `provides` from provider node to repo abstract appears in graph after --update
    - id: T3.c2
      from_touchpoint: test_running_splits_repo_test
      do: |
        Create test/features/running/data/repositories/supabase_running_splits_repo_test.dart
        - Cover happy path + AppException mapping for network and unauthorized
      done_when:
        - flutter test <path> passes
        - covers ≥1 branch of every public method on the impl
    - ...
```

## Generation rules

For every `touchpoint.state == open`, emit exactly one subtask. For each, the model fills:

1. **`do`** — concrete instruction, not a goal. Names the file, the pattern to reuse, and the boundary (what NOT to touch).
2. **`done_when`** — the closure-verify rules for this touchpoint kind, restated as user-visible checklist.
3. **`reuse`** (optional) — graphify nearest-neighbour with same `kind`. Pull a sibling implementation as the template. This is the single biggest quality lever — never let the model invent a layer when an existing one is one BFS hop away.

## Reuse heuristic

```
For each subtask whose touchpoint has kind ∈ {provider_wired, impl_complete, data_contract_intact}:
  candidates = graphify.find_neighbours(
    seed = nearest existing node of same kind in same feature directory,
    radius = 2,
    same_kind = true
  )
  if candidates: pick the one with highest cohesion (most edges back into the feature).
  attach as subtask.reuse = source_file:line_range
```

If no candidates exist (greenfield feature): fall back to `templates/dart-layering.yaml` skeletons.

## Ordering

Subtasks within a task are topologically sorted by graph dependency:

```
domain entity → mapper → datasource impl → repository impl → provider → consumer → test → preview
```

If a subtask depends on another within the same task, it gets `depends_on: [T3.cN]`. Execute processes them in dependency order.

## Output to STATE.md

Append a one-line entry per task to `.specs/project/STATE.md` under `Closure log`:

```
- 2026-05-03 T3 SupabaseRunningSplitsDataSource → 4 subtasks (1 impl, 1 provider, 1 consumer, 1 test)
```

This makes `Resume work` aware of in-flight closure plans.

## Honesty

- Every subtask must trace back to exactly one touchpoint. No "miscellaneous cleanup" subtasks.
- If a subtask cannot be auto-generated (rule missing, no template, ambiguous), emit it as `do: <ASK USER>` and pause Execute until clarified. Never invent the spec.
