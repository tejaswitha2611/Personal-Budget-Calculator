# Test evidence — empty reset revision

- Original core regression suite: 20 passing tests.
- Public-demo backend suite: 11 passing tests, including original coverage and
  clearing all tables, retaining the empty snapshot across a fresh server
  instance, entering new transactions, optionally loading samples again,
  recovering an invalid snapshot, and not touching the private local database.
- JavaScript syntax: node --check passed.
- Frontend integration: both reset buttons and cancel behavior, zero-value
  dashboard rendering, simulated page reload, and entry after reset passed
  using the actual app.js and a DOM stub against a locally running Flask server.
- A real browser verified the previous deployment before this revision; a live
  browser test of the new revision requires committing to GitHub and redeploying.
