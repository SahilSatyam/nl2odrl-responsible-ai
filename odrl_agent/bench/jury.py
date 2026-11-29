"""Optional LLM jury for live benchmark telemetry (not a publish gate)."""
from __future__ import annotations

import json
from typing import Any

from odrl_agent.extractor import DEFAULT_MODEL
from odrl_agent.llm import StructuredLlm
from odrl_agent.reflect import extract_nl_checkpoints

DEFAULT_JURORS = 2
MAX_UNITS = 32

_JURY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "unit_id": {"type": "string"},
        "compliant": {"type": "boolean"},
        "score": {"type": "number"},
        "rationale": {"type": "string"},
    },
    "required": ["unit_id", "compliant", "score", "rationale"],
    "additionalProperties": False,
}


def _compact_odrl_summary(odrl: dict[str, Any] | None) -> str:
    if not odrl:
        return "{}"
    keys = ("type", "permission", "prohibition", "obligation")
    slim = {k: odrl[k] for k in keys if k in odrl}
    text = json.dumps(slim, ensure_ascii=False)
    return text[:4000]


def _unit_id(index: int, kind: str, value: str) -> str:
    return f"u{index}:{kind}:{value}"


def run_jury(
    source: str,
    odrl: dict[str, Any] | None,
    llm: StructuredLlm,
    *,
    model: str = DEFAULT_MODEL,
    jurors: int = DEFAULT_JURORS,
) -> dict[str, Any]:
    """Score each NL unit with K independent jurors; return bench telemetry fields."""
    units = extract_nl_checkpoints(source)[:MAX_UNITS]
    if not units:
        return {
            "score_jury_pct": None,
            "jury_agreement_pct": None,
            "n_units": 0,
            "juror_calls": 0,
        }

    summary = _compact_odrl_summary(odrl)
    scores: list[float] = []
    agreements = 0
    calls = 0
    for index, cp in enumerate(units):
        uid = _unit_id(index, cp.kind, cp.value)
        votes: list[tuple[bool, float]] = []
        prompt = (
            f"NL clause: {cp.clause or source[:160]}\n"
            f"Unit: kind={cp.kind} value={cp.value}\n"
            f"ODRL summary: {summary}\n"
            "Decide if the ODRL policy encodes this unit. "
            "Return score 0, 0.5, or 1."
        )
        messages = [
            {"role": "system", "content": "You are a compliance juror for ODRL policies."},
            {"role": "user", "content": prompt},
        ]
        for _j in range(jurors):
            reply = llm.complete_json(
                model=model,
                messages=messages,
                schema=_JURY_SCHEMA,
                schema_name="JuryUnit",
            )
            calls += 1
            compliant = bool(reply.get("compliant"))
            raw_score = reply.get("score", 0)
            try:
                score = float(raw_score)
            except (TypeError, ValueError):
                score = 1.0 if compliant else 0.0
            if score not in (0.0, 0.5, 1.0):
                score = 1.0 if score >= 0.75 else (0.5 if score >= 0.25 else 0.0)
            votes.append((compliant, score))
        if len({v[0] for v in votes}) == 1:
            agreements += 1
        unit_score = sum(v[1] for v in votes) / len(votes)
        scores.append(unit_score)

    mean = sum(scores) / len(scores) if scores else 0.0
    jury_pct = round(mean * 100.0, 2)
    agreement_pct = round(100.0 * agreements / len(units), 2) if units else None
    return {
        "score_jury_pct": jury_pct,
        "jury_agreement_pct": agreement_pct,
        "n_units": len(units),
        "juror_calls": calls,
    }


def apply_jury_to_semantic(semantic: dict[str, Any], jury: dict[str, Any]) -> dict[str, Any]:
    """Merge jury fields into an existing per-case ``eval.semantic`` dict."""
    out = dict(semantic)
    if jury.get("score_jury_pct") is not None:
        out["score_jury_pct"] = jury["score_jury_pct"]
    if jury.get("jury_agreement_pct") is not None:
        out["jury_agreement_pct"] = jury["jury_agreement_pct"]
    return out