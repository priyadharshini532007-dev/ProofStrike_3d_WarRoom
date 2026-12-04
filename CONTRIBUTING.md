# Contributing

1. Install: `pip install -r requirements.txt` and `npm --prefix frontend ci`
2. Enable hooks: `pip install pre-commit && pre-commit install`
3. Run checks before pushing:
   - `python -m pytest tests_py -q`
   - `npm --prefix frontend test -- --run`
   - `python tools/forbidden_scan.py`
4. Rules: stay read-only, never commit `.env`, never add game assets, keep every statement a typed claim that cites facts.
