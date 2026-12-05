# Testing strategy

| Layer | Tool | What it covers |
|---|---|---|
| Unit | pytest, Vitest | agents, gate, templates, ledger, scheduler, model client, reducers, panels |
| Integration | FastAPI `TestClient` | upload to receipt through all seven agents with a scripted model and detector; ownership; replanning; village plan |
| Contract | jsonschema, ajv | every event envelope on both sides |
| Truthfulness | `eval/planted_test.py`, `eval/ablation.py` | 20 planted false claims against the gate (20 caught with the gate, 0 without) |
| Concurrency | `tests_py/test_ledger_threads.py`, `tools/benchmark.py` | ledger under 16 threads; real uvicorn under parallel reads |
| Accessibility | axe-core, eslint-plugin-jsx-a11y | village planner, run panels, cover page (2D), in jsdom |
| Browser end-to-end | Playwright (Chromium) against the real backend on a throwaway store and the production build | 13 tests: the strict CSP is present and never violated, axe-core with colour contrast on every page (game and analysis pages included), keyboard-only sign-in, focus visibility, page titles, reflow at 320 px, high-contrast modes (`frontend/e2e/a11y.spec.ts`) |
| Manual browser | built-in browser | live run on a real test screenshot with two-corner taps, run page, village planner |

## Commands
```powershell
python -m pytest tests_py --cov=app --cov=agents --cov=core --cov=kb --cov=sim --cov=vision
ruff check .
npm --prefix frontend run lint
npm --prefix frontend run coverage
npm --prefix frontend run build
npm --prefix frontend run e2e        # first time: npx --prefix frontend playwright install chromium
python tools/benchmark.py
```
Both coverage gates fail below 98% lines. Excluded files are listed in `.coveragerc` and `frontend/vite.config.ts`
(offline training scripts, the two WebGL scenes, bootstrap shims).

## Not covered
- The browser suite covers accessibility and keyboard use; a full live analysis (upload to receipt) is covered by the API tests, not in the browser.
- No test against a real language model.
- WebGL scenes are checked by eye only.
- No load test beyond 16 parallel readers; no soak test; frontend frame rate not measured.
