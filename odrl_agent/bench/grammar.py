"""AgentODRL-style grammar (pySHACL) scoring for the benchmark harness."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from odrl_agent.bench import generate
from odrl_agent.odrl import shacl_constraint_budget, validate_odrl_shacl


@dataclass(frozen=True)
class ShaclGrammarReport:
    conforms: bool
    n_errors: int
    n_constraints: int
    errors: list[str]
    score_pct: float
    e_grammar_pct: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _score(n_errors: int, n_constraints: int) -> tuple[float, float]:
    denom = max(n_constraints, 1)
    raw = max(0.0, 1.0 - n_errors / denom)
    score_pct = round(raw * 100.0, 2)
    return score_pct, round(100.0 - score_pct, 2)


def suite_constraint_budget() -> int:
    """Return the manifest ``shacl_constraint_budget`` or compute it on demand."""
    manifest_path = generate.BENCH_DIR / "manifest.json"
    if manifest_path.is_file():
        import json

        manifest = json.loads(manifest_path.read_text("utf-8"))
        value = manifest.get("shacl_constraint_budget")
        if isinstance(value, int) and value > 0:
            return value
    return shacl_constraint_budget()


def grammar_score(doc: dict[str, Any] | None, *, n_constraints: int | None = None) -> ShaclGrammarReport:
    """Score one ODRL document with AgentODRL-style grammar %."""
    budget = n_constraints if n_constraints is not None else suite_constraint_budget()
    if doc is None:
        report = ShaclGrammarReport(
            conforms=False,
            n_errors=1,
            n_constraints=budget,
            errors=["missing odrl document"],
            score_pct=0.0,
            e_grammar_pct=100.0,
        )
        return report
    conforms, errors, n_errors = validate_odrl_shacl(doc)
    score_pct, e_grammar_pct = _score(n_errors if not conforms else 0, budget)
    if conforms and not errors:
        score_pct, e_grammar_pct = 100.0, 0.0
    return ShaclGrammarReport(
        conforms=conforms,
        n_errors=n_errors if not conforms else 0,
        n_constraints=budget,
        errors=errors,
        score_pct=score_pct,
        e_grammar_pct=e_grammar_pct,
    )


def write_manifest_budget(directory: Path | None = None) -> int:
    """Recompute and persist ``shacl_constraint_budget`` in the benchmark manifest."""
    import json

    root = directory or generate.BENCH_DIR
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8"))
    budget = shacl_constraint_budget()
    manifest["shacl_constraint_budget"] = budget
    manifest_path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", "utf-8")
    return budget