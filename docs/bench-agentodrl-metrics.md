# AgentODRL benchmark telemetry (not publish gates)

Grammar and semantic percentages follow the AgentODRL paper (arXiv:2512.00602): SHACL error rate and checkpoint unit coverage. They appear in `python -m odrl_agent.bench run` reports as **informational** fields only.

- **Grammar:** `score_grammar_pct` from `odrl_agent/bench/grammar.py` and manifest `shacl_constraint_budget`.
- **Semantic (deterministic):** `score_semantic_det_pct` from `odrl_agent/bench/semantic.py`; failed compiles count as `0.0` in aggregates.
- **Optional LLM jury:** `score_semantic_jury_pct` and `jury_agreement_pct_mean` via `--jury` or `BENCH_JURY=1` on live runs only. Not wired into `gates.py` (see `research_papers/SYNTHESIS.md` G.29).