"""Deterministic AgentODRL-style semantic unit scoring (no LLM)."""
from __future__ import annotations

import re
from typing import Any

import rdflib

from odrl_agent.odrl import jsonld_to_graph
from odrl_agent.reflect import (
    extract_nl_checkpoints,
    evaluate_fidelity,
    project_rdf_checkpoints,
    SemanticCheckpoint,
)

_ODRL = rdflib.Namespace("http://www.w3.org/ns/odrl/2/")

_UNTIL_RE = re.compile(r"\buntil\b", re.IGNORECASE)
_AFTER_RE = re.compile(r"\bafter\b", re.IGNORECASE)
_BY_RE = re.compile(r"\bby\b", re.IGNORECASE)
_BEFORE_RE = re.compile(r"\bbefore\b", re.IGNORECASE)
_COUNT_LTE_RE = re.compile(
    r"\b(?:at most|up to|no more than|max(?:imum)?)\s+\d+\b", re.IGNORECASE
)

_DATE_OPS_UNTIL = frozenset({"lteq", "eq"})
_DATE_OPS_AFTER = frozenset({"gt", "gteq"})
_DATE_OPS_BY = frozenset({"lteq", "eq"})
_DATE_OPS_BEFORE = frozenset({"lt", "lteq"})


def _date_operators_from_clause(clause: str) -> frozenset[str] | None:
    if _UNTIL_RE.search(clause):
        return _DATE_OPS_UNTIL
    if _AFTER_RE.search(clause):
        return _DATE_OPS_AFTER
    if _BY_RE.search(clause):
        return _DATE_OPS_BY
    if _BEFORE_RE.search(clause):
        return _DATE_OPS_BEFORE
    return None


def _rdf_bound_tuples(graph: rdflib.Graph) -> dict[str, list[tuple[str, str, str]]]:
    """Map checkpoint kind -> (left_operand, operator, normalized value)."""
    out: dict[str, list[tuple[str, str, str]]] = {
        "date": [],
        "count": [],
        "duration": [],
    }

    def walk(node: Any) -> None:
        op = graph.value(node, _ODRL.operator)
        ro = graph.value(node, _ODRL.rightOperand)
        lo = graph.value(node, _ODRL.leftOperand)
        if op is None or ro is None or lo is None:
            for prop in (_ODRL["and"], _ODRL["or"], _ODRL.xone):
                for child in graph.objects(node, prop):
                    walk(child)
            return
        left = _local_name(lo)
        operator = _local_name(op)
        val = str(ro)
        if left in ("dateTime", "date"):
            out["date"].append((left, operator, val[:10]))
        elif left == "count":
            out["count"].append((left, operator, val))
        elif left in ("elapsedTime", "timeInterval") or re.match(r"^P", val):
            out["duration"].append((left, operator, val))
        for prop in (_ODRL["and"], _ODRL["or"], _ODRL.xone):
            for child in graph.objects(node, prop):
                walk(child)

    for rule_prop in (_ODRL.permission, _ODRL.prohibition, _ODRL.obligation):
        for rule_node in graph.objects(None, rule_prop):
            for c in graph.objects(rule_node, _ODRL.constraint):
                walk(c)
            act = graph.value(rule_node, _ODRL.action)
            if act is not None and not isinstance(act, rdflib.URIRef):
                for r in graph.objects(act, _ODRL.refinement):
                    walk(r)
    return out


def _local_name(node: Any) -> str:
    text = str(node)
    if "/" in text:
        return text.rsplit("/", 1)[-1]
    if "#" in text:
        return text.rsplit("#", 1)[-1]
    return text


def _score_unit(
    cp: SemanticCheckpoint,
    rdf_sets: dict[str, set[str]],
    bounds: dict[str, list[tuple[str, str, str]]],
) -> bool:
    if cp.kind == "modality":
        rdf_modalities = rdf_sets.get("modality", set())
        return cp.value in rdf_modalities or (
            cp.value == "permission" and "obligation" in rdf_modalities
        )
    if cp.kind == "prohibited_action":
        return cp.value in rdf_sets.get("prohibited_action", set())
    if cp.kind == "permitted_action":
        return cp.value in rdf_sets.get("action", set())
    if cp.kind == "date":
        tuples = bounds.get("date", [])
        matching = [t for t in tuples if t[2] == cp.value]
        if not matching:
            return cp.value in rdf_sets.get("date", set())
        expected_ops = _date_operators_from_clause(cp.clause)
        if expected_ops is None:
            return True
        return any(t[1] in expected_ops for t in matching)
    if cp.kind == "count":
        tuples = bounds.get("count", [])
        matching = [t for t in tuples if t[2] == cp.value]
        if not matching:
            return cp.value in rdf_sets.get("count", set())
        if _COUNT_LTE_RE.search(cp.clause):
            return any(t[1] in ("lteq", "eq") for t in matching)
        return True
    if cp.kind == "duration":
        return cp.value in rdf_sets.get("duration", set())
    return False


def _comparable_units(nl_cps: list[SemanticCheckpoint]) -> list[SemanticCheckpoint]:
    kinds = (
        "modality",
        "prohibited_action",
        "permitted_action",
        "date",
        "count",
        "duration",
    )
    return [cp for cp in nl_cps if cp.kind in kinds]


def deterministic_semantic_score(
    source: str,
    odrl: dict[str, Any] | None,
    *,
    reflection: dict[str, Any] | None = None,
    compile_failed: bool = False,
) -> dict[str, Any]:
    """Aggregate deterministic semantic % over NL checkpoints vs RDF."""
    nl_cps = extract_nl_checkpoints(source)
    units = _comparable_units(nl_cps)
    n_units = len(units)
    if n_units == 0:
        return {
            "score_det_pct": 100.0,
            "e_semantic_det_pct": 0.0,
            "n_units": 0,
            "n_matched": 0,
            "fidelity_f1": 1.0,
            "coverage_recall": 1.0,
            "reason": "no_units",
            "score_jury_pct": None,
            "jury_agreement_pct": None,
        }

    if compile_failed or odrl is None:
        f1 = recall = 0.0
        if reflection:
            f1 = float(reflection.get("fidelity_f1", 0.0))
            recall = float(reflection.get("coverage_recall", 0.0))
        return {
            "score_det_pct": 0.0,
            "e_semantic_det_pct": 100.0,
            "n_units": n_units,
            "n_matched": 0,
            "fidelity_f1": f1,
            "coverage_recall": recall,
            "reason": "compile_failed",
            "score_jury_pct": None,
            "jury_agreement_pct": None,
        }

    try:
        graph = jsonld_to_graph(odrl)
    except Exception:
        return {
            "score_det_pct": 0.0,
            "e_semantic_det_pct": 100.0,
            "n_units": n_units,
            "n_matched": 0,
            "fidelity_f1": 0.0,
            "coverage_recall": 0.0,
            "reason": "odrl_parse_failed",
            "score_jury_pct": None,
            "jury_agreement_pct": None,
        }

    rdf_cps = project_rdf_checkpoints(graph)
    rdf_sets: dict[str, set[str]] = {}
    for cp in rdf_cps:
        rdf_sets.setdefault(cp.kind, set()).add(cp.value)
    bounds = _rdf_bound_tuples(graph)

    matched = sum(1 for cp in units if _score_unit(cp, rdf_sets, bounds))
    score_det_pct = round(100.0 * matched / n_units, 2)
    refl = evaluate_fidelity(source, graph)
    return {
        "score_det_pct": score_det_pct,
        "e_semantic_det_pct": round(100.0 - score_det_pct, 2),
        "n_units": n_units,
        "n_matched": matched,
        "fidelity_f1": refl.fidelity_f1,
        "coverage_recall": refl.coverage_recall,
        "reason": None,
        "score_jury_pct": None,
        "jury_agreement_pct": None,
    }