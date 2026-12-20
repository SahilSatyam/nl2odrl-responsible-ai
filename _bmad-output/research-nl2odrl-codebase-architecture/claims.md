---
type: codebase
repository: /Users/mukesh/Projects/nl2odrl-responsible-ai
commit: e5b1bff6458b3718b259c79682457ba5fe239d99
created: 2026-12-20T02:49
---

- (decision) Ask: complete analysis of nl2odrl-responsible-ai converted to 6 bounded factual questions at commit e5b1bff
- (decision) Q1 (how): NL policy flow through IR extraction, grounding, compilation, ODRL generation, reasoning, verification, remediation, and strict mode
- (decision) Q2 (how/what touches): LLM invocation, prompt packs, DSPy optimization, tool adapters, netguard, chaos, and what touches policies/, prompts/, scenarios/
- (decision) Q3 (where/how): HTTP API, CLI, persistence, publishing, instrumentation, observability, and schemas/ usage
- (decision) Q4 (how): Benchmark generation, pinning, oracles, metrics, and regression gates locally and in CI
- (decision) Q5 (how/what touches): ui/ and ui-react/ backend communication and HTTP routes consumed
- (decision) Q6 (how/what touches): Test suite structure and what tests/scripted_llm.py, tests/conftest.py, and tests/fixtures/ exercise
- (decision) Excluded paths: _bmad/, _bmad-output/, docs/, .ua/, .archify/
- (claim) ref=[1] status=unverified kind=code — convert loops up to MAX_REPAIRS = 2 with shrink-only widening rejection and calls grounder.ground, compile_ir, validate_odrl, and analyze — odrl_agent/pipeline.py:57 (MAX_REPAIRS) @ e5b1bff, odrl_agent/pipeline.py:585-792 (convert) @ e5b1bff
- (claim) ref=[2] status=unverified kind=code — run_conversion invokes strict_validate whenever state_path is not None and calls _publish only when doc is not None and draft.auto_publish — odrl_agent/pipeline.py:894-895 (run_conversion) @ e5b1bff, odrl_agent/pipeline.py:921-932 (run_conversion) @ e5b1bff
- (claim) ref=[3] status=unverified kind=code — StructuredLlm.complete_json posts to /chat/completions with response_format json_schema strict=False and retries up to 4 times on 429/500/502/503/504 — odrl_agent/llm.py:22-25 (TRANSIENT_STATUS) @ e5b1bff, odrl_agent/llm.py:110-157 (StructuredLlm.complete_json) @ e5b1bff
- (claim) ref=[4] status=unverified kind=code — validate_base_url allows loopback and unresolvable hostnames and is only called in production at apply_model_settings — odrl_agent/netguard.py:10-58 (validate_base_url) @ e5b1bff, odrl_agent/web.py:849 (apply_model_settings) @ e5b1bff
- (claim) ref=[5] status=unverified kind=code — odrl_agent/odrl.py loads schemas/odrl-2.2.{ttl,jsonld} and schemas/odrl-2.2-shapes.ttl at import time, while none of the five schemas/*.json files are referenced in odrl_agent/ — odrl_agent/odrl.py:41-50 (_repo_file) @ e5b1bff, odrl_agent/odrl.py:99-111 (_load_context) @ e5b1bff
- (claim) ref=[6] status=unverified kind=code — RunRegistry manages a bounded worker pool/FIFO queue (workers=4, queue_depth=16, ttl=900, max_retained=256) and returns 429 with Retry-After when full — odrl_agent/web.py:499-754 (RunRegistry) @ e5b1bff, odrl_agent/app.py:150-166 (convert) @ e5b1bff
- (claim) ref=[7] status=unverified kind=code — benchmarks/v1/pins.json holds extractor_prompt_pack_sha 00f813636afe9d94 while benchmarks/v1/baseline_v1.json holds e250987b0efac22d and fails 10 of 15 absolute gates — benchmarks/v1/pins.json:1-7 (extractor_prompt_pack_sha) @ e5b1bff, benchmarks/v1/baseline_v1.json:6-13 (extractor_prompt_pack_sha) @ e5b1bff, benchmarks/v1/baseline_v1.json:90-182 (gates) @ e5b1bff
- (claim) ref=[8] status=unverified kind=code — ui-react/ builds directly into ui/ via outDir ../ui while /ui/assets/ is gitignored and cmd_serve checks ui/index.html — ui-react/vite.config.ts:5-10 (defineConfig) @ e5b1bff, .gitignore:20 (ui/assets) @ e5b1bff, odrl_agent/cli.py:318-336 (cmd_serve) @ e5b1bff
- (claim) ref=[9] status=unverified kind=code — ui-react/src/api.ts uses fetch and EventSource on relative /api/* paths with polling fallback and no client-sent X-Request-ID — ui-react/src/api.ts:51-108 (json, api, followRun) @ e5b1bff
- (claim) ref=[10] status=unverified kind=code — tests/conftest.py registers ODRL verifiers and sets TRUSTED_PARTIES_ENV=data-steward as autouse fixtures; ruff and npm run lint are not invoked in CI — tests/conftest.py:9-21 (_odrl_verifiers, _trusted_issuer) @ e5b1bff, .github/workflows/ci.yml:8-61 (converter, studio, image) @ e5b1bff
- (claim) ref=[11] status=unverified kind=history — commit a39253a introduced non-recursive ir.wire_schema and pinned wire_schema_sha because api.meta.ai rejects recursive response_format schemas nested over 10 levels — a39253a "fix(extractor): non-recursive wire schema for api.meta.ai; freeze Baseline v1"
- (claim) ref=[12] status=unverified kind=history — commit ea336c7 switched PR live benchmark runs to --enforce regression while keeping --enforce all for nightly/manual runs — ea336c7 "ci(bench): block PR live runs on regressions only; keep absolute gates for nightly"
- (claim by verifier) ref=[1] status=disputed kind=code — odrl_agent/pipeline.py:57 (MAX_REPAIRS) @ e5b1bff, odrl_agent/pipeline.py:585-792 (convert) @ e5b1bff — grant_side_authorized (lines 685-687) filters out 'repair adds permission' widening reasons when a violation starts with 'the text grants access' (lines 649-656)
- (claim by verifier) ref=[2] status=verified kind=code — odrl_agent/pipeline.py:894-895 (run_conversion) @ e5b1bff, odrl_agent/pipeline.py:921-932 (run_conversion) @ e5b1bff
- (claim by verifier) ref=[3] status=disputed kind=code — odrl_agent/llm.py:22-23 (TRANSIENT_STATUS, DEFAULT_MAX_ATTEMPTS) @ e5b1bff, odrl_agent/llm.py:110-182 (StructuredLlm.complete_json) @ e5b1bff — DEFAULT_MAX_ATTEMPTS = 4 caps total attempts (1 initial call + up to 3 retries), also retries httpx.TransportError
- (claim by verifier) ref=[4] status=verified kind=code — odrl_agent/netguard.py:18-19 (_blocked) @ e5b1bff, odrl_agent/netguard.py:22-58 (validate_base_url) @ e5b1bff, odrl_agent/web.py:849 (apply_model_settings) @ e5b1bff
- (claim by verifier) ref=[5] status=verified kind=code — odrl_agent/odrl.py:41-50 (_repo_file) @ e5b1bff, odrl_agent/odrl.py:99-111 (_load_context) @ e5b1bff
- (claim by verifier) ref=[6] status=verified kind=code — odrl_agent/web.py:74-77 (DEFAULT_WORKERS) @ e5b1bff, odrl_agent/web.py:499-754 (RunRegistry) @ e5b1bff, odrl_agent/app.py:150-166 (convert) @ e5b1bff
- (claim by verifier) ref=[7] status=verified kind=code — benchmarks/v1/pins.json:1-7 (extractor_prompt_pack_sha) @ e5b1bff, benchmarks/v1/baseline_v1.json:7-13 (extractor_prompt_pack_sha) @ e5b1bff, benchmarks/v1/baseline_v1.json:90-182 (gates) @ e5b1bff
- (claim by verifier) ref=[8] status=verified kind=code — ui-react/vite.config.ts:5-10 (defineConfig) @ e5b1bff, .gitignore:20 (ui/assets) @ e5b1bff, odrl_agent/cli.py:318-336 (cmd_serve) @ e5b1bff, odrl_agent/web.py:87-93 (find_repo_root) @ e5b1bff
- (claim by verifier) ref=[9] status=verified kind=code — ui-react/src/api.ts:51-109 (json, api, followRun) @ e5b1bff
- (claim by verifier) ref=[10] status=verified kind=code — tests/conftest.py:9-21 (_odrl_verifiers, _trusted_issuer) @ e5b1bff, .github/workflows/ci.yml:8-61 (converter, studio, image) @ e5b1bff
- (claim by verifier) ref=[11] status=verified kind=history — a39253a "fix(extractor): non-recursive wire schema for api.meta.ai; freeze Baseline v1" #11
- (claim by verifier) ref=[12] status=verified kind=history — ea336c7 "ci(bench): block PR live runs on regressions only; keep absolute gates for nightly" #11
- (event) Closed codebase recon at e5b1bff: 215/215 anchors passed, claims tally {verified: 10, disputed: 2}
