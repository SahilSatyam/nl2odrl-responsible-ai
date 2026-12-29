<!-- bmad:context -->
<!-- Verified 2026-12-20 against e5b1bff. Managed by bmad-project-context; edits inside this block are replaced on refresh. Keep anything you want preserved outside the markers. -->

## nl2odrl-responsible-ai

Converts natural-language access rules into W3C ODRL 2.2 JSON-LD/RDF on top of `agentcrash-core`. Python >=3.11 (`odrl_agent/`, FastAPI, Pydantic, `rdflib`, `pyshacl`, `z3-solver`, `dspy`) with a React/TypeScript/Vite studio in `ui-react/`. Deep Recon analysis lives in `_bmad-output/research-nl2odrl-codebase-architecture/`; the stage-by-stage walkthrough lives in `docs/ODRL_PIPELINE_WALKTHROUGH.md`.

## Policy

- Never let LLM output emit ODRL directly; extract `PolicyIR` (`odrl_agent/ir.py`) and compile deterministically through `odrl_agent/compiler.py`.
- Treat `benchmarks/v1/cases.json` and `benchmarks/v1/manifest.json` as generated — never hand-edit; regenerate with `python -m odrl_agent.bench generate` and verify with `verify`.
- Updating `odrl_agent/extractor.py`, `odrl_agent/ir.py`, or `odrl_agent/grounder.py` changes benchmark pins; keep `benchmarks/v1/pins.json` in sync via `python -m odrl_agent.bench pins --write` (PRs touching those files, `llm.py`, `pipeline.py`, `prompts/**`, or `pins.json` trigger `.github/workflows/bench-live.yml`).
- Never hand-edit `ui/` — it is overwritten by `ui-react/`'s Vite build (`outDir: '../ui'`, `emptyOutDir: true`); `/ui/assets/` is gitignored while `ui/index.html` stays tracked.
- Never commit secrets (`LLAMA_API_KEY`, `AGENTCRASH_API_KEY`, `AGENTCRASH_SIGNING_KEY`), `agentcrash.db`, `traces/`, or `reports/`.

## Where things are

- Pipeline core: `odrl_agent/pipeline.py` (`convert`, `run_conversion`), `ir.py`, `extractor.py`, `grounder.py`, `compiler.py`, `odrl.py`, `reasoning.py`, `verifiers.py`.
- HTTP API, worker queue, persistence, HITL publish gate: `odrl_agent/app.py`, `web.py`, `db.py`, `publish.py`, `observability.py`, `instrument.py`.
- CLI (`odrl-host`): `odrl_agent/cli.py` (`run`, `diagnose`, `replay`, `optimize-prompts`, `serve`, `chaos`).
- Benchmarks & CI gates: `odrl_agent/bench/`, `benchmarks/v1/`, `.github/workflows/ci.yml`, `.github/workflows/bench-live.yml`.
- Tracing a policy sentence through the pipeline? Read `docs/ODRL_PIPELINE_WALKTHROUGH.md` (reproducible offline via `PYTHONPATH=.:tests python docs/examples/walkthrough_demo.py`).
- Working in `ui-react/`? Read `ui-react/AGENTS.md`.

## Running and verifying

- Required runtimes from `pyproject.toml` and `.github/workflows/ci.yml`: Python `>=3.11` (CI matrix `3.11`–`3.13`), Node `22` for `ui-react/`.
- Use `.venv/bin/pytest` (or activated `.venv`) — plain `uv run` on external/BMad scripts inside this repo tries to sync `pyproject.toml`; pass `uv run --no-project` for scripts outside the project environment.
- CI runs five checks beyond `pytest`: `odrl-host chaos --max-cases 20 --report-out reports/chaos.json`, `python -m odrl_agent.bench verify`, `python -m odrl_agent.bench pins`, `python -m odrl_agent.bench run --mode offline --out reports/bench-offline.json`, and `agentcrash check` with `--scan-pii` on `tests/fixtures/traces/odrl_convert-fixed-seed42.{jsonl,state.json}`.
- `[tool.ruff]` is configured in `pyproject.toml`, but `ruff` is not installed in `.venv` and does not run in CI; `ui-react/` `npm run lint` (`oxlint`) also does not run in CI.

## Conventions that differ from defaults

- Send `odrl_agent.ir.wire_schema()` (non-recursive, `WIRE_LOGICAL_DEPTH = 1`) to LLM `response_format`, never `ir_json_schema()` — `api.meta.ai` rejects recursive schemas and nesting > 10 levels (HTTP 400); validate replies with full `PolicyIR` via `parse_ir`. Hosts in `odrl_agent/llm.py:JSON_OBJECT_HOSTS` (`api.deepseek.com`) get `json_object` with the schema in the prompt instead.
- All SHACL/JSON-LD validation (`odrl_agent/odrl.py:validate_odrl`) runs offline against bundled `schemas/odrl-2.2.{ttl,jsonld}` and `schemas/odrl-2.2-shapes.ttl`; never introduce remote `@context` fetches.
- The five `schemas/*.json` Draft-07 files are not loaded by `odrl_agent/` at runtime (runtime validates via `agentcrash-core` and Pydantic); keep tests in `tests/test_schemas.py` passing if editing them.
- `odrl_agent/pipeline.py:convert`, `grounder.py:Grounder.ground`, `compiler.py:compile_ir`, `odrl.py:validate_odrl`, `reasoning.py:analyze`, and `pipeline.py:widening` are shared by both live conversion and `odrl_agent/publish.py:decide` — changes affect both auto-publish and human-review edits.
- Use `tests/scripted_llm.py` for offline test mocks; do not import `tests/` from `odrl_agent/` (production chaos uses `odrl_agent/chaos.py:mock_llm`).
- `odrl_agent/strict.py:strict_validate` validates legacy trace envelopes; `odrl_agent/tools.py` `parse_policy` `mode="strict"` selects fixture `expected_odrl` — do not conflate them.
- Live benchmark PR runs use `--enforce regression` (drift from `benchmarks/v1/baseline_deepseek_flash.json` only); scheduled (every 15 days, 00:00 IST) and manual runs omit `--enforce` and enforce every absolute gate.

## Known pitfalls

- `runner.report()` raises if a `--baseline` file's `cases_sha` or `ir_version` differs from current (`benchmarks/v1/baseline_v1.json` is IR 1.0 and no longer loads); other pin drift only prints a warning.
- `odrl_agent/llm.py:DEFAULT_MAX_ATTEMPTS = 4` means 1 initial call plus up to 3 retries (including `httpx.TransportError`); `llm.py` defaults `max_tokens` to `8000` while `adapter.py` defaults to `16000`.
- `odrl_agent/netguard.py:validate_base_url` allows loopback and unresolvable hostnames and is only called in `odrl_agent/web.py:apply_model_settings` — do not assume CLI/env LLM URLs pass through it.
- `odrl_agent/pipeline.py:widening` has a one-round `grant_side_authorized` carve-out for `"repair adds permission"` when a violation starts with `"the text grants access"`.
- `odrl-host serve` exits with `E_CONFIG` if `ui/index.html` is missing from repo root (found by walking up at most 3 parents from `cwd`).
- `odrl_agent/observability.py:route_template` collapses `/api/runs/{key}` and `/api/runs/{key}/events` but not `/api/runs/{key}/publish`.
- `tests/conftest.py` applies two `autouse=True` fixtures (`register_odrl_verifiers` + `SETTINGS.reset`, and `TRUSTED_PARTIES_ENV=data-steward`) — account for them when testing untrusted issuers or settings persistence.
- `scripts/baseline_v0.py` and `scripts/make_baseline_cases.py` are legacy v0 scripts unreferenced by CI; use `python -m odrl_agent.bench`.

<!-- /bmad:context -->
