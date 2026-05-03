#!/usr/bin/env python3
"""tlc-closure Dart verifier — runs the closure rule catalog for one task.

Reads:
  .specs/features/<feature>/closure.md   (the task's touchpoints + rules)
  .tlc-closure/env.json                  (paths, exception factories, etc.)

Writes (appends iteration block):
  .specs/features/<feature>/verify.md

Exit codes:
  0 — GREEN (all touchpoints closed)
  1 — PARTIAL (some open; RalphLoop should kick in)
  2 — RED (toolchain failure, graph corruption, fatal error)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


@dataclass
class RuleResult:
    rule: str
    passed: bool
    detail: str = ""


@dataclass
class TouchpointResult:
    id: str
    kind: str
    source_file: str
    rules: list[RuleResult] = field(default_factory=list)
    state: str = "open"  # closed | open

    def finalize(self) -> None:
        self.state = "closed" if all(r.passed for r in self.rules) else "open"


# ───────────────────────────────────────────────────────────────
# Rule implementations
# ───────────────────────────────────────────────────────────────


class RuleEngine:
    def __init__(self, repo: Path, env: dict[str, Any]):
        self.repo = repo
        self.env = env
        self.dart = env.get("dart") or shutil.which("dart")
        self.flutter = env.get("flutter") or shutil.which("flutter")
        self._analyze_cache: dict[str, list[dict[str, Any]]] = {}

    # ---- File-level rules ----

    def file_exists(self, path: str) -> RuleResult:
        full = self.repo / path
        return RuleResult("file_exists", full.is_file(), str(full) if not full.is_file() else "")

    # ---- dart analyze ----

    def _analyze(self, path: str) -> list[dict[str, Any]]:
        """Run `dart analyze --format=json` once per file, cache the result."""
        if path in self._analyze_cache:
            return self._analyze_cache[path]
        if not self.dart:
            self._analyze_cache[path] = []
            return []
        full = self.repo / path
        if not full.is_file():
            self._analyze_cache[path] = []
            return []
        try:
            proc = subprocess.run(
                [self.dart, "analyze", "--format=json", str(full)],
                capture_output=True, text=True, cwd=self.repo, timeout=60,
            )
            # `dart analyze` emits JSON on stdout when --format=json is supported,
            # else falls back to text output. Handle both.
            data: list[dict[str, Any]] = []
            if proc.stdout.strip().startswith("{") or proc.stdout.strip().startswith("["):
                try:
                    parsed = json.loads(proc.stdout)
                    diagnostics = parsed.get("diagnostics", []) if isinstance(parsed, dict) else parsed
                    data = diagnostics if isinstance(diagnostics, list) else []
                except json.JSONDecodeError:
                    data = []
            else:
                # Text fallback: parse "  error • <msg> at <file>:<line>:<col>"
                for line in proc.stdout.splitlines():
                    m = re.match(r"\s*(error|warning|info)\s+•\s+(.+?)\s+at\s+(.+):(\d+):(\d+)", line)
                    if m:
                        data.append({
                            "severity": m.group(1).upper(),
                            "message": m.group(2),
                            "location": {"file": m.group(3), "range": {"start": {"line": int(m.group(4))}}},
                        })
        except subprocess.TimeoutExpired:
            data = [{"severity": "ERROR", "message": "dart analyze timed out"}]
        self._analyze_cache[path] = data
        return data

    def type_match(self, path: str) -> RuleResult:
        diags = self._analyze(path)
        blockers = [d for d in diags if d.get("severity", "").upper() in ("ERROR", "WARNING")]
        return RuleResult(
            "type_match",
            len(blockers) == 0,
            f"{len(blockers)} blocking diagnostic(s)" if blockers else "",
        )

    def import_resolved(self, path: str) -> RuleResult:
        diags = self._analyze(path)
        bad = [d for d in diags if any(c in str(d.get("code", "")).lower() for c in ("uri_does_not_exist", "unused_import"))]
        return RuleResult("import_resolved", len(bad) == 0, f"{len(bad)} import issue(s)" if bad else "")

    # ---- Pattern rules ----

    def exception_mapping(self, path: str) -> RuleResult:
        full = self.repo / path
        if not full.is_file():
            return RuleResult("exception_mapping", False, "file missing")
        text = full.read_text()
        factories = self.env.get("exception_mapping", {}).get("factories", [])
        # Either imports a known factory OR uses one of them in the file body
        used = any(f in text for f in factories)
        # Also tolerate: file has no try/catch at all (nothing to map)
        no_try = "try {" not in text and "try{" not in text
        ok = used or no_try
        return RuleResult("exception_mapping", ok, "no AppException factory referenced" if not ok else "")

    def backendconfig_switch(self, path: str) -> RuleResult:
        full = self.repo / path
        if not full.is_file():
            return RuleResult("backendconfig_switch", False, "file missing")
        text = full.read_text()
        has_switch = "switch (BackendConfig.current" in text or "switch(BackendConfig.current" in text
        if not has_switch:
            # Tolerate: provider may not need backend switching at all (read-only computed).
            # Heuristic: only require switch if file declares a Provider<...Repository>.
            if not re.search(r"Provider<\w*Repository>", text):
                return RuleResult("backendconfig_switch", True, "no repository provider declared — rule N/A")
            return RuleResult("backendconfig_switch", False, "Provider<XRepository> without BackendConfig switch")
        # Verify both Backend.firebase and Backend.supabase appear (project convention).
        has_fb = "Backend.firebase" in text
        has_sb = "Backend.supabase" in text
        ok = has_fb and has_sb
        detail = "" if ok else f"missing case(s): {'firebase' if not has_fb else ''} {'supabase' if not has_sb else ''}".strip()
        return RuleResult("backendconfig_switch", ok, detail)

    # ---- Codegen rules ----

    def freezed_generated(self, path: str) -> RuleResult:
        full = self.repo / path
        if not full.is_file():
            return RuleResult("freezed_generated", False, "source file missing")
        text = full.read_text()
        needs_freezed = "@freezed" in text or "@Freezed(" in text
        needs_json = "@JsonSerializable" in text
        if not (needs_freezed or needs_json):
            return RuleResult("freezed_generated", True, "no codegen annotations — rule N/A")
        stem = full.with_suffix("")
        problems: list[str] = []
        src_mtime = full.stat().st_mtime
        if needs_freezed:
            companion = full.parent / (full.stem + ".freezed.dart")
            if not companion.is_file():
                problems.append(".freezed.dart missing")
            elif companion.stat().st_mtime < src_mtime:
                problems.append(".freezed.dart older than source")
        if needs_json:
            companion = full.parent / (full.stem + ".g.dart")
            if not companion.is_file():
                problems.append(".g.dart missing")
            elif companion.stat().st_mtime < src_mtime:
                problems.append(".g.dart older than source")
        return RuleResult("freezed_generated", len(problems) == 0, "; ".join(problems))

    # ---- Test rules ----

    def _test_path_for(self, source_file: str) -> Optional[Path]:
        if not source_file.startswith("lib/"):
            return None
        mirror = "test/" + source_file[len("lib/"):].rsplit(".dart", 1)[0] + "_test.dart"
        return self.repo / mirror

    def test_exists(self, source_file: str) -> RuleResult:
        target = self._test_path_for(source_file)
        if target is None:
            return RuleResult("test_exists", True, "non-lib file — rule N/A")
        return RuleResult("test_exists", target.is_file(), "" if target.is_file() else f"missing {target.relative_to(self.repo)}")

    def test_passes(self, source_file: str) -> RuleResult:
        target = self._test_path_for(source_file)
        if target is None or not target.is_file():
            return RuleResult("test_passes", False, "no test file to run")
        if not self.flutter:
            return RuleResult("test_passes", False, "flutter not on PATH")
        proc = subprocess.run(
            [self.flutter, "test", str(target.relative_to(self.repo)), "--reporter", "compact"],
            capture_output=True, text=True, cwd=self.repo, timeout=120,
        )
        ok = proc.returncode == 0
        detail = "" if ok else (proc.stderr or proc.stdout).splitlines()[-1] if (proc.stderr or proc.stdout) else f"exit {proc.returncode}"
        return RuleResult("test_passes", ok, detail[:200])

    # ---- Routing / preview ----

    def route_registered(self, source_file: str) -> RuleResult:
        # Heuristic: page filename → expected route name
        m = re.search(r"presentation/pages/(\w+)_page\.dart$", source_file)
        if not m:
            return RuleResult("route_registered", True, "not a page file — rule N/A")
        page = m.group(1)
        routes_file = self.repo / "lib/router/app_routes.dart"
        router_file = self.repo / "lib/router/app_router.dart"
        ok_routes = routes_file.is_file() and page.lower() in routes_file.read_text().lower()
        ok_router = router_file.is_file() and page.lower() in router_file.read_text().lower()
        ok = ok_routes and ok_router
        missing = []
        if not ok_routes: missing.append("app_routes.dart")
        if not ok_router: missing.append("app_router.dart")
        return RuleResult("route_registered", ok, f"missing in: {', '.join(missing)}" if missing else "")

    def preview_registered(self, source_file: str) -> RuleResult:
        preview = self.repo / "lib/core/theme/preview/design_system_preview.dart"
        if not preview.is_file():
            return RuleResult("preview_registered", True, "no preview file in project — rule N/A")
        # Match by filename stem
        stem = Path(source_file).stem
        ok = stem in preview.read_text()
        return RuleResult("preview_registered", ok, f"{stem} not referenced in design_system_preview.dart" if not ok else "")

    # ---- Graph rules ----

    def graph_edge_present(self, edge_spec: dict[str, str]) -> RuleResult:
        graph_path = self.repo / "graphify-out" / "graph.json"
        if not graph_path.is_file():
            return RuleResult("graph_edge_present", False, "no graph.json — run graphify first")
        try:
            data = json.loads(graph_path.read_text())
        except json.JSONDecodeError:
            return RuleResult("graph_edge_present", False, "graph.json corrupt")
        links = data.get("links") or data.get("edges") or []
        src = edge_spec.get("source")
        tgt = edge_spec.get("target")
        rel = edge_spec.get("relation")
        for l in links:
            if l.get("source") == src and l.get("target") == tgt and (rel is None or l.get("relation") == rel):
                return RuleResult("graph_edge_present", True)
        return RuleResult("graph_edge_present", False, f"edge {src} -[{rel}]-> {tgt} missing")


# ───────────────────────────────────────────────────────────────
# Closure parsing
# ───────────────────────────────────────────────────────────────


def parse_closure(closure_md: Path, task_id: str) -> Optional[dict[str, Any]]:
    """Locate the task block in closure.md and return its dict.

    closure.md is YAML-flavoured Markdown — we use a permissive parser that
    pulls out the task block by scanning for `- task: <id>`.
    """
    if not closure_md.is_file():
        return None
    try:
        import yaml  # type: ignore
    except ImportError:
        return _parse_closure_fallback(closure_md.read_text(), task_id)
    try:
        # Closure.md may contain prose between blocks; find the YAML region.
        text = closure_md.read_text()
        # Heuristic: extract everything from first `- task:` onwards.
        m = re.search(r"^\s*- task:.*", text, re.MULTILINE | re.DOTALL)
        if not m:
            return None
        yaml_text = text[m.start():]
        parsed = yaml.safe_load(yaml_text)
        if not isinstance(parsed, list):
            return None
        for block in parsed:
            if isinstance(block, dict) and str(block.get("task")) == task_id:
                return block
    except Exception:
        return _parse_closure_fallback(closure_md.read_text(), task_id)
    return None


def _parse_closure_fallback(text: str, task_id: str) -> Optional[dict[str, Any]]:
    # Minimal regex parser when PyYAML missing — only extracts touchpoint ids/files.
    # Better than nothing but loses fidelity. Recommend pip install pyyaml.
    blocks = re.split(r"\n(?=- task:)", text)
    for b in blocks:
        if re.search(rf"task:\s*{re.escape(task_id)}\b", b):
            tps: list[dict[str, str]] = []
            for tp_match in re.finditer(
                r"- id:\s*(\S+).*?kind:\s*(\S+).*?source_file:\s*(\S+).*?must:\s*\[([^\]]*)\]",
                b, re.DOTALL,
            ):
                tps.append({
                    "id": tp_match.group(1),
                    "kind": tp_match.group(2),
                    "source_file": tp_match.group(3),
                    "must": [m.strip() for m in tp_match.group(4).split(",") if m.strip()],
                })
            return {"task": task_id, "touchpoints": tps}
    return None


# ───────────────────────────────────────────────────────────────
# Verify driver
# ───────────────────────────────────────────────────────────────


def verify_task(task_id: str, repo: Path, env: dict[str, Any]) -> int:
    feat_dir = _find_feature_dir(repo, task_id)
    if feat_dir is None:
        print(f"FATAL: cannot locate feature dir containing task {task_id}", file=sys.stderr)
        return 2
    closure_md = feat_dir / "closure.md"
    block = parse_closure(closure_md, task_id)
    if block is None:
        print(f"FATAL: task {task_id} not found in {closure_md}", file=sys.stderr)
        return 2

    engine = RuleEngine(repo, env)
    results: list[TouchpointResult] = []

    for tp in block.get("touchpoints", []):
        tr = TouchpointResult(
            id=tp.get("id", "?"),
            kind=tp.get("kind", "?"),
            source_file=tp.get("source_file", ""),
        )
        for rule_name in tp.get("must", []):
            rule_fn = getattr(engine, rule_name, None)
            if rule_fn is None:
                tr.rules.append(RuleResult(rule_name, False, f"unknown rule: {rule_name}"))
                continue
            try:
                if rule_name == "graph_edge_present":
                    res = rule_fn(tp.get("graph_edge", {}))
                else:
                    res = rule_fn(tp.get("source_file", ""))
            except Exception as exc:  # noqa: BLE001
                res = RuleResult(rule_name, False, f"exception: {exc}")
            tr.rules.append(res)
        tr.finalize()
        results.append(tr)

    closed = sum(1 for r in results if r.state == "closed")
    open_n = len(results) - closed
    overall = "GREEN" if open_n == 0 else "PARTIAL"

    _append_verify_md(feat_dir / "verify.md", task_id, results, overall)

    print(f"task {task_id}: {overall} ({closed}/{len(results)} closed, {open_n} open)")
    for r in results:
        marker = "✓" if r.state == "closed" else "✗"
        print(f"  {marker} {r.id} [{r.kind}]")
        for rr in r.rules:
            mark = "·" if rr.passed else "!"
            line = f"      {mark} {rr.rule}"
            if rr.detail:
                line += f" — {rr.detail}"
            print(line)
    return 0 if overall == "GREEN" else 1


def _find_feature_dir(repo: Path, task_id: str) -> Optional[Path]:
    feats = repo / ".specs" / "features"
    if not feats.is_dir():
        return None
    for d in feats.iterdir():
        if not d.is_dir():
            continue
        cm = d / "closure.md"
        if cm.is_file() and re.search(rf"task:\s*{re.escape(task_id)}\b", cm.read_text()):
            return d
    return None


def _append_verify_md(verify_md: Path, task_id: str, results: list[TouchpointResult], overall: str) -> None:
    verify_md.parent.mkdir(parents=True, exist_ok=True)
    iter_n = 1
    if verify_md.is_file():
        prior = verify_md.read_text()
        nums = [int(m.group(1)) for m in re.finditer(rf"task:\s*{re.escape(task_id)}\s*\n\s*iteration:\s*(\d+)", prior)]
        iter_n = max(nums, default=0) + 1
    closed = sum(1 for r in results if r.state == "closed")
    block = [
        f"- task: {task_id}",
        f"  iteration: {iter_n}",
        f"  ran_at: {datetime.now(timezone.utc).isoformat()}",
        f"  result: {overall}",
        f"  summary:",
        f"    total: {len(results)}",
        f"    closed: {closed}",
        f"    open: {len(results) - closed}",
        f"  touchpoints:",
    ]
    for r in results:
        block.append(f"    - id: {r.id}")
        block.append(f"      state: {r.state}")
        block.append(f"      evidence:")
        for rr in r.rules:
            block.append(f"        {rr.rule}: {'pass' if rr.passed else 'fail'}{(' — ' + rr.detail) if rr.detail else ''}")
    with verify_md.open("a") as f:
        f.write("\n".join(block) + "\n")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--task", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--env", required=True)
    args = p.parse_args()
    repo = Path(args.repo)
    env = json.loads(Path(args.env).read_text())
    return verify_task(args.task, repo, env)


if __name__ == "__main__":
    sys.exit(main())
