<p align="center">
  <img src="https://img.shields.io/badge/Skill-tlc--closure-blue?style=for-the-badge" alt="skill" />
  <img src="https://img.shields.io/badge/Stack-Dart%20%2F%20Flutter-02569B?style=for-the-badge" alt="stack" />
  <img src="https://img.shields.io/badge/Version-0.1.0-purple?style=for-the-badge" alt="version" />
  <img src="https://img.shields.io/badge/License-Apache%202.0-green?style=for-the-badge" alt="license" />
</p>

<h1 align="center">tlc-closure — No Loose Ends</h1>

<p align="center"><strong>A graph-verified contract for every task: a task is <em>done</em> only when every dependent node confirms it is closed.</strong></p>

<p align="center">EN ↓ · <a href="#pt-br">PT-BR ↓</a></p>

---

## What this skill is

A fork-augmented merge of two upstream projects:

- [tlc-spec-driven](https://github.com/tech-leads-club) — adaptive 4-phase planning (Specify → Design → Tasks → Execute) with auto-sizing and STATE memory.
- [graphify](https://github.com/safishamsi/graphify) — persistent knowledge graph of your codebase, with EXTRACTED / INFERRED / AMBIGUOUS edge audit.

Plus a **Closure phase** that injects between Tasks and Execute. For every task, Closure walks the graph, lists every dependent node, and only allows commit when verify confirms zero loose ends. If verify fails, an auto **RalphLoop** re-prompts Execute up to 5 times (configurable, with stall detection).

```
┌──────────┐   ┌──────────┐   ┌─────────┐   ┌─────────┐   ┌─────────┐
│ SPECIFY  │ → │  DESIGN  │ → │  TASKS  │ → │ CLOSURE │ → │ EXECUTE │
└──────────┘   └──────────┘   └─────────┘   └─────────┘   └─────────┘
                                              injected      auto
                                              by skill      RalphLoop
```

## Why

You finish features, but the project keeps accumulating debt: function declared but never called, entity added but mapper missing, route created but no preview, controller wired but no test. tlc-closure exists to prevent that class of debt at the moment of implementation, by **failing closed**: no commit until the graph confirms every touchpoint is wired.

## v0.1 scope

- **Stack:** Dart / Flutter only. v0.2 roadmap covers TypeScript, Python, Go.
- **Self-bootstrap:** `scripts/bootstrap.sh` auto-installs graphify (`pip install graphifyy`) and verifies the Dart toolchain. No "would you like to install" prompts — the skill installs what it needs.
- **Forked, not symlinked:** the entire tlc-spec-driven `references/` tree is vendored here, so this skill is self-sufficient (you do NOT need tlc-spec-driven separately installed).

## Install

```bash
# clone or copy the skill into your global Claude skills dir:
cp -r /media/fitiodev/FITIO/Skill/tlc-closure ~/.claude/skills/tlc-closure
# or symlink:
ln -s /media/fitiodev/FITIO/Skill/tlc-closure ~/.claude/skills/tlc-closure
```

Then in any Dart/Flutter project, invoke the skill — it will run `scripts/bootstrap.sh` automatically on first use.

## How it works

1. **Closure scan** ([references/closure-scan.md](references/closure-scan.md))
   Walks the graphify graph BFS depth=2 from the task's anchor node. Classifies neighbors by relation type into touchpoint kinds. Synthesises forward touchpoints from `templates/dart-layering.yaml` for new symbols not yet in the graph.

2. **Closure plan** ([references/closure-plan.md](references/closure-plan.md))
   Converts each touchpoint into a closure subtask with concrete `do` / `done_when` / `reuse` fields, topologically ordered by graph dependency.

3. **Execute** (unmodified tlc behaviour)
   Model implements the task following the closure subtasks.

4. **Closure verify** ([references/closure-verify.md](references/closure-verify.md))
   Runs the rule catalog for each touchpoint: `dart analyze`, `freezed_generated`, `route_registered`, `flutter test`, `graph_edge_present`, etc. Writes `verify.md` iteration block.

5. **RalphLoop** ([references/ralph-loop.md](references/ralph-loop.md))
   If verify reports `PARTIAL`, re-prompts Execute with the open touchpoints injected as next instructions. Caps at 5 iterations or zero-progress.

## Project layout

```
.specs/                         (tlc — vendored)
├── project/                    PROJECT, ROADMAP, STATE
├── codebase/                   brownfield 7 docs
├── features/<name>/
│   ├── spec.md                 tlc
│   ├── design.md               tlc
│   ├── tasks.md                tlc
│   ├── closure.md              ← NEW: graph-derived subtasks per task
│   └── verify.md               ← NEW: closure verify reports per iteration
└── quick/                      tlc

graphify-out/                   graphify state
.tlc-closure/                   skill-private state
├── env.json                    detected stack, paths, exception factories
├── ralph/<task>.json           per-task loop transcripts
└── cache/                      AST diff cache for fast re-verify
```

## Key references

| File | Purpose |
|---|---|
| [SKILL.md](SKILL.md) | Entry point — orchestration of all 5 phases |
| [references/closure-scan.md](references/closure-scan.md) | Graph traversal + touchpoint classification |
| [references/closure-plan.md](references/closure-plan.md) | Touchpoint → subtask generation |
| [references/closure-verify.md](references/closure-verify.md) | Rule catalog (Dart v0.1) |
| [references/ralph-loop.md](references/ralph-loop.md) | Auto-iterating verify→re-prompt loop |
| [templates/dart-layering.yaml](templates/dart-layering.yaml) | Forward touchpoint synthesis rules |

All vendored tlc references (specify, design, tasks, implement, brownfield-mapping, etc.) remain in [references/](references/) unchanged.

## Honesty rules

Inherited from graphify and extended:

- Never invent a touchpoint. Mark `AMBIGUOUS` and ask before counting it as `closed`.
- Never declare verify GREEN with any touchpoint open. Use `--skip-touchpoint <id>` explicitly and log it.
- Never silently skip a stale graph. Re-extract or abort.
- Never run RalphLoop past cap or past zero-progress.
- Token cost is reported every loop, every feature.

## License & lineage

Apache-2.0 © 2026 Fitio Devs.

Forked from [tlc-spec-driven](https://github.com/tech-leads-club) (CC-BY-4.0, Felipe Rodrigues — see [LICENSE-tlc](LICENSE-tlc)) and integrates [graphify](https://github.com/safishamsi/graphify) (MIT, Safi Shamsi — see [LICENSE-graphify](LICENSE-graphify)). Closure layer, RalphLoop, and Dart bootstrap are original work, Apache-2.0.

## v0.2 roadmap

- TypeScript scanner (`tsc --noEmit --listFiles` + `eslint --format json`)
- Python scanner (`pyright --outputjson` + `pytest --collect-only`)
- Go scanner (`go list -deps` + `go vet`)
- Configurable layering rules via project-level `.tlc-closure/layering.yaml`
- MCP server exposing `tlc_closure_scan`, `tlc_closure_verify`, `ralph_status` tools

---

<a id="pt-br"></a>

# tlc-closure — Sem Pontas Abertas (PT-BR)

**Um contrato verificado por grafo para cada task: a task só está *pronta* quando todos os nós dependentes confirmam que estão fechados.**

## O que é

Fork augmentado de dois projetos:

- [tlc-spec-driven](https://github.com/tech-leads-club) — planejamento adaptativo de 4 fases (Specify → Design → Tasks → Execute), auto-sizing, memória STATE.
- [graphify](https://github.com/safishamsi/graphify) — grafo de conhecimento persistente do seu código, com auditoria EXTRACTED / INFERRED / AMBIGUOUS por edge.

Mais uma fase **Closure** entre Tasks e Execute. Para cada task, Closure varre o grafo, lista todo nó dependente, e só libera commit quando o verify confirma zero pontas abertas. Se o verify falha, um **RalphLoop** automático re-prompta Execute até 5 vezes (configurável, com detecção de stall).

## Por quê

Você termina features, mas o projeto continua acumulando dívida: função declarada mas nunca chamada, entidade adicionada mas mapper faltando, rota criada mas sem preview, controller ligado mas sem teste. tlc-closure existe pra prevenir essa classe de dívida no momento da implementação, **falhando fechado**: não commita enquanto o grafo não confirmar que toda touchpoint foi ligada.

## Escopo v0.1

- **Stack:** Dart / Flutter apenas. Roadmap v0.2 cobre TypeScript, Python, Go.
- **Self-bootstrap:** `scripts/bootstrap.sh` instala graphify automaticamente (`pip install graphifyy`) e valida toolchain Dart. Sem "deseja instalar?" — a skill instala o que precisa.
- **Forkado, não symlink:** toda a árvore `references/` do tlc-spec-driven está vendored aqui — você NÃO precisa do tlc-spec-driven instalado separadamente.

## Instalar

```bash
cp -r /media/fitiodev/FITIO/Skill/tlc-closure ~/.claude/skills/tlc-closure
# ou symlink:
ln -s /media/fitiodev/FITIO/Skill/tlc-closure ~/.claude/skills/tlc-closure
```

Depois, em qualquer projeto Dart/Flutter, invoque a skill — `scripts/bootstrap.sh` roda automaticamente no primeiro uso.

## Honestidade

- Nunca inventa uma touchpoint. Marca `AMBIGUOUS` e pergunta antes de contar como `closed`.
- Nunca declara verify GREEN com touchpoint aberta. Usa `--skip-touchpoint <id>` explícito e registra.
- Nunca pula grafo stale silenciosamente. Re-extrai ou aborta.
- Nunca passa do cap do RalphLoop nem de zero-progress.
- Custo de token reportado em todo loop, em toda feature.

## Licença & linhagem

Apache-2.0 © 2026 Fitio Devs.

Forkado de [tlc-spec-driven](https://github.com/tech-leads-club) (CC-BY-4.0) e integra [graphify](https://github.com/safishamsi/graphify) (MIT). Camada Closure, RalphLoop e bootstrap Dart são trabalho original, Apache-2.0.
