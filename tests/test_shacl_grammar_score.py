"""SHACL grammar scoring for AgentODRL-style benchmarks (PR1 scope)."""
from __future__ import annotations

from odrl_agent.bench import grammar
from odrl_agent.compiler import compile_ir
from odrl_agent.ir import PolicyIR
from odrl_agent.odrl import ODRL_CONTEXT, validate_odrl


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