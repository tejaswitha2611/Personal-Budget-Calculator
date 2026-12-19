# Budgetly Pro — Vercel portfolio edition

A local-first full-stack portfolio project built with Flask, SQLite and vanilla JavaScript. Budgetly Pro extends the original calculator with adaptive categorization, recurring schedules, evaluated forecasting, comparison analytics, CSV import and complete database backups.

## Deploy a public portfolio demo on Vercel

Read [VERCEL_SETUP.md](VERCEL_SETUP.md) first. This edition has a dedicated
public entrypoint (`app:app`) with fictional sample data, and keeps the
original private local entrypoint (`python app.py`). The demo is deliberately
not a multi-user personal finance service. No personal database should be
uploaded and visitors should only enter fictional records.

The public backend runs the original Flask/SQLite business logic using
a new temporary database for every request. Each tab supplies its own
HMAC-signed database snapshot stored in sessionStorage. The signing key
must be configured as a Vercel environment variable. The snapshot is
signed, not encrypted, and only intended for fictional data. Reloads
retain data within the tab; closing the tab or rotating the key can reset
it. No external database service is needed. There is a 512 KiB database
size limit and a Reset demo button that clears the tab to an empty dashboard. Use Load demo data to bring back fictional examples. CSV and SQLite exports remain
available. Vercel's actual deployment has not been verified in this package.

## Run on Windows in VS Code (private local version)

1. Extract the ZIP and open the **Budgetly-Vercel** folder using **File → Open Folder**.
2. Open **Terminal → New Terminal**. Python 3.10+ is recommended.
3. Run the following commands independently:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

4. Visit **http://127.0.0.1:5000**. Keep the terminal running; Ctrl+C stops the server.
5. Optionally, click **Load demo data** in a new empty workspace. It creates 12 prior months and the current month's fictional transactions, budgets, savings goals and example schedules.

You can also double-click `run.bat` to set up and launch the app. If your system only recognizes `py`, replace the first two Python commands with `py --version` and `py -m venv .venv`. The first installation needs Internet access. The dashboard itself needs no external API, CDN or Internet connection.

### Mac / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

### Upgrading from Budgetly v1 without losing data

- Keep the v1 folder and stop its server.
- In the new extracted folder, create `instance` if it doesn't exist yet.
- Copy (not move) the old folder's `instance/budget.db` file into the new `instance/` directory **before** opening the new app. If the new folder already has a database, back it up before replacing it.
- Start Budgetly Pro. SQLite creates the new recurring and category-memory tables without overwriting the original transactions, budgets or goals.
- Your original folder remains a fallback; this is a separate download, not an in-place change.

## Features

| Module | What it does |
|---|---|
| Dashboard | Monthly cash balance, savings rate, category spending, six-month charts, budget alerts and due-schedule summary. |
| Transaction management | Add, edit and delete income/expenses; search and filter by type, category and date range. |
| Adaptive categorization | Remembers an explicitly selected category for the same normalized description and transaction type. Auto uses this rule first, then keyword matches; new descriptions are not learned automatically. |
| Monthly budgets | Set per-category limits; show progress, 80% threshold and overspending. |
| Savings goals | Track target, deadline and manually entered savings progress. Goal progress is separate from transaction totals. |
| Recurring transactions | Add weekly or monthly schedules and pause/edit/delete them. Click **Post due entries** to record occurrences through today. Each rule/date is posted at most once by a unique history key. Monthly rules use their original day, clamped to month-end when needed. Posting creates local records only; it does not make real payments. |
| Analytics | Month-over-month category changes and income/expense totals, trend tables, expense shares, and historical-average/linear-regression forecasting with model comparison. |
| CSV import | Download a template, choose a CSV, preview validity and duplicate counts, then explicitly import valid rows. The batch is all-or-nothing if any row is invalid. Exact duplicates are skipped, even if deliberately repeated. |
| CSV export | Export the selected month's full transactions in INR. User text beginning with spreadsheet formula characters is prefixed to prevent spreadsheet formula execution. |
| SQLite backup | Download an online snapshot containing all records; restore manually with the server stopped. |

## Forecast methodology

The advanced forecast uses up to 12 consecutive **completed, recorded** preceding months. Missing records break the contiguous history; they are not treated as zero. The selected month never enters its own training data. Future selections beyond the current month extrapolate from history available through the preceding completed month.

Three candidate models:

1. Last observed month (persistence baseline).
2. Three-month moving average, or average of available months when fewer than three exist.
3. Ordinary least-squares linear trend, clamped to zero for negative predictions.

With at least four months, models can be compared over shared one-step chronological holdouts: train on the first three, predict the next, expand the training window and repeat. Mean absolute error is the mean absolute difference between the actual and predicted expenses, expressed in INR. With at least six months, choose the method with the smallest backtest MAE; before that, use the moving-average baseline. At least two consecutive months are needed to show any forecast. In-sample model selection scores are not independent generalization-test results. Multi-month predictions are extrapolations, not measured multi-step accuracy, and incomplete bookkeeping can distort the results.

The code in `analytics.py` implements ordinary least squares directly, with no large ML library required. This is an explainable statistical forecasting feature, not a neural network, AI chatbot or guaranteed expense prediction.

## CSV import format

Required columns (order is flexible):

```csv
Date,Description,Type,Category,Amount (INR)
2026-12-01,Monthly salary,income,Salary,50000.00
2026-12-02,Groceries,expense,Auto,1500.00
```

Use ISO dates, positive amounts, and either a valid category or `Auto`. Accepts up to 1 MB and 5,000 data rows. Exact matches on description, type, category, amount and date are skipped during both preview and commit. Preview does not alter the database. Import revalidates the complete file within a transaction; no valid subset is silently inserted when errors exist.

## Architecture

```text
Budgetly-Pro/
├── app.py                    Flask REST-style JSON endpoints and database layer
├── analytics.py              Forecast models and chronological backtest
├── requirements.txt          Minimal Python dependency
├── run.bat                  Windows startup helper
├── README.md                Documentation
├── .gitignore
├── templates/
│   └── index.html           Responsive dashboard shell and dialogs
├── static/
│   ├── styles.css           Custom responsive dashboard
│   └── app.js               API calls, forms, charts and validation preview
└── tests/
    ├── test_app.py          Original backend tests
    └── test_pro.py          Upgrade tests including database migration
```

Money is stored as **integer paise**, not floating-point rupees. SQLite statements use parameters. Tables include `transactions`, `budgets`, `goals`, `recurring`, `recurring_history` and `category_memory`. The runtime database is `instance/budget.db`; it is excluded from Git and the source archive.

## Automated tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The suite uses temporary databases. It covers transaction CRUD, validation, budget and goal logic, currency precision, data persistence, CSV export, safe demo seeding, adaptive category learning, recurring month-end scheduling and idempotency, CSV import validation and rollback, backup integrity, comparison, forecasting/gaps and v1 database migration.

## Backup & restore

Download from **Import & backup → Download SQLite backup**. Backups contain all personal finance data, so store them privately. To restore: stop the server, back up the current database, copy a compatible backup into `instance/budget.db`, and restart. Never overwrite a database while the app is running. The export CSV is not a complete database backup.

## Upload to your GitHub repository

Because the existing repository already contains a README, clone it into a separate folder, copy the new source files into that clone, keep its hidden `.git` directory and do not copy `.venv`, `instance`, `__pycache__` or private backups. Run the tests, then:

```bash
git add .
git status
git commit -m "Upgrade Budgetly with forecasting, recurring schedules and data tools"
git push
```

Existing GitHub repository: https://github.com/tejaswitha2611/Personal-Budget-Calculator

## Scope and limitations

This is a **single-user, localhost application**. There is no login system, bank integration, real payment activity or publicly hosted production deployment. Do not expose Flask's development server or the local financial database to the Internet. A production multi-user version would require authentication, authorization, CSRF protections, hardened hosting, and security review.

Schedules are user-posted in the app; there is no background daemon. The demo data is fictional. Category memory only learns exact normalized descriptions and type, not semantic similarity. Forecasts require sufficient complete records and are not guarantees. Budget and savings data are informational, not financial advice.

## Resume description (after you understand and demonstrate the app)

**Budgetly Pro – Personal Finance Analytics Web App**  
Developed a full-stack Flask/SQLite personal finance dashboard with transaction management, adaptive rule-based categorization, recurring transaction scheduling, category-budget alerts, savings goals and month-over-month analytics. Implemented chronological forecast evaluation using a persistence baseline, moving averages and ordinary least squares regression; evaluated models with MAE. Added validated CSV import, duplicate detection, database backups and automated regression tests.
