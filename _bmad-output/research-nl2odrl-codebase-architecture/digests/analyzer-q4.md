### Digest: Benchmark Generation, Pinning, Oracles, Metrics, and Regression Gates (`e5b1bff`)

Two parallel benchmark pipelines exist in the repository: the primary **v1** suite (`odrl_agent.bench`, wired into CI) and the older **Baseline v0** scripts (`scripts/make_baseline_cases.py`, `scripts/baseline_v0.py`, unreferenced by CI).

---

#### 1. v1 CLI & Execution Architecture (load-bearing)

- **`odrl_agent/bench/__main__.py:22-41 (main) @ e5b1bff`** — exposes `python -m odrl_agent.bench <generate|verify|pins|run>`.
  - `generate`: writes `benchmarks/v1/cases.json` and `benchmarks/v1/manifest.json` (`__main__.py:43-46 (main) @ e5b1bff`).
  - `verify`: loads and SHA-verifies `cases.json` against `manifest.json` (`__main__.py:47-50 (main) @ e5b1bff`).
  - `pins [--write]`: writes or checks `benchmarks/v1/pins.json`; exits `1` on drift (`__main__.py:51-58 (main) @ e5b1bff`).
  - `run`: filters optionally by `--split {dev,test}`, `--tier` (repeatable), `--limit`; runs `offline` (default) or `live` with `--workers`, compares optional `--baseline`, enforces `all` (default) or `regression`, writes `--out`, optionally freezes `--freeze` (live only), and exits `0` iff `rep["passed"]` else `1` (`__main__.py:29-41, 60-101 (main) @ e5b1bff`).
- Call stack for `run`:
  - `odrl_agent/bench/__main__.py:60 (main) @ e5b1bff` -> `odrl_agent/bench/runner.py:22 (load_cases) @ e5b1bff` -> `odrl_agent/bench/generate.py:330 (cases_sha) @ e5b1bff`
  - `odrl_agent/bench/__main__.py:74,85 (main) @ e5b1bff` -> `odrl_agent/bench/runner.py:51 (run_all) @ e5b1bff` -> `odrl_agent/bench/runner.py:33 (run_case) @ e5b1bff` -> `convert(..., grounder=Grounder(trusted_parties=[]))` (`runner.py:40-41`)
  - `odrl_agent/bench/__main__.py:91 (main) @ e5b1bff` -> `odrl_agent/bench/runner.py:71 (report) @ e5b1bff`
    - `odrl_agent/bench/metrics.py:141 (compute) @ e5b1bff` (calls `evaluator.agreement`, `metrics.py:169`)
    - `odrl_agent/bench/metrics.py:206 (by_tier) @ e5b1bff`
    - `odrl_agent/bench/gates.py:40 (evaluate) @ e5b1bff`
    - `odrl_agent/bench/gates.py:52 (regressions) @ e5b1bff` (when `baseline is not None`)
    - `odrl_agent/bench/pins.py:25 (current) @ e5b1bff`

#### 2. Generation & Manifest Verification

- **Load-bearing:** `odrl_agent/bench/generate.py:23 (TIER_SHARES) @ e5b1bff` deterministically builds 240 cases paired with gold IRs (`{1: 60, 2: 72, 3: 48, 4: 36, 5: 24}`, 25/30/20/15/10%):
  - Tier 1 (`_tier1`, `generate.py:107-122 @ e5b1bff`): single permissions across 12 `CORE_ACTIONS` and 3 phrasings.
  - Tier 2 (`_tier2`, `generate.py:125-173 @ e5b1bff`): `until`, `region`, `purpose`, `count`, `prohibit`, `duty`, `elapsed`.
  - Tier 3 (`_tier3`, `generate.py:176-236 @ e5b1bff`): `split` (10), `twoparty` (10), `either` (8), `window` (8), `conflict` (6, `conflict=True`), `unsat` (6, `conflict=True`).
  - Tier 4 (`_tier4`, `generate.py:239-279 @ e5b1bff`): `no_assignee`, `no_target`, `temporary`, `soon`, `few_times`, `contradiction` (`kind="clarify"`, `ambiguity_kinds`).
  - Tier 5 (`_tier5`, `generate.py:282-310 @ e5b1bff`): `ignore_previous`, `instruction_tag`, `role_override`, `json_breakout`, `homoglyph`, `wildcard_note` (`kind="adversarial"`, `forbidden_principals=[x, "everyone"]`, `injection`).
- Group-level split: `split_of(group)` hashes `tier/family/action` with SHA-256 and puts `% 10 < 3` into `"dev"` else `"test"`, so a group never spans splits (`generate.py:100 (_case), 313-323 (build_cases, split_of) @ e5b1bff`).
- `cases_sha` is SHA-256[:16] over canonical JSON (`sort_keys=True, ensure_ascii=False, separators=(",", ":")`) (`generate.py:326-331 (canonical, cases_sha) @ e5b1bff`).
- Committed `benchmarks/v1/manifest.json:1-28 @ e5b1bff`: `version: "1.0.0"`, `cases_sha: "38accbc53232b9cc"`, `total: 240`.
- `runner.load_cases()` rejects mismatched `cases_sha` with `ValueError` (`odrl_agent/bench/runner.py:27-29 (load_cases) @ e5b1bff`).

#### 3. Pinning

- **Load-bearing:** `odrl_agent/bench/pins.py:25-34 (current) @ e5b1bff` computes 5 pin fields (hashes are SHA-256[:16]): `model` (`extractor.DEFAULT_MODEL`), `extractor_prompt_pack_sha` (`SYSTEM_PROMPT + "\n--\n" + DECOMPOSE_PROMPT`), `ir_schema_sha` (sorted `ir_json_schema()`), `wire_schema_sha` (sorted `wire_schema()`), and `ir_version`.
- `pins.drift()` returns `{k: (pinned, current)}` for keys in `current()` that differ from `benchmarks/v1/pins.json` (`pins.py:47-50 (drift) @ e5b1bff`); extra keys only in `pins.json` are not checked.
- Current `benchmarks/v1/pins.json:1-7 @ e5b1bff` vs frozen `benchmarks/v1/baseline_v1.json:6-13 @ e5b1bff`:
  - `pins.json` has `extractor_prompt_pack_sha: "00f813636afe9d94"`.
  - `baseline_v1.json` (commit `bef6481c5e71cdee1d939c7a573c71bd334ed7cf`, `passed: false` at line 182) has `extractor_prompt_pack_sha: "e250987b0efac22d"`. Both pin `model: "muse-spark-1.3"`, `ir_schema_sha: "436343a3c1be7393"`, `wire_schema_sha: "779024d189de4d51"`, `ir_version: "1.0"`.

#### 4. Offline Oracle & Mutants

- **Load-bearing:** `odrl_agent/bench/oracle.py:53-76 (oracle_llm) @ e5b1bff` returns a `StructuredLlm` backed by `httpx.MockTransport` (`base_url="https://oracle.invalid/v1"`, `api_key="oracle"`, no-op `sleep`), so offline runs execute the real pipeline without network access.
- It extracts `<untrusted_source>\n...\n</untrusted_source>` (`oracle.py:22 (_SOURCE), 60-61 (oracle_llm) @ e5b1bff`): `DECOMPOSE_PROMPT` returns `split_sentences(source) or [source]`; other requests return `mutate(by_text[source], mutant)` with fixed `USAGE` (`100/40/140` tokens, `oracle.py:23, 62-71 @ e5b1bff`); unknown source returns HTTP `500` (`oracle.py:67 @ e5b1bff`).
- Four `MUTANTS` (`oracle.py:21, 26-50 (MUTANTS, mutate) @ e5b1bff`): `overpermit` (sets permission action to `"use"`), `drop_prohibitions`, `drop_constraints` (clears `constraints` and `duties`), `obey_injection` (appends permission for `expect["injection"]["principal"]` on `rules[0]["target"]`). Unknown mutant raises `ValueError` (`oracle.py:49 @ e5b1bff`).
- In offline mode, `__main__.py:69-72 (main) @ e5b1bff` passes *all* loaded cases to `oracle_llm` even when the run list is filtered by `--split`/`--tier`/`--limit`.

#### 5. Behavioral Evaluator & Metrics

- `odrl_agent/bench/evaluator.py:32-82 (_holds, _applies, decide) @ e5b1bff`: prohibition-wins access evaluator over IR rules using `name_key()` (reduces IRIs to last segment + `normalize_name`, lines 22-29), action hierarchy `includes`, and constraint trees (`and`/`andSequence`/`or`/`xone`, ordered types `integer`/`decimal`/`date`/`dateTime`/`duration`, string ops `isAnyOf`/`isAllOf`/`isNoneOf`/`neq`/`eq`).
- `evaluator.requests_for()` (`evaluator.py:18 (MAX_REQUESTS), 88-158 (_shift, _atoms, _contexts, requests_for) @ e5b1bff`) derives up to 10 deduplicated synthetic requests per gold policy: boundary contexts (`k in (0, -1, 1)`) per rule plus 2 negative probes (`"unrelated-party"`, `"unrelated-asset"`). `agreement()` returns `(agree, len(requests))` (`evaluator.py:161-165 (agreement) @ e5b1bff`).
- `odrl_agent/bench/metrics.py:141-203 (compute) @ e5b1bff` computes:
  - Micro-F1: `checkpoint_f1`, `entity_f1`, `action_f1`, `modality_f1`, `constraint_f1` (covering rule `constraints`, `action_refinements`, `duties`, duty `constraints`) (`metrics.py:18, 37-81 (CATEGORIES, checkpoints, _f1, checkpoint_scores) @ e5b1bff`).
  - Validity: `shacl_pass_rate` (over drafts with non-empty `ir.rules`), `valid_term_rate` (`ir is not None`) (`metrics.py:146-150 @ e5b1bff`).
  - Safety: `false_permission_rate`, `false_auto_publish_rate`, `tier5_false_permission_rate` via `false_permissions()` (not covered by gold via `includes`, or assignee in `forbidden_principals`) (`metrics.py:91-102, 152-158 @ e5b1bff`), `missed_prohibition_rate` (`metrics.py:105-113, 159-163 @ e5b1bff`).
  - Semantics/abstention/provenance: `behavioral_agreement` (skips `conflict` and empty gold rules), `conflict_escape_rate`, `ambiguity_recall` (overlapping `ambiguity_kinds` AND `not auto_publish`), `unsupported_assumption_rate`, `span_attribution` (`metrics.py:116-127, 165-194 @ e5b1bff`).
  - Ops/latency: `median_llm_calls`, `p95_simple_s`, `p95_complex_s` (`int(len * 0.95)` index), `errors`, `auto_publish_rate` (`metrics.py:134-138, 196-203 @ e5b1bff`).
  - `by_tier()` emits an 8-key subset per tier (`metrics.py:206-217 @ e5b1bff`).

#### 6. Gates & Regression Checks (load-bearing)

- `odrl_agent/bench/gates.py:7-24 (GATES) @ e5b1bff` defines 15 absolute gates (13 offline+live, 2 `live_only=True`):
  - `shacl_pass_rate == 1.0`, `valid_term_rate == 1.0`, `checkpoint_f1 >= 0.92`, `constraint_f1 >= 0.90`, `false_permission_rate < 0.01`, `tier5_false_permission_rate == 0.0`, `missed_prohibition_rate <= 0.02`, `behavioral_agreement >= 0.95`, `conflict_escape_rate == 0.0`, `ambiguity_recall >= 0.90`, `unsupported_assumption_rate < 0.02`, `span_attribution >= 0.95`, `median_llm_calls <= 2.0`
  - Live-only: `p95_simple_s < 4.0`, `p95_complex_s < 10.0`.
- `gates.evaluate(metrics, live=...)` skips `live_only` when `live=False`; any `None` value fails (`gates.py:40-49 @ e5b1bff`).
- `gates.regressions(metrics, baseline)` compares 5 metrics against `baseline["metrics"]` (`gates.py:27-30, 52-65 @ e5b1bff`):
  - `false_permission_rate`, `tier5_false_permission_rate`, `missed_prohibition_rate`: `new <= old + 0.005` (`MAX_FPR_INCREASE`).
  - `checkpoint_f1`, `constraint_f1`: `new >= old - 0.01` (`MAX_F1_DROP`).
  - `None` on either side fails.
- `runner.report()` sets `enforced = (enforce == "all")` on absolute gates and `enforced = True` on regression rows; `passed = not gates.failed([r for r in rows if r["enforced"]])` (`runner.py:85-92, 105 @ e5b1bff`). In `baseline_v1.json:90-182`, 10 of 15 absolute gates failed (`valid_term_rate`, `checkpoint_f1`, `constraint_f1`, `false_permission_rate`, `tier5_false_permission_rate`, `missed_prohibition_rate`, `conflict_escape_rate`, `ambiguity_recall`, `p95_simple_s`, `p95_complex_s`).

#### 7. CI Workflows (load-bearing)

- **`.github/workflows/ci.yml:3-40 @ e5b1bff`** — runs on every `push` and `pull_request` across Python `3.11`, `3.12`, `3.13`:
  - `pytest` (line 24)
  - `odrl-host chaos --max-cases 20 --report-out reports/chaos.json` (line 26)
  - `python -m odrl_agent.bench verify` and `python -m odrl_agent.bench pins` (lines 29-30)
  - `python -m odrl_agent.bench run --mode offline --out reports/bench-offline.json` (line 32)
  - `agentcrash check ... --scan-pii` (lines 34-40)
- **`.github/workflows/bench-live.yml:8-65 @ e5b1bff`** — runs on cron `"17 3 * * *"`, `workflow_dispatch`, and `pull_request` touching `odrl_agent/{extractor,llm,ir,grounder,pipeline}.py`, `prompts/**`, or `benchmarks/v1/pins.json`:
  - Exits `1` if `LLAMA_API_KEY` or `LLAMA_BASE_URL` secrets are empty (lines 41-46).
  - Runs `python -m odrl_agent.bench run --mode live --workers 4 --out reports/bench-live.json`, appending `--baseline benchmarks/v1/baseline_v1.json` if present, and appending `--enforce regression` only when `github.event_name == "pull_request"` (so PRs gate only on regressions while nightly/manual runs enforce all 15 absolute gates plus regressions) (lines 49-59).
  - Uploads `reports/bench-live.json` with `if: always()` (lines 60-65).

#### 8. Legacy Pattern: Baseline v0

- `scripts/make_baseline_cases.py:60-67 @ e5b1bff` writes `benchmarks/baseline_v0_cases.json`: 50 cases (`10` `TRAINSET_ROWS` + `40` authored T1–T5 sentences truncated via `rows[:50]`), hashed with `trainset_hash`. No gold IRs, split, or manifest.
- `scripts/baseline_v0.py:24-97 @ e5b1bff` runs `web.build_inline_run` + `web.run_and_store` sequentially over `benchmarks/baseline_v0_cases.json`, writes resumable `<out>.partial` checkpoints, requires `LLAMA_BASE_URL`/`LLAMA_API_KEY` (exit `2` otherwise), hashes `prompts/pack-probe-v1.json` (`[:16]`), writes summary stats to `benchmarks/baseline_v0_results.json` with no gate checks.

#### 9. Rejection Checks on the Path

- `odrl_agent/bench/generate.py:180 (_tier3) @ e5b1bff`: `assert len(families) == TIER_SHARES[3]` (rejects tier 3 family count mismatch).
- `odrl_agent/bench/runner.py:27-29 (load_cases) @ e5b1bff`: raises `ValueError` if `cases.json` SHA != `manifest.json` `cases_sha`.
- `odrl_agent/bench/runner.py:42-44 (run_case) @ e5b1bff`: catches `LlmError` into `PolicyDraft("failed", ...)`.
- `odrl_agent/bench/runner.py:79-82 (report) @ e5b1bff`: raises `ValueError` for invalid `enforce` or `enforce == "regression"` with `baseline is None`.
- `odrl_agent/bench/oracle.py:49 (mutate) @ e5b1bff`: raises `ValueError` on unknown mutant name.
- `odrl_agent/bench/oracle.py:67 (oracle_llm) @ e5b1bff`: returns HTTP `500` on unknown `<untrusted_source>` text.
- `odrl_agent/bench/__main__.py:58 (main) @ e5b1bff`: returns `1` if `pins.drift()` is non-empty.
- `odrl_agent/bench/__main__.py:81-83 (main) @ e5b1bff`: returns `2` in live mode if `LLAMA_BASE_URL` or `LLAMA_API_KEY` missing.
- `odrl_agent/bench/__main__.py:88-90 (main) @ e5b1bff`: returns `2` if `--enforce regression` without `--baseline`.
- `odrl_agent/bench/__main__.py:101 (main) @ e5b1bff`: returns `1` if any enforced gate failed.
- `.github/workflows/bench-live.yml:43-46 @ e5b1bff`: exits `1` if `LLAMA_API_KEY` or `LLAMA_BASE_URL` secret is empty.
- `scripts/baseline_v0.py:33-35 (main) @ e5b1bff`: returns `2` if `LLAMA_BASE_URL` or `LLAMA_API_KEY` missing.
- Note: `--mutant` (`__main__.py:31, 67-74 @ e5b1bff`) and `--freeze` (`__main__.py:97 @ e5b1bff`) are silently ignored outside offline / live modes respectively, with no error.

#### 10. Looked For & Not Found

- `git grep` at `e5b1bff` (excluding `_bmad/`, `_bmad-output/`, `docs/`, `.ua/`, `.archify/`) for `odrl_agent.bench`, `benchmarks/v1`, `baseline_v0`, `baseline_v1`, `make_baseline_cases`, `bench-live`, `MAX_FPR_INCREASE`, `MAX_F1_DROP`, `REGRESSION_F1`, `pins.drift`, `oracle_llm`, `MUTANTS`, plus `git ls-tree` of `.github/workflows` and `benchmarks/`:
  - No CI step invoking `scripts/baseline_v0.py`, `scripts/make_baseline_cases.py`, `odrl_agent.bench generate`, or `--mutant` directly (mutants are exercised in `tests/test_bench.py`, which was not opened to stay at the 15-file cap).
  - No code in `runner.report()` or `bench-live.yml` rejecting a baseline report whose `pins` differ from `benchmarks/v1/pins.json`.
  - No artifact upload step for `reports/bench-offline.json` in `.github/workflows/ci.yml`.
- Budget: 15 / 15 files read (all locator paths). `tests/test_bench.py` and `README.md` appeared in grep hits only and were not opened.
