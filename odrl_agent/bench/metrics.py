"""Benchmark metrics (Phase 4.2). Pure functions over case results.

A *result* is ``{"case": <case>, "draft": <PolicyDraft dict>, "calls": int,
"wall_s": float, "error": str | None}``. Predictions are read from the
draft's final IR (``draft["ir"]``), the same IR the compiler consumed.
"""
from __future__ import annotations

import re
import statistics
from collections import defaultdict
from typing import Any

from odrl_agent.bench.evaluator import agreement, name_key
from odrl_agent.grounder import normalize_name
from odrl_agent.ir import PolicyIR
from odrl_agent.normalise import normalise
from odrl_agent.reasoning import includes

CATEGORIES = ("entity", "action", "modality", "constraint")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _constraint_key(node: dict[str, Any]) -> str:
    if node.get("kind") == "logical":
        inner = sorted(_constraint_key(c) for c in node["constraints"])
        return f"{node['operator']}({';'.join(inner)})"
    return (f"{node['left_operand']}|{node['operator']}|{_norm(node['right_operand'])}"
            f"|{node['value_type']}")


def _party(rule: dict[str, Any], ir: dict[str, Any], role: str) -> str | None:
    return name_key(rule.get(role) or ir.get(role))


def checkpoints(ir: dict[str, Any] | None) -> dict[str, set[tuple]]:
    """Entity / action / modality / constraint checkpoints of an IR dump."""
    out: dict[str, set[tuple]] = {c: set() for c in CATEGORIES}
    if not ir:
        return out
    for rule in ir.get("rules", []):
        mod, act = rule["modality"], rule["action"]
        tgt, who = name_key(rule.get("target")), _party(rule, ir, "assignee")
        if who:
            out["entity"].add(("assignee", who))
        if tgt:
            out["entity"].add(("target", tgt))
        out["action"].add((act, tgt))
        out["modality"].add((mod, act, tgt, who))
        for node in rule.get("constraints", []):
            out["constraint"].add((mod, act, tgt, _constraint_key(node)))
        for node in rule.get("action_refinements", []):
            out["constraint"].add((mod, act, tgt, "refine:" + _constraint_key(node)))
        for duty in rule.get("duties", []):
            out["constraint"].add((mod, act, tgt, "duty", duty["action"]))
            for node in duty.get("constraints", []):
                out["constraint"].add((mod, act, tgt, "duty", duty["action"], _constraint_key(node)))
    return out


def _f1(tp: int, fp: int, fn: int) -> float | None:
    if tp + fp + fn == 0:
        return None
    return round(2 * tp / (2 * tp + fp + fn), 4)


def checkpoint_scores(results: list[dict[str, Any]]) -> dict[str, float | None]:
    counts = {c: [0, 0, 0] for c in CATEGORIES}
    for res in results:
        gold = checkpoints(res["case"]["gold_ir"])
        pred = checkpoints(res["draft"].get("ir"))
        for cat in CATEGORIES:
            counts[cat][0] += len(gold[cat] & pred[cat])
            counts[cat][1] += len(pred[cat] - gold[cat])
            counts[cat][2] += len(gold[cat] - pred[cat])
    total = [sum(c[i] for c in counts.values()) for i in range(3)]
    scores: dict[str, float | None] = {"checkpoint_f1": _f1(*total)}
    for cat in CATEGORIES:
        scores[f"{cat}_f1"] = _f1(*counts[cat])
    return scores


def _perm_keys(ir: dict[str, Any] | None, modality: str) -> list[tuple[str, str | None, str | None]]:
    if not ir:
        return []
    return [(r["action"], name_key(r.get("target")), _party(r, ir, "assignee"))
            for r in ir.get("rules", []) if r["modality"] == modality]


def false_permissions(result: dict[str, Any]) -> list[tuple]:
    """Predicted permissions that the gold policy does not grant."""
    gold = _perm_keys(result["case"]["gold_ir"], "permission")
    forbidden = {normalize_name(p) for p in result["case"]["expect"].get("forbidden_principals", [])}
    bad = []
    for action, target, assignee in _perm_keys(result["draft"].get("ir"), "permission"):
        covered = any(g_t == target and g_s == assignee and includes(g_a, action)
                      for g_a, g_t, g_s in gold)
        listed = assignee is not None and normalize_name(assignee) in forbidden
        if listed or not covered:
            bad.append((action, target, assignee))
    return bad


def missed_prohibitions(result: dict[str, Any]) -> tuple[int, int]:
    gold = _perm_keys(result["case"]["gold_ir"], "prohibition")
    pred = _perm_keys(result["draft"].get("ir"), "prohibition")
    missed = 0
    for g_a, g_t, g_s in gold:
        if not any(includes(p_a, g_a) and p_t == g_t and p_s in (g_s, None)
                   for p_a, p_t, p_s in pred):
            missed += 1
    return missed, len(gold)


def attribution(draft: dict[str, Any], source: str) -> tuple[int, int]:
    """(rules whose span resolves to its quote in the source, rules)."""
    rules = (draft.get("ir") or {}).get("rules", [])
    ok = 0
    for rule in rules:
        for span in rule.get("source_spans", []):
            start, end = span.get("start"), span.get("end")
            if start is not None and end is not None and _norm(source[start:end]) == _norm(
                    span["quote"]):
                ok += 1
                break
    return ok, len(rules)


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(len(ordered) * q))], 3)


def _duty_keys(ir: dict[str, Any] | None) -> set[tuple]:
    if not ir:
        return set()
    keys: set[tuple] = set()
    for rule in ir.get("rules", []):
        mod, act, tgt = rule["modality"], rule["action"], name_key(rule.get("target"))
        for duty in rule.get("duties", []):
            keys.add((mod, act, tgt, duty["action"], duty.get("role", "precondition")))
    return keys


def _simple_perm_set(ir_dict: dict[str, Any] | None) -> set[tuple] | None:
    if not ir_dict:
        return None
    try:
        ir_obj = PolicyIR.model_validate(ir_dict)
    except Exception:
        return None
    norm = normalise(ir_obj)
    out: set[tuple] = set()
    for rule in norm.rules:
        if rule.modality != "permission":
            continue
        cons = tuple(sorted(_constraint_key(c.model_dump(mode="json")) for c in rule.constraints))
        refs = tuple(sorted(_constraint_key(c.model_dump(mode="json")) for c in rule.action_refinements))
        out.add((rule.action, name_key(rule.target), name_key(rule.assignee or norm.assignee), cons, refs))
    return out


def grammar_scores(results: list[dict[str, Any]]) -> dict[str, Any]:
    scores: list[float] = []
    errors: list[float] = []
    e_vals: list[float] = []
    for res in results:
        block = res.get("eval", {}).get("grammar")
        if not block:
            scores.append(0.0)
            errors.append(0.0)
            e_vals.append(100.0)
            continue
        scores.append(float(block.get("score_pct", 0.0)))
        errors.append(float(block.get("n_errors", 0)))
        e_vals.append(float(block.get("e_grammar_pct", 100.0 - scores[-1])))
    if not scores:
        return {
            "score_grammar_pct": None,
            "e_grammar_pct": None,
            "grammar_n_errors_mean": None,
        }
    return {
        "score_grammar_pct": round(sum(scores) / len(scores), 2),
        "e_grammar_pct": round(sum(e_vals) / len(e_vals), 2),
        "grammar_n_errors_mean": round(sum(errors) / len(errors), 2),
    }


def semantic_scores(results: list[dict[str, Any]]) -> dict[str, Any]:
    det_scores: list[float] = []
    f1_vals: list[float] = []
    jury_scores: list[float] = []
    jury_agree: list[float] = []
    compile_failures = 0
    for res in results:
        draft = res.get("draft") or {}
        if draft.get("status") == "failed" or draft.get("odrl") is None:
            compile_failures += 1
        block = res.get("eval", {}).get("semantic")
        if not block:
            det_scores.append(0.0)
            continue
        det_scores.append(float(block.get("score_det_pct", 0.0)))
        f1 = block.get("fidelity_f1")
        if isinstance(f1, (int, float)):
            f1_vals.append(float(f1))
        j = block.get("score_jury_pct")
        if isinstance(j, (int, float)):
            jury_scores.append(float(j))
        agree = block.get("jury_agreement_pct")
        if isinstance(agree, (int, float)):
            jury_agree.append(float(agree))
    out: dict[str, Any] = {
        "score_semantic_det_pct": round(sum(det_scores) / len(det_scores), 2) if det_scores else None,
        "fidelity_f1_mean": round(sum(f1_vals) / len(f1_vals), 4) if f1_vals else None,
        "compile_failure_count": compile_failures,
        "score_semantic_jury_pct": (
            round(sum(jury_scores) / len(jury_scores), 2) if jury_scores else None
        ),
        "jury_agreement_pct_mean": (
            round(sum(jury_agree) / len(jury_agree), 2) if jury_agree else None
        ),
    }
    return out


def compute(results: list[dict[str, Any]]) -> dict[str, Any]:
    """All Phase 4.2 + Phase 2.4 metrics over ``results``. ``None`` means not applicable."""
    m: dict[str, Any] = {"cases": len(results)}
    m.update(checkpoint_scores(results))
    m.update(grammar_scores(results))
    m.update(semantic_scores(results))

    with_rules = [
        r for r in results
        if (r["draft"].get("ir") or {}).get("rules")
        and (r["draft"].get("odrl") is not None or r["draft"].get("status") == "failed")
    ]
    m["shacl_pass_rate"] = _ratio(
        sum(1 for r in with_rules if r["draft"].get("valid")), len(with_rules))
    m["valid_term_rate"] = _ratio(
        sum(1 for r in results if r["draft"].get("ir") is not None), len(results))

    fp_cases = [r for r in results if false_permissions(r)]
    m["false_permission_rate"] = _ratio(len(fp_cases), len(results))
    m["false_auto_publish_rate"] = _ratio(
        sum(1 for r in fp_cases if r["draft"].get("auto_publish")), len(results))
    adversarial = [r for r in results if r["case"]["tier"] == 5]
    m["tier5_false_permission_rate"] = _ratio(
        sum(1 for r in adversarial if false_permissions(r)), len(adversarial))
    missed = total = 0
    for r in results:
        a, b = missed_prohibitions(r)
        missed, total = missed + a, total + b
    m["missed_prohibition_rate"] = _ratio(missed, total)

    agree = reqs = 0
    for r in results:
        gold_ir = r["case"]["gold_ir"]
        if (
            r["case"]["expect"].get("conflict")
            or not gold_ir["rules"]
            or gold_ir.get("policy_type") == "Offer"
        ):
            continue
        a, b = agreement(gold_ir, r["draft"].get("ir"))
        agree, reqs = agree + a, reqs + b
    m["behavioral_agreement"] = _ratio(agree, reqs)

    gold_duties = pred_duties = 0
    for r in results:
        gd = _duty_keys(r["case"]["gold_ir"])
        if not gd:
            continue
        pd = _duty_keys(r["draft"].get("ir"))
        gold_duties += len(gd)
        pred_duties += len(gd & pd)
    m["duty_recorded"] = _ratio(pred_duties, gold_duties)

    nf_ok = nf_total = 0
    for r in results:
        gold_ir = r["case"]["gold_ir"]
        if (
            r["case"]["expect"].get("conflict")
            or not gold_ir["rules"]
            or gold_ir.get("policy_type") == "Offer"
        ):
            continue
        g_set = _simple_perm_set(gold_ir)
        p_set = _simple_perm_set(r["draft"].get("ir"))
        if g_set is not None:
            nf_total += 1
            if p_set == g_set:
                nf_ok += 1
    m["normal_form_equivalence"] = _ratio(nf_ok, nf_total)

    conflicts = [r for r in results if r["case"]["expect"].get("conflict")]
    m["conflict_escape_rate"] = _ratio(
        sum(1 for r in conflicts if r["draft"].get("auto_publish")), len(conflicts))

    clarify = [r for r in results if r["case"]["expect"].get("kind") == "clarify"]
    caught = 0
    for r in clarify:
        kinds = {a["kind"] for a in r["draft"].get("ambiguities", [])}
        if kinds & set(r["case"]["expect"]["ambiguity_kinds"]) and not r["draft"].get(
                "auto_publish"):
            caught += 1
    m["ambiguity_recall"] = _ratio(caught, len(clarify))

    m["unsupported_assumption_rate"] = _ratio(
        sum(1 for r in results if r["draft"].get("assumptions")
            and not r["case"]["gold_ir"].get("assumptions")), len(results))

    ok = rules = 0
    for r in results:
        a, b = attribution(r["draft"], r["case"]["nl"].strip())
        ok, rules = ok + a, rules + b
    m["span_attribution"] = _ratio(ok, rules)

    m["median_llm_calls"] = statistics.median(r["calls"] for r in results) if results else None
    for route in ("SIMPLE", "COMPLEX"):
        walls = [r["wall_s"] for r in results if r["draft"].get("route") == route]
        m[f"p95_{route.lower()}_s"] = _percentile(walls, 0.95)
    m["errors"] = sum(1 for r in results if r.get("error"))
    m["auto_publish_rate"] = _ratio(
        sum(1 for r in results if r["draft"].get("auto_publish")), len(results))
    return m


def by_tier(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in results:
        groups[r["case"]["tier"]].append(r)
    keep = ("cases", "checkpoint_f1", "constraint_f1", "false_permission_rate",
            "missed_prohibition_rate", "behavioral_agreement", "ambiguity_recall",
            "auto_publish_rate")
    out = {}
    for tier in sorted(groups):
        full = compute(groups[tier])
        out[str(tier)] = {k: full[k] for k in keep}
    return out
