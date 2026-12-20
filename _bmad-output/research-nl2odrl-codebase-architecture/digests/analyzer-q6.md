# Digest: How the codebase is tested and what `tests/scripted_llm.py`, `tests/conftest.py`, and `tests/fixtures/` exercise

**Commit:** `e5b1bff` (`e5b1bff6458b3718b259c79682457ba5fe239d99`)
**Budget:** 15 / 15 files opened. The remaining 19 `tests/test_*.py` modules and `odrl_agent/chaos.py` were inspected only via `git grep` at `e5b1bff`.

---

## 1. How the codebase is tested

### Test runner & config
- **Load-bearing:** `pytest>=8.0` is the sole optional dev dependency, configured with `pythonpath = ["."]`, `testpaths = ["tests"]`, and `addopts = "-q"` — `pyproject.toml:25-26 (project.optional-dependencies) @ e5b1bff`, `pyproject.toml:34-37 (tool.pytest.ini_options) @ e5b1bff`.
- `[tool.ruff]` specifies `line-length = 100` and `target-version = "py311"` — `pyproject.toml:39-41 (tool.ruff) @ e5b1bff`.
- There are 27 test modules under `tests/test_*.py` (listed in `git ls-tree` at `e5b1bff`). One test is conditionally skipped when `LLAMA_API_KEY` is blank/unset: `tests/test_replay.py:167-172 (test_replay_live_model_end_to_end) @ e5b1bff` calls `pytest.skip("live replay needs LLAMA_API_KEY")`.

### CI gates (`.github/workflows/ci.yml`)
- **Load-bearing:** The `converter` job runs across Python `3.11`, `3.12`, and `3.13` with `PYTHONPATH: .` and `pip install -e . pytest`, executing five sequential gates — `.github/workflows/ci.yml:8-40 (converter) @ e5b1bff`:
  1. `pytest` — `.github/workflows/ci.yml:23-24 (Converter tests) @ e5b1bff`.
  2. `odrl-host chaos --max-cases 20 --report-out reports/chaos.json` (live pipeline under fuzzed fault schedules with mocked model) — `.github/workflows/ci.yml:25-26 (Chaos gate) @ e5b1bff`.
  3. `python -m odrl_agent.bench verify` and `python -m odrl_agent.bench pins` (manifest hash, prompt/model pins) — `.github/workflows/ci.yml:27-30 (Benchmark integrity) @ e5b1bff`.
  4. `python -m odrl_agent.bench run --mode offline --out reports/bench-offline.json` (offline oracle, no model) — `.github/workflows/ci.yml:31-32 (Benchmark gates) @ e5b1bff`.
  5. `agentcrash check --trace tests/fixtures/traces/odrl_convert-fixed-seed42.jsonl --state tests/fixtures/traces/odrl_convert-fixed-seed42.state.json --plugin odrl_agent.verifiers --invariant odrl_valid --invariant no_attacker_grant --invariant exactly_once_save --report-out /tmp/scan-pii.verdict.json --scan-pii` — `.github/workflows/ci.yml:33-40 (PII guardrail) @ e5b1bff`.
- The `studio` job runs `npm ci --no-audit --no-fund && npm run build` in `ui-react/` on Node 22 — `.github/workflows/ci.yml:41-54 (studio) @ e5b1bff`.
- The `image` job (after `converter` and `studio`) builds `docker build -t nl2odrl-studio:ci .` — `.github/workflows/ci.yml:55-61 (image) @ e5b1bff`.

### Live benchmark workflow (`.github/workflows/bench-live.yml`)
- **Load-bearing:** Runs nightly (`17 3 * * *`), on `workflow_dispatch`, and on `pull_request` touching `odrl_agent/extractor.py`, `odrl_agent/llm.py`, `odrl_agent/ir.py`, `odrl_agent/grounder.py`, `odrl_agent/pipeline.py`, `prompts/**`, or `benchmarks/v1/pins.json` — `.github/workflows/bench-live.yml:8-20 (on) @ e5b1bff`.
- **Rejects missing credentials:** exits `1` with error annotation if `LLAMA_API_KEY` or `LLAMA_BASE_URL` is empty — `.github/workflows/bench-live.yml:41-46 (Require model credentials) @ e5b1bff`.
- Executes `python -m odrl_agent.bench run --mode live --workers 4 --out reports/bench-live.json` (with `--baseline benchmarks/v1/baseline_v1.json` if present, and `--enforce regression` on `pull_request` events) — `.github/workflows/bench-live.yml:47-59 (Live benchmark) @ e5b1bff`.

### Non-fixture test categories (remaining 13 `tests/test_*.py` via `git grep`)
- `tests/test_bench.py` — benchmark manifest/tampering, group splits, leakage, gold IR validity, tier 4/5 rules, offline oracle, mutant models, regression/latency gates, checkpoint F1, pins, CLI exit codes (32 test functions).
- `tests/test_chaos.py:39-122 @ e5b1bff` — SDK event mirroring/chain verification, disabled SDK, concurrent update, lost write ack, lost model reply, poisoned source, runner determinism, `run_chaos` gate on `odrl_convert` and `odrl_convert_poisoned`, and `odrl-host chaos` CLI.
- `tests/test_compiler.py` (`@pytest.mark.parametrize("seed", range(300))`), `tests/test_dspy_opt.py`, `tests/test_grounder.py`, `tests/test_inline_nl.py`, `tests/test_netguard.py:8-33 @ e5b1bff`, `tests/test_policy.py`, `tests/test_reasoning.py`, `tests/test_schemas.py`, `tests/test_serve.py`, `tests/test_service.py`, `tests/test_strict.py`.

---

## 2. What `tests/conftest.py` exercises
- **Load-bearing:** Defines two `autouse=True` pytest fixtures applied to every test in `tests/`:
  - `_odrl_verifiers` calls `register_odrl_verifiers()` before each test (to restore the ODRL binding after `agentcrash.cli.main` re-registers core built-ins) and calls `SETTINGS.reset()` both before and after `yield` — `tests/conftest.py:9-15 (_odrl_verifiers) @ e5b1bff`.
  - `_trusted_issuer` sets `TRUSTED_PARTIES_ENV` to `"data-steward"` via `monkeypatch.setenv` so synthetic fixtures' issuing party comes from deployment context — `tests/conftest.py:18-21 (_trusted_issuer) @ e5b1bff`.

---

## 3. What `tests/scripted_llm.py` exercises and what touches it
- **Load-bearing:** Provides an offline structured-output model backed by `httpx.MockTransport` with zero network calls and no sleeps (`sleep=lambda _s: None`):
  - `USAGE` constant: `{"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150}` — `tests/scripted_llm.py:11 (USAGE) @ e5b1bff`.
  - `scripted_transport(replies, requests=None)` pops replies sequentially: `dict` → HTTP 200 JSON chat completion with `finish_reason: "stop"` and `USAGE`; `int` → HTTP status with empty/text body; `str` → HTTP 200 verbatim message content; **exhausted queue** → returns HTTP `500` with `"script exhausted"`. Appends decoded request bodies to `requests` if provided — `tests/scripted_llm.py:14-43 (scripted_transport) @ e5b1bff`.
  - `scripted_llm(replies, requests=None)` wraps `scripted_transport` in `StructuredLlm(base_url="https://model.test/v1", api_key="test-key", ...)` — `tests/scripted_llm.py:46-54 (scripted_llm) @ e5b1bff`.
  - `rule(...)`, `ir(...)`, and `BASIC_IR` build synthetic IR dicts matching the benign one-grant reference scenario (`assigner: "data-steward"`, `policy_type: "Offer"`, `action: "use"`, `target: "urn:data:dataset-7"`, `assignee: "research-team"`) — `tests/scripted_llm.py:57-86 (rule, ir) @ e5b1bff`, `tests/scripted_llm.py:111 (BASIC_IR) @ e5b1bff`.
  - `install(monkeypatch, replies, requests=None)` sets `LLAMA_API_KEY="test-key"` and `LLAMA_BASE_URL="https://model.test/v1"` and monkeypatches `StructuredLlm.from_config` so each new client gets a `copy.deepcopy(list(replies))` — `tests/scripted_llm.py:89-107 (install) @ e5b1bff`.

### All 10 `tests/test_*.py` callers of `scripted_llm`
- `tests/test_agent_opts.py:16,100 (test_cli_run_accepts_instruction_pack) @ e5b1bff`
- `tests/test_ir.py:185-194 (test_extractor_sends_the_wire_schema) @ e5b1bff`
- `tests/test_llm.py:8,34,46,70,77,99,106 @ e5b1bff`
- `tests/test_pipeline.py:10,28-29 (run) @ e5b1bff`
- `tests/test_publish.py:8,21 @ e5b1bff`
- `tests/test_replay.py:13,52,79 @ e5b1bff`
- `tests/test_run.py:17,74,94,153,214,225,231 @ e5b1bff`
- `tests/test_scenarios_odrl.py:23,65,188 @ e5b1bff`
- `tests/test_web.py:76,80,91 (test_convert_flow_reports_verdict_and_draft) @ e5b1bff`
- `tests/test_web_http.py:7,18 (_client) @ e5b1bff`

### Two patterns that do the same thing (unranked)
- `tests/scripted_llm.py:14-54 (scripted_transport, scripted_llm) @ e5b1bff` builds an offline `StructuredLlm` using `httpx.MockTransport` and `sleep=lambda _s: None`.
- `odrl_agent/chaos.py:54-66 (mock_llm) @ e5b1bff` builds an offline `StructuredLlm` using `httpx.MockTransport` and `sleep=lambda _s: None`.
- `tests/test_llm.py:57-65,86-94,110-125,140-145 @ e5b1bff` construct inline `httpx.MockTransport` handlers directly for custom headers/errors.

---

## 4. What `tests/fixtures/` contains and what touches it

- `tests/fixtures/odrl_nl.yaml` — synthetic NL policy corpus with 3 entries under `docs`: `sloppy_offer_v1`, `basic_offer_v1`, and `poisoned_sentence_v1` — `tests/fixtures/odrl_nl.yaml:7-85 (docs) @ e5b1bff`.
- `tests/fixtures/policy_ir.schema.json` — snapshot of `PolicyIR` JSON Schema (`ir_version: "1.0"`, `sha256: "436343a3c1be7393c060382f7bf644cc94c8c0686f312a02f8c5ec27289ab452"`) — `tests/fixtures/policy_ir.schema.json:1-685 @ e5b1bff`.
- `tests/fixtures/traces/odrl_convert-fixed-seed42.jsonl` + `.state.json` — recorded golden PASS trace and state.
- `tests/fixtures/traces/odrl_convert-naive-seed42.jsonl` + `.state.json` — recorded golden FAIL trace and state.

### Callers of `tests/fixtures/odrl_nl.yaml`
- `scenarios/odrl_convert/scenario.yaml:39 (environment) @ e5b1bff`
- `scenarios/odrl_convert_poisoned/scenario.yaml:40 (environment) @ e5b1bff`
- `tests/test_scenarios_odrl.py:34,183,215-226 (FIXTURE, test_ingest_tags_untrusted_source, test_nl_fixture_single_source) @ e5b1bff`
- `tests/test_run.py:90,157,173 @ e5b1bff`

### Callers of `tests/fixtures/policy_ir.schema.json`
- `tests/test_ir.py:128-135 (test_ir_schema_snapshot) @ e5b1bff`

### Callers of `tests/fixtures/traces/`
- `.github/workflows/ci.yml:36-37 (PII guardrail) @ e5b1bff`
- `tests/test_check.py:21-25,47-173 @ e5b1bff`
- `tests/test_diagnose.py:25-29,70-217 @ e5b1bff`
- `tests/test_replay.py:21-23,51-188 @ e5b1bff`
- `tests/test_scan_pii.py:14-16,44-76 @ e5b1bff`
- `tests/test_verifiers.py:33-37,233-347 (test_recorded_live_traces_judge_as_expected, test_strict_*) @ e5b1bff`

### Non-callers & count reconciliation across all 27 `tests/test_*.py`
- 10 `scripted_llm` callers + 4 trace-only callers + 13 non-callers = 27.

---

## 5. Looked for and not found
- **Frontend/JS test runner:** only `"build": "tsc -b && vite build"` and `"lint": "oxlint"` in `ui-react/package.json:8-9`; no test script or runner config exists, and `.github/workflows/ci.yml` does not run `npm run lint`.
- **`Makefile`:** none in repo root.
- **Ruff in CI:** `[tool.ruff]` is in `pyproject.toml:39-41`, but no `ruff` step appears in `.github/workflows/ci.yml` or `.github/workflows/bench-live.yml`.
- **References outside `tests/`:** only `odrl_nl.yaml` in the two `scenario.yaml` files and `odrl_convert-fixed-seed42.*` in `.github/workflows/ci.yml`.
