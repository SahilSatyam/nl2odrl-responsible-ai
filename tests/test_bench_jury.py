"""Optional LLM jury telemetry (not a publish gate)."""
from __future__ import annotations

import pytest

from odrl_agent.bench import jury
from odrl_agent.compiler import compile_ir
from odrl_agent.ir import PolicyIR
from odrl_agent.reflect import extract_nl_checkpoints
from scripted_llm import scripted_llm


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


@pytest.mark.jury
def test_jury_disagreement_lowers_agreement_pct() -> None:
    text = "Deadline 2031-12-31."
    doc = _minimal_valid_doc()
    agree = {"unit_id": "u0", "compliant": True, "score": 1, "rationale": "ok"}
    disagree = {"unit_id": "u0", "compliant": False, "score": 0, "rationale": "no"}
    n_units = max(1, min(len(extract_nl_checkpoints(text)), 1))
    replies = [agree, disagree] * n_units
    llm = scripted_llm(replies)
    out = jury.run_jury(text, doc, llm, model="test-model", jurors=2)
    assert out["score_jury_pct"] is not None
    assert out["jury_agreement_pct"] is not None
    assert out["jury_agreement_pct"] < 100.0