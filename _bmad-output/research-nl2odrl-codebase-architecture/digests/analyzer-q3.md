# Digest: HTTP API, CLI, Persistence, Publishing, Instrumentation, Observability & `schemas/`

Commit: `e5b1bff6458b3718b259c79682457ba5fe239d99` (`e5b1bff`). File budget: 15/15 used (no excluded paths read).

## Where each subsystem lives

- **HTTP API (load-bearing):** `odrl_agent/app.py:64-310 (create_app) @ e5b1bff` builds the FastAPI app (`title="NL2ODRL Studio API"`, `version="2.0.0"`), attaches `app.state.root`, `app.state.out_dir`, `app.state.registry` (`web.RunRegistry`), registers `ApiError` handler (`odrl_agent/app.py:51-61 (ApiError) @ e5b1bff`, `odrl_agent/app.py:85-90 (_api_error) @ e5b1bff`), HTTP observability middleware (`odrl_agent/app.py:92-113 (_observe) @ e5b1bff`), and routes:
  - `GET /api/healthz` — `odrl_agent/app.py:131-134 (healthz) @ e5b1bff`
  - `GET /api/settings`, `POST /api/settings` — `odrl_agent/app.py:137-147 (get_settings) @ e5b1bff`
  - `POST /api/convert` — `odrl_agent/app.py:150-166 (convert) @ e5b1bff`
  - `GET /api/runs`, `GET /api/runs/{run_key}`, `GET /api/runs/{run_key}/events` (SSE) — `odrl_agent/app.py:168-231 (runs) @ e5b1bff`
  - `GET /api/drafts`, `POST /api/runs/{run_key}/publish` — `odrl_agent/app.py:234-277 (drafts) @ e5b1bff`
  - `GET /api/odrl`, `GET /api/usage`, `GET /api/metrics` (Prometheus text), catch-all `/api/{rest:path}` (404), static `/` mount for `ui_dir` — `odrl_agent/app.py:280-310 (odrl) @ e5b1bff`
- **Service core & server runner (load-bearing):** `odrl_agent/web.py:1-883 @ e5b1bff` holds what `app.py` calls:
  - `validate_convert` (`odrl_agent/web.py:102-120 (validate_convert) @ e5b1bff`), `build_inline_run` (`odrl_agent/web.py:123-162 (build_inline_run) @ e5b1bff`), `run_and_store` (`odrl_agent/web.py:343-431 (run_and_store) @ e5b1bff`)
  - `RunRegistry` bounded worker pool/FIFO queue (`NL2ODRL_WORKERS`=4, `NL2ODRL_QUEUE_DEPTH`=16, `NL2ODRL_RUN_TTL`=900s, `NL2ODRL_MAX_RETAINED`=256) with EWMA `Retry-After` and DB fallback on eviction — `odrl_agent/web.py:499-754 (RunRegistry) @ e5b1bff`
  - `ServerSettings` / `SETTINGS` in-memory model endpoint overrides (never written to `os.environ`, never echoes `api_key`), `model_status`, `apply_model_settings` — `odrl_agent/web.py:783-866 (ServerSettings) @ e5b1bff`
  - `find_repo_root` (`odrl_agent/web.py:87-93 (find_repo_root) @ e5b1bff`) searches upward (up to 3 parents) for `ui/index.html`; `serve_ui` (`odrl_agent/web.py:868-883 (serve_ui) @ e5b1bff`) runs Uvicorn with `proxy_headers=False`, `access_log=False`, `log_level="warning"`.
- **CLI (`odrl-host`):** `odrl_agent/cli.py:791-827 (main) @ e5b1bff` dispatches 6 subcommands:
  - `run` — `odrl_agent/cli.py:65-198 (cmd_run) @ e5b1bff`
  - `optimize-prompts` — `odrl_agent/cli.py:239-315 (cmd_optimize_prompts) @ e5b1bff`
  - `serve` — `odrl_agent/cli.py:318-336 (cmd_serve) @ e5b1bff` (default `--port 8901 --bind 127.0.0.1`, delegates to `web.serve_ui`)
  - `chaos` — `odrl_agent/cli.py:339-374 (cmd_chaos) @ e5b1bff`
  - `diagnose` — `odrl_agent/cli.py:400-566 (cmd_diagnose) @ e5b1bff`
  - `replay` — `odrl_agent/cli.py:569-745 (cmd_replay) @ e5b1bff` (helper `_regress_golden` ends at line 788)
- **Persistence (SQLite query layer + immutable JSONL artifacts) (load-bearing):**
  - `odrl_agent/db.py:15-87 (SCHEMA_VERSION) @ e5b1bff`: SQLite `SCHEMA_VERSION = 1`; `_SCHEMA` defines tables `schema_version`, `runs`, `events`, `verdicts`, `patches`, `odrl_docs` (with `PRAGMA foreign_keys = ON` in `connect`, `odrl_agent/db.py:94-98 (connect) @ e5b1bff`).
  - `migrate` (`odrl_agent/db.py:101-109 (migrate) @ e5b1bff`), `insert_run` (`odrl_agent/db.py:112-222 (insert_run) @ e5b1bff`), `list_runs` (`odrl_agent/db.py:241-274 (list_runs) @ e5b1bff`), `get_run` (`odrl_agent/db.py:277-371 (get_run) @ e5b1bff`), `list_odrl_docs` (`odrl_agent/db.py:374-411 (list_odrl_docs) @ e5b1bff`).
  - Called by `odrl_agent/web.py:274-317 (_record_snapshot) @ e5b1bff`, `odrl_agent/web.py:441-467 (_db_conn) @ e5b1bff`, `odrl_agent/web.py:740-744 (RunRegistry) @ e5b1bff` against `<out_dir or root>/agentcrash.db`; trace JSONL lives in `traces/<run_id>.jsonl` and state snapshots in `reports/<run_id>.state.json` (`odrl_agent/web.py:159-161 (build_inline_run) @ e5b1bff`).
  - Additional table `nl2odrl_publications` is owned outside `db.py` by `odrl_agent/publish.py:38-50 (PUBLICATIONS_SQL) @ e5b1bff` and created lazily by `ensure_tables` (`odrl_agent/publish.py:66-67 (ensure_tables) @ e5b1bff`).
- **Publishing / HITL gate:** `odrl_agent/publish.py:1-291 @ e5b1bff`
  - `PublishError` (`odrl_agent/publish.py:55-63 (PublishError) @ e5b1bff`), `review_draft` (`odrl_agent/publish.py:140-182 (review_draft) @ e5b1bff`), `decide` (`odrl_agent/publish.py:185-258 (decide) @ e5b1bff`), `list_drafts` (`odrl_agent/publish.py:261-291 (list_drafts) @ e5b1bff`).
  - `decide` recomputes `PolicyIR.model_validate`, span grounding, `Grounder().ground`, `widening` (for `edit`), `compile_ir`, `validate_odrl`, and `analyze` (conflicts), then writes once per `run_key` (PK) to `nl2odrl_publications` and inserts the published doc into `odrl_docs` with `outcome="published"`.
  - Called from `odrl_agent/app.py:185 (run) @ e5b1bff`, `odrl_agent/app.py:244 (drafts) @ e5b1bff`, `odrl_agent/app.py:262-266 (publish) @ e5b1bff`.
- **Instrumentation (AgentCrash SDK wrapper):** `odrl_agent/instrument.py:1-117 @ e5b1bff`
  - Three boundary constants: `BOUNDARY_SOURCE = "read_source"`, `BOUNDARY_LLM = "llm"`, `BOUNDARY_STORE = "save_odrl"` (`odrl_agent/instrument.py:42-45 (BOUNDARIES) @ e5b1bff`).
  - `build_sdk` (`odrl_agent/instrument.py:51-63 (build_sdk) @ e5b1bff`) reads `NL2ODRL_ENV`, `NL2ODRL_AGENTCRASH` (`!= "0"`), `AGENTCRASH_ENDPOINT`, `AGENTCRASH_API_KEY`, `AGENTCRASH_SIGNING_KEY`.
  - `default_sdk` (`odrl_agent/instrument.py:66-72 (default_sdk) @ e5b1bff`) lazy thread-safe singleton; `chaos_sdk` (`odrl_agent/instrument.py:75-79 (chaos_sdk) @ e5b1bff`) forces `fault_injection=True, endpoint=None` and arms a schedule.
  - `finish` (`odrl_agent/instrument.py:82-110 (finish) @ e5b1bff`) pops events from `sdk.traces`, writes `<trace>.sdk.jsonl` sidecar, verifies chain with `verify_sdk_chain`, and exports OTel spans if `NL2ODRL_OTEL=1` (silently ignoring `ImportError`). `load_sidecar` (`odrl_agent/instrument.py:113-117 (load_sidecar) @ e5b1bff`) reads `<trace>.sdk.jsonl`.
  - Imported by `odrl_agent/pipeline.py:41-46,846` and `odrl_agent/chaos.py:26,93` (from `git grep`, files not read due to budget).
- **Observability (stdlib-only):** `odrl_agent/observability.py:1-163 @ e5b1bff`
  - `request_id` (`odrl_agent/observability.py:32-36 (request_id) @ e5b1bff`) validates `X-Request-ID` against `^[A-Za-z0-9._-]{8,64}$` or mints `uuid.uuid4().hex`.
  - `route_template` (`odrl_agent/observability.py:39-45 (route_template) @ e5b1bff`) collapses `/api/runs/{key}` and `/api/runs/{key}/events` (and non-`/api/` to `/static`) for low-cardinality labels.
  - `log_event` / `configure_logging` (`odrl_agent/observability.py:48-62 (log_event) @ e5b1bff`) emit sorted-key JSON lines to stderr on logger `nl2odrl.http`.
  - `Metrics` / global `METRICS` (`odrl_agent/observability.py:75-163 (Metrics) @ e5b1bff`): thread-safe counters/gauges/cumulative-bucket histograms rendered in Prometheus text format; pre-registers 12 `nl2odrl_*` metrics (`QUEUE_WAIT_P95_SLO_SECONDS = 5.0`), plus `app.py` registers `nl2odrl_drafts_decided_total` (`odrl_agent/app.py:48 @ e5b1bff`).
- **Container packaging & runtime wiring:**
  - `Dockerfile:1-30 @ e5b1bff`: builds `ui-react/` in Node 22 stage, copies `odrl_agent/`, `policies/`, `prompts/`, `schemas/`, `scenarios/`, `tests/fixtures/odrl_nl.yaml`, and built `ui/` into Python 3.12 image; `HEALTHCHECK` polls `http://127.0.0.1:8901/api/healthz`; `CMD ["odrl-host", "serve", "--port", "8901", "--bind", "0.0.0.0"]`.
  - `docker-compose.yml:1-36 @ e5b1bff`: exposes `8901:8901`, passes `LLAMA_*`, `NL2ODRL_*`, `AGENTCRASH_*` env vars, mounts `./agentcrash-data/agentcrash.db:/app/agentcrash.db`, `agentcrash-traces:/app/traces`, `agentcrash-reports:/app/reports`.

## How they use `schemas/`

`schemas/` contains **two distinct groups** of files (`git ls-tree --name-only e5b1bff schemas/`):

1. **ODRL 2.2 Semantic Web files — loaded directly at runtime (load-bearing):**
   - `schemas/odrl-2.2.ttl`, `schemas/odrl-2.2.jsonld`, `schemas/odrl-2.2-shapes.ttl`
   - `odrl_agent/odrl.py:41-46 (_repo_file) @ e5b1bff` locates `schemas/<name>` by walking up from `__file__`.
   - At module import:
     - `odrl_agent/odrl.py:49-50 @ e5b1bff` parses `schemas/odrl-2.2.ttl` into `_ONTOLOGY_GRAPH` (and asserts `VALID_TYPES = ("Set", "Offer", "Agreement")` are `rdfs:subClassOf odrl:Policy`, raising `ImportError` if missing at `odrl_agent/odrl.py:60-64 @ e5b1bff`).
     - `odrl_agent/odrl.py:99-105 (_load_context) @ e5b1bff` loads `schemas/odrl-2.2.jsonld` `["@context"]` into `LOCAL_CONTEXT` so JSON-LD is parsed offline (`odrl_agent/odrl.py:124-132 (jsonld_to_graph) @ e5b1bff`).
     - `odrl_agent/odrl.py:110-111 @ e5b1bff` parses `schemas/odrl-2.2-shapes.ttl` into `_FULL_SHAPES`, passed to `pyshacl.validate` in `validate_odrl` (`odrl_agent/odrl.py:135-170 (validate_odrl) @ e5b1bff`).
   - `odrl_agent/web.py:54-57,211 @ e5b1bff` calls `validate_odrl` in `summarize_saves`; `odrl_agent/publish.py:35,172 @ e5b1bff` calls `validate_odrl` in `review_draft` (blocking publish on failure).
   - `odrl_agent/reasoning.py:39` also points `_ONTOLOGY` at `schemas/odrl-2.2.ttl` (via `git grep`; file not opened).
   - `Dockerfile:21 @ e5b1bff` copies `schemas/` into `/app/schemas/`.
2. **Draft-07 JSON Schema contract files — NOT loaded by `odrl_agent/` runtime (load-bearing):**
   - `schemas/policy.json:1-42 @ e5b1bff` (`policy/v1`)
   - `schemas/policy-patch.json:1-13 @ e5b1bff` (`policy_patch/v1`)
   - `schemas/scenario.json:1-49 @ e5b1bff` (`scenario/v1`)
   - `schemas/env-state.json:1-20 @ e5b1bff` (`env_state/v1`, `ledger_hash` pattern `^sha256:[0-9a-f]{64}$`)
   - `schemas/trace-event.json:1-35 @ e5b1bff` (`trace/v1`, `event_id` pattern `^evt_[0-9a-f]{16}_[0-9]{4}$`, `outcome` enum)
   - None of `app.py`, `web.py`, `cli.py`, `db.py`, `publish.py`, `instrument.py`, or `observability.py` import `jsonschema` or load any `schemas/*.json` file.
   - Instead, runtime policy/patch/scenario/trace validation delegates to `agentcrash.*` (`validate_patch_data`, `load_patch_doc`, `load_policy`, `apply_patch`, `validate_run_inputs`, `load_trace_events`, `load_state_snapshot`) and Pydantic `PolicyIR.model_validate` (`odrl_agent/publish.py:152 (review_draft) @ e5b1bff`).
   - `odrl_agent/strict.py:16,52,64-67` accepts an optional `envelope_schema` dict for `jsonschema.validate`, and `git grep` shows `odrl_agent/pipeline.py:925` calls `strict_validate` without loading `schemas/trace-event.json` in this repo's `odrl_agent/`. The `schemas/*.json` files are loaded by tests (`tests/test_schemas.py:9,116,121`, `tests/test_run.py:80,82`, `tests/test_scenarios_odrl.py:35,175`, via `git grep`).
   - Note: `odrl_agent/app.py:71 (create_app) @ e5b1bff` docstring mentions `schemas/` alongside `scenarios/` and `policies/`, though `app.py` itself never reads `app.state.root / "schemas"`.

## Two-pattern observations (unranked)

- **Two persistence layers for run evidence:** immutable JSONL trace files (`traces/<run_id>.jsonl`, state in `reports/<run_id>.state.json`) plus `<trace>.sdk.jsonl` sidecar (`odrl_agent/instrument.py:93-97 (finish) @ e5b1bff`), alongside the SQLite query database (`agentcrash.db`, `odrl_agent/db.py:17-87 (_SCHEMA) @ e5b1bff`, `odrl_agent/publish.py:38-50 (PUBLICATIONS_SQL) @ e5b1bff`).
- **Two schema mechanisms in `odrl_agent/`:** `schemas/odrl-2.2.{ttl,jsonld}` and `schemas/odrl-2.2-shapes.ttl` parsed via `rdflib`/`pyshacl`, vs Pydantic `PolicyIR` (`odrl_agent/publish.py:34,152 @ e5b1bff`) and `agentcrash.*` validators; the five `schemas/*.json` files are referenced by tests rather than loaded in `odrl_agent/`.
- **Two SQL table definition sites:** `odrl_agent/db.py:17-87 (_SCHEMA) @ e5b1bff` (migrated by `db.migrate`) vs `odrl_agent/publish.py:38-50 (PUBLICATIONS_SQL) @ e5b1bff` (created lazily by `publish.ensure_tables`).

## Checks / rejections on the path

- `odrl_agent/app.py:115-122 (json_body) @ e5b1bff`: rejects empty or `> 65536` byte bodies (400 `E_CONFIG`), non-UTF-8/invalid JSON (400 `E_CONFIG`).
- `odrl_agent/app.py:124-128 (own_snapshot) @ e5b1bff`: rejects unknown `run_key` (404 `E_CONFIG`).
- `odrl_agent/app.py:162-166 (convert) @ e5b1bff` + `odrl_agent/web.py:594-621 (RunRegistry) @ e5b1bff`: rejects new conversions when `active >= workers` and `len(queue) >= queue_depth` (429 `E_BUSY` + `Retry-After`).
- `odrl_agent/app.py:253-257 (publish) @ e5b1bff`: rejects non-dict body (400 `E_CONFIG`) or runs still `running`/`queued` (409 `E_STATE`).
- `odrl_agent/app.py:303-306 (unknown) @ e5b1bff`: rejects unknown `/api/*` routes (404 `E_CONFIG`).
- `odrl_agent/web.py:102-120 (validate_convert) @ e5b1bff`: rejects non-dict body, empty/non-str `nl_text`, `len(nl_text) > 4000`, `policy_variant` not in `("naive", "fixed")`, `seed` not int (or bool) in `0..2**31-1`, `max_steps` not int (or bool) in `1..24`.
- `odrl_agent/web.py:837-866 (apply_model_settings) @ e5b1bff`: rejects non-dict body, empty/non-str `base_url` or scheme not `http://`/`https://` or rejected by `validate_base_url` (SSRF guard), empty/non-str `api_key`, non-numeric/bool/out-of-range `timeout_s` (`1..600`) or `max_tokens` (`1..128000`).
- `odrl_agent/publish.py:149-157 (review_draft) @ e5b1bff`: returns invalid review if IR missing; raises `PublishError(400, "E_SCHEMA")` if `PolicyIR.model_validate(raw_ir)` fails.
- `odrl_agent/publish.py:195-224 (decide) @ e5b1bff`: rejects `decision` not in `("approve", "edit", "reject")` (400), blank or `> 2000` char `reason` (400), `edit` without dict `ir` (400), non-`edit` with `ir` (400), missing draft (409 `E_STATE`), `auto_publish` draft (409 `E_STATE`), already-decided `run_key` (409 `E_DECIDED`, also on IntegrityError at lines 249-253), any SHACL/compile/conflict/no-doc blocking errors (422 `E_BLOCKED`).
- `odrl_agent/odrl.py:60-64 @ e5b1bff`: raises `ImportError` if `Set`/`Offer`/`Agreement` missing from `odrl-2.2.ttl`.
- `odrl_agent/odrl.py:114-121 (_localize_context) @ e5b1bff`: raises `ValueError` for any remote `@context` string other than `http://www.w3.org/ns/odrl.jsonld`.
- `odrl_agent/odrl.py:142-161 (validate_odrl) @ e5b1bff`: returns `(False, errors)` (never raises) for non-dict doc, wrong `@context`, JSON-LD parse error, missing valid policy type, or pySHACL violations (`allow_warnings=False`).
- `odrl_agent/cli.py:329-335 (cmd_serve) @ e5b1bff`: exits `EXIT_USAGE` if `ui/index.html` not found; `odrl_agent/cli.py:255-282 (cmd_optimize_prompts) @ e5b1bff`: rejects `--max-live-calls < 1` or missing `LLAMA_API_KEY`/`LLAMA_BASE_URL`; `odrl_agent/cli.py:425-458,520-542 (cmd_diagnose) @ e5b1bff`: rejects `--max-rules < 1`, missing trace/state, corrupt trace/state, invalid patch (`validate_patch_data`/`apply_patch`), patch exceeding `--max-rules`, or read-only input mutation; `odrl_agent/cli.py:597-652 (cmd_replay) @ e5b1bff`: requires exactly one of `--policy`/`--patch`, rejects missing/corrupt trace or state, invalid policy/patch, or scenario without invariants.

## Searched for and did not find

- `git grep -n -E "trace-event|env-state|policy-patch|policy\.json|scenario\.json|envelope_schema|schema" e5b1bff6458b3718b259c79682457ba5fe239d99 -- odrl_agent/`: found **zero** references to any of the five `schemas/*.json` filenames anywhere inside `odrl_agent/`.
- `git grep -n -E "jsonschema|SCHEMA_DIR|schema_dir|policy\.json|policy-patch\.json|scenario\.json|env-state\.json|trace-event\.json|Draft.*Validator|validate\(" e5b1bff6458b3718b259c79682457ba5fe239d99 -- . ':(exclude)_bmad/' ':(exclude)_bmad-output/' ':(exclude)docs/' ':(exclude).ua/' ':(exclude).archify/'`: in `odrl_agent/`, `jsonschema` is imported only in `odrl_agent/strict.py:16`.
- `git grep -n -E "schemas/" e5b1bff6458b3718b259c79682457ba5fe239d99 -- . ':(exclude)_bmad/' ':(exclude)_bmad-output/' ':(exclude)docs/' ':(exclude).ua/' ':(exclude).archify/'`: in `odrl_agent/`, only docstrings/comments in `app.py`, `ir.py`, `odrl.py`, `reasoning.py` mention `schemas/` (plus `odrl.py` and `reasoning.py` loading `odrl-2.2*` files).
- **Left unread due to 15/15 file budget:** `odrl_agent/reasoning.py`, `odrl_agent/strict.py`, `odrl_agent/pipeline.py`, `odrl_agent/chaos.py`, and test files (`tests/test_schemas.py`, `tests/test_run.py`, `tests/test_scenarios_odrl.py`). Only their `git grep` matches were observed.
