## Digest — How `ui/` and `ui-react/` communicate with the backend, and what touches the HTTP routes they consume

Commit: `e5b1bff6458b3718b259c79682457ba5fe239d99` (`e5b1bff`) · File budget: 15/15 read (excluded: `_bmad/`, `_bmad-output/`, `docs/`, `.ua/`, `.archify/`).

### 1. Relationship between `ui-react/` and `ui/` (build and serving)
- **[load-bearing]** `ui-react/` is the React/TypeScript source; Vite compiles it directly into `ui/` (`outDir: '../ui'`, `emptyOutDir: true`, `base: './'`) — `ui-react/vite.config.ts:5-10 (defineConfig) @ e5b1bff`, `ui-react/package.json:6-11 (scripts) @ e5b1bff`.
- **[load-bearing]** In the committed tree at `e5b1bff`, `ui/` contains only `ui/index.html`, which loads `./assets/index-BvBUxd62.js` and `./assets/index-BdOa6nQD.css` (`ui/index.html:10-11 (head) @ e5b1bff`); `/ui/assets/` is gitignored (`.gitignore:20 @ e5b1bff`).
- In development, Vite runs on port `5173` and proxies `/api` to `http://localhost:8901` — `ui-react/vite.config.ts:9 (defineConfig) @ e5b1bff`.
- In production/Docker/CI:
  - CI job `studio` runs `npm ci --no-audit --no-fund && npm run build` inside `ui-react/`, and job `image` runs `docker build -t nl2odrl-studio:ci .` — `.github/workflows/ci.yml:41-61 (studio, image) @ e5b1bff`.
  - `Dockerfile` builds `ui-react/` into `/build/ui` (stage `ui`), copies `/build/ui/` to `ui/`, and launches `odrl-host serve --port 8901 --bind 0.0.0.0` — `Dockerfile:4-10,25,30 @ e5b1bff`.
- Backend static serving call chain:
  - `odrl_agent/cli.py:318-336 (cmd_serve) @ e5b1bff` — calls `find_repo_root()`; exits with `EXIT_USAGE` and stderr `E_CONFIG: ui/index.html not found` if `None`; otherwise calls `serve_ui(args.port, args.bind, root / "ui")`.
  - `odrl_agent/web.py:87-93 (find_repo_root) @ e5b1bff` — searches `start` (default `Path.cwd()`) and up to 3 parent directories for `ui/index.html`.
  - `odrl_agent/web.py:868-883 (serve_ui) @ e5b1bff` — derives `root = ui_dir.parent`, calls `create_app(root, ui_dir=ui_dir)`, and starts `uvicorn.run(app, host=bind, port=port, log_level="warning", access_log=False, proxy_headers=False)`.
  - `odrl_agent/app.py:308-309 (create_app) @ e5b1bff` — mounts `StaticFiles(directory=str(ui_dir), html=True)` at `/` only when `ui_dir is not None and ui_dir.is_dir()`.
- `ui/` has no separate API client code of its own; `ui/index.html` only loads the compiled bundle from `ui-react/` (`ui/index.html:10-14 @ e5b1bff`, `ui-react/src/main.tsx:6-10 (createRoot) @ e5b1bff`).

### 2. How `ui-react/` communicates with the backend
- **[load-bearing]** All HTTP calls go through relative same-origin `/api/*` paths in `ui-react/src/api.ts`:
  - `json<T>` calls `fetch(url, { ...init, credentials: 'same-origin', headers: { Accept: 'application/json', ...(init?.headers) } })`, parses JSON (falling back to `{}` on parse error), and throws `ApiError` when `!r.ok` — `ui-react/src/api.ts:37-47 (ApiError), 51-64 (json) @ e5b1bff`.
  - `post` sets `method: 'POST'`, `Content-Type: application/json`, and `JSON.stringify(body)` — `ui-react/src/api.ts:65 (post) @ e5b1bff`.
- **[load-bearing]** Live run progress uses two patterns in `followRun` (unranked):
  - **SSE (`EventSource`)**: opens `new EventSource('/api/runs/${encodeURIComponent(runKey)}/events', { withCredentials: true })`; updates progress on `status` and `trace`, calls `api.run(runKey)` on `end`, and switches to `poll()` on `timeout` or `onerror` — `ui-react/src/api.ts:86,97-108 (followRun) @ e5b1bff`.
  - **Polling (`poll`)**: runs immediately when `typeof EventSource === 'undefined'` or as fallback; calls `api.run(runKey)` up to 600 times with a 1000 ms delay until `status` is neither `'running'` nor `'queued'` — `ui-react/src/api.ts:87-96 (followRun) @ e5b1bff`.
- Routes consumed by `api` / `followRun` and their UI call sites:
  - `POST /api/convert` — `ui-react/src/api.ts:68-70 (api) @ e5b1bff` sends hardcoded `{ nl_text, policy_variant: 'fixed', seed: 42, max_steps: 12 }`; called by `ui-react/src/App.tsx:136 (ConvertView) @ e5b1bff`.
  - `GET /api/runs/{run_key}/events` — `ui-react/src/api.ts:101 (followRun) @ e5b1bff`; triggered by `ui-react/src/App.tsx:138 (ConvertView) @ e5b1bff`.
  - `GET /api/runs/{run_key}` — `ui-react/src/api.ts:71 (api) @ e5b1bff`; called by `followRun` (`ui-react/src/api.ts:89,94,105 (followRun) @ e5b1bff`) and `ui-react/src/App.tsx:197 (RunView) @ e5b1bff`.
  - `GET /api/runs?limit=${limit}` (default `100`) — `ui-react/src/api.ts:72 (api) @ e5b1bff`; called by `ui-react/src/App.tsx:190 (RunView) @ e5b1bff`.
  - `GET /api/odrl${q}` — `ui-react/src/api.ts:73 (api) @ e5b1bff`; called by `ui-react/src/App.tsx:49-50 (PoliciesView) @ e5b1bff` with `?scenario=${encodeURIComponent(scenario)}&valid=${valid}&attacker=${attacker}`.
  - `GET /api/drafts` (`?include_decided=1` supported by client helper) — `ui-react/src/api.ts:74 (api) @ e5b1bff`; called by `ui-react/src/App.tsx:299 (ReviewView) @ e5b1bff` with no arguments (`includeDecided` defaults to `false`).
  - `POST /api/runs/{run_key}/publish` — `ui-react/src/api.ts:75-77 (api) @ e5b1bff`; called by `ui-react/src/App.tsx:319 (ReviewView) @ e5b1bff` with `{ decision, reason: reason.trim(), ...(decision === 'edit' ? { ir } : {}) }`.
  - `GET /api/settings` — `ui-react/src/api.ts:78 (api) @ e5b1bff`; called on mount by `ui-react/src/App.tsx:392 (App) @ e5b1bff` (opens setup dialog when `!settings.configured` at line 395).
  - `POST /api/settings` — `ui-react/src/api.ts:79 (api) @ e5b1bff`; called by `ui-react/src/App.tsx:103 (ModelSetupDialog) @ e5b1bff` with `{ base_url, api_key }` (trimmed).
- Backend routes defined in `odrl_agent/app.py` that `ui-react/` does **not** call:
  - `GET /api/healthz` — `odrl_agent/app.py:131-134 (create_app) @ e5b1bff`
  - `GET /api/usage` — `odrl_agent/app.py:289-295 (create_app) @ e5b1bff`
  - `GET /api/metrics` — `odrl_agent/app.py:297-301 (create_app) @ e5b1bff`
  - Catch-all `GET|POST|PUT|PATCH|DELETE /api/{rest:path}` — `odrl_agent/app.py:303-306 (create_app) @ e5b1bff`

### 3. Validation, rejection, and error paths on the consumed routes
- Client-side:
  - Non-OK HTTP response -> throws `ApiError(b.hint || 'request failed ('+status+')', r.status, b.error || 'E_HTTP', b.detail)` — `ui-react/src/api.ts:59-62 (json) @ e5b1bff`.
  - Invalid JSON in edited IR -> sets error state and returns before calling `api.publish` — `ui-react/src/App.tsx:316-318 (ReviewView) @ e5b1bff`.
  - `ApiError.detail.blocking` array rendered in alert list on publish failure — `ui-react/src/App.tsx:324-326 (ReviewView) @ e5b1bff`.
  - Disabled submit guards for blank inputs — `ui-react/src/App.tsx:118 (ModelSetupDialog), 157 (ConvertView), 372-375 (ReviewView) @ e5b1bff`.
- Server-side (`odrl_agent/app.py` & `odrl_agent/web.py`):
  - `json_body` rejects empty body, body > `MAX_BODY` (`65536` bytes), or invalid UTF-8/JSON -> HTTP 400 `E_CONFIG` — `odrl_agent/app.py:47,115-122 (create_app) @ e5b1bff`.
  - `own_snapshot` rejects unknown `run_key` -> HTTP 404 `E_CONFIG` — `odrl_agent/app.py:124-128 (create_app) @ e5b1bff`.
  - `POST /api/settings` catches `web.ConvertError` -> HTTP 400 `E_CONFIG` (`odrl_agent/app.py:141-147 (create_app) @ e5b1bff`). `apply_model_settings` rejects non-dict body, empty/non-string `base_url`, `base_url` not starting with `http://`/`https://`, `UnsafeBaseUrlError` from `validate_base_url`, empty/non-string `api_key`, and bool/non-numeric/out-of-range `timeout_s` (`1..600`) or `max_tokens` (`1..128000`) — `odrl_agent/web.py:837-866 (apply_model_settings) @ e5b1bff`.
  - `POST /api/convert` catches `web.ConvertError` -> HTTP 400 `E_CONFIG`, and `web.BusyError` -> HTTP 429 `E_BUSY` with `Retry-After` header and `detail.retry_after` (`odrl_agent/app.py:150-166 (create_app) @ e5b1bff`). `validate_convert` rejects non-dict body, blank/non-string `nl_text`, `len(nl_text) > 4000`, `policy_variant` not in `("naive", "fixed")`, bool/non-int/out-of-range `seed` (`0..2^31-1`), and bool/non-int/out-of-range `max_steps` (`1..24`) — `odrl_agent/web.py:71,102-119 (validate_convert) @ e5b1bff`.
  - `GET /api/runs/{run_key}/events` validates `run_key` via `own_snapshot`; emits `timeout` frame and closes after `SSE_MAX_SECONDS` (`600.0`), emits `: keep-alive` after `SSE_HEARTBEAT_SECONDS` (`15.0`), returns on `request.is_disconnected()`, polls every `SSE_POLL_SECONDS` (`0.25`) — `odrl_agent/app.py:190-231 (create_app) @ e5b1bff`, `odrl_agent/web.py:79-81 @ e5b1bff`.
  - `POST /api/runs/{run_key}/publish` rejects non-dict body (400 `E_CONFIG`), `running`/`queued` run (409 `E_STATE`), and translates `publish_module.PublishError` to `ApiError(exc.status, exc.code, exc.hint, detail=exc.detail)` — `odrl_agent/app.py:250-277 (create_app) @ e5b1bff`.
  - Catch-all `/api/{rest:path}` rejects unknown API routes (GET/POST/PUT/PATCH/DELETE) -> HTTP 404 `E_CONFIG` — `odrl_agent/app.py:303-306 (create_app) @ e5b1bff`.
  - Middleware `_observe` sets/propagates `X-Request-ID` on every response, emits one JSON `http_request` log line, and records Prometheus counters/histograms using `request.scope["route"].path` or fallback `route_template(request.url.path)` — `odrl_agent/app.py:92-113 (create_app) @ e5b1bff`.

### 4. Exhaustive `what touches` call sites for `/api/` routes (excluding `_bmad/`, `_bmad-output/`, `docs/`, `.ua/`, `.archify/`)
Source: `git grep -n -E "/api/" e5b1bff6458b3718b259c79682457ba5fe239d99` (plus `-p` on `tests/`).

**Route definitions & middleware (backend)**
- `odrl_agent/app.py:131,137,141,150,168,177,190,234,250,280,289,297,303 (create_app) @ e5b1bff` — registers all `/api/*` FastAPI handlers and catch-all.
- `odrl_agent/observability.py:21,42-43 (_RUN_PATH, route_template) @ e5b1bff` — regex collapses `/api/runs/{key}` and `/api/runs/{key}/events` for low-cardinality metric labels. (Note: `_RUN_PATH` does **not** match `/api/runs/{key}/publish`; when `route` is absent from scope, `route_template` returns the raw path.)

**UI client (`ui-react/`)**
- `ui-react/src/api.ts:69,71-74,76,78-79 (api) @ e5b1bff` — `fetch` wrappers for `/api/convert`, `/api/runs/{key}`, `/api/runs?limit=`, `/api/odrl`, `/api/drafts`, `/api/runs/{key}/publish`, `/api/settings` (GET/POST).
- `ui-react/src/api.ts:101 (followRun) @ e5b1bff` — `EventSource` stream for `/api/runs/{key}/events`.

**Container / infra healthchecks**
- `Dockerfile:29 @ e5b1bff` — `HEALTHCHECK` calls `urllib.request.urlopen('http://127.0.0.1:8901/api/healthz', timeout=4)`.
- `docker-compose.yml:30 @ e5b1bff` — `healthcheck` calls `urllib.request.urlopen('http://127.0.0.1:8901/api/healthz', timeout=4)`.
- `docker-compose.yml:8 @ e5b1bff` — comment noting runtime override via `POST /api/settings`.

**Tests**
- `tests/test_publish.py`:
  - `:24 (_held_run) @ e5b1bff` — `POST /api/convert`
  - `:34 (_decide) @ e5b1bff` — `POST /api/runs/{rk}/publish`
  - `:39,41,55,56,58,60 (test_ungrounded_draft_is_queued_then_approved_once) @ e5b1bff` — `GET /api/runs/{rk}`, `GET /api/drafts`, `GET /api/drafts?include_decided=1`, `GET /api/odrl`
  - `:65 (test_conflicting_draft_cannot_be_approved_only_fixed_by_edit) @ e5b1bff` — `GET /api/runs/{rk}`
  - `:96 (test_reject_publishes_nothing) @ e5b1bff` — `GET /api/odrl`
- `tests/test_service.py`:
  - `:104-105 (test_route_template_bounds_label_cardinality) @ e5b1bff` — calls `route_template` on `/api/runs/abc-1` and `/api/runs/abc-1/events`
  - `:176,179 (test_http_429_carries_retry_after_and_request_id) @ e5b1bff` — `POST /api/convert` (first with `X-Request-ID`)
  - `:188,190 (test_http_sse_streams_status_then_end) @ e5b1bff` — `POST /api/convert`, streamed `GET /api/runs/{run_key}/events`
  - `:201 (test_http_sse_unknown_run_is_404) @ e5b1bff` — `GET /api/runs/nope-1/events`
  - `:207-208,212 (test_http_metrics_endpoint) @ e5b1bff` — `POST /api/convert`, `GET /api/metrics`, asserts metric label `route="/api/convert"`
- `tests/test_web_http.py`:
  - `:26,36,41,43,46 (test_http_convert_roundtrip) @ e5b1bff` — `POST /api/convert`, `GET /api/runs/{run_key}`, `GET /api/runs`, `GET /api/odrl?valid=true`, `GET /api/usage`
  - `:52 (test_request_id_reaches_the_trace) @ e5b1bff` — `POST /api/convert` with `X-Request-ID`
  - `:66-69 (test_endpoints_are_open_without_keys) @ e5b1bff` — `GET /api/settings`, `GET /api/runs`, `GET /api/healthz`, `GET /api/nope`
  - `:74-77 (test_bad_bodies_are_400) @ e5b1bff` — `POST /api/convert` (empty, non-JSON, 70000 bytes, empty `nl_text`)
  - `:83 (test_openapi_schema_is_generated) @ e5b1bff` — asserts OpenAPI schema contains `/api/convert`, `/api/runs/{run_key}/publish`, `/api/drafts`, `/api/settings`

*(Documentation mentions also appeared in `README.md:214-215,248-250,256-258` and `odrl_agent/app.py:3-4,9-16` docstrings; not counted as call sites.)*

### 5. What I looked for and did not find
- `git grep -n -E "CORSMiddleware|add_middleware|X-Request-ID|withCredentials|credentials:" e5b1bff6458b3718b259c79682457ba5fe239d99 -- ui-react/src/ odrl_agent/ ':(exclude)_bmad/' ':(exclude)_bmad-output/' ':(exclude)docs/' ':(exclude).ua/' ':(exclude).archify/'` — **no** `CORSMiddleware` or custom `add_middleware` calls in `odrl_agent/`; **no** `X-Request-ID` header sent by `ui-react/src/`.
- `git ls-tree -r --name-only e5b1bff6458b3718b259c79682457ba5fe239d99 -- ui/ ui-react/` — **no** `ui/assets/` JS/CSS artifacts in the commit (ignored via `.gitignore:20`).
- `git grep -n -E "fetch\(|EventSource|XMLHttpRequest|WebSocket|urllib\.request|httpx|requests\." e5b1bff6458b3718b259c79682457ba5fe239d99 -- ui/ ui-react/src/ odrl_agent/ ':(exclude)_bmad/' ':(exclude)_bmad-output/' ':(exclude)docs/' ':(exclude).ua/' ':(exclude).archify/'` — **no** `WebSocket`, `XMLHttpRequest`, or `requests.` usage; `ui-react/src/` uses only `fetch` and `EventSource` (all in `api.ts`).
- No callers of `GET /api/usage`, `GET /api/metrics`, or `GET /api/healthz` exist inside `ui/` or `ui-react/src/`. No callers pass `includeDecided=true` to `api.drafts()` in `ui-react/src/App.tsx`.
- **Budget note:** 15/15 files read. Test files and `odrl_agent/publish.py` were not opened directly; test call sites above come from `git grep -n -p`. `odrl_agent/web.py` lines 120–773 were outside the truncated preview and not inspected.
