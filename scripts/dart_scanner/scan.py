#!/usr/bin/env python3
"""tlc-closure scan — walk the graphify graph for one task and emit closure.md
block with touchpoints. See references/closure-scan.md for algorithm.

Usage:
  scan.py --task <T-id> --task-title "<title>" --task-where <path-glob> \\
          --repo <repo-root> --env <env.json> [--feature <feature-name>]

Outputs (appends YAML block to):
  .specs/features/<feature>/closure.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


# ───────────────────────────────────────────────────────────────
# Graph loader
# ───────────────────────────────────────────────────────────────


def load_graph(graph_json: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    if not graph_json.is_file():
        raise SystemExit(f"FATAL: graph.json missing at {graph_json}. Run graphify first.")
    data = json.loads(graph_json.read_text())
    nodes = {n["id"]: n for n in data.get("nodes", [])}
    edges = data.get("links") or data.get("edges") or []
    return nodes, edges


# ───────────────────────────────────────────────────────────────
# Anchor resolution
# ───────────────────────────────────────────────────────────────


def resolve_anchor(
    nodes: dict[str, dict[str, Any]],
    title: str,
    where: Optional[str],
) -> Optional[str]:
    """Best-effort match: prefer source_file path, fall back to label tokens."""
    title_low = title.lower()
    tokens = [t for t in re.findall(r"[a-z0-9]+", title_low) if len(t) > 2]

    # 1. Exact source_file match
    if where:
        for nid, n in nodes.items():
            if n.get("source_file") == where:
                return nid

    # 2. Path glob via where
    if where and "*" in where:
        regex = re.compile("^" + re.escape(where).replace(r"\*", ".*") + "$")
        for nid, n in nodes.items():
            if regex.match(n.get("source_file", "")):
                return nid

    # 3. Score by token overlap on label
    scored: list[tuple[int, str]] = []
    for nid, n in nodes.items():
        label = str(n.get("label", "")).lower()
        score = sum(1 for t in tokens if t in label)
        if score >= max(1, len(tokens) // 2):
            scored.append((score, nid))
    scored.sort(reverse=True)
    return scored[0][1] if scored else None


# ───────────────────────────────────────────────────────────────
# Neighborhood traversal
# ───────────────────────────────────────────────────────────────


def bfs_neighborhood(
    edges: list[dict[str, Any]],
    nodes: dict[str, dict[str, Any]],
    anchor: str,
    depth: int = 2,
    min_confidence: float = 0.6,
) -> list[dict[str, Any]]:
    """Return list of {neighbor_id, relation, depth, edge} reachable from anchor."""
    adj: dict[str, list[dict[str, Any]]] = {}
    for e in edges:
        adj.setdefault(e["source"], []).append(e)
        # treat undirected too — neighbors back from target
        adj.setdefault(e["target"], []).append({**e, "source": e["target"], "target": e["source"], "_reversed": True})

    visited = {anchor}
    frontier = [(anchor, 0)]
    out: list[dict[str, Any]] = []
    while frontier:
        nid, d = frontier.pop(0)
        if d >= depth:
            continue
        for e in adj.get(nid, []):
            tgt = e["target"]
            if tgt in visited:
                continue
            conf_score = float(e.get("confidence_score", 1.0))
            conf_tag = e.get("confidence", "EXTRACTED")
            if conf_tag != "EXTRACTED" and conf_score < min_confidence:
                continue
            visited.add(tgt)
            out.append({"neighbor_id": tgt, "relation": e.get("relation", ""), "depth": d + 1, "edge": e})
            frontier.append((tgt, d + 1))
    return out


# ───────────────────────────────────────────────────────────────
# Relation → touchpoint kind + rules
# ───────────────────────────────────────────────────────────────

RELATION_RULES: dict[str, tuple[str, list[str]]] = {
    "imports":           ("import_resolved",         ["import_resolved"]),
    "import":            ("import_resolved",         ["import_resolved"]),
    "calls":             ("consumer_compiles",       ["type_match"]),
    "implements":        ("impl_complete",           ["type_match", "exception_mapping"]),
    "extends":           ("impl_complete",           ["type_match"]),
    "provides":          ("provider_wired",          ["file_exists", "backendconfig_switch"]),
    "consumes":          ("consumer_compiles",       ["import_resolved", "type_match"]),
    "references":        ("doc_link_valid",          ["file_exists"]),
    "cites":             ("doc_link_valid",          ["file_exists"]),
    "shares_data_with":  ("data_contract_intact",    ["type_match"]),
    "rationale_for":     ("rationale_still_applies", ["file_exists"]),
    "semantically_similar_to": ("parallel_impl_consistent", ["type_match"]),
}


def classify(relation: str) -> tuple[str, list[str]]:
    return RELATION_RULES.get(relation, ("weak_link", ["file_exists"]))


# ───────────────────────────────────────────────────────────────
# Layering synthesis (when anchor is new / has no neighbors)
# ───────────────────────────────────────────────────────────────


def synthesise_from_layering(
    where: Optional[str],
    layering_yaml: Path,
) -> list[dict[str, Any]]:
    if not where or not layering_yaml.is_file():
        return []
    try:
        import yaml  # type: ignore
    except ImportError:
        return []
    rules = yaml.safe_load(layering_yaml.read_text()).get("rules", [])
    feature_match = re.match(r"lib/features/([^/]+)/", where)
    feature = feature_match.group(1) if feature_match else "unknown"
    stem = Path(where).stem.replace("_repository", "").replace("_datasource", "")
    out: list[dict[str, Any]] = []
    for rule in rules:
        pat = rule.get("when_path")
        if not pat:
            continue
        regex = re.compile("^" + re.escape(pat).replace(r"\*\*", ".*").replace(r"\*", "[^/]+") + "$")
        if not regex.match(where):
            continue
        for exp in rule.get("expects", []):
            target_path = (exp.get("path", "") or "").replace("{feature}", feature).replace("{stem}", stem).replace("{mirror}", "")
            out.append({
                "id": f"synth_{exp.get('kind', 'tp')}_{stem}",
                "kind": exp.get("kind", "weak_link"),
                "relation": "expected_by_layering",
                "source_file": target_path,
                "synthetic": True,
                "must": exp.get("rules", ["file_exists"]),
                "state": "open",
            })
    return out


# ───────────────────────────────────────────────────────────────
# Output
# ───────────────────────────────────────────────────────────────


def emit_block(
    task_id: str,
    title: str,
    anchor: Optional[str],
    nodes: dict[str, dict[str, Any]],
    neighbors: list[dict[str, Any]],
    layering_synth: list[dict[str, Any]],
    graph_path: Path,
) -> str:
    lines = [
        f"- task: {task_id}",
        f"  title: {title}",
        f"  graph_anchor: {anchor or 'NONE_synthetic_only'}",
        f"  generated_at: {datetime.now(timezone.utc).isoformat()}",
        f"  graph_timestamp: {datetime.fromtimestamp(graph_path.stat().st_mtime, tz=timezone.utc).isoformat() if graph_path.is_file() else 'unknown'}",
        f"  touchpoints:",
    ]
    seen_ids: set[str] = set()
    for nbr in neighbors:
        nid = nbr["neighbor_id"]
        if nid in seen_ids:
            continue
        seen_ids.add(nid)
        n = nodes.get(nid, {})
        kind, rules = classify(nbr["relation"])
        lines.append(f"    - id: {nid}")
        lines.append(f"      kind: {kind}")
        lines.append(f"      relation: {nbr['relation']}")
        lines.append(f"      source_file: {n.get('source_file', '')}")
        lines.append(f"      synthetic: false")
        lines.append(f"      must: [{', '.join(rules)}]")
        lines.append(f"      state: open")
    for tp in layering_synth:
        if tp["id"] in seen_ids:
            continue
        seen_ids.add(tp["id"])
        lines.append(f"    - id: {tp['id']}")
        lines.append(f"      kind: {tp['kind']}")
        lines.append(f"      relation: {tp['relation']}")
        lines.append(f"      source_file: {tp['source_file']}")
        lines.append(f"      synthetic: true")
        lines.append(f"      must: [{', '.join(tp['must'])}]")
        lines.append(f"      state: open")
    lines.append(f"  verify_cmd: bash scripts/verify.sh {task_id}")
    lines.append(f"  ralph_max_iter: 5")
    return "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--task", required=True)
    p.add_argument("--task-title", required=True)
    p.add_argument("--task-where", default=None, help="path or glob from tasks.md 'Where' field")
    p.add_argument("--feature", default=None)
    p.add_argument("--repo", required=True)
    p.add_argument("--env", required=True)
    args = p.parse_args()

    repo = Path(args.repo)
    env = json.loads(Path(args.env).read_text())
    skill_dir = Path(env.get("skill_dir", ""))
    graph_path = Path(env.get("graph_path", repo / "graphify-out" / "graph.json"))

    nodes, edges = load_graph(graph_path)
    anchor = resolve_anchor(nodes, args.task_title, args.task_where)
    neighbors = bfs_neighborhood(edges, nodes, anchor) if anchor else []
    layering = synthesise_from_layering(args.task_where, skill_dir / "templates" / "dart-layering.yaml")

    feature = args.feature or _infer_feature(args.task_where) or "unknown"
    closure_md = repo / ".specs" / "features" / feature / "closure.md"
    closure_md.parent.mkdir(parents=True, exist_ok=True)
    block = emit_block(args.task, args.task_title, anchor, nodes, neighbors, layering, graph_path)
    with closure_md.open("a") as f:
        f.write(block)

    print(f"closure block written: {closure_md}")
    print(f"  anchor: {anchor or '(synthetic only)'}")
    print(f"  graph touchpoints: {len(neighbors)}")
    print(f"  layering touchpoints: {len(layering)}")
    return 0


def _infer_feature(where: Optional[str]) -> Optional[str]:
    if not where:
        return None
    m = re.search(r"lib/features/([^/]+)/", where)
    return m.group(1) if m else None


if __name__ == "__main__":
    sys.exit(main())
