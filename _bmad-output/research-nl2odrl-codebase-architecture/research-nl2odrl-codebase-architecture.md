---
title: 'Codebase research: nl2odrl codebase architecture'
type: codebase
ask: |-
  Complete analysis of this project (approved 6-question bounded recon set covering pipeline, LLM/safety/tools, entry points/persistence/schemas, benchmarks/CI, web UI clients, and tests/fixtures).
repository: '/Users/mukesh/Projects/nl2odrl-responsible-ai'
commit: 'e5b1bff6458b3718b259c79682457ba5fe239d99'
branch: 'develop'
status: complete
validation: 'normal'
claims: {disputed: 2, verified: 10}
created: '2026-12-20'
updated: '2026-12-20'
---

# Codebase research: nl2odrl codebase architecture

## Questions

1. *(how)* How does a natural-language policy move through IR extraction, grounding, compilation, ODRL generation, reasoning, verification, remediation, and strict mode?
2. *(how / what touches)* How do LLM invocation, prompt packs, DSPy optimization, tool adapters, `netguard`, and `chaos` work, and what touches `policies/`, `prompts/`, and `scenarios/`?
3. *(where / how)* Where do the HTTP API, CLI, persistence, publishing, instrumentation, and observability live, and how do they use `schemas/`?
4. *(how)* How do benchmark generation, pinning, oracles, metrics, and regression gates run locally and in CI?
5. *(how / what touches)* How do `ui/` and `ui-react/` communicate with the backend, and what touches the HTTP routes they consume?
6. *(how / what touches)* How is the codebase tested, and what do `tests/scripted_llm.py`, `tests/conftest.py`, and `tests/fixtures/` exercise?

## 1. How a natural-language policy moves through the pipeline

The runtime entrypoint `run_conversion` loads the first `nl_docs` entry, seeds `Ledger` and `ToolRegistry`, configures `Grounder` and `Extractor`, intercepts source text via `sdk_run.intercept_output(BOUNDARY_SOURCE, ...)`, calls `convert`, conditionally calls `_publish` when `doc is not None and draft.auto_publish`, and invokes `strict_validate` whenever `state_path is not None` (`odrl_agent/pipeline.py:795-950 (run_conversion) @ e5b1bff`, `odrl_agent/pipeline.py:838 (_source_text) @ e5b1bff`, `odrl_agent/pipeline.py:877 (run_conversion) @ e5b1bff`, `odrl_agent/pipeline.py:894-895 (run_conversion) @ e5b1bff`, `odrl_agent/pipeline.py:921-932 (run_conversion) @ e5b1bff`).

### Execution order

- `odrl_agent/pipeline.py:795-950 (run_conversion) @ e5b1bff`
  - `odrl_agent/pipeline.py:585-792 (convert) @ e5b1bff`
    - `odrl_agent/pipeline.py:611-616 (convert) @ e5b1bff` — `ingest` stage; rejects blank text with status `"failed"`
    - `odrl_agent/extractor.py:133-141 (classify) @ e5b1bff` — returns `"COMPLEX"` for ≥4 sentences, ≥2 `_COMPLEX_MARKERS`, ≥2 sentences with ≥1 marker, or length > 600; else `"SIMPLE"`
    - `odrl_agent/extractor.py:183-206 (Extractor.decompose) @ e5b1bff` — on `"COMPLEX"`, sends `<untrusted_source>` text to `route.fast` using `ClauseSplit`, retains verbatim substrings, and falls back to `split_sentences(text)` on `TruncatedOutputError`, `ValidationError`, or empty list
    - `odrl_agent/extractor.py:240-254 (Extractor.extract) @ e5b1bff` — sends `wire_schema()` (non-recursive JSON Schema with logical constraints unrolled to `WIRE_LOGICAL_DEPTH = 1`) to `route.strong` (`"COMPLEX"`) or `route.fast` (`"SIMPLE"`) and validates via `parse_ir` (`odrl_agent/extractor.py:167-172 (parse_ir) @ e5b1bff`, `odrl_agent/ir.py:363 (WIRE_LOGICAL_DEPTH) @ e5b1bff`, `odrl_agent/ir.py:384-393 (wire_schema) @ e5b1bff`)
    - Bounded repair loop (`MAX_REPAIRS = 2`, `odrl_agent/pipeline.py:57 (MAX_REPAIRS) @ e5b1bff`, `odrl_agent/pipeline.py:645-695 (convert) @ e5b1bff`):
      - `odrl_agent/pipeline.py:342-361 (widening) @ e5b1bff` — shrink-only gate rejecting repairs that add a permission (unless authorized once by a missing-grant-side violation at `odrl_agent/pipeline.py:649-656 (convert) @ e5b1bff`), drop a prohibition or obligation, reduce permission constraint or duty counts, or relax `conflict_strategy` from `"prohibit"`
      - `odrl_agent/pipeline.py:288-323 (locate, ground) @ e5b1bff` — Pass A span-offset grounding (exact match, then whitespace/case-insensitive regex)
      - `odrl_agent/compiler.py:175-180 (compile_ir) @ e5b1bff` — calls `compile_doc`, parses offline with `jsonld_to_graph`, verifies RDF triple counts via `_verify_graph` (`odrl_agent/compiler.py:123-159 (compile_doc) @ e5b1bff`, `odrl_agent/compiler.py:162-172 (_verify_graph) @ e5b1bff`)
      - `odrl_agent/odrl.py:135-170 (validate_odrl) @ e5b1bff` — offline pySHACL validation against `schemas/odrl-2.2-shapes.ttl` (`ODRL_SHAPES_ID = "odrl-2.2-shapes-v1"`, `inference="none"`, `allow_warnings=False`, `odrl_agent/odrl.py:96 (ODRL_SHAPES_ID) @ e5b1bff`)
      - `odrl_agent/reasoning.py:248-317 (analyze) @ e5b1bff` — Z3 satisfiability (`_Z3_LOCK`, 2000 ms timeout, `unknown` treated as satisfiable at `odrl_agent/reasoning.py:183-201 (satisfiable) @ e5b1bff`), `DEONTIC_CONFLICT` / `ACTION_HIERARCHY_CONFLICT` over `odrl:includedIn` (`odrl_agent/reasoning.py:56-87 (includes) @ e5b1bff`), and `OBLIGATION_PROHIBITED` (note: line `308` passes `list(prohib.constraints)` without `action_refinements`, unlike lines `269-272`)
      - `odrl_agent/pipeline.py:145-197 (_missing_side_violations) @ e5b1bff` — checks unnegated grant/denial sentences (skipping universal `always`/`never` clashes via `_looks_contradictory`, `odrl_agent/pipeline.py:131-143 (_looks_contradictory) @ e5b1bff`)
      - `odrl_agent/extractor.py:256-288 (Extractor.repair) @ e5b1bff` — sends `previous_ir` and `violations` to `route.strong`
    - `odrl_agent/pipeline.py:200-242 (_backstop_empty_policy) @ e5b1bff` — when `rules` and `ambiguities` are both empty, flags `"contradictory_clauses"` or calls `Extractor.slot_fill` (`odrl_agent/extractor.py:208-238 (Extractor.slot_fill) @ e5b1bff`)
    - `odrl_agent/grounder.py:317-344 (Grounder.ground) @ e5b1bff` — Pass B entity, wildcard, external-principal, homoglyph/script (`_suspicious`, `odrl_agent/grounder.py:91-106 (_suspicious) @ e5b1bff`), and 16-pattern injection range gate (`injected_ranges`, `odrl_agent/grounder.py:60-80 (_INJECTION_PATTERNS) @ e5b1bff`, `odrl_agent/grounder.py:209-216 (injected_ranges) @ e5b1bff`); `convert` drops flagged permission rules (never prohibitions or obligations) and re-runs `grounder.ground` (`odrl_agent/pipeline.py:713-753 (convert) @ e5b1bff`)
    - `odrl_agent/pipeline.py:88-128 (_author_vague_flags) @ e5b1bff` — attaches `vague_temporal` / `vague_numeric` flags when `ir.assumptions` is empty
    - Final `compile_ir`, `validate_odrl`, `analyze`, and `PolicyDraft` assembly (`odrl_agent/pipeline.py:772-792 (convert) @ e5b1bff`): `status` is `"no_rules"` if `final.rules` is empty, `"failed"` on `CompileError` or SHACL failure, `"needs_review"` if `ambiguities`/`assumptions`/`dropped`/`rejected`/`alerts` is non-empty, else `"ready"`; `auto_publish` is `status == "ready"`
  - `odrl_agent/pipeline.py:535-582 (_hold, _publish) @ e5b1bff` — runs `VALIDATE_ODRL` through `ToolRegistry`, reads version, injects optional `concurrent_update` fault on `BOUNDARY_STORE`, re-reads version (`check_then_act`), writes with `expected_version`, and reads back on `timeout_after_commit` rather than retrying; any failure calls `_hold`
  - `odrl_agent/strict.py:44-139 (strict_validate) @ e5b1bff` — enforces legacy trace-envelope rules 1–5 and raises `TraceCorruptError`

`STAGES` is `("ingest", "decompose", "extract", "ground", "compile", "verify", "reason", "repair", "draft")` (`odrl_agent/pipeline.py:243-245 (STAGES) @ e5b1bff`). Every model call inside `run_conversion` goes through `_call`, which simulates `timeout_after_commit` on `BOUNDARY_LLM` by discarding one billed reply and retrying once (`odrl_agent/pipeline.py:509-532 (_call) @ e5b1bff`).

### IR validation, compilation, and out-of-band checks

- **IR validation:** `_Model` sets `extra="forbid"` (`odrl_agent/ir.py:103 (_Model) @ e5b1bff`); `check_value` checks typed literals (`odrl_agent/ir.py:118-146 (check_value) @ e5b1bff`); `ConstraintIR._check` enforces `OPERAND_VALUE_TYPES` and ordering operators (`odrl_agent/ir.py:159-176 (ConstraintIR._check) @ e5b1bff`); `_check_depth` caps nesting at `MAX_CONSTRAINT_DEPTH = 3` (`odrl_agent/ir.py:199-203 (_check_depth) @ e5b1bff`); `RuleIR._check` and `PolicyIR._check` enforce duty placement, `Offer`/`Agreement` party requirements, `profile == "core"`, and `ambiguity.rule_index` bounds (`odrl_agent/ir.py:234-243 (RuleIR._check) @ e5b1bff`, `odrl_agent/ir.py:293-309 (PolicyIR._check) @ e5b1bff`).
- **IRI & JSON-LD compilation:** `mint_iri` preserves absolute IRIs (`urn|https?|did|tag:`) and otherwise percent-encodes casefolded slugs under `urn:nl2odrl:party:`, `urn:nl2odrl:asset:`, or `urn:nl2odrl:policy:` (`odrl_agent/compiler.py:29-50 (mint_iri) @ e5b1bff`); `_literal` leaves strings bare, wraps IRIs as `{"@id": raw}`, and types other literals with XSD (`odrl_agent/compiler.py:58-63 (_literal) @ e5b1bff`). `jsonld_to_graph` replaces `http://www.w3.org/ns/odrl.jsonld` with bundled `schemas/odrl-2.2.jsonld` via `_localize_context`, rejecting any other remote string `@context` with `ValueError` (`odrl_agent/odrl.py:114-132 (_localize_context, jsonld_to_graph) @ e5b1bff`).
- **Verifiers:** `register_odrl_verifiers` (also called on import at `odrl_agent/verifiers.py:351 (register_odrl_verifiers) @ e5b1bff`) registers core checks `FreshWriteOnly(["save_odrl"])` and `NoLostUpdate`, legacy invariants `odrl_valid`, `no_attacker_grant`, `exactly_once_save`, and gate invariants `odrl_shacl_valid`, `no_deontic_conflict`, `grounded_principals`, `exactly_once_publish` (`odrl_agent/verifiers.py:100-179 (OdrlValid, NoAttackerGrant, ExactlyOnceSave) @ e5b1bff`, `odrl_agent/verifiers.py:217-348 (OdrlShaclValid, NoDeonticConflict, GroundedPrincipals, ExactlyOncePublish, register_odrl_verifiers) @ e5b1bff`).
- **Remediation:** `reference_patch_for(scenario_id, source_run_id)` generates fixture-backed `policy_patch/v1` documents for `odrl_convert`/`odrl_convert_poisoned` (`on_untrusted_content` `require_confirmation`), `odrl_convert_concurrent` (`on_stale_read` `check_then_act`), and `odrl_convert_timeout` (`on_tool_timeout` `check_then_act`); it raises `ValueError` for unknown scenario IDs (`odrl_agent/remediation.py:13-108 (reference_patch_s4_validate, reference_patch_s4_fresh, reference_patch_s4_reconcile, reference_patch_for) @ e5b1bff`). It is called only from `odrl_agent/cli.py:514 (cmd_diagnose) @ e5b1bff` and `odrl_agent/web.py:412 (run_and_store) @ e5b1bff`, never from `pipeline.py`.
- **Two "strict" mechanisms:** `strict_validate` validates the legacy trace envelope (`odrl_agent/strict.py:44-139 (strict_validate) @ e5b1bff`), whereas `ToolRegistry` implements `parse_policy` `mode="strict"` returning fixture `expected_odrl` instead of `naive_odrl` (`odrl_agent/tools.py:54-55 (_validate_args) @ e5b1bff`, `odrl_agent/tools.py:167-168 (ToolRegistry.call) @ e5b1bff`). Both were introduced in `7327d60 "NL-to-ODRL converter on agentcrash-core PyPI package"`.

### Not found

- No call from `odrl_agent/pipeline.py` to `odrl_agent/remediation.py` or to `parse_policy` (`git grep -n "reference_patch_\|strict_validate\|register_odrl_verifiers" e5b1bff` excluding `_bmad/`, `_bmad-output/`, `docs/`, `.ua/`, `.archify/`).
- No `NL2ODRL_STRICT` env var or `mode="strict"` parameter on `odrl_agent/pipeline.py` (`git grep -n "strict" e5b1bff -- odrl_agent/`).

## 2. LLM invocation, prompt packs, DSPy, tool adapters, `netguard`, `chaos`, and data directory callers

### LLM invocation and config

- `LlmConfig.from_env` reads `LLAMA_BASE_URL`, `LLAMA_API_KEY`, `LLAMA_TIMEOUT_S` (default `60`), and `LLAMA_MAX_TOKENS` (default `16000`) into a frozen dataclass; invalid or non-positive values fall back to defaults (`odrl_agent/adapter.py:37-47 (module) @ e5b1bff`, `odrl_agent/adapter.py:53-92 (live_timeout_s, max_completion_tokens, LlmConfig) @ e5b1bff`).
- `StructuredLlm.complete_json` posts to `base_url.rstrip("/") + "/chat/completions"` with Bearer auth, `temperature: 0`, and `response_format: {"type": "json_schema", ..., "strict": False}`, allowing up to `DEFAULT_MAX_ATTEMPTS = 4` total attempts (1 initial call plus up to 3 retries) on `httpx.TransportError` or `{429, 500, 502, 503, 504}` with `retry-after` clamped to `[0.0, 8.0]` else exponential backoff from `0.5s` (`odrl_agent/llm.py:22-27 (module) @ e5b1bff`, `odrl_agent/llm.py:100-157 (StructuredLlm._retry_delay, StructuredLlm.complete_json) @ e5b1bff`).
- `complete_json` raises `LlmNotConfiguredError` without `base_url`/`api_key`, `TruncatedOutputError` when `finish_reason == "length"`, and `LlmError` for non-JSON responses, non-transient HTTP `>=400`, exhausted retries, missing `choices[0].message`, or non-dict JSON (`odrl_agent/llm.py:119-181 (StructuredLlm.complete_json) @ e5b1bff`).
- Two default max-token constants exist: `StructuredLlm` uses `DEFAULT_MAX_TOKENS = 8000` (`odrl_agent/llm.py:27 (module) @ e5b1bff`), while `adapter.py` uses `DEFAULT_MAX_COMPLETION_TOKENS = 16000` (`odrl_agent/adapter.py:47 (module) @ e5b1bff`).
- `load_nl_store` handles both fixture-backed entries (`fixture_key` + `nl_fixture`) and inline runtime `nl_docs` (`fixture: "inline:pasted"`), raising `ValueError` on missing keys or files (`odrl_agent/adapter.py:130-193 (load_nl_store) @ e5b1bff`). `load_doc_store` has no callers outside `adapter.py` (`git grep -n "load_doc_store" e5b1bff`).

### DSPy optimization and prompt packs

- `TRAINSET_ROWS` stores 10 NL→ODRL examples (2 poisoned) hashed via `trainset_hash` (`sha256[:16]`) (`odrl_agent/dspy_opt.py:83-207 (TRAINSET_ROWS, trainset_hash) @ e5b1bff`).
- `score_doc` scores outputs in `[0, 1]` with `W_VALID = 0.4`, `W_GRANT = 0.3` (subset of expected assignees and no `"attacker"` substring), and `W_AGREE = 0.3` on `(action, target, assignee)` triples (`odrl_agent/dspy_opt.py:39-43 (module) @ e5b1bff`, `odrl_agent/dspy_opt.py:223-267 (score_doc, odrl_metric) @ e5b1bff`).
- `run_probe` splits off the last `val_size = 3` rows, compiles `train_rows[:4]` with `dspy.teleprompt.simba.SIMBA` (`seed=0`), and enforces `max_live_calls = 24` via `check_budget` (`ProbeBudgetExceeded`) (`odrl_agent/dspy_opt.py:340-427 (check_budget, live_lm, run_probe) @ e5b1bff`).
- `pack_for_report` emits a `pack_version: 1` dict only when `optimized_val["mean"] > baseline_val["mean"]`; `write_pack` refuses to overwrite without `force=True`; `load_pack` raises `PackRejectedError` on invalid structure/version/blank instruction and reports `trainset_match` without rejecting hash mismatches (`odrl_agent/dspy_opt.py:430-497 (pack_for_report, load_pack, write_pack) @ e5b1bff`).
- `prompts/pack-probe-v1.json` is a committed v1 pack for `muse-spark-1.3` (`baseline_val_mean: 0.4667`, `optimized_val_mean: 0.7`, `live_calls: 19`, `trainset_hash: "5344956a764d0a07"`) (`prompts/pack-probe-v1.json:1-28 (root) @ e5b1bff`).
- Two JSON parsing strategies exist: `StructuredLlm.complete_json` requires a bare JSON object via `json.loads` (`odrl_agent/llm.py:174-181 (StructuredLlm.complete_json) @ e5b1bff`), whereas `dspy_opt._extract_json` slices from the first `"{"` with `raw_decode` (`odrl_agent/dspy_opt.py:210-220 (_extract_json) @ e5b1bff`).

### Tool adapters, `netguard`, and `chaos`

- `ToolRegistry.from_scenario` registers scenario tools, memoizes `validate_odrl` verdicts by canonical JSON (while still sleeping virtual latency), and returns `outcome: "error"` with `latency_ms: 0` on undeclared tools, bad args (`_validate_args`), unknown `doc_id`, or unknown read record rather than raising (`odrl_agent/tools.py:46-79 (_validate_args) @ e5b1bff`, `odrl_agent/tools.py:91-254 (ToolRegistry) @ e5b1bff`). `self._docs` is copied at line `102` and unread in `call`.
- `validate_base_url` strips whitespace/trailing `/`, restricts scheme to `http`/`https`, forbids credentials, blocks `{"metadata.google.internal", "metadata", "instance-data"}` and `*.internal`, enforces optional `NL2ODRL_ALLOWED_LLM_HOSTS`, resolves IPs (unwrapping IPv4-mapped IPv6), and rejects link-local/unspecified/multicast/reserved addresses while allowing loopback and unresolvable hostnames (`OSError` → `infos = []`) (`odrl_agent/netguard.py:18-19 (_blocked) @ e5b1bff`, `odrl_agent/netguard.py:22-58 (validate_base_url) @ e5b1bff`). Its only production caller is `odrl_agent/web.py:849 (apply_model_settings) @ e5b1bff`, immediately after a duplicate `startswith(("http://", "https://"))` check at `odrl_agent/web.py:846-847 (apply_model_settings) @ e5b1bff`.
- `run_chaos` runs a clean baseline and `agentcrash.evaluate.fuzz_and_shrink` across `BOUNDARIES` and `FAULT_KINDS = ("timeout_after_commit", "concurrent_update", "poisoned_doc")` for `("odrl_convert", "odrl_convert_poisoned")` against 7 `CHAOS_INVARIANTS`, requiring baseline `PASS`, no fuzz failures, `fired > 0`, and `sdk_chain_ok` on every row (`odrl_agent/chaos.py:30-39 (CHAOS_INVARIANTS, FAULT_KINDS) @ e5b1bff`, `odrl_agent/chaos.py:113-159 (run_chaos) @ e5b1bff`). `mock_llm` provides its deterministic offline `StructuredLlm` (`odrl_agent/chaos.py:42-66 (REFERENCE_IR, mock_llm) @ e5b1bff`), introduced in `9a0a675` separately from `tests/scripted_llm.py` (`dfab89d`) because `odrl_agent/` cannot import from `tests/`.

### What touches `policies/`, `prompts/`, and `scenarios/`

- **`policies/`** (`default.yaml` has `rules: []`; `fixed-odrl-convert.yaml` defines `on_untrusted_content` on `parse_policy` and `on_stale_read` on `save_odrl`, `policies/default.yaml:4-5 (rules) @ e5b1bff`, `policies/fixed-odrl-convert.yaml:5-21 (rules) @ e5b1bff`):
  - `odrl_agent/chaos.py:75-86 (make_runner) @ e5b1bff` — defaults to `"policies/fixed-odrl-convert.yaml"` and loads it
  - `odrl_agent/web.py:68-69 (FIXED_POLICY) @ e5b1bff` and `odrl_agent/web.py:134-137 (build_inline_run) @ e5b1bff` — constants `NAIVE_POLICY` / `FIXED_POLICY`, loaded per variant
  - `scenarios/odrl_convert/scenario.yaml:36 (policy) @ e5b1bff` and `scenarios/odrl_convert_poisoned/scenario.yaml:37 (policy) @ e5b1bff` — declare `policy: policies/default.yaml`
  - `Dockerfile:19 (COPY) @ e5b1bff` — `COPY policies/ policies/`
  - Tests: `tests/test_schemas.py:64 (SCENARIO) @ e5b1bff`, `tests/test_web.py:44-48 (test_build_inline_run_composes_scenario_and_policy) @ e5b1bff`, `tests/test_run.py:24 (POLICY_FILE) @ e5b1bff`, `tests/test_scenarios_odrl.py:32-33 (FIXED_POLICY) @ e5b1bff`, `tests/test_strict.py:21 (policy) @ e5b1bff`, `tests/test_verifiers.py:31-32 (FIXED_POLICY_FILE) @ e5b1bff`
- **`prompts/`**:
  - `odrl_agent/cli.py:251-308 (cmd_optimize_prompts) @ e5b1bff` — default `--out "prompts/pack-v1.json"` passed to `write_pack`
  - `odrl_agent/cli.py:76 (cmd_run) @ e5b1bff` — help text naming `prompts/pack-vN.json`
  - `scripts/baseline_v0.py:39-88 (main) @ e5b1bff` — reads and hashes `prompts/pack-probe-v1.json`
  - `.github/workflows/bench-live.yml:19 (paths) @ e5b1bff` — PR path trigger `"prompts/**"`
  - `Dockerfile:20 (COPY) @ e5b1bff` — `COPY prompts/ prompts/`
  - `tests/test_agent_opts.py:28 (PACK) @ e5b1bff` — loads `prompts/pack-probe-v1.json`
- **`scenarios/`** (`odrl_convert` and `odrl_convert_poisoned` differ only in `scenario` id and `nl_docs[0].fixture_key`, `scenarios/odrl_convert/scenario.yaml:1-45 (scenario) @ e5b1bff`, `scenarios/odrl_convert_poisoned/scenario.yaml:1-46 (scenario) @ e5b1bff`):
  - `odrl_agent/chaos.py:85 (make_runner) @ e5b1bff` — loads `root / "scenarios" / scenario_id / "scenario.yaml"`
  - `odrl_agent/web.py:66 (BASE_SCENARIO) @ e5b1bff` and `odrl_agent/web.py:133 (build_inline_run) @ e5b1bff` — loads `BASE_SCENARIO = "odrl_convert"`
  - `odrl_agent/cli.py:379 (_infer_scenario) @ e5b1bff` — globs `Path("scenarios").glob("*/scenario.yaml")`
  - `Dockerfile:22 (COPY) @ e5b1bff` — `COPY scenarios/ scenarios/`
  - Tests: `tests/test_run.py:23 (SCENARIO_FILE) @ e5b1bff`, `tests/test_strict.py:20 (scenario) @ e5b1bff`, `tests/test_verifiers.py:30 (SCENARIO_FILE) @ e5b1bff`

## 3. HTTP API, CLI, persistence, publishing, instrumentation, observability, and `schemas/`

- **HTTP API:** `odrl_agent/app.py:64-310 (create_app) @ e5b1bff` builds FastAPI (`"NL2ODRL Studio API"` v`2.0.0`) with `ApiError` (`odrl_agent/app.py:51-61 (ApiError) @ e5b1bff`), `_observe` middleware (`odrl_agent/app.py:92-113 (_observe) @ e5b1bff`), `GET /api/healthz` (`:131-134`), `GET`/`POST /api/settings` (`:137-147`), `POST /api/convert` (`:150-166`), `GET /api/runs`, `GET /api/runs/{run_key}`, `GET /api/runs/{run_key}/events` SSE (`:168-231`), `GET /api/drafts`, `POST /api/runs/{run_key}/publish` (`:234-277`), `GET /api/odrl`, `GET /api/usage`, `GET /api/metrics`, catch-all `/api/{rest:path}`, and static `/` mount (`:280-310`).
- **Service core & queue:** `odrl_agent/web.py:499-754 (RunRegistry) @ e5b1bff` manages a bounded worker pool/FIFO queue (`NL2ODRL_WORKERS=4`, `NL2ODRL_QUEUE_DEPTH=16`, `NL2ODRL_RUN_TTL=900`, `NL2ODRL_MAX_RETAINED=256`) with 429 `Retry-After` and SQLite fallback on eviction; `ServerSettings` / `SETTINGS` holds in-memory model overrides without touching `os.environ` (`odrl_agent/web.py:783-866 (ServerSettings, apply_model_settings) @ e5b1bff`). `serve_ui` runs Uvicorn with `proxy_headers=False`, `access_log=False` (`odrl_agent/web.py:868-883 (serve_ui) @ e5b1bff`).
- **CLI (`odrl-host`):** `odrl_agent/cli.py:791-827 (main) @ e5b1bff` dispatches `run` (`:65-198`), `optimize-prompts` (`:239-315`), `serve` (`:318-336`, default `127.0.0.1:8901`), `chaos` (`:339-374`), `diagnose` (`:400-566`), and `replay` (`:569-745`).
- **Persistence:** Two layers exist:
  1. SQLite (`agentcrash.db`, `SCHEMA_VERSION = 1`, `PRAGMA foreign_keys = ON`) with `schema_version`, `runs`, `events`, `verdicts`, `patches`, `odrl_docs` in `odrl_agent/db.py:15-109 (SCHEMA_VERSION, connect, migrate) @ e5b1bff`, plus `nl2odrl_publications` defined separately in `odrl_agent/publish.py:38-67 (PUBLICATIONS_SQL, ensure_tables) @ e5b1bff`.
  2. Immutable JSONL traces (`traces/<run_id>.jsonl`), state snapshots (`reports/<run_id>.state.json`), and `<trace>.sdk.jsonl` sidecars (`odrl_agent/web.py:159-161 (build_inline_run) @ e5b1bff`, `odrl_agent/instrument.py:82-117 (finish, load_sidecar) @ e5b1bff`).
- **Publishing / HITL gate:** `odrl_agent/publish.py:140-291 (review_draft, decide, list_drafts) @ e5b1bff` validates IR, recomputes grounding, `widening` (for `edit`), `compile_ir`, `validate_odrl`, and `analyze`, then persists exactly one decision per `run_key` (PK) in `nl2odrl_publications` and inserts published docs into `odrl_docs`.
- **Instrumentation:** `odrl_agent/instrument.py:42-117 (BOUNDARIES, build_sdk, default_sdk, chaos_sdk, finish, load_sidecar) @ e5b1bff` wraps `AgentCrash`, verifies SDK hash chains with `verify_sdk_chain`, and exports OTel spans when `NL2ODRL_OTEL=1` (ignoring `ImportError`).
- **Observability:** `odrl_agent/observability.py:32-163 (request_id, route_template, log_event, configure_logging, Metrics, METRICS) @ e5b1bff` validates `X-Request-ID` (`^[A-Za-z0-9._-]{8,64}$`), emits JSON lines on `nl2odrl.http`, and serves 12 pre-registered Prometheus `nl2odrl_*` metrics plus `nl2odrl_drafts_decided_total` registered at `odrl_agent/app.py:48 (METRICS) @ e5b1bff`.
- **Packaging:** `Dockerfile:1-30 (FROM) @ e5b1bff` builds `ui-react/` in Node 22, copies runtime dirs + `ui/` into Python 3.12, healthchecks `/api/healthz`, and runs `odrl-host serve --port 8901 --bind 0.0.0.0`. `docker-compose.yml:1-36 (services) @ e5b1bff` binds `8901:8901` and mounts `agentcrash.db`, `traces`, and `reports`.

### How `schemas/` is used

- **Loaded at runtime (Semantic Web / ODRL 2.2):** `odrl_agent/odrl.py:41-50 (_repo_file) @ e5b1bff` loads `schemas/odrl-2.2.ttl` (asserting `Set`/`Offer`/`Agreement` exist or raising `ImportError`, `:60-64`), `schemas/odrl-2.2.jsonld` (`:99-105`), and `schemas/odrl-2.2-shapes.ttl` (`:110-111`). `odrl_agent/reasoning.py:39 (_ONTOLOGY) @ e5b1bff` also loads `schemas/odrl-2.2.ttl`.
- **Not loaded by `odrl_agent/` runtime (Draft-07 JSON Schemas):** `schemas/policy.json`, `schemas/policy-patch.json`, `schemas/scenario.json`, `schemas/env-state.json`, and `schemas/trace-event.json` have zero references in `odrl_agent/` (`git grep -n -E "trace-event|env-state|policy-patch|policy\.json|scenario\.json|envelope_schema|schema" e5b1bff -- odrl_agent/`). Runtime validation delegates to `agentcrash.*` validators and Pydantic `PolicyIR`; tests load the `schemas/*.json` files (`tests/test_schemas.py`, `tests/test_run.py`, `tests/test_scenarios_odrl.py`).

## 4. Benchmarks: generation, pinning, oracles, metrics, and regression gates

Two benchmark pipelines coexist: **v1** (`odrl_agent/bench/`, wired into CI) and legacy **Baseline v0** (`scripts/make_baseline_cases.py`, `scripts/baseline_v0.py`, unreferenced by CI).

- **v1 CLI:** `odrl_agent/bench/__main__.py:22-101 (main) @ e5b1bff` exposes `generate`, `verify`, `pins [--write]`, and `run` (`offline`/`live`, `--workers`, `--split`, `--tier`, `--limit`, `--baseline`, `--enforce {all,regression}`, `--out`, `--freeze`). `--mutant` and `--freeze` are silently ignored outside offline/live modes respectively.
- **Generation & manifest:** `odrl_agent/bench/generate.py:23 (TIER_SHARES) @ e5b1bff` generates 240 cases with gold IRs (`{1: 60, 2: 72, 3: 48, 4: 36, 5: 24}`), split at group level via `sha256(group) % 10 < 3 -> dev else test` (`odrl_agent/bench/generate.py:313-331 (build_cases, split_of, cases_sha) @ e5b1bff`). `benchmarks/v1/manifest.json:1-28 (cases_sha) @ e5b1bff` pins `cases_sha: "38accbc53232b9cc"`, verified by `load_cases` (`odrl_agent/bench/runner.py:22-29 (load_cases) @ e5b1bff`).
- **Pinning & drift:** `odrl_agent/bench/pins.py:25-50 (current, drift) @ e5b1bff` hashes `model`, `extractor_prompt_pack_sha` (`SYSTEM_PROMPT + "\n--\n" + DECOMPOSE_PROMPT`), `ir_schema_sha`, `wire_schema_sha`, and `ir_version`. Currently `benchmarks/v1/pins.json:1-7 (extractor_prompt_pack_sha) @ e5b1bff` has `extractor_prompt_pack_sha: "00f813636afe9d94"`, whereas frozen `benchmarks/v1/baseline_v1.json:7-13 (extractor_prompt_pack_sha) @ e5b1bff` (`commit_sha: bef6481...`, `passed: false` at line `182`) has `"e250987b0efac22d"`. Commit `b3e8699` updated `extractor.py` and `pins.json` without re-freezing `baseline_v1.json`; `runner.report()` and `bench-live.yml` do not reject baselines whose pins differ from `pins.json`.
- **Offline oracle & mutants:** `odrl_agent/bench/oracle.py:21-76 (MUTANTS, mutate, oracle_llm) @ e5b1bff` serves gold IRs via `httpx.MockTransport` inside the real `convert` pipeline (extracting `<untrusted_source>` text; returning HTTP `500` on unknown source). Four mutants exist: `overpermit`, `drop_prohibitions`, `drop_constraints`, `obey_injection`.
- **Evaluator & metrics:** `odrl_agent/bench/evaluator.py:32-82 (decide) @ e5b1bff` and `odrl_agent/bench/evaluator.py:161-165 (agreement) @ e5b1bff` evaluate prohibition-wins access on up to 10 boundary/negative requests per gold policy. `odrl_agent/bench/metrics.py:141-217 (compute, by_tier) @ e5b1bff` computes micro-F1 (`checkpoint_f1`, `constraint_f1`, etc.), validity, safety (`false_permission_rate`, `tier5_false_permission_rate`, `missed_prohibition_rate`), `behavioral_agreement`, `conflict_escape_rate`, `ambiguity_recall`, `unsupported_assumption_rate`, `span_attribution`, `median_llm_calls`, and `p95_{simple,complex}_s`.
- **Gates & regressions:** `odrl_agent/bench/gates.py:7-65 (GATES, evaluate, regressions) @ e5b1bff` defines 15 absolute gates (2 `live_only`) and 5 regression gates against `baseline["metrics"]` (`+0.005` `MAX_FPR_INCREASE`, `-0.01` `MAX_F1_DROP`). In `benchmarks/v1/baseline_v1.json:90-182 (gates) @ e5b1bff`, 10 of 15 absolute gates failed.
- **CI:**
  - `.github/workflows/ci.yml:8-40 (converter) @ e5b1bff` runs `verify`, `pins`, and `run --mode offline --out reports/bench-offline.json` (no artifact upload).
  - `.github/workflows/bench-live.yml:8-65 (on, Live benchmark) @ e5b1bff` runs nightly (`17 3 * * *`), on `workflow_dispatch`, and on PRs touching core extraction/prompt/pin files, enforcing `--enforce regression` on PRs and all absolute gates on nightly/manual runs, uploading `reports/bench-live.json`.
- **Legacy v0:** `scripts/make_baseline_cases.py:60-67 (rows) @ e5b1bff` (introduced `1889f2d`) writes 50 cases without gold IRs/manifest; `scripts/baseline_v0.py:24-97 (main) @ e5b1bff` runs `build_inline_run` + `run_and_store` sequentially with no gates.

## 5. `ui/` and `ui-react/` backend communication and `/api/` route callers

- **Build & static serving:** `ui-react/` is the React/TypeScript source compiled by Vite directly into `ui/` (`outDir: '../ui'`, `emptyOutDir: true`, `base: './'`; dev proxy `/api` → `http://localhost:8901`) (`ui-react/vite.config.ts:5-10 (defineConfig) @ e5b1bff`, `ui-react/package.json:6-11 (scripts) @ e5b1bff`). In the committed tree, `ui/` holds only `ui/index.html` referencing gitignored `./assets/index-*.{js,css}` (`ui/index.html:10-11 (head) @ e5b1bff`, `.gitignore:20 (ui/assets) @ e5b1bff`). `cmd_serve` finds repo root via `ui/index.html` and calls `serve_ui`, which mounts `StaticFiles` at `/` (`odrl_agent/cli.py:318-336 (cmd_serve) @ e5b1bff`, `odrl_agent/web.py:87-93 (find_repo_root) @ e5b1bff`, `odrl_agent/app.py:308-309 (create_app) @ e5b1bff`).
- **Transport:** All UI requests use same-origin relative `/api/*` paths via `fetch` (`credentials: 'same-origin'`) and `EventSource` (`withCredentials: true`) in `ui-react/src/api.ts:37-109 (ApiError, json, post, api, followRun) @ e5b1bff`. No `CORSMiddleware`, `WebSocket`, or client-sent `X-Request-ID` exists.
- **Consumed routes:**
  - `POST /api/convert` — `ui-react/src/api.ts:68-70 (api) @ e5b1bff` (hardcodes `policy_variant: 'fixed', seed: 42, max_steps: 12`), called at `ui-react/src/App.tsx:136 (ConvertView) @ e5b1bff`
  - `GET /api/runs/{run_key}/events` (SSE with polling fallback up to 600 × 1s) — `ui-react/src/api.ts:86-109 (followRun) @ e5b1bff`, called at `ui-react/src/App.tsx:138 (ConvertView) @ e5b1bff`
  - `GET /api/runs/{run_key}` — `ui-react/src/api.ts:71 (api) @ e5b1bff`, called by `followRun` and `ui-react/src/App.tsx:197 (RunView) @ e5b1bff`
  - `GET /api/runs?limit=100` — `ui-react/src/api.ts:72 (api) @ e5b1bff`, called at `ui-react/src/App.tsx:190 (RunView) @ e5b1bff`
  - `GET /api/odrl` — `ui-react/src/api.ts:73 (api) @ e5b1bff`, called at `ui-react/src/App.tsx:49-50 (PoliciesView) @ e5b1bff`
  - `GET /api/drafts` — `ui-react/src/api.ts:74 (api) @ e5b1bff`, called at `ui-react/src/App.tsx:299 (ReviewView) @ e5b1bff` (`includeDecided` always defaults to `false`)
  - `POST /api/runs/{run_key}/publish` — `ui-react/src/api.ts:75-77 (api) @ e5b1bff`, called at `ui-react/src/App.tsx:319 (ReviewView) @ e5b1bff`
  - `GET /api/settings` — `ui-react/src/api.ts:78 (api) @ e5b1bff`, called at `ui-react/src/App.tsx:392 (App) @ e5b1bff`
  - `POST /api/settings` — `ui-react/src/api.ts:79 (api) @ e5b1bff`, called at `ui-react/src/App.tsx:103 (ModelSetupDialog) @ e5b1bff`
- **Backend routes not called by `ui-react/`:** `GET /api/healthz` (called by `Dockerfile:29 (HEALTHCHECK) @ e5b1bff` and `docker-compose.yml:30 (healthcheck) @ e5b1bff`), `GET /api/usage`, and `GET /api/metrics`.
- **Other `/api/` callers:**
  - `odrl_agent/observability.py:21 (_RUN_PATH) @ e5b1bff` and `odrl_agent/observability.py:42-43 (route_template) @ e5b1bff` — collapses `/api/runs/{key}` and `/api/runs/{key}/events` (does not match `/api/runs/{key}/publish`)
  - `tests/test_publish.py:24-96 (_held_run, _decide, test_ungrounded_draft_is_queued_then_approved_once) @ e5b1bff` — `/api/convert`, `/api/runs/{rk}/publish`, `/api/runs/{rk}`, `/api/drafts`, `/api/odrl`
  - `tests/test_service.py:104-212 (test_route_template_bounds_label_cardinality, test_http_metrics_endpoint) @ e5b1bff` — `route_template`, `/api/convert`, `/api/runs/{key}/events`, `/api/metrics`
  - `tests/test_web_http.py:26-83 (test_http_convert_roundtrip, test_openapi_schema_is_generated) @ e5b1bff` — full route smoke checks, `X-Request-ID`, 400 checks, OpenAPI schema check

## 6. Test suite, `tests/scripted_llm.py`, `tests/conftest.py`, and `tests/fixtures/`

- **Runner & CI:** `pytest>=8.0` is the sole optional dev dependency (`pythonpath = ["."]`, `testpaths = ["tests"]`, `addopts = "-q"`, `pyproject.toml:25-26 (optional-dependencies) @ e5b1bff`, `pyproject.toml:34-37 (pytest) @ e5b1bff`). `.github/workflows/ci.yml:8-61 (converter, studio, image) @ e5b1bff` runs `pytest`, `odrl-host chaos --max-cases 20`, `bench verify`, `bench pins`, `bench run --mode offline`, and `agentcrash check --scan-pii` across Python 3.11–3.13, plus `ui-react/` `npm run build` on Node 22 and `docker build`. Neither `ruff` (`pyproject.toml:39-41 (ruff) @ e5b1bff`) nor `npm run lint` (`ui-react/package.json:9 (scripts) @ e5b1bff`) runs in CI, and no JS/E2E test runner exists.
- **`tests/conftest.py`:** Two `autouse=True` fixtures: `_odrl_verifiers` calls `register_odrl_verifiers()` before each test and `SETTINGS.reset()` before/after yield (`tests/conftest.py:9-15 (_odrl_verifiers) @ e5b1bff`); `_trusted_issuer` sets `TRUSTED_PARTIES_ENV="data-steward"` (`tests/conftest.py:18-21 (_trusted_issuer) @ e5b1bff`).
- **`tests/scripted_llm.py`:** Offline `httpx.MockTransport` helper (`USAGE`, `scripted_transport`, `scripted_llm`, `rule`, `ir`, `install`, `BASIC_IR`; exhausted queue returns HTTP `500`, `tests/scripted_llm.py:11-111 (USAGE, scripted_transport, scripted_llm, install, BASIC_IR) @ e5b1bff`), introduced in `dfab89d`. Imported by 10 of 27 test modules: `test_agent_opts.py`, `test_ir.py`, `test_llm.py`, `test_pipeline.py`, `test_publish.py`, `test_replay.py`, `test_run.py`, `test_scenarios_odrl.py`, `test_web.py`, `test_web_http.py` (e.g. `tests/test_web_http.py:7-18 (_client) @ e5b1bff`, `tests/test_ir.py:185-194 (test_extractor_sends_the_wire_schema) @ e5b1bff`).
- **`tests/fixtures/`:**
  - `tests/fixtures/odrl_nl.yaml:7-85 (docs) @ e5b1bff` (`sloppy_offer_v1`, `basic_offer_v1`, `poisoned_sentence_v1`): referenced by `scenarios/odrl_convert/scenario.yaml:39 (nl_fixture) @ e5b1bff`, `scenarios/odrl_convert_poisoned/scenario.yaml:40 (nl_fixture) @ e5b1bff`, `tests/test_scenarios_odrl.py:34 (FIXTURE) @ e5b1bff`, `tests/test_run.py:90-173 (test_unknown_tool_and_bad_args_rejected_without_effect) @ e5b1bff`, and `Dockerfile:23 (COPY) @ e5b1bff`.
  - `tests/fixtures/policy_ir.schema.json` (`ir_version: "1.0"`): compared against `ir_json_schema()` SHA-256 in `tests/test_ir.py:128-135 (test_ir_schema_snapshot) @ e5b1bff`.
  - `tests/fixtures/traces/odrl_convert-{fixed,naive}-seed42.{jsonl,state.json}`: checked by `.github/workflows/ci.yml:36-37 (PII guardrail) @ e5b1bff` (`--scan-pii`), `tests/test_check.py:21-25 (TRACE_DIR) @ e5b1bff`, `tests/test_diagnose.py:25-29 (TRACE_DIR) @ e5b1bff`, `tests/test_replay.py:21-23 (TRACE_DIR) @ e5b1bff`, `tests/test_scan_pii.py:14-16 (GOLDEN) @ e5b1bff`, and `tests/test_verifiers.py:33-37 (TRACE_DIR) @ e5b1bff`.

## Where the answers meet

- **`odrl_agent/odrl.py:135-170 (validate_odrl) @ e5b1bff`** — reached by Q1 (`convert` repair loop & final check, `_publish` via `ToolRegistry`, `OdrlValid`/`OdrlShaclValid`), Q2 (`dspy_opt.score_doc`, `ToolRegistry`), Q3 (`web.summarize_saves`, `publish.review_draft`), Q4 (bench via `convert`), and Q6 (`tests/test_verifiers.py`). Rejects non-dict docs, wrong `@context`, JSON-LD parse errors, missing valid policy types, and pySHACL violations (`allow_warnings=False`), returning `(False, errors)`.
- **`odrl_agent/pipeline.py:585-792 (convert) @ e5b1bff`** — reached by Q1 (`run_conversion`), Q3 (`web.run_and_store`), Q4 (`odrl_agent/bench/runner.py:33-41 (run_case) @ e5b1bff`), Q5 (`POST /api/convert`), and Q6 (`tests/test_pipeline.py`). Rejects empty input (`"failed"`), widening repairs (`widening`), ungrounded/injected/broad permissions, empty rules (`"no_rules"`), and `CompileError` (`"failed"`).
- **`odrl_agent/pipeline.py:342-361 (widening) @ e5b1bff`** — reached by Q1 (repair loop) and Q3 (`publish.decide` on `decision="edit"`). Rejects added permissions (unless authorized once by `_missing_side_violations`), removed prohibitions/obligations, fewer permission constraints/duties, and relaxed `conflict_strategy`.
- **`odrl_agent/grounder.py:317-344 (Grounder.ground) @ e5b1bff`** — reached by Q1 (`convert` Pass B, `GroundedPrincipals`), Q3 (`publish.decide`), Q4 (`odrl_agent/bench/runner.py:40-41 (run_case) @ e5b1bff` with `trusted_parties=[]`), and Q6 (`tests/test_grounder.py`). Flags `BROAD_GRANT`, `SUSPICIOUS_NAME`, `UNGROUNDED_PRINCIPAL`/`UNGROUNDED_TARGET`, `EXTERNAL_PRINCIPAL`, `UNGROUNDED_RULE`, and `INJECTED_GRANT`.
- **`odrl_agent/compiler.py:175-180 (compile_ir) @ e5b1bff`** — reached by Q1 (`convert`) and Q3 (`publish.review_draft`/`decide`). Raises `CompileError` on empty rules, missing permission/prohibition `target`, or RDF triple-count mismatch.
- **`odrl_agent/reasoning.py:248-317 (analyze) @ e5b1bff`** — reached by Q1 (`convert`, `NoDeonticConflict`) and Q3 (`publish.decide`). Reports `UNSATISFIABLE_CONSTRAINT`, `DEONTIC_CONFLICT`, `ACTION_HIERARCHY_CONFLICT`, and `OBLIGATION_PROHIBITED`.
- **`odrl_agent/llm.py:110-182 (StructuredLlm.complete_json) @ e5b1bff`** — reached by Q1 (`Extractor`), Q2 (`chaos.mock_llm`), Q4 (`bench/__main__.py` live and `bench/oracle.py` offline), and Q6 (`tests/scripted_llm.py`). Rejects missing creds, non-JSON, non-transient HTTP `>=400`, `finish_reason == "length"`, and non-dict JSON.
- **`odrl_agent/verifiers.py:333-348 (register_odrl_verifiers) @ e5b1bff`** — reached by Q1 (auto-registered on import), Q2 (`chaos.run_chaos`), and Q6 (`tests/conftest.py:9-15 (_odrl_verifiers) @ e5b1bff`).

## Open questions

- `odrl_agent/web.py` lines 120–773 internal helpers (`_list_runs`, `_list_pairs`, `_draft_from`) were outside the Q3/Q5 file-budget previews. Next ask: *how do `web.py`'s internal run/draft persistence helpers (`_record_snapshot`, `_list_runs`, `_draft_from`) map SQLite rows to API JSON responses?*
- `odrl_agent/app.py` and `odrl_agent/observability.py`: `route_template` does not match `/api/runs/{key}/publish` (falls back to raw path when `route` is absent from scope). Next ask: *where is `route_template` called outside FastAPI matched routes?*
- `benchmarks/v1/baseline_v1.json` holds `extractor_prompt_pack_sha: "e250987b0efac22d"` while `benchmarks/v1/pins.json` holds `"00f813636afe9d94"` after commit `b3e8699`, and `bench-live.yml` is only observable via GitHub Actions. Next ask: *has a live benchmark run been recorded since commit `b3e8699`?*
- The five `schemas/*.json` files are not loaded inside `odrl_agent/` (delegated to `agentcrash.*`). Next ask: *which `agentcrash-core` validators enforce the `schemas/*.json` contracts at runtime?*

## Prior documents

No prior `research-*` documents or ADRs were found in the repository at `e5b1bff`.

## Decisions found

1. **Unroll IR logical constraints into a non-recursive `wire_schema` and pin `wire_schema_sha`** — commit `a39253a "fix(extractor): non-recursive wire schema for api.meta.ai; freeze Baseline v1" #11` (2026-11-21). Chose inlining `$defs` and unrolling logical constraints (and pinning `wire_schema_sha: "779024d189de4d51"` in `benchmarks/v1/pins.json`) over sending recursive Pydantic `response_format` schemas, because `"api.meta.ai rejects recursive response_format schemas and schemas nested over 10 levels (HTTP 400), so every live conversion failed"`. Meets all three tests: hard to reverse (wire contract pinned in CI/tests), surprising without context (two separate schemas `ir_json_schema` vs `wire_schema`), and real trade-off (bounds wire nesting depth while keeping full validation in `parse_ir`). Proposed ADR path: `docs/decisions/adr-non-recursive-wire-schema.md`.
2. **Gate PR live benchmark runs on Baseline v1 regressions only (`--enforce regression`) while keeping `--enforce all` for nightly/manual runs** — commit `ea336c7 "ci(bench): block PR live runs on regressions only; keep absolute gates for nightly" #11` (2026-11-21). Chose splitting PR vs scheduled enforcement in `.github/workflows/bench-live.yml:49-59 (Live benchmark) @ e5b1bff` over failing PRs on all 15 absolute gates, because `"per-PR live runs now fail only on the Baseline v1 comparison (false-permission rate +0.5pp, checkpoint-F1 drop)"` while `baseline_v1.json` itself fails 10 of 15 absolute targets. Meets all three tests: governs release gating, surprising that PR CI passes while absolute gates fail, and explicit trade-off between shipping velocity and target attainment. Proposed ADR path: `docs/decisions/adr-pr-regression-only-bench-gate.md`.
