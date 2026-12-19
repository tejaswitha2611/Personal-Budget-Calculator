# Test evidence

- Original core regression suite: 20 passing tests.
- Vercel public-demo backend suite: 8 passing tests (fictional seed, forecasts,
  tamper protection, route validation, isolated visitors, simulated cold start,
  CSV/SQLite downloads, goals/budgets/recurring/CSV operations, missing config,
  and failed mutation preserving prior state).
- JavaScript syntax: node --check passed.
- Python syntax and imports: checked via the test suite.
- Full browser smoke test: attempted, but the installed Chromium launcher had
  no browser executable. Browser test and live Vercel deployment remain to be
  performed using the checklist in VERCEL_SETUP.md.
