#!/usr/bin/env python3
"""tlc-closure RalphLoop runner — orchestrates the verify → re-prompt → re-execute
cycle. The loop body itself runs OUTSIDE this script (the agent re-implements);
this script's job is bookkeeping: read latest verify.md iteration, build the
re-prompt payload, detect stall, write transcript, append telemetry to STATE.md.

Usage:
  loop.py status   --task <T-id> --repo <repo>           → print loop state
  loop.py prompt   --task <T-id> --repo <repo>           → emit re-prompt to stdout
  loop.py record   --task <T-id> --repo <repo> \\
                    --iter <N> --closed <K> --tokens <N> --walltime <S>
                                                         → append to .tlc-closure/ralph/
  loop.py decide   --task <T-id> --repo <repo>           → exit 0=continue, 1=stop_clean,
                                                                 2=stop_stalled, 3=stop_max
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def _env(repo: Path) -> dict[str, Any]:
    p = repo / ".tlc-closure" / "env.json"
    if not p.is_file():
        raise SystemExit("FATAL: bootstrap not run")
    return json.loads(p.read_text())


def _feature_dir(repo: Path, task_id: str) -> Path:
    feats = repo / ".specs" / "features"
    if not feats.is_dir():
        raise SystemExit(f"FATAL: no .specs/features in {repo}")
    for d in feats.iterdir():
        if d.is_dir() and (d / "closure.md").is_file() and re.search(rf"task:\s*{re.escape(task_id)}\b", (d / "closure.md").read_text()):
            return d
    raise SystemExit(f"FATAL: task {task_id} not found")


def _latest_verify(repo: Path, task_id: str) -> Optional[dict[str, Any]]:
    feat = _feature_dir(repo, task_id)
    vmd = feat / "verify.md"
    if not vmd.is_file():
        return None
    text = vmd.read_text()
    blocks = re.split(r"\n(?=- task:)", text)
    matching = [b for b in blocks if re.search(rf"task:\s*{re.escape(task_id)}\b", b)]
    if not matching:
        return None
    latest = matching[-1]
    iter_n = int(re.search(r"iteration:\s*(\d+)", latest).group(1)) if re.search(r"iteration:\s*(\d+)", latest) else 0
    result = (re.search(r"result:\s*(\w+)", latest).group(1) if re.search(r"result:\s*(\w+)", latest) else "PARTIAL")
    closed = int(re.search(r"closed:\s*(\d+)", latest).group(1)) if re.search(r"closed:\s*(\d+)", latest) else 0
    open_n = int(re.search(r"open:\s*(\d+)", latest).group(1)) if re.search(r"open:\s*(\d+)", latest) else 0
    open_ids = re.findall(r"- id:\s*(\S+)\n\s*state:\s*open", latest)
    return {
        "iteration": iter_n,
        "result": result,
        "closed": closed,
        "open": open_n,
        "open_ids": open_ids,
    }


def _ralph_log_path(repo: Path, task_id: str) -> Path:
    return repo / ".tlc-closure" / "ralph" / f"{task_id}.json"


def _read_log(repo: Path, task_id: str) -> dict[str, Any]:
    p = _ralph_log_path(repo, task_id)
    if not p.is_file():
        return {"iterations": []}
    return json.loads(p.read_text())


def _write_log(repo: Path, task_id: str, log: dict[str, Any]) -> None:
    p = _ralph_log_path(repo, task_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(log, indent=2))


def cmd_status(repo: Path, task_id: str) -> int:
    v = _latest_verify(repo, task_id)
    log = _read_log(repo, task_id)
    print(json.dumps({"verify": v, "ralph_iterations_recorded": len(log.get("iterations", []))}, indent=2))
    return 0


def cmd_prompt(repo: Path, task_id: str) -> int:
    v = _latest_verify(repo, task_id)
    if not v or v["result"] == "GREEN":
        print("Loop is clean. No re-prompt needed.")
        return 0
    feat = _feature_dir(repo, task_id)
    closure_text = (feat / "closure.md").read_text()
    log = _read_log(repo, task_id)
    iter_n = (v["iteration"] or 0) + 1
    env = _env(repo)
    ralph_max = env.get("ralph_default_max", 5)

    open_block_lines = []
    for tp_id in v["open_ids"]:
        # extract source_file + must from closure.md if present
        m = re.search(rf"- id:\s*{re.escape(tp_id)}\n\s*kind:\s*(\S+)\n[\s\S]*?source_file:\s*(\S+)\n[\s\S]*?must:\s*\[([^\]]*)\]", closure_text)
        kind = m.group(1) if m else "?"
        src = m.group(2) if m else "?"
        rules = m.group(3) if m else ""
        open_block_lines.append(f"- {tp_id} ({kind})")
        open_block_lines.append(f"  source_file: {src}")
        open_block_lines.append(f"  failed rules: {rules}")

    prior = log.get("iterations", [])[-3:]
    prior_block = "\n".join(
        f"- iter {p['iter']}: closed {p['closed']}, tokens {p.get('tokens', 0)}, walltime {p.get('walltime_s', 0)}s"
        for p in prior
    ) or "(none)"

    out = f"""You are inside an autonomous closure loop (iteration {iter_n} of max {ralph_max}).
The previous Execute attempt left {v['open']} touchpoint(s) open.

Open touchpoints:
{chr(10).join(open_block_lines)}

Constraints:
- Touch ONLY the files listed above + their direct dependencies.
- Do NOT introduce new abstractions, helpers, or refactors.
- Each subtask must satisfy its done_when criteria from closure.md.
- If a subtask is genuinely impossible, say so explicitly. Do not paper over it.

Prior attempts (last 3):
{prior_block}

Implement now.
"""
    print(out)
    return 0


def cmd_record(repo: Path, task_id: str, iter_n: int, closed: int, tokens: int, walltime: float) -> int:
    log = _read_log(repo, task_id)
    log["iterations"].append({
        "iter": iter_n,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "closed": closed,
        "tokens": tokens,
        "walltime_s": walltime,
    })
    _write_log(repo, task_id, log)
    print(f"recorded iter {iter_n} for {task_id}")
    return 0


def cmd_decide(repo: Path, task_id: str) -> int:
    v = _latest_verify(repo, task_id)
    log = _read_log(repo, task_id)
    env = _env(repo)
    ralph_max = env.get("ralph_default_max", 5)
    iters = log.get("iterations", [])

    if v and v["result"] == "GREEN":
        print("decision: stop_clean (all touchpoints closed)")
        return 1
    if len(iters) >= ralph_max:
        print(f"decision: stop_max (cap {ralph_max} reached)")
        return 3
    # zero-progress detection: last 2 iterations same closed count and same open ids
    if len(iters) >= 2 and v:
        last, prev = iters[-1], iters[-2]
        if last["closed"] == prev["closed"]:
            print("decision: stop_stalled (no progress between last two iterations)")
            return 2
    print("decision: continue")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["status", "prompt", "record", "decide"])
    p.add_argument("--task", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--iter", type=int, default=0)
    p.add_argument("--closed", type=int, default=0)
    p.add_argument("--tokens", type=int, default=0)
    p.add_argument("--walltime", type=float, default=0.0)
    args = p.parse_args()
    repo = Path(args.repo)
    if args.cmd == "status":
        return cmd_status(repo, args.task)
    if args.cmd == "prompt":
        return cmd_prompt(repo, args.task)
    if args.cmd == "record":
        return cmd_record(repo, args.task, args.iter, args.closed, args.tokens, args.walltime)
    if args.cmd == "decide":
        return cmd_decide(repo, args.task)
    return 0


if __name__ == "__main__":
    sys.exit(main())
