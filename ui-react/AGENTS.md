<!-- bmad:context -->
<!-- Verified 2026-12-20 against e5b1bff. Managed by bmad-project-context; edits inside this block are replaced on refresh. Keep anything you want preserved outside the markers. -->

## ui-react

React 19 / TypeScript / Vite 8 frontend for NL2ODRL Studio. Parent instructions live in `../AGENTS.md`.

## Policy

- Never edit `../ui/` directly — Vite builds `ui-react/` straight into `../ui` with `emptyOutDir: true` and `base: './'` (`vite.config.ts`). Keep `../ui/index.html` tracked; `../ui/assets/` is gitignored.

## Running and verifying

- Run `npm run build` (`tsc -b && vite build`) to typecheck and emit `../ui/` — CI (`.github/workflows/ci.yml`, Node 22) runs this only, not `npm run lint`.
- Run `npm run lint` (`oxlint`, configured in `.oxlintrc.json`) locally; no JS unit or E2E test runner is configured.
- Local dev server (`npm run dev`) runs on port `5173` and proxies `/api` to `http://localhost:8901`.

## Conventions that differ from defaults

- Route all backend requests through `src/api.ts` using relative same-origin `/api/*` paths (`fetch` with `credentials: 'same-origin'`, `EventSource` with `withCredentials: true`). No `CORSMiddleware` or client-sent `X-Request-ID` header exists.
- `followRun` (`src/api.ts`) streams `GET /api/runs/{run_key}/events` over SSE and falls back to polling `GET /api/runs/{run_key}` (up to 600 × 1s) when `EventSource` is unavailable, times out, or errors.

## Known pitfalls

- `api.convert` (`src/api.ts`) hardcodes `policy_variant: 'fixed'`, `seed: 42`, and `max_steps: 12` — backend schema changes affecting those defaults need updates here.
- `GET /api/healthz`, `GET /api/usage`, and `GET /api/metrics` exist on the backend but are not consumed by `ui-react/`; `api.drafts()` supports `includeDecided`, though `src/App.tsx` currently always uses default `false`.

<!-- /bmad:context -->
