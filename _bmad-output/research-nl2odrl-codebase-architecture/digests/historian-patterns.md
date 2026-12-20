## Historian Digest (at `e5b1bff6458b3718b259c79682457ba5fe239d99`)

Budget used: 8 of 10 commits inspected (`7327d60`, `1889f2d`, `dfab89d`, `9a0a675`, `bef6481`, `a39253a`, `ea336c7`, `b3e8699`). No PR numbers appear in any of these commit subjects or merge headers (all direct commits); network/`gh` not queried. Excluded paths omitted from all commands: `_bmad/`, `_bmad-output/`, `docs/`, `.ua/`, `.archify/`.

### 1. Benchmark suites (`odrl_agent/bench/__main__.py` v1 vs `scripts/baseline_v0.py` v0) and `extractor_prompt_pack_sha` drift

- **v0 — `scripts/baseline_v0.py` (`main`)**: introduced `1889f2d` (2026-11-21), last touched `1889f2d`.
- **v1 — `odrl_agent/bench/__main__.py` (`main`)**: introduced `bef6481` (2026-11-21), last touched `ea336c7` (2026-11-21).
- **Why `benchmarks/v1/pins.json` (`"00f813636afe9d94"`) differs from `benchmarks/v1/baseline_v1.json` (`"e250987b0efac22d"`):**
  1. `bef6481` (2026-11-21) created `benchmarks/v1/pins.json` with `extractor_prompt_pack_sha: "e250987b0efac22d"`.
  2. `a39253a` (2026-11-21) added `wire_schema_sha: "779024d189de4d51"` to `benchmarks/v1/pins.json` while keeping `extractor_prompt_pack_sha: "e250987b0efac22d"`, and froze `benchmarks/v1/baseline_v1.json` (recording `commit_sha: "bef6481c5e71cdee1d939c7a573c71bd334ed7cf"` and `pins.extractor_prompt_pack_sha: "e250987b0efac22d"`).
  3. `b3e8699` (2026-11-26) edited `odrl_agent/extractor.py` (166 lines changed) and updated only `benchmarks/v1/pins.json:3` from `"e250987b0efac22d"` to `"00f813636afe9d94"`, without touching `benchmarks/v1/baseline_v1.json`.
- **Decisions shown in commits:**
  - `a39253a` "fix(extractor): non-recursive wire schema for api.meta.ai; freeze Baseline v1" — added `ir.wire_schema` and pinned `wire_schema_sha` because "api.meta.ai rejects recursive response_format schemas and schemas nested over 10 levels (HTTP 400), so every live conversion failed".
  - `ea336c7` "ci(bench): block PR live runs on regressions only; keep absolute gates for nightly" — switched PR live runs to `--enforce regression` (keeping `--enforce all` for scheduled/manual runs).
  - `b3e8699` "Remove SaaS plumbing; single-user local server plus gate-score work" — updated `benchmarks/v1/pins.json` only, without re-freezing `benchmarks/v1/baseline_v1.json`.

### 2. Strict validation mechanisms (`odrl_agent/strict.py` vs `odrl_agent/tools.py`)

- `odrl_agent/strict.py:44 (strict_validate) @ 7327d60` — introduced and last touched `7327d60` "NL-to-ODRL converter on agentcrash-core PyPI package" (2026-11-04). Legacy trace-envelope validator (doc 06 S8 rules 1-5).
- `odrl_agent/tools.py:54 (_validate_args) @ 7327d60`, `odrl_agent/tools.py:167-168 (call) @ 7327d60` — `parse_policy` `mode="strict"` introduced and last touched `7327d60` (2026-11-04); file later updated in `dfab89d` (2026-11-21) only for `validate_odrl` / `ODRL_SHAPES_ID`.

### 3. Mocked LLM helpers (`tests/scripted_llm.py` vs `odrl_agent/chaos.py`)

- `tests/scripted_llm.py:46 (scripted_llm) @ dfab89d` — introduced and last touched `dfab89d` (2026-11-21) as test-only queued mock helper.
- `odrl_agent/chaos.py:54 (mock_llm) @ 9a0a675` — introduced and last touched `9a0a675` (2026-11-21) inside production package for `odrl-host chaos`, which cannot import from `tests/`.
