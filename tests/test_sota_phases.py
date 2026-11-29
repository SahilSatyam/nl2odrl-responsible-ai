"""Regression & integration suite for SOTA Phases 1, 2, and 3."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from scripted_llm import install, ir, rule, scripted_llm

from odrl_agent.app import create_app
from odrl_agent.carve import carve
from odrl_agent.compiler import compile_doc, compile_ir
from odrl_agent.dspy_opt import ir_baseline_instruction, score_ir
from odrl_agent.enforce import enforce, enforce_with_audit
from odrl_agent.extractor import (
    Extractor,
    classify_route,
    inline_references,
    match_scr_hints,
)
from odrl_agent.grounder import Grounder, locate_span
from odrl_agent.ir import PolicyIR, wire_schema
from odrl_agent.normalise import normalise, normalise_canonical
from odrl_agent.odrl import validate_odrl
from odrl_agent.pipeline import convert, ground as ground_spans, locate
from odrl_agent.positions import report as positions_report
from odrl_agent.reasoning import (
    DEONTIC_CONFLICT,
    HIERARCHY_CONFLICT,
    OBLIGATION_CONFLICT,
    analyze,
)
from odrl_agent.reflect import evaluate_fidelity, extract_nl_checkpoints

REPO = Path(__file__).resolve().parent.parent


def _c(lo: str, op: str, ro: str, vt: str = "string") -> dict:
    return {
        "kind": "atomic",
        "left_operand": lo,
        "operator": op,
        "right_operand": ro,
        "value_type": vt,
    }


def _policy(*rules: dict, **extra) -> PolicyIR:
    return PolicyIR.model_validate({"rules": list(rules), **extra})


# ---- Phase 1: Solvers, Enforce, Review Gate, Fuzzy Grounding, SCR ------------


def test_phase1_reasoning_distinguishes_functional_hierarchy_from_compliance_duties() -> None:
    # Unconditional broad prohibition on `use` conflicts with functional `read`
    clash = _policy(
        {"modality": "permission", "action": "read", "target": "ds", "assignee": "team"},
        {"modality": "prohibition", "action": "use", "target": "ds", "assignee": "team"},
    )
    assert [f.code for f in analyze(clash).findings] == [HIERARCHY_CONFLICT]

    # Constrained `use` prohibition never swallows compliance duties (`attribute`, `delete`)
    with_duties = _policy(
        {
            "modality": "permission",
            "action": "read",
            "target": "ds",
            "assignee": "team",
            "duties": [{"action": "attribute"}, {"action": "delete"}],
        },
        {
            "modality": "prohibition",
            "action": "use",
            "target": "ds",
            "assignee": "team",
            "constraints": [_c("purpose", "eq", "commercial")],
        },
    )
    assert analyze(with_duties).ok


def test_phase1_enforce_blocks_narrower_action_under_broad_prohibition() -> None:
    ir_obj = _policy(
        {"modality": "permission", "action": "read", "target": "ds", "assignee": "lab"},
        {
            "modality": "prohibition",
            "action": "use",
            "target": "ds",
            "assignee": "lab",
            "constraints": [_c("purpose", "isA", "commercial")],
        },
    )
    doc = compile_doc(ir_obj)
    # Non-commercial read succeeds; commercial read is blocked via includedIn("use", "read").
    assert enforce(doc, ir_obj, {"assignee": "lab", "target": "ds", "action": "read", "purpose": "research"}) == [
        ("read", "read")
    ]
    assert enforce(doc, ir_obj, {"assignee": "lab", "target": "ds", "action": "read", "purpose": "marketing"}) == []


def test_phase1_publish_override_unblocks_deontic_conflict_but_keeps_fatal_blocks(
    monkeypatch, tmp_path
) -> None:
    text = "Allow the research team to use dataset-7."
    conflict_reply = ir(rule(), rule(modality="prohibition"))
    install(monkeypatch, [conflict_reply] * 3)
    monkeypatch.chdir(REPO)
    client = TestClient(create_app(REPO, out_dir=tmp_path))
    rk = client.post(
        "/api/convert", json={"nl_text": text, "policy_variant": "fixed", "seed": 42}
    ).json()["run_key"]
    client.app.state.registry.wait(rk, timeout=30.0)

    # Default approve still fails 422 E_BLOCKED
    blocked = client.post(f"/api/runs/{rk}/publish", json={"decision": "approve", "reason": "ok"})
    assert blocked.status_code == 422

    # Explicit override_conflicts=True succeeds for overridable DEONTIC_CONFLICT
    ok = client.post(
        f"/api/runs/{rk}/publish",
        json={"decision": "approve", "reason": "Prohibition carves exception", "override_conflicts": True},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["published"] is True

    # Fatal OBLIGATION_PROHIBITED cannot be overridden even with override_conflicts=True
    fatal_reply = ir(rule(action="delete", modality="obligation"), rule(action="delete", modality="prohibition"))
    install(monkeypatch, [fatal_reply] * 3)
    rk2 = client.post(
        "/api/convert", json={"nl_text": text, "policy_variant": "fixed", "seed": 43}
    ).json()["run_key"]
    client.app.state.registry.wait(rk2, timeout=30.0)
    still_blocked = client.post(
        f"/api/runs/{rk2}/publish",
        json={"decision": "approve", "reason": "try override", "override_conflicts": True},
    )
    assert still_blocked.status_code == 422
    assert OBLIGATION_CONFLICT in still_blocked.json()["hint"]


def test_phase1_fuzzy_locate_handles_smart_quotes_dashes_and_ligatures() -> None:
    src = "“Alpha–Lab” may access the \ufb01le — strictly until 2026-12-31."
    quote = '"Alpha-Lab" may access the file - strictly until 2026-12-31'
    span = locate(quote, src)
    assert span is not None
    assert src[span[0]:span[1]].startswith("“Alpha–Lab”")

    # Fuzzy token window tolerates missing punctuation
    src2 = "University Labs may read, derive, and print dataset-7."
    span2 = locate_span("University Labs may read derive and print dataset-7", src2)
    assert span2 is not None and "dataset-7" in src2[span2[0]:span2[1]]

    # Grounder entity matching survives NFKC ligature expansion
    ir_obj = _policy({
        "modality": "permission",
        "action": "read",
        "target": "file",
        "assignee": "Alpha-Lab",
        "source_spans": [{"quote": quote}],
    })
    span_grounded, span_errs = ground_spans(ir_obj, src)
    assert span_errs == []
    _grounded, report = Grounder().ground(span_grounded, src)
    assert report.grounded, report.issues


def test_phase1_scr_retains_shacl_path_without_leaking_raw_prose() -> None:
    sanitized, hints = match_scr_hints(["shacl: SECRET FOCUS NODE PROSE [target]"])
    assert "SECRET FOCUS NODE PROSE" not in sanitized[0]
    assert "[target]" in sanitized[0]
    assert any("SCR[SHACL_TARGET]" in h for h in hints)


# ---- Phase 2: Deontic Elimination, Profiles, Authority & Audit Enforce ------


def test_phase2_deontic_elimination_and_action_refinements() -> None:
    src = _policy(
        {
            "modality": "permission",
            "action": "print",
            "target": "ds",
            "assignee": "team",
            "constraints": [_c("count", "gteq", "5", "integer")],
            "action_refinements": [_c("resolution", "lteq", "300", "integer")],
        },
        {
            "modality": "prohibition",
            "action": "print",
            "target": "ds",
            "assignee": "team",
            "constraints": [_c("count", "eq", "10", "integer")],
        },
        {
            "modality": "obligation",
            "action": "delete",
            "target": "ds",
            "assignee": "team",
            "constraints": [_c("elapsedTime", "lteq", "P30D", "duration")],
        },
    )
    canon = normalise_canonical(src)
    mods = {r.modality for r in canon.rules}
    # Numeric prohibition (count == 10) is compiled out into permissions only; obligation untouched.
    assert mods == {"permission", "obligation"}
    perm_counts = {
        c.right_operand
        for r in canon.rules if r.modality == "permission"
        for c in r.constraints if c.left_operand == "count"
    }
    # Split intervals: eq 5, (5, 10), > 10 — count == 10 is eliminated!
    assert "5" in perm_counts
    assert all(
        [c.operator for c in r.constraints if c.left_operand == "count"] != ["eq"]
        or [c.right_operand for c in r.constraints if c.left_operand == "count"] != ["10"]
        for r in canon.rules if r.modality == "permission"
    )
    for r in canon.rules:
        if r.modality == "permission":
            for ref in r.action_refinements:
                assert ref.operator in ("eq", "lt", "gt")
    obls = [r for r in canon.rules if r.modality == "obligation"]
    assert len(obls) == 1 and obls[0].constraints[0].operator == "lteq"


def test_phase2_modular_profiles_compile_and_shacl_validate() -> None:
    dpv_ir = _policy(
        {
            "modality": "permission",
            "action": "dpv:Consult",
            "target": "patient-records",
            "assignee": "hospital-ai",
            "constraints": [_c("dpv:Purpose", "isA", "dpv:AcademicResearch")],
        },
        profile="dpv",
        policy_type="Agreement",
        assigner="clinic",
        assignee="hospital-ai",
    )
    doc, _ = compile_ir(dpv_ir)
    assert validate_odrl(doc) == (True, [])
    assert "dpv" in doc["@context"][1]

    schema = wire_schema(profile="cc")
    action_enum = schema["properties"]["rules"]["items"]["properties"]["action"]["enum"]
    assert "cc:Attribution" in action_enum


def test_phase2_duty_authority_positions_and_enforce_with_audit() -> None:
    ir_obj = _policy(
        {
            "modality": "permission",
            "action": "read",
            "target": "logs",
            "assignee": "processor",
        },
        {
            "modality": "prohibition",
            "action": "transfer",
            "target": "logs",
            "assignee": "processor",
            "duties": [{"action": "compensate", "role": "remedy", "authority": "DPA"}],
        },
        {
            "modality": "obligation",
            "action": "delete",
            "target": "logs",
            "assignee": "processor",
        },
        profile="odrl-l",
        policy_type="Agreement",
        assigner="controller",
        assignee="processor",
    )
    rep = positions_report(ir_obj)
    powers = [p for p in rep["positions"] if p["position"] == "Power"]
    assert powers[0]["bearer"] == "DPA"

    doc = compile_doc(ir_obj)
    assert validate_odrl(doc) == (True, [])
    audit = enforce_with_audit(
        doc,
        ir_obj,
        {"assignee": "processor", "target": "logs", "action": "transfer"},
    )
    assert audit["decisions"] == []
    assert len(audit["breaches"]) == 1
    assert audit["remedies"][0]["action"] == "compensate"
    assert "dpa" in audit["remedies"][0]["power_holder"].casefold()
    assert audit["obligations"][0]["action"] == "delete"


# ---- Phase 3: MAS Orchestrator/Rewriter/Splitter, Reflection & DSPy IR ------


def test_phase3_3way_routing_and_multiline_reference_inlining() -> None:
    assert classify_route("Team may read ds.") == "SIMPLE"
    assert classify_route("Team may read ds-1. Team may print ds-2. Team may derive ds-3.") == "PARALLEL"
    assert classify_route("Section 2 applies to ds unless revoked.") == "RECURSIVE"

    text = (
        "Section 2: Interns may read logs. Interns must not export logs. "
        "Section 5: Section 2 applies to billing-db."
    )
    rew = inline_references(text)
    assert rew.path == "deterministic"
    assert "Interns must not export logs." in rew.inlined[0]["span"]


def test_phase3_parallel_worker_extraction_and_reflection_loop() -> None:
    text = "Steward permits Lab to read ds-1. Lab must not distribute ds-2."
    split_reply = {"clauses": ["Steward permits Lab to read ds-1.", "Lab must not distribute ds-2."]}
    worker1 = ir(
        rule(action="read", target="ds-1", assignee="Lab", quote="Steward permits Lab to read ds-1."),
        policy_type="Agreement",
        assigner="Steward",
        assignee="Lab",
    )
    worker2 = ir(
        rule(
            modality="prohibition",
            action="distribute",
            target="ds-2",
            assignee="Lab",
            quote="Lab must not distribute ds-2.",
        ),
        policy_type="Agreement",
        assigner="Steward",
        assignee="Lab",
    )
    draft, doc = convert(
        text,
        Extractor(scripted_llm([split_reply, worker1, worker2])),
        enable_parallel_workers=True,
        enable_reflection_gate=True,
    )
    assert doc is not None
    assert draft.status == "ready"
    assert draft.reflection["coverage_recall"] == 1.0
    assert draft.positions["summary"]["Permission"] == 1
    assert draft.positions["summary"]["Duty-to-Omit"] == 1


def test_phase3_reflection_catches_omitted_denial_in_mixed_sentence() -> None:
    text = "Lab may read ds-1 until 2026-12-31, but may not distribute ds-1."
    incomplete = ir(
        rule(
            action="read",
            target="ds-1",
            assignee="Lab",
            quote="Lab may read ds-1 until 2026-12-31",
            constraints=[_c("dateTime", "lteq", "2026-12-31", "date")],
        ),
        policy_type="Set",
        assigner=None,
    )
    fixed = ir(
        rule(
            action="read",
            target="ds-1",
            assignee="Lab",
            quote="Lab may read ds-1 until 2026-12-31",
            constraints=[_c("dateTime", "lteq", "2026-12-31", "date")],
        ),
        rule(
            modality="prohibition",
            action="distribute",
            target="ds-1",
            assignee="Lab",
            quote="may not distribute ds-1",
        ),
        policy_type="Set",
        assigner=None,
    )
    # Complex input consumes decompose first, then extract (incomplete), then reflection repair (fixed).
    draft, doc = convert(
        text,
        Extractor(scripted_llm([{"clauses": [text]}, incomplete, fixed])),
        enable_reflection_gate=True,
    )
    assert doc is not None
    assert draft.repairs == 1
    assert draft.reflection["coverage_recall"] == 1.0
    assert len(doc["prohibition"]) == 1

    # Also test standalone evaluate_fidelity on incomplete graph
    _, incomplete_graph = compile_ir(PolicyIR.model_validate(incomplete))
    rep = evaluate_fidelity(text, incomplete_graph)
    assert rep.coverage_recall < 1.0
    assert any("distribute" in o or "prohibition" in o for o in rep.omissions)


def test_phase3_dspy_ir_scoring() -> None:
    assert "OSES Syntax and Grounding Guide" in ir_baseline_instruction()
    gold = ir(rule())
    assert score_ir(gold, gold) == 1.0
    assert score_ir({"bad": 1}, gold) == 0.0
