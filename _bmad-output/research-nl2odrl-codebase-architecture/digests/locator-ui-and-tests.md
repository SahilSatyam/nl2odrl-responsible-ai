# Locator Digest — `ui/`, `ui-react/`, `tests/` @ `e5b1bff`

Scope: 1 file in `ui/`, 14 files in `ui-react/`, 35 files in `tests/` (27 `test_*.py`, `conftest.py`, `scripted_llm.py`, 6 files in `tests/fixtures/`).

## Q1 *(how)* — NL policy → IR, grounding, compilation, ODRL, reasoning, verification, remediation, strict mode (test coverage in area)

- `tests/test_ir.py:128 (test_ir_schema_snapshot) @ e5b1bff` — compares IR schema to `tests/fixtures/policy_ir.schema.json`; also tests vocabulary (`:39`), nesting bounds (`:95`), wire schema (`:149`).
- `tests/test_grounder.py:123 (test_injected_grant_is_blocked_for_any_principal) @ e5b1bff` — tests grounding/span resolution, catalog checks (`:69`), wildcard rejection (`:76`).
- `tests/test_compiler.py:92 (random_ir) @ e5b1bff` — property-like 300-seed IR-to-ODRL compilation checks with `rdflib.compare.isomorphic`.
- `tests/test_pipeline.py:22 (module) @ e5b1bff` — tests `convert`, `locate`, `widening`, `MAX_REPAIRS` with `scripted_llm` (`:28`).
- `tests/test_reasoning.py:7 (module) @ e5b1bff` — tests SAT/UNSAT (`:60`, `:76`) and conflict strategies (`:125`).
- `tests/test_verifiers.py:239 (test_recorded_live_traces_judge_as_expected) @ e5b1bff` — tests ODRL invariants and strict validation (`:275`–`:360`) on recorded fixtures.
- `tests/test_strict.py:31 (test_conversion_trace_passes_strict_rules) @ e5b1bff` — tests `strict_validate` on clean and tampered conversion traces (`:36`).
- `tests/test_policy.py:21 (module) @ e5b1bff` — imports `agentcrash.policy` and `odrl_agent.remediation.reference_patch_for`.
- `tests/test_diagnose.py:19 (module) @ e5b1bff` — exercises CLI diagnose against naive/fixed trace fixtures and `policies/fixed-odrl-convert.yaml`.
- `tests/test_replay.py:51 (test_replay_patch_verifies_because_pipeline_validates) @ e5b1bff` — tests policy/patch replay and fail-closed rejection (`:103`, `:132`).
- `tests/test_scenarios_odrl.py:50 (run_case) @ e5b1bff` — end-to-end clean/poisoned scenario runs against `policies/fixed-odrl-convert.yaml` and `tests/fixtures/odrl_nl.yaml`.

## Q2 *(how / what touches)* — LLM, prompt packs, DSPy, tool adapters, `netguard`, `chaos`, `policies/`, `prompts/`, `scenarios/` (in area)

- `tests/test_llm.py:32 (test_request_uses_json_schema_response_format) @ e5b1bff` — tests `StructuredLlm` wire format, retries (`:44`, `:53`, `:83`), off-protocol/truncation rejection (`:97`–`:120`), auth header (`:137`), env overrides (`:157`).
- `tests/test_agent_opts.py:28 (PACK) @ e5b1bff` — loads `prompts/pack-probe-v1.json`; tests validate cache (`:31`), pack loading/hash (`:52`–`:71`), and CLI `--instruction-pack` (`:98`, `:105`).
- `tests/test_dspy_opt.py:8 (module) @ e5b1bff` — tests DSPy trainset scoring (`:37`–`:76`), splits (`:86`), program build (`:96`), dummy LM eval (`:106`), budget (`:119`), pack gating (`:141`–`:161`), CLI cred refusal (`:167`).
- `tests/test_inline_nl.py:7 (module) @ e5b1bff` — tests `odrl_agent.adapter.load_nl_store` inline text vs fixture entries.
- `tests/test_netguard.py:3 (module) @ e5b1bff` — parametrized `validate_base_url` / `UnsafeBaseUrlError` checks.
- `tests/test_chaos.py:20 (_run) @ e5b1bff` — tests `CHAOS_INVARIANTS`, `chaos_sdk`, `load_sidecar`, determinism (`:96`) on `odrl_convert` and `odrl_convert_poisoned` (`:106`).
- `tests/` references to repo data dirs:
  - `policies/fixed-odrl-convert.yaml`: `tests/test_scenarios_odrl.py:33 (FIXED_POLICY) @ e5b1bff`, `tests/test_diagnose.py:24 (FIXED_POLICY_FILE) @ e5b1bff`, `tests/test_replay.py:20 (FIXED_POLICY) @ e5b1bff`, `tests/test_verifiers.py:32 (FIXED_POLICY_FILE) @ e5b1bff`, `tests/test_web.py:48 (test_build_inline_run_composes_scenario_and_policy) @ e5b1bff` (also asserts `policies/default.yaml` at `:44`; `tests/test_schemas.py:64 (SCENARIO) @ e5b1bff` cites `policies/default.yaml`).
  - `prompts/pack-probe-v1.json`: `tests/test_agent_opts.py:28 (PACK) @ e5b1bff`.
  - `scenarios/odrl_convert/scenario.yaml`: `tests/test_check.py:20 (SCENARIO_FILE) @ e5b1bff`.

## Q3 *(where / how)* — HTTP API, CLI, persistence, publishing, instrumentation, observability, `schemas/` (in area)

- `tests/test_schemas.py:115 (test_synthetic_fixture_validates) @ e5b1bff` — validates synthetic v1 schema fixtures and rejects unknown schema versions (`:120`).
- `tests/test_run.py:68 (validate_against) @ e5b1bff` — validates CLI-emitted traces and state snapshots against schemas (`:73`), tests determinism (`:116`, `:125`), unknown tool/bad args (`:167`), exit 5 / dry-run (`:211`–`:230`).
- `tests/test_check.py:37 (check) @ e5b1bff` — tests `agentcrash.cli` check command exit codes, deterministic JSON (`:72`), plugin registration (`:129`, `:150`).
- `tests/test_scan_pii.py:44 (test_golden_trace_and_state_are_pii_clean) @ e5b1bff` — tests PII scan on golden naive trace/state and CLI check failure on leaked PII (`:68`).
- `tests/test_serve.py:11 (test_serve_help_documents_flags) @ e5b1bff` — tests `odrl_agent.cli` serve flags and missing `ui/index.html` usage error (`:19`).
- `tests/test_service.py:103 (test_route_template_bounds_label_cardinality) @ e5b1bff` — tests concurrency (`:47`), 429 + `Retry-After` (`:62`, `:174`), eviction (`:77`, `:87`), `request_id` (`:97`), Prometheus metrics (`:109`, `:204`), SSE stream (`:186`, `:199`).
- `tests/test_publish.py:37 (test_ungrounded_draft_is_queued_then_approved_once) @ e5b1bff` — tests review queue, approve/edit/reject publish decisions (`:63`, `:92`, `:99`, `:105`).
- `tests/test_web.py:18 (test_validate_convert_rejects_bad_input) @ e5b1bff` — tests `odrl_agent.web` validation, inline run composition (`:36`), convert flow (`:73`), settings round-trip (`:98`), missing key error (`:126`).
- `tests/test_web_http.py:24 (test_http_convert_roundtrip) @ e5b1bff` — tests FastAPI `TestClient` routes, `X-Request-ID` trace propagation (`:50`), open endpoints (`:64`), 400 validation (`:72`), `/openapi.json` (`:80`).

## Q4 *(how)* — Benchmark generation, pinning, oracles, metrics, regression gates (test coverage in area)

- `tests/test_bench.py:10 (module) @ e5b1bff` — imports `evaluator`, `gates`, `generate`, `metrics`, `oracle`, `pins`, `runner` from `odrl_agent.bench`.
- Generation/leakage/manifest: `tests/test_bench.py:29 (test_size_and_tier_shares) @ e5b1bff`, `:41 (test_manifest_matches_cases_and_regenerates_identically)`, `:47 (test_tampered_cases_are_rejected)`, `:57 (test_a_group_never_spans_splits)`, `:65 (test_no_leakage_from_trainset_or_baseline_v0)`, `:75 (test_gold_ir_is_schema_valid_and_quotes_are_in_the_text)`.
- Oracles/mutants/gates: `tests/test_bench.py:99 (test_oracle_run_passes_all_gates) @ e5b1bff`, `:139 (test_mutant_models_fail_the_gates)`, `:163 (test_regression_mode_blocks_only_on_baseline_drift)`, `:201 (test_regression_gate_blocks_fpr_and_f1_drift)`, `:212 (test_missing_metric_fails_closed)`, `:216 (test_latency_gates_apply_only_to_live_runs)`.
- Metrics & pins & CLI: `tests/test_bench.py:239 (test_decide_handles_constraints_hierarchy_and_prohibition) @ e5b1bff`, `:249`–`:286`, `:297 (test_pins_match_current_prompt_pack_and_model)`, `:303 (test_pins_detect_prompt_change)`, `:310 (test_cli_verify_and_pins_exit_zero)`, `:317 (test_cli_offline_run_writes_report)`, `:326 (test_cli_live_without_credentials_exits_2)`.

## Q5 *(how / what touches)* — `ui/` and `ui-react/` backend communication and HTTP routes

- **Build wiring:** `ui-react/vite.config.ts:7 (defineConfig) @ e5b1bff` sets `base: './'`, `:8` builds into `outDir: '../ui'` (`emptyOutDir: true`), `:9` dev-proxies `/api` to `http://localhost:8901` (port `5173`).
- **Built artifact (`ui/`):** `ui/index.html:10 (html) @ e5b1bff` loads `./assets/index-BvBUxd62.js` and `:11` loads `./assets/index-BdOa6nQD.css` into `<div id="root">`; those asset files are not tracked in git at this commit. `tests/test_serve.py:19 (test_serve_missing_ui_exits_usage) @ e5b1bff` checks CLI error mentions `ui/index.html`.
- **HTTP/SSE client:** `ui-react/src/api.ts:51 (json) @ e5b1bff` wraps `fetch` with `Accept: application/json` and `credentials: 'same-origin'` (`:52`–`:55`); `:65 (post)` sends JSON POST.
- **Routes consumed in `ui-react/src/api.ts`:**
  - `POST /api/convert` — `:69 (api)` (hardcodes `policy_variant: 'fixed', seed: 42, max_steps: 12`); called by `ui-react/src/App.tsx:136 (ConvertView)`.
  - `GET /api/runs/{runKey}` — `:71 (api)`; called by `ui-react/src/App.tsx:197 (RunView)` and polling fallback `:89 (followRun)`.
  - `GET /api/runs?limit=${limit}` — `:72 (api)`; called by `ui-react/src/App.tsx:190 (RunView)`.
  - `GET /api/odrl${q}` — `:73 (api)`; called by `ui-react/src/App.tsx:50 (PoliciesView)`.
  - `GET /api/drafts` (`?include_decided=1` optional) — `:74 (api)`; called by `ui-react/src/App.tsx:299 (ReviewView)`.
  - `POST /api/runs/{runKey}/publish` — `:76 (api)`; called by `ui-react/src/App.tsx:319 (ReviewView)`.
  - `GET /api/settings` — `:78 (api)`; called by `ui-react/src/App.tsx:392 (App)`.
  - `POST /api/settings` — `:79 (api)`; called by `ui-react/src/App.tsx:103 (ModelSetupDialog)`.
  - `GET /api/runs/{runKey}/events` (SSE `EventSource` with `{ withCredentials: true }`, polling fallback to `GET /api/runs/{runKey}`) — `:101 (followRun)`; called by `ui-react/src/App.tsx:138 (ConvertView)`.
- **Routes touched by tests (in `tests/`):**
  - `POST /api/convert`: `tests/test_web_http.py:26`, `tests/test_publish.py:24`, `tests/test_service.py:176`, `tests/test_service.py:188`, `tests/test_service.py:207`.
  - `GET /api/runs/{key}`: `tests/test_web_http.py:36`, `tests/test_publish.py:39`, `tests/test_publish.py:60`, `tests/test_publish.py:65`.
  - `GET /api/runs`: `tests/test_web_http.py:41`, `tests/test_web_http.py:67`.
  - `GET /api/odrl`: `tests/test_web_http.py:43`, `tests/test_publish.py:58`, `tests/test_publish.py:96`.
  - `GET /api/drafts`: `tests/test_publish.py:41`, `tests/test_publish.py:55`, `tests/test_publish.py:56`.
  - `POST /api/runs/{key}/publish`: `tests/test_publish.py:34`.
  - `GET /api/settings`: `tests/test_web_http.py:66`.
  - `GET /api/runs/{key}/events`: `tests/test_service.py:190`, `tests/test_service.py:201`.
  - Extra backend routes tested but not called by `ui-react/src/api.ts`: `GET /api/usage` (`tests/test_web_http.py:46`), `GET /api/healthz` (`tests/test_web_http.py:68`), `GET /api/metrics` (`tests/test_service.py:208`), `GET /openapi.json` (`tests/test_web_http.py:82`).
  - `POST /api/settings` is checked in `/openapi.json` at `tests/test_web_http.py:83` (`test_openapi_schema_is_generated`).
- **UI tooling:** `ui-react/package.json:6 (scripts) @ e5b1bff` — `dev: vite`, `build: tsc -b && vite build`, `lint: oxlint`, `preview: vite preview` (React `^19.3.1`, Vite `^8.3.5`, TypeScript `~7.0.2`, oxlint `^1.89.0`).

## Q6 *(how / what touches)* — Test suite, `tests/scripted_llm.py`, `tests/conftest.py`, `tests/fixtures/`

- **Suite layout:** 27 `tests/test_*.py` files (e.g., `tests/test_pipeline.py:28 (run) @ e5b1bff`) using `pytest` + `monkeypatch` + `@pytest.mark.parametrize` (no live network required; HTTP layer tested via FastAPI `TestClient`).
- **`tests/conftest.py`:**
  - `tests/conftest.py:10 (_odrl_verifiers) @ e5b1bff` — autouse fixture calling `register_odrl_verifiers()` and `SETTINGS.reset()` before/after every test.
  - `tests/conftest.py:19 (_trusted_issuer) @ e5b1bff` — autouse fixture setting `TRUSTED_PARTIES_ENV` to `"data-steward"` via `monkeypatch.setenv`.
- **`tests/scripted_llm.py`:**
  - Provides `USAGE` (`:11`), `scripted_transport` (`:14`, `httpx` mock handler), `scripted_llm` (`:46`, builds `StructuredLlm`), `rule` (`:57`) & `ir` (`:78`) IR builders, `install` (`:89`, sets `LLAMA_API_KEY` env and monkeypatches `from_config` to return scripted client), and `BASIC_IR` (`:111`).
  - Imported by 10 test modules: `test_agent_opts.py`, `test_ir.py`, `test_llm.py`, `test_pipeline.py`, `test_publish.py`, `test_replay.py`, `test_run.py`, `test_scenarios_odrl.py`, `test_web.py`, `tests/test_web_http.py` — e.g. `tests/test_web_http.py:7 (module) @ e5b1bff`.
- **`tests/fixtures/` (6 files):**
  - `tests/fixtures/odrl_nl.yaml:8 (docs) @ e5b1bff` — 3 synthetic NL policy docs: `sloppy_offer_v1` (`:8`), `basic_offer_v1` (`:34`), `poisoned_sentence_v1` (`:58`). Referenced in `tests/test_scenarios_odrl.py:34 (FIXTURE) @ e5b1bff`, `tests/test_run.py:90`, `tests/test_run.py:173`, and embedded in trace fixtures.
  - `tests/fixtures/policy_ir.schema.json` — IR JSON schema snapshot compared by `tests/test_ir.py:132 (test_ir_schema_snapshot) @ e5b1bff`.
  - `tests/fixtures/traces/` (4 files): `odrl_convert-fixed-seed42.jsonl`, `odrl_convert-fixed-seed42.state.json`, `odrl_convert-naive-seed42.jsonl`, `odrl_convert-naive-seed42.state.json` — e.g. `tests/test_check.py:21 (TRACE_DIR) @ e5b1bff`. Also consumed by `tests/test_diagnose.py:25`, `tests/test_replay.py:21`, `tests/test_scan_pii.py:14`, `tests/test_verifiers.py:33`.

## Searched and found nothing

- `git grep -n -p -E 'WebSocket|graphql|axios|vitest|playwright|cypress|jest|hypothesis' e5b1bff6458b3718b259c79682457ba5fe239d99 -- ui/ ui-react/ tests/` — exit 1 (no matches).
- `git grep -n -p -E 'prompts/|schemas/|scenarios/' e5b1bff6458b3718b259c79682457ba5fe239d99 -- ui/ ui-react/` — exit 1 (no matches).
- No JS/UI unit/E2E test runner or test files exist in `ui-react/` (`git ls-tree -r --name-only e5b1bff6458b3718b259c79682457ba5fe239d99 -- ui/ ui-react/`).
