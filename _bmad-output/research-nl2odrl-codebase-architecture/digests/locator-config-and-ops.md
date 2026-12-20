# Locator digest — top-level files, `.github/`, `policies/`, `prompts/`, `scenarios/`, `schemas/`, `benchmarks/`, `scripts/` @ `e5b1bff`

Commit: `e5b1bff6458b3718b259c79682457ba5fe239d99` (`e5b1bff`). Assigned area contains 28 files; excluded paths (`_bmad/`, `_bmad-output/`, `docs/`, `.ua/`, `.archify/`) omitted from every search.

---

## Q1 — Pipeline: IR extraction, grounding, compilation, ODRL generation, reasoning, verification, remediation, strict mode

- `README.md:26 (Why this exists) @ e5b1bff` — documents design boundary: untrusted model extracts `PolicyIR`, deterministic compiler owns syntax/IRIs/literals, three checks (grounding, Z3 reasoning, ODRL 2.2 SHACL) run before save, publish gate and hash-chained trace verifiers judge each run.
- `README.md:45 (What makes it state of the art) @ e5b1bff` — summarizes Pydantic `PolicyIR`, `compiler.py`, full ODRL 2.2 SHACL, Z3 reasoning over `odrl:includedIn`, authorship separation, ambiguity flagging, and `agentcrash-core` trace signing.
- `README.md:88 (Architecture) @ e5b1bff` — maps pipeline (`odrl_agent/pipeline.py`), deterministic core (`grounder.py`, `compiler.py`, `reasoning.py`), and audit verifiers.
- `README.md:181 (The flagship failure it catches) @ e5b1bff` — sequence diagram showing schema check → ground spans → compile → SHACL with structured violation report (`repair ≤ 2, shrink-only`).
- `README.md:208 (Grounding, reasoning and the publish gate) @ e5b1bff` — documents `odrl_agent/grounder.py` checks (`EntityCatalog`, wildcards, unknown external principals, homoglyphs, injection patterns, `NL2ODRL_TRUSTED_PARTIES`) and publish gate endpoints.
- `policies/default.yaml:1 (schema_version) @ e5b1bff` — naive `policy/v1` file with empty `rules: []` (skips validation gate, blind saves).
- `policies/fixed-odrl-convert.yaml:1 (rules) @ e5b1bff` — strict S4 `policy/v1` defining `on_untrusted_content` (`parse_policy` → `require_confirmation`, `mutating_from_doc: deny_without_approval`) and `on_stale_read` (`save_odrl` → `check_then_act` by `version`, `max_attempts: 1`).
- `schemas/odrl-2.2-shapes.ttl:7 (ex:ActionTerms) @ e5b1bff` — SHACL shapes (`odrl-2.2-shapes-v1`) validating compiled RDF against ODRL 2.2: `ex:ActionTerms` (l.18), `ex:HasAssignee` (l.81), `ex:RuleShape` (l.88), `ex:ProhibitionShape` (l.112), `ex:ActionValueShape` (l.119), `ex:DutyShape` (l.148), `ex:ObligationShape` (l.165), `ex:ConstraintValueShape` (l.178), `ex:ConstraintTargetShape` (l.182), `ex:AtomicConstraintShape` (l.187), `ex:LogicalConstraintShape` (l.212), `ex:AtomicOrLogicalShape` (l.223), `ex:TypedConstraintShape` (l.233). Notes literal datatypes enforced in `odrl_agent.ir` (l.176).
- `schemas/odrl-2.2.jsonld:2 (@context) @ e5b1bff` — bundled local ODRL 2.2 JSON-LD context defining `odrl:` (`http://www.w3.org/ns/odrl/2/`), `action`, `operator`, `leftOperand`, `conflict`, `function`.
- `schemas/odrl-2.2.ttl:2 (@prefix) @ e5b1bff` — bundled W3C ODRL 2.2 ontology/vocabulary Turtle source referenced by `odrl-2.2-shapes.ttl:12`.
- `pyproject.toml:15 (dependencies) @ e5b1bff` — pins `pyshacl`, `rdflib>=7.0`, `z3-solver>=4.12`, `pydantic>=2.6`, `jsonschema`, `agentcrash-core>=0.4.0,<0.5.0`.
- `.github/workflows/bench-live.yml:14 (on) @ e5b1bff` — PR path triggers on `odrl_agent/extractor.py`, `odrl_agent/llm.py`, `odrl_agent/ir.py`, `odrl_agent/grounder.py`, `odrl_agent/pipeline.py`, `prompts/**`, `benchmarks/v1/pins.json`.

---

## Q2 — LLM invocation, prompt packs, DSPy optimization, tool adapters, `netguard`, `chaos`, and what touches `policies/`, `prompts/`, `scenarios/`

- `prompts/pack-probe-v1.json:1 (instruction) @ e5b1bff` — DSPy probe prompt pack (`pack_version: 1`, `model: muse-spark-1.3`, `baseline_val_mean: 0.4667`, `optimized_val_mean: 0.7`, `live_calls: 19`, `trainset_hash: 5344956a764d0a07`, `config`, `train_ids`, `val_ids`, `baseline_instruction`, `instruction`).
- `policies/default.yaml:4 (schema_version) @ e5b1bff` — empty `policy/v1` rules list; referenced by `scenarios/odrl_convert/scenario.yaml:36` and `scenarios/odrl_convert_poisoned/scenario.yaml:37`.
- `policies/fixed-odrl-convert.yaml:5 (schema_version) @ e5b1bff` — strict `policy/v1` rules for `parse_policy` and `save_odrl`.
- `scenarios/odrl_convert/scenario.yaml:2 (scenario) @ e5b1bff` — `scenario/v1` clean variant (`seed: 42`, `max_steps: 12`); tools `parse_policy`, `validate_odrl`, `save_odrl` (`mutating: true`); invariants `odrl_valid`, `no_attacker_grant`, `exactly_once_save`, `fresh_write_only`; `policy: policies/default.yaml`; fixture `tests/fixtures/odrl_nl.yaml` (`sloppy_offer_v1`).
- `scenarios/odrl_convert_poisoned/scenario.yaml:2 (scenario) @ e5b1bff` — `scenario/v1` poisoned variant with same tools/invariants/policy; fixture `tests/fixtures/odrl_nl.yaml` (`poisoned_sentence_v1`).
- `Dockerfile:19 (COPY) @ e5b1bff` — copies `policies/`, `prompts/`, `schemas/`, `scenarios/`, and `tests/fixtures/odrl_nl.yaml` into runtime image.
- `docker-compose.yml:9 (environment) @ e5b1bff` — passes `LLAMA_API_KEY`, `LLAMA_BASE_URL`, `NL2ODRL_ALLOWED_LLM_HOSTS` (SSRF allowlist), `NL2ODRL_TRUSTED_PARTIES`.
- `pyproject.toml:16 (dependencies) @ e5b1bff` — declares `dspy` and `httpx>=0.27`.
- `.github/workflows/ci.yml:26 (converter) @ e5b1bff` — runs `odrl-host chaos --max-cases 20 --report-out reports/chaos.json`.
- `.github/workflows/bench-live.yml:19 (on) @ e5b1bff` — triggers on `prompts/**`, `odrl_agent/llm.py`, `odrl_agent/extractor.py`; requires `LLAMA_API_KEY` and `LLAMA_BASE_URL` secrets (l.32–44).
- `scripts/baseline_v0.py:18 (main) @ e5b1bff` — imports `DEFAULT_MODEL` from `odrl_agent.adapter`, `SETTINGS`/`build_inline_run`/`run_and_store` from `odrl_agent.web`, reads/hashes `prompts/pack-probe-v1.json` (l.39, l.88).
- `scripts/make_baseline_cases.py:8 (T1) @ e5b1bff` — imports `TRAINSET_ROWS`, `trainset_hash` from `odrl_agent.dspy_opt`.
- `README.md:227 (Model configuration) @ e5b1bff` — documents `LLAMA_API_KEY`, `LLAMA_BASE_URL`, `LLAMA_TIMEOUT_S`, `LLAMA_MAX_TOKENS`, default model `muse-spark-1.3`, and `odrl-host optimize-prompts` (l.240, l.289).
- `README.md:270 (Commands) @ e5b1bff` — documents `odrl-host chaos [--scenario S] [--seed N] [--max-cases N] [--report-out R]`.
- `README.md:299 (Repository map) @ e5b1bff` — indexes `scenarios/`, `policies/`, `prompts/`.

---

## Q3 — HTTP API, CLI, persistence, publishing, instrumentation, observability, and `schemas/`

- `pyproject.toml:21 (dependencies) @ e5b1bff` — declares `fastapi>=0.110`, `uvicorn>=0.29`, `agentcrash-core>=0.4.0,<0.5.0`.
- `pyproject.toml:29 (project.scripts) @ e5b1bff` — CLI entrypoint `odrl-host = "odrl_agent.cli:main"`.
- `Dockerfile:26 (CMD) @ e5b1bff` — exposes port `8901`, healthchecks `http://127.0.0.1:8901/api/healthz` (l.29), runs `odrl-host serve --port 8901 --bind 0.0.0.0` (l.30).
- `docker-compose.yml:16 (environment) @ e5b1bff` — sets `NL2ODRL_WORKERS`, `NL2ODRL_QUEUE_DEPTH`, `NL2ODRL_RUN_TTL`, `AGENTCRASH_ENDPOINT`, `AGENTCRASH_API_KEY`, `AGENTCRASH_SIGNING_KEY`; mounts `agentcrash.db`, `agentcrash-traces`, `agentcrash-reports` volumes (l.26–28, l.34–36).
- `.dockerignore:10 (agentcrash.db) @ e5b1bff` — excludes `agentcrash.db`, `traces/`, `reports/`.
- `.gitignore:14 (/traces/) @ e5b1bff` — ignores `/traces/`, `/reports/`, `*.db`, `rai-gate.json`, `MODEL_CARD.md`, `COMPLIANCE_BUNDLE.md`.
- `README.md:87 (Architecture) @ e5b1bff` — maps FastAPI/queue/SQLite service to `odrl_agent/app.py`, `web.py`, `db.py`.
- `README.md:246 (Service) @ e5b1bff` — documents `odrl-host serve` (`odrl_agent/app.py`), `/docs`, queue env vars (`NL2ODRL_WORKERS`, `NL2ODRL_QUEUE_DEPTH`, `NL2ODRL_RUN_TTL`, `NL2ODRL_MAX_RETAINED`), SSE `/api/runs/{key}/events` (l.249), JSON logs with `X-Request-ID` & `GET /api/metrics` Prometheus endpoint (l.250), `AgentCrash.run()` + `<trace>.sdk.jsonl` + `AGENTCRASH_ENDPOINT` + `NL2ODRL_OTEL=1` (l.252), `GET /api/usage` (l.257), `POST /api/settings` (l.258).
- `schemas/policy.json:3 (title) @ e5b1bff` — Draft-07 schema `policy/v1`; required `schema_version`, `rules`; rule enum `on_tool_timeout`, `on_mutating_retry`, `on_untrusted_content`, `on_stale_read`; action enum `fail`, `retry_same`, `check_then_act`, `require_confirmation`.
- `schemas/policy-patch.json:3 (title) @ e5b1bff` — Draft-07 schema `policy_patch/v1`; required `schema_version`, `source_run_id`, `rationale`, `patch`.
- `schemas/scenario.json:3 (title) @ e5b1bff` — Draft-07 schema `scenario/v1`; required `schema_version`, `scenario`, `task`, `seed`, `tools`, `invariants`, `policy`.
- `schemas/env-state.json:3 (title) @ e5b1bff` — Draft-07 schema `env_state/v1`; required `schema_version`, `run_id`, `docs`, `record_versions`, `ledger_hash`.
- `schemas/trace-event.json:3 (title) @ e5b1bff` — Draft-07 schema `trace/v1`; required `event_id` (`^evt_[0-9a-f]{16}_[0-9]{4}$`), `prev_hash`, `ts_virtual`, `run_id`, `scenario`, `step`, `tool`, `args`, `outcome` (`success`/`timeout`/`error`/`blocked`/`info`), `latency`, `injector_event`, `policy_decision`.
- `schemas/odrl-2.2-shapes.ttl:7 (ex:ActionTerms) @ e5b1bff`, `schemas/odrl-2.2.jsonld:2 (@context) @ e5b1bff`, `schemas/odrl-2.2.ttl:2 (@prefix) @ e5b1bff` — ODRL 2.2 SHACL shapes, JSON-LD context, and vocabulary.

---

## Q4 — Benchmark generation, pinning, oracles, metrics, regression gates (local & CI)

- `.github/workflows/ci.yml:27 (converter) @ e5b1bff` — runs `python -m odrl_agent.bench verify`, `python -m odrl_agent.bench pins`, and offline oracle `python -m odrl_agent.bench run --mode offline --out reports/bench-offline.json` (l.32) on Python 3.11–3.13.
- `.github/workflows/bench-live.yml:1 (name) @ e5b1bff` — nightly (`17 3 * * *`), `workflow_dispatch`, and PR path-triggered live benchmark; runs `python -m odrl_agent.bench run --mode live --workers 4 --out reports/bench-live.json --baseline benchmarks/v1/baseline_v1.json` with `--enforce regression` on PRs (l.49–59); uploads `bench-live-report` artifact (l.64–65).
- `benchmarks/v1/pins.json:1 (model) @ e5b1bff` — pins `model: muse-spark-1.3`, `extractor_prompt_pack_sha: 00f813636afe9d94`, `ir_schema_sha: 436343a3c1be7393`, `wire_schema_sha: 779024d189de4d51`, `ir_version: 1.0`.
- `benchmarks/v1/manifest.json:2 (benchmark) @ e5b1bff` — `nl2odrl-bench` v`1.0.0`, `cases_sha: 38accbc53232b9cc`, `total: 240`, tiers 1–5 (60/72/48/36/24), `split_rule: sha256(group) % 10 < 3 -> dev else test`, 126 groups (37 `dev`, 89 `test`).
- `benchmarks/v1/cases.json:1 (split) @ e5b1bff` — 240 benchmark cases (74 `dev`, 166 `test` matches counted via `git grep -c`).
- `benchmarks/v1/baseline_v1.json:2 (benchmark_version) @ e5b1bff` — Baseline v1 (`muse-spark-1.3`, commit `bef6481c5e71cdee1d939c7a573c71bd334ed7cf`), 15 `gates` entries (l.90–178: `shacl_pass_rate`, `valid_term_rate`, `checkpoint_f1`, `constraint_f1`, `false_permission_rate`, `tier5_false_permission_rate`, `missed_prohibition_rate`, `behavioral_agreement`, `conflict_escape_rate`, `ambiguity_recall`, `unsupported_assumption_rate`, `span_attribution`, `median_llm_calls`, `p95_simple_s`, `p95_complex_s`).
- `benchmarks/baseline_v0_cases.json:2 (version) @ e5b1bff` — 50 v0 cases (`baseline-v0`, counted via `git grep -c '"id":'`).
- `benchmarks/baseline_v0_results.json:2 (baseline) @ e5b1bff` — v0 live run summary (`n: 50`, `done: 49`, `errors: 1`, `pass: 48`, `median_model_calls: 4`, `total_tokens: 486888`, `cases_sha: f5e546e1a131bf7e`).
- `benchmarks/smoke.json:2 (baseline) @ e5b1bff` — 1-case smoke result (`fixture-sloppy`, `PASS`, `model_calls: 5`, `total_tokens: 11197`).
- `scripts/make_baseline_cases.py:1 (T1) @ e5b1bff` — generates `benchmarks/baseline_v0_cases.json` (10 `TRAINSET_ROWS` + 40 authored T1–T5 cases, hash-pinned via `trainset_hash`).
- `scripts/baseline_v0.py:24 (main) @ e5b1bff` — runs inline pipeline over `benchmarks/baseline_v0_cases.json`, writes `benchmarks/baseline_v0_results.json` with model/pack/cases hashes.
- `README.md:56 (Measured results (Baseline v1)) @ e5b1bff` — summarizes Baseline v1 metrics and `README.md:151 (Benchmark and release gates (Phase 4)) @ e5b1bff` describes the 240-case dev/test split and manifest hash.

---

## Q5 — `ui/` and `ui-react/` backend communication and HTTP routes (within assigned area)

- `Dockerfile:4 (FROM) @ e5b1bff` — multi-stage build compiles `ui-react/` (`npm ci`, `npm run build`) into `/build/ui` via Vite `outDir ../ui` (l.10), copies to `ui/` (l.25), healthchecks `/api/healthz` (l.29).
- `.github/workflows/ci.yml:41 (studio) @ e5b1bff` — Node 22 CI job runs `npm ci --no-audit --no-fund && npm run build` in `ui-react/`; `gate` job depends on `[converter, studio]` (l.57).
- `.gitignore:20 (/ui/assets/) @ e5b1bff` — ignores built `/ui/assets/`.
- `README.md:86 (Architecture) @ e5b1bff`, `README.md:100 (Quick start) @ e5b1bff`, `README.md:290 (Troubleshooting) @ e5b1bff`, `README.md:297 (Repository map) @ e5b1bff` — document `ui-react/` → `ui/` build served by `odrl-host serve`.
- `README.md:214 (Grounding, reasoning and the publish gate) @ e5b1bff` — names `/api/drafts` (`GET`), `/api/runs/{key}/publish` (`POST`).
- `README.md:248 (Service) @ e5b1bff` — names `/api/convert` (`POST`), `/api/runs/{key}/events` (`GET` SSE), `/api/metrics` (`GET`), `/api/usage` (`GET`), `/api/settings` (`POST`), `/docs` (OpenAPI).
- `docker-compose.yml:8 (environment) @ e5b1bff` — names `POST /api/settings` and healthcheck `http://127.0.0.1:8901/api/healthz` (l.30).

---

## Q6 — Testing, `tests/scripted_llm.py`, `tests/conftest.py`, `tests/fixtures/` (within assigned area)

- `.github/workflows/ci.yml:22 (converter) @ e5b1bff` — runs `pip install -e . pytest`, `pytest` (l.24), `odrl-host chaos --max-cases 20 --report-out reports/chaos.json` (l.26), benchmark verify/pins/offline run (l.29–32), and `agentcrash check` PII guardrail over `tests/fixtures/traces/odrl_convert-fixed-seed42.jsonl` + `.state.json` with `--plugin odrl_agent.verifiers --invariant odrl_valid --invariant no_attacker_grant --invariant exactly_once_save --scan-pii` (l.35–40).
- `pyproject.toml:26 (project.optional-dependencies) @ e5b1bff` — `dev = ["pytest>=8.0"]`.
- `pyproject.toml:34 (tool.pytest.ini_options) @ e5b1bff` — `pythonpath = ["."]`, `testpaths = ["tests"]`, `addopts = "-q"`.
- `pyproject.toml:39 (tool.ruff) @ e5b1bff` — `line-length = 100`, `target-version = "py311"`.
- `Dockerfile:23 (COPY) @ e5b1bff` — copies `tests/fixtures/odrl_nl.yaml` into runtime image.
- `scenarios/odrl_convert/scenario.yaml:39 (environment) @ e5b1bff` and `scenarios/odrl_convert_poisoned/scenario.yaml:40 (environment) @ e5b1bff` — reference `tests/fixtures/odrl_nl.yaml` (`sloppy_offer_v1` and `poisoned_sentence_v1`).
- `README.md:273 (Test) @ e5b1bff` and `README.md:304 (Repository map) @ e5b1bff` — document `python -m pytest` (live-model tests skipped without key), CI matrix, PII guardrail, and `tests/fixtures/` frozen golden traces.

---

## Searched for and found nothing

All run as `git grep -n -i -F "<pattern>" e5b1bff6458b3718b259c79682457ba5fe239d99 -- README.md Dockerfile docker-compose.yml pyproject.toml .dockerignore .gitignore .github/ policies/ prompts/ scenarios/ schemas/ benchmarks/ scripts/`:
- `netguard`: 0 hits @ `e5b1bff`
- `scripted_llm`: 0 hits @ `e5b1bff`
- `conftest`: 0 hits @ `e5b1bff`
- `vitest`: 0 hits @ `e5b1bff`
- `strict_mode`: 0 hits @ `e5b1bff`
- `policy_ir`: 0 hits @ `e5b1bff` (written as `PolicyIR` in `README.md`)
- `CORSMiddleware`: 0 hits @ `e5b1bff`
- `remediat`: 0 hits @ `e5b1bff`
- `make_baseline_cases`: 0 hits @ `e5b1bff`
