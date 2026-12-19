# Update the existing Vercel deployment

This version preserves the original project and adds a clear-to-zero reset.
First-time visitors get fictional samples. Both Reset demo buttons now clear
all demo records after confirmation. The empty state is saved in the current
tab instead of being automatically reseeded. Add new fictional transactions
or click Load demo data to re-create the examples. With no history, forecasting
correctly reports that there is insufficient data.

To update your existing GitHub project, extract the archive and replace these
three files at their existing paths inside the Budgetly-Vercel directory:

- public_demo.py
- public/static/app.js
- templates/index.html

The test and documentation files are also updated in this archive. You may
upload the entire updated Budgetly-Vercel directory from the repository root,
keeping the directory name unchanged. Do not upload the ZIP, .venv, personal
databases, or secrets.

Commit the files to the production branch (normally main); Vercel will normally
build and deploy automatically. If necessary select Redeploy after the new
commit is visible in Vercel. Keep the existing environment variable. The
production domain need not change.

Open the live site, refresh, click Reset demo and confirm. Verify that the
income, expenses, balance and transaction counts are zero. Refresh again to
check the empty state persists, then add a fictional transaction.

This is still only a public demonstration: do not enter real financial
details, because there is no user login or permanent cloud database.
