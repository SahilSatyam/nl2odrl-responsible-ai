"""AgentODRL-style grammar / semantic / jury benchmark metrics."""
from __future__ import annotations

import pytest

from odrl_agent.bench import grammar, metrics, semantic
from odrl_agent.bench import runner
from odrl_agent.compiler import compile_ir
from odrl_agent.ir import PolicyIR
from odrl_agent.odrl import ODRL_CONTEXT, validate_odrl
from odrl_agent.extractor import Extractor
from scripted_llm import ir, rule, scripted_llm


def _minimal_valid_doc() -> dict:
    policy = PolicyIR.model_validate(
        {
            "policy_type": "Offer",
            "assigner": "steward",
            "assignee": "team-a",
            "rules": [
                {
                    "modality": "permission",
                    "action": "use",
                    "target": "dataset-7",
                    "assignee": "team-a",
                    "source_spans": [{"quote": "may use dataset-7"}],
                }
            ],
        }
    )
    return compile_ir(policy)[0]


def test_grammar_valid_fixture_scores_100() -> None:
    doc = _minimal_valid_doc()
    assert validate_odrl(doc) == (True, [])
    report = grammar.grammar_score(doc)
    assert report.n_errors == 0
    assert report.score_pct == 100.0


def test_grammar_corrupt_document_scores_below_100() -> None:
    bad = {"@context": ODRL_CONTEXT, "type": "Offer", "uid": "x", "permission": [{"action": 123}]}
    report = grammar.grammar_score(bad)
    assert report.n_errors > 0
    assert report.score_pct < 100.0


def test_date_operator_mismatch_scores_zero_on_unit() -> None:
    text = "Acme permits Labs to read Data until 2031-12-31."
    policy = PolicyIR.model_validate(
        {
            "policy_type": "Offer",
            "assigner": "Acme",
            "assignee": "Labs",
            "rules": [
                {
                    "modality": "permission",
                    "action": "read",
                    "target": "Data",
                    "assignee": "Labs",
                    "constraints": [
                        {
                            "kind": "atomic",
                            "left_operand": "dateTime",
                            "operator": "gt",
                            "right_operand": "2031-12-31",
                            "value_type": "date",
                        }
                    ],
                    "source_spans": [{"quote": text}],
                }
            ],
        }
    )
    doc = compile_ir(policy)[0]
    scored = semantic.deterministic_semantic_score(text, doc)
    assert scored["n_units"] >= 1
    assert scored["score_det_pct"] < 100.0


def test_compile_failure_semantic_score_is_zero_not_null() -> None:
    text = "Team may read dataset until 2031-12-31."
    scored = semantic.deterministic_semantic_score(text, None, compile_failed=True)
    assert scored["n_units"] > 0
    assert scored["score_det_pct"] == 0.0


def test_aggregate_mean_includes_compile_failure_at_zero() -> None:
    good = {
        "draft": {"status": "ready", "odrl": _minimal_valid_doc()},
        "eval": {
            "semantic": semantic.deterministic_semantic_score("may use x", _minimal_valid_doc()),
        },
    }
    bad = {
        "draft": {"status": "failed", "odrl": None},
        "eval": {
            "semantic": semantic.deterministic_semantic_score(
                "Team may read dataset until 2031-12-31.",
                None,
                compile_failed=True,
            ),
        },
    }
    agg = metrics.semantic_scores([good, bad])
    assert agg["score_semantic_det_pct"] == pytest.approx(50.0, abs=0.1)
    assert agg["compile_failure_count"] == 1


def test_runner_attaches_eval_envelope() -> None:
    case = {"nl": "steward permits team-a to use dataset-7.", "gold_ir": {}, "expect": {}, "tier": 1}
    reply = ir(rule())
    result = runner.run_case(
        case,
        lambda: scripted_llm([reply]),
        model=None,
    )
    assert "eval" in result
    assert set(result["eval"]) == {"grammar", "semantic", "formal"}
    assert result["eval"]["formal"] is None
    assert "score_pct" in result["eval"]["grammar"]
    assert "score_det_pct" in result["eval"]["semantic"]


def test_empty_nl_semantic_vacuous_pass() -> None:
    scored = semantic.deterministic_semantic_score("", None)
    assert scored["n_units"] == 0
    assert scored["score_det_pct"] == 100.0
    assert scored.get("reason") == "no_units"