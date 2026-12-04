# Contributing

1. Install: `pip install -r requirements.txt` and `npm --prefix frontend ci`
2. Enable hooks: `pip install pre-commit && pre-commit install`
3. Run checks before pushing:
   - `ruff check .` and `npm --prefix frontend run lint`
   - `python -m pytest tests_py --cov` (fails below 98 % line coverage)
   - `npm --prefix frontend run coverage` (fails below 98 % line coverage)
   - `python tools/forbidden_scan.py`
   - or all of them with timings: `python tools/run_all_checks.py`
4. Rules: stay read-only, never commit `.env`, never add game assets, keep every statement a typed claim that cites facts.
