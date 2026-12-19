# Deploy Budgetly Pro on Vercel

This folder is a separate, deployment-ready edition of Budgetly Pro.
Do not delete your existing local project or replace its private database.
The public demo contains fictional sample data only; it is not a real
financial-account service and does not connect to Gmail or SMS.

## 1. Extract and open in Visual Studio Code (Windows)

Extract Budgetly-Vercel.zip. Open the inner Budgetly-Vercel folder in VS Code.
Check that app.py, public_demo.py, requirements.txt, vercel.json, templates/
and public/ are at the folder's top level.

Optional: run the public demo on your laptop before deploying.

Open Terminal → New Terminal (PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:BUDGETLY_DEMO_SECRET = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
.\.venv\Scripts\python.exe -m flask --app app run
```

Open http://127.0.0.1:5000. It should show an interactive fictional
dashboard, including historical data and expense forecasts. Ctrl+C stops it.
If you want the original private local application, use
`.\.venv\Scripts\python.exe app.py` instead.

## 2. Upload source code to GitHub

Recommended: create a new repository named Budgetly-Pro-Vercel, so your
existing repository and old project are preserved.

For the GitHub website option: create a new repository at
https://github.com/new, initialize with README if desired, then use
Add file → Upload files. Upload the contents of the inner Budgetly-Vercel
folder, preserving the directory structure. Do not upload the ZIP itself.
Confirm app.py appears at the repository root, not inside another folder.
Do not upload .venv, instance, any .db file, environment variables or secret.

If Git is installed, alternatively create an empty repo (no README)
and run the following commands one at a time from the project folder.
Replace YOUR_USERNAME with your actual GitHub username:
```powershell
git init
git add .
git commit -m "Prepare Budgetly Pro Vercel portfolio demo"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/Budgetly-Pro-Vercel.git
git push -u origin main
```

## 3. Generate a private signing key

In VS Code PowerShell:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```
Copy the random output privately. Never put it in GitHub or show it in a
screenshot. Do not change this value between deployments unless you intend
for open demo sessions to lose their previous signed state.

## 4. Deploy

Open https://vercel.com/new and sign in with GitHub.
Import Budgetly-Pro-Vercel. Choose a project name.
Use the Flask framework preset, automatic build settings, and the root
directory containing app.py. No Gunicorn or custom start command is needed.

Under Environment Variables, add:
- Name: BUDGETLY_DEMO_SECRET
- Value: the random output from step 3

Use the Production environment, and Preview too if you want previews
to work. Click Deploy. Visit the link Vercel creates after a successful
deployment. It will normally be a *.vercel.app URL. A project name does
not guarantee the exact URL, because names may be taken.

If you add the environment variable after the first deployment, redeploy
so the updated variable takes effect.

## 5. Verify the public link

- Open the production URL from the project's Domains/Deployment page.
- Open that URL in an incognito window or on a different device, without
  being signed into Vercel. If Vercel prompts for authentication, review
  project Deployment Protection and use a publicly accessible production URL.
- Confirm the sample dashboard loads with charts.
- Add a fictional transaction, refresh, and confirm it remains in that tab.
- Open a fresh browser session and confirm it does not share the edit.
- Open Analytics and try the forecast, recurring entries, and CSV export.
- Use Reset demo, confirm the warning, and verify income, expenses, net balance, budgets, goals and recurring records are cleared. Refresh to confirm the demo remains empty. Use Load demo data if you want the fictional samples again.

Share the actual production URL in the resume (Live Demo link).
Your laptop does not need to stay running.

## Troubleshooting and limits

- Missing key error: add BUDGETLY_DEMO_SECRET with at least 32 characters,
  then redeploy. Generate a random key rather than typing a word.
- Build errors: verify the Flask preset, project root, requirements.txt,
  app.py and build logs.
- If the frontend fails to load: confirm public/static/app.js and
  public/static/styles.css were committed, and templates/index.html exists.
- Session invalid: click Reset demo (key changed or previous state was
  corrupted).
- Database state is session-local and signed but not encrypted. Use fictional
  data only; no login, permanent shared storage or production data protection
  is provided. Individual demo data survives a server cold start because the
  browser sends the signed snapshot with each request. A closed tab, cleared
  storage, or rotated signing key can reset it.
- The 512 KiB snapshot limit prevents large demo sessions. Delete fictional
  entries or reset if you reach it. Real personal finance deployment would
  require authentication, authorization and durable storage.
- The original local app still uses SQLite in instance/budget.db.

Official Flask deployment instructions:
https://vercel.com/docs/frameworks/backend/flask
