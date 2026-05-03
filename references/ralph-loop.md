# RalphLoop

Auto-iterating verify→implement→verify cycle that runs after Execute when closure-verify reports `PARTIAL`. Caps at 5 iterations or zero-progress detection.

> **Why "Ralph"?** Named after the recursive-and-loop pattern: "Ralph again, Ralph again, Ralph again — until it's done." The loop body is the model itself: each iteration is a fresh re-prompt with the open touchpoints injected as next instructions.

## When this runs

Automatically when `closure-verify` returns `PARTIAL`. Also: `Run ralph T3`, `Loop until clean`, `Close the loose ends`.

## Inputs

- Current `closure.md` block for the task.
- Latest `verify.md` iteration block.
- `--ralph-max <n>` (default 5).
- `--ralph-timeout <sec>` (default unset; per-iteration timeout if set).

## Algorithm

```
iter = 0
prev_closed = -1
log = []

while True:
    iter += 1
    if iter > ralph_max:
        emit("ralph cap reached", reason="max_iter")
        break

    open_tps = [tp for tp in touchpoints if tp.state == "open"]
    if not open_tps:
        emit("ralph clean exit", reason="all_closed")
        break

    # 1. Build re-prompt
    prompt = render_template("ralph-prompt.md", {
        "task": task,
        "iter": iter,
        "open_touchpoints": open_tps,
        "prior_attempts": log[-3:],   # last 3 attempts for context, not all of them
        "blockers": detect_blockers(log),
    })

    # 2. Re-execute (model writes code)
    impl_result = tlc.implement(task, prompt_override=prompt)

    # 3. Re-verify
    if not graph_fresh():
        run("graphify --update")
    verify_result = closure_verify(task)

    # 4. Progress check
    closed_now = verify_result.summary.closed
    log.append({
        "iter": iter,
        "closed": closed_now,
        "open_ids": [tp.id for tp in verify_result.open],
        "tokens": impl_result.tokens,
        "walltime_s": impl_result.walltime,
    })

    if verify_result.result == "GREEN":
        emit("ralph clean exit", reason="all_closed", iter=iter)
        break

    if verify_result.result == "RED":
        emit("ralph aborted", reason=verify_result.error)
        break

    if closed_now == prev_closed:
        # zero progress — same set of touchpoints stayed open
        emit("ralph stalled", reason="no_progress", iter=iter)
        break

    prev_closed = closed_now
```

## Re-prompt template (`templates/ralph-prompt.md`)

```
You are inside an autonomous closure loop (iteration {{iter}} of max {{ralph_max}}).
The previous Execute attempt left {{open_count}} touchpoint(s) open.

Open touchpoints:
{{#each open_touchpoints}}
- {{id}} ({{kind}})
  source_file: {{source_file}}
  failed rules: {{evidence.failures}}
  next_prompt: {{next_prompt}}
{{/each}}

Constraints:
- Touch ONLY the files listed above + their direct dependencies.
- Do NOT introduce new abstractions, helpers, or refactors.
- Each subtask must satisfy its done_when criteria from closure.md.
- If a subtask is genuinely impossible (missing API, blocked by external system), say so explicitly. Do not paper over it.

Prior attempts (last 3):
{{#each prior_attempts}}
- iter {{iter}}: closed {{closed}}, open ids {{open_ids}}, tokens {{tokens}}, walltime {{walltime_s}}s
{{/each}}

Implement now.
```

## Stall detection

A loop stalls when iteration N closes the same number of touchpoints as N-1 AND the *same set of open IDs* persists across the two iterations. Common causes:

| Stall pattern | Likely cause | Resolution |
|---|---|---|
| Same touchpoint reopens iter after iter | Rule too strict OR generated code keeps regressing | Surface to user; suggest `--skip-touchpoint <id>` or rule revision |
| `dart analyze` fails on unrelated file | Cross-feature breakage | Abort RalphLoop; user must fix manually |
| `flutter test` crashes (not fails — crashes) | Toolchain issue | Abort; print stderr |
| `graphify --update` returns same graph | Code change not reaching disk | Investigate filesystem / build_runner |

## Telemetry

Every loop appends to `.specs/project/STATE.md`:

```
### Closure log
- 2026-05-03 17:18 T3 ralph: 2 iter, 4/4 closed, 12,400 tokens, 41s walltime, exit=all_closed
- 2026-05-03 18:02 T7 ralph: 5 iter, 3/5 closed, 41,200 tokens, 138s walltime, exit=max_iter (HUMAN REVIEW)
```

Per-task transcripts persist at `.tlc-closure/ralph/<feature>/<task-id>/iter-NN.md` (full prompts, full diffs).

## Cost protection

Default cap = 5 iterations is intentionally low. Users running long features should:
- Bump cap explicitly: `Run ralph T3 --ralph-max 10`
- Or set timeout: `Run ralph T3 --ralph-timeout 300` (5 min wall clock per iter)

A tlc-closure session reports cumulative ralph token cost at end of every feature, alongside graphify cost. Both go in `STATE.md`.

## Output on exit

```
Ralph result for T3:
  exit: all_closed
  iterations: 2
  closed: 4/4
  tokens: 12,400 (in: 9,800, out: 2,600)
  walltime: 41s

Touchpoints closed:
  ✓ domain_running_splits_repo_abstract
  ✓ providers_running_splits_repo_provider
  ✓ presentation_running_finished_splits_card
  ✓ test_running_splits_repo_test

Ready to commit.
```

Or, on stall:

```
Ralph result for T7:
  exit: stalled (no progress in iter 4 vs iter 3)
  iterations: 4
  closed: 3/5
  tokens: 32,100
  walltime: 96s

Persistently open:
  ✗ providers_x_provider — backendconfig_switch fails. Latest diff:
       case Backend.firebase: return FirebaseXDataSource()
       case Backend.supabase: throw UnimplementedError()  ← rule fails here
  ✗ test_x_test — exists but flutter test reports type error in src

Handing back to you. Options:
  1. Fix manually and re-run `Verify closure T7`
  2. Skip a touchpoint: `--skip-touchpoint <id>` (logged in STATE.md)
  3. Revise the rule (e.g. allow stub impl): edit .tlc-closure/env.json
```

## Honesty

- The loop NEVER claims `GREEN` based on partial evidence.
- The loop NEVER skips `graphify --update` to save time — graph-dependent rules require fresh data.
- Stall is announced as stall, not as completion. The user always knows when ralph gave up.
- Token cost is reported every time, even on small loops.
