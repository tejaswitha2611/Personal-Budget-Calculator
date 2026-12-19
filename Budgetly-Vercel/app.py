"""Personal Budget Calculator: Flask routes and SQLite data layer."""
import calendar
import csv
import io
import os
import re
import sqlite3
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from flask import Flask, Response, g, jsonify, render_template, request, send_file
from analytics import forecast as advanced_forecast
import tempfile

CATEGORIES = {
    "expense": ["Food & groceries", "Housing", "Transport", "Bills & utilities",
                "Shopping", "Health", "Education", "Entertainment", "Other"],
    "income": ["Salary", "Freelance", "Interest", "Other income"],
}
RULES = [
    ("Food & groceries", r"\b(food|grocery|groceries|restaurant|swiggy|zomato|lunch|dinner|coffee|milk|supermarket|vegetables)\b"),
    ("Housing", r"\b(rent|mortgage|hostel|accommodation|pg|house rent)\b"),
    ("Transport", r"\b(bus|train|metro|fuel|petrol|diesel|uber|ola|auto|cab|parking|toll)\b"),
    ("Bills & utilities", r"\b(electricity|water|wifi|internet|recharge|phone|gas|utility|bill)\b"),
    ("Health", r"\b(medicine|hospital|doctor|pharmacy|medical|clinic|dentist)\b"),
    ("Education", r"\b(college|school|course|tuition|books|exam|udemy|coursera|fees)\b"),
    ("Entertainment", r"\b(movie|cinema|netflix|spotify|concert|game|ott|theatre)\b"),
    ("Shopping", r"\b(amazon|flipkart|clothes|shirt|shoes|shopping|myntra|dress)\b"),
]
SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('income','expense')),
 amount INTEGER NOT NULL CHECK(amount > 0), category TEXT NOT NULL, day TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS tx_day ON transactions(day);
CREATE TABLE IF NOT EXISTS budgets (
 month TEXT NOT NULL, category TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount > 0),
 PRIMARY KEY(month, category)
);
CREATE TABLE IF NOT EXISTS recurring (
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('income','expense')),
 amount INTEGER NOT NULL CHECK(amount > 0), category TEXT NOT NULL,
 frequency TEXT NOT NULL CHECK(frequency IN ('weekly','monthly')), next_day TEXT NOT NULL,
 anchor_day INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))
);
CREATE TABLE IF NOT EXISTS recurring_history (
 rule_id INTEGER NOT NULL, due_day TEXT NOT NULL, transaction_id INTEGER NOT NULL,
 PRIMARY KEY(rule_id,due_day)
);
CREATE TABLE IF NOT EXISTS category_memory (
 title_key TEXT NOT NULL, kind TEXT NOT NULL, category TEXT NOT NULL, PRIMARY KEY(title_key,kind)
);
CREATE TABLE IF NOT EXISTS goals (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, target INTEGER NOT NULL CHECK(target > 0),
 saved INTEGER NOT NULL CHECK(saved>=0), deadline TEXT
);
"""


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True, static_folder="public/static", static_url_path="/static")
    app.config.from_mapping(DATABASE=os.environ.get("BUDGET_DATABASE", str(Path(app.instance_path) / "budget.db")), MAX_CONTENT_LENGTH=2*1024*1024)
    if test_config:
        app.config.update(test_config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    with app.app_context():
        db().executescript(SCHEMA)
        db().commit()

    def payload():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError("Please provide a valid JSON object.")
        return data

    def clean_text(value, label, maxlen=100):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > maxlen:
            raise ValueError(f"{label} must contain 1–{maxlen} characters.")
        return value.strip()

    def money(value, label="Amount", allow_zero=False):
        try:
            n = Decimal(str(value))
            if not n.is_finite() or n < 0 or (not allow_zero and n == 0) or n > Decimal("1000000000"):
                raise ValueError
            if n != n.quantize(Decimal("0.01")):
                raise ValueError
            return int(n * 100)
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError(f"{label} must be a {'non-negative' if allow_zero else 'positive'} INR amount with at most two decimal places (max ₹1 billion).")

    def valid_day(value):
        try:
            if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError
            parsed = date.fromisoformat(value)
            if not 1901 <= parsed.year <= 9998:
                raise ValueError
            return parsed.isoformat()
        except (ValueError, TypeError):
            raise ValueError("Enter a valid date (YYYY-MM-DD).")

    def valid_month(value):
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}", value):
            raise ValueError("Choose a valid month (YYYY-MM).")
        y, m = map(int, value.split("-"))
        if not 1901 <= y <= 9998 or not 1 <= m <= 12:
            raise ValueError("Choose a valid month between 1901 and 9998.")
        return value

    def shift_month(month, delta):
        y, m = map(int, month.split("-"))
        n = y * 12 + m - 1 + delta
        return f"{n // 12:04d}-{n % 12 + 1:02d}"

    def month_bounds(month):
        y, m = map(int, month.split("-"))
        return f"{month}-01", f"{month}-{calendar.monthrange(y, m)[1]:02d}"

    def title_key(title):
        return " ".join(title.casefold().split())

    def remember_category(data, fields):
        title, kind, _, category, _ = fields
        if data.get("category") not in (None, "", "Auto"):
            db().execute("INSERT INTO category_memory(title_key,kind,category) VALUES(?,?,?) ON CONFLICT(title_key,kind) DO UPDATE SET category=excluded.category",
                         (title_key(title),kind,category))

    def expense_category(title, kind):
        learned = db().execute("SELECT category FROM category_memory WHERE title_key=? AND kind=?", (title_key(title),kind)).fetchone()
        if learned and learned[0] in CATEGORIES[kind]:
            return learned[0]
        if kind == "income":
            if re.search(r"\b(salary|stipend|payroll|wages)\b", title, re.I): return "Salary"
            if re.search(r"\b(freelance|client|contract)\b", title, re.I): return "Freelance"
            if re.search(r"\b(interest)\b", title, re.I): return "Interest"
            return "Other income"
        for category, pattern in RULES:
            if re.search(pattern, title, re.I):
                return category
        return "Other"

    def read_transactions(start, end):
        return [dict(row) for row in db().execute("SELECT * FROM transactions WHERE day BETWEEN ? AND ? ORDER BY day DESC, id DESC", (start, end))]

    def totals(rows):
        income = sum(x["amount"] for x in rows if x["kind"] == "income")
        expenses = sum(x["amount"] for x in rows if x["kind"] == "expense")
        return {"income": income, "expenses": expenses, "balance": income - expenses}

    def transaction_fields(data):
        title = clean_text(data.get("title"), "Description")
        kind = data.get("kind")
        if not isinstance(kind, str) or kind not in CATEGORIES:
            raise ValueError("Choose income or expense.")
        category = data.get("category") or "Auto"
        if category == "Auto":
            category = expense_category(title, kind)
        if category not in CATEGORIES[kind]:
            raise ValueError("Choose a valid category.")
        return title, kind, money(data.get("amount")), category, valid_day(data.get("day"))

    @app.errorhandler(ValueError)
    def bad_input(error):
        return jsonify(error=str(error)), 400

    @app.after_request
    def secure_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def home():
        return render_template("index.html", categories=CATEGORIES)

    @app.get("/api/dashboard")
    def dashboard():
        month = valid_month(request.args.get("month", date.today().strftime("%Y-%m")))
        start, end = month_bounds(month)
        rows = read_transactions(start, end)
        summary = totals(rows)
        by_category = {c: 0 for c in CATEGORIES["expense"]}
        by_day = {}
        for row in rows:
            if row["kind"] == "expense":
                by_category[row["category"]] += row["amount"]
            day_bucket = by_day.setdefault(row["day"], {"income": 0, "expenses": 0})
            day_bucket["income" if row["kind"] == "income" else "expenses"] += row["amount"]
        plans = dict(db().execute("SELECT category,amount FROM budgets WHERE month=?", (month,)).fetchall())
        budgets = [{"category": c, "limit": plans[c], "spent": by_category[c]} for c in CATEGORIES["expense"] if c in plans]
        trend = []
        for offset in range(-5, 1):
            label = shift_month(month, offset)
            history = read_transactions(*month_bounds(label))
            trend.append({"month": label, **totals(history), "count": len(history)})
        # Simple, transparent baseline: mean spending of up to 3 prior completed
        # months with recorded transactions; never treat unrecorded months as zero.
        cutoff = min(month, date.today().strftime("%Y-%m"))
        prior = []
        for offset in range(-3, 0):
            label = shift_month(cutoff, offset)
            mrows = read_transactions(*month_bounds(label))
            if mrows:
                prior.append({"month": label, "expenses": totals(mrows)["expenses"]})
        forecast = {"estimate": round(sum(x["expenses"] for x in prior) / len(prior)) if len(prior) >= 2 else None,
                    "months": prior, "target": month if month >= date.today().strftime("%Y-%m") else cutoff}
        previous_label=shift_month(month,-1)
        previous_rows=read_transactions(*month_bounds(previous_label))
        previous=totals(previous_rows)
        previous_categories={c:0 for c in CATEGORIES["expense"]}
        for r in previous_rows:
            if r["kind"]=="expense": previous_categories[r["category"]]+=r["amount"]
        comparison={"month":previous_label, "summary":previous,"count":len(previous_rows),
                    "category_changes":[{"category":c,"current":by_category[c],"previous":previous_categories[c],
                                         "change":by_category[c]-previous_categories[c]} for c in CATEGORIES["expense"]]}
        # Use only a contiguous sequence immediately before the target or current month.
        # Stop on gaps instead of pretending that unrecorded months are zero.
        continuous=[]
        for offset in range(-1,-13,-1):
            label=shift_month(cutoff,offset)
            mrows=read_transactions(*month_bounds(label))
            if not mrows: break
            continuous.insert(0,{"month":label,"expenses":totals(mrows)["expenses"]})
        y,m=map(int,month.split("-")); cy,cm=map(int,cutoff.split("-"))
        advanced=advanced_forecast(continuous,month,(y-cy)*12+m-cm+1)
        recurring=[dict(r) for r in db().execute("SELECT * FROM recurring ORDER BY active DESC,next_day,id")]
        return jsonify(month=month, summary=summary, transactions=rows, comparison=comparison,
                       advanced_forecast=advanced, recurring=recurring,
                       learned_categories=db().execute("SELECT COUNT(*) FROM category_memory").fetchone()[0],
                       categories=by_category, budgets=budgets, daily=by_day, trend=trend,
                       goals=[dict(r) for r in db().execute("SELECT * FROM goals ORDER BY id DESC")],
                       forecast=forecast,
                       empty=(db().execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0),
                       can_seed=not any(db().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("transactions", "goals", "budgets", "recurring")))

    @app.post("/api/transactions")
    def add_transaction():
        data = payload()
        fields = transaction_fields(data)
        cur = db().execute("INSERT INTO transactions(title,kind,amount,category,day) VALUES (?,?,?,?,?)", fields)
        remember_category(data, fields)
        db().commit()
        return jsonify(id=cur.lastrowid), 201

    @app.put("/api/transactions/<int:ident>")
    def edit_transaction(ident):
        data = payload()
        fields = transaction_fields(data)
        cur = db().execute("UPDATE transactions SET title=?,kind=?,amount=?,category=?,day=? WHERE id=?", (*fields, ident))
        if cur.rowcount: remember_category(data, fields)
        db().commit()
        if not cur.rowcount: return jsonify(error="Transaction not found."), 404
        return jsonify(ok=True)

    @app.delete("/api/transactions/<int:ident>")
    def delete_transaction(ident):
        cur = db().execute("DELETE FROM transactions WHERE id=?", (ident,))
        db().commit()
        if not cur.rowcount: return jsonify(error="Transaction not found."), 404
        return jsonify(ok=True)

    @app.post("/api/budgets")
    def set_budget():
        data = payload()
        month = valid_month(data.get("month"))
        category = data.get("category")
        if category not in CATEGORIES["expense"]:
            raise ValueError("Choose an expense category.")
        amount = money(data.get("amount"), "Budget limit")
        db().execute("INSERT INTO budgets(month,category,amount) VALUES(?,?,?) ON CONFLICT(month, category) DO UPDATE SET amount=excluded.amount", (month, category, amount))
        db().commit()
        return jsonify(ok=True)

    @app.delete("/api/budgets")
    def delete_budget():
        month = valid_month(request.args.get("month"))
        category = request.args.get("category")
        db().execute("DELETE FROM budgets WHERE month=? AND category=?", (month, category))
        db().commit()
        return jsonify(ok=True)

    def goal_fields(data):
        name = clean_text(data.get("name"), "Goal name")
        target = money(data.get("target"), "Target")
        saved = money(data.get("saved", 0), "Saved amount", True)
        deadline = valid_day(data["deadline"]) if data.get("deadline") else None
        return name, target, saved, deadline

    @app.post("/api/goals")
    def add_goal():
        cur = db().execute("INSERT INTO goals(name,target,saved,deadline) VALUES(?,?,?,?)", goal_fields(payload()))
        db().commit()
        return jsonify(id=cur.lastrowid), 201

    @app.put("/api/goals/<int:ident>")
    def edit_goal(ident):
        cur = db().execute("UPDATE goals SET name=?,target=?,saved=?,deadline=? WHERE id=?", (*goal_fields(payload()), ident))
        db().commit()
        if not cur.rowcount: return jsonify(error="Goal not found."), 404
        return jsonify(ok=True)

    @app.delete("/api/goals/<int:ident>")
    def delete_goal(ident):
        cur = db().execute("DELETE FROM goals WHERE id=?", (ident,))
        db().commit()
        if not cur.rowcount: return jsonify(error="Goal not found."), 404
        return jsonify(ok=True)

    @app.get("/api/export")
    def export_csv():
        month = valid_month(request.args.get("month", date.today().strftime("%Y-%m")))
        rows = read_transactions(*month_bounds(month))
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["Date", "Description", "Type", "Category", "Amount (INR)"])
        for row in rows:
            # Prevent spreadsheet formula interpretation for user-entered text.
            title = row["title"]
            if title.startswith(("=", "+", "-", "@", "\t", "\r")):
                title = "'" + title
            writer.writerow([row["day"], title, row["kind"], row["category"], f'{Decimal(row["amount"])/100:.2f}'])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f'attachment; filename="budget-{month}.csv"'})

    @app.post("/api/demo")
    def demo():
        # Only seed an empty database, never overwrite real entries.
        if any(db().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("transactions","goals","budgets","recurring")):
            return jsonify(error="Sample data can only be added to an entirely empty database."), 409
        today = date.today()
        current = today.strftime("%Y-%m")
        samples = [
            ("Monthly salary", "income", 4250000, "Salary", 1),
            ("Freelance design", "income", 600000, "Freelance", 12),
            ("Apartment rent", "expense", 1000000, "Housing", 2),
            ("Weekly groceries", "expense", 245000, "Food & groceries", 4),
            ("Electricity bill", "expense", 115000, "Bills & utilities", 6),
            ("Bus pass", "expense", 120000, "Transport", 8),
            ("Restaurant dinner", "expense", 98000, "Food & groceries", 11),
            ("Online course", "expense", 180000, "Education", 14),
            ("Movie tickets", "expense", 65000, "Entertainment", 16),
            ("Shopping", "expense", 235000, "Shopping", 18),
            ("Pharmacy", "expense", 82000, "Health", 20),
            ("Groceries", "expense", 170000, "Food & groceries", 23),
        ]
        for offset in range(-12, 1):
            m = shift_month(current, offset)
            limit = today.day if offset == 0 else int(month_bounds(m)[1][-2:])
            for i, (title, kind, amount, category, d) in enumerate(samples):
                if offset == 0 and d > limit: continue
                factor = 100 if offset == 0 else 81 + ((offset * 7 + i * 3) % 31)
                db().execute("INSERT INTO transactions(title,kind,amount,category,day) VALUES(?,?,?,?,?)",
                             (title, kind, round(amount * factor / 100), category, f"{m}-{min(d,limit):02d}"))
        for c, amount in [("Food & groceries", 650000), ("Transport", 250000), ("Shopping", 300000), ("Housing", 1200000)]:
            db().execute("INSERT INTO budgets VALUES (?,?,?)", (current, c, amount))
        db().executemany("INSERT INTO goals(name,target,saved,deadline) VALUES (?,?,?,?)",
                         [("Emergency fund", 10000000, 3200000, None), ("New laptop", 6500000, 2500000, None)])
        db().executemany("INSERT INTO recurring(title,kind,amount,category,frequency,next_day,anchor_day,active) VALUES (?,?,?,?,?,?,?,?)", [
            ("Internet subscription", "expense", 79900, "Bills & utilities", "monthly", today.isoformat(),today.day,1),
            ("Next month salary", "income", 4250000, "Salary", "monthly", shift_month(current,1)+"-01",1,1),
        ])
        db().commit()
        return jsonify(ok=True)

    def recurring_fields(data):
        copy = dict(data)
        copy["day"] = data.get("next_day")
        title,kind,amount,category,day = transaction_fields(copy)
        frequency = data.get("frequency")
        if frequency not in ("weekly","monthly"):
            raise ValueError("Choose weekly or monthly recurrence.")
        active=data.get("active",True)
        if type(active) is not bool:
            raise ValueError("Active must be true or false.")
        return title,kind,amount,category,frequency,day,date.fromisoformat(day).day,int(active)

    @app.post("/api/recurring")
    def create_recurring():
        fields=recurring_fields(payload())
        cur=db().execute("INSERT INTO recurring(title,kind,amount,category,frequency,next_day,anchor_day,active) VALUES(?,?,?,?,?,?,?,?)",fields)
        db().commit()
        return jsonify(id=cur.lastrowid),201

    @app.put("/api/recurring/<int:ident>")
    def update_recurring(ident):
        fields=list(recurring_fields(payload()))
        old=db().execute("SELECT * FROM recurring WHERE id=?",(ident,)).fetchone()
        if not old: return jsonify(error="Recurring rule not found."),404
        if old["next_day"]==fields[5] and old["frequency"]==fields[4]:
            fields[6]=old["anchor_day"]
        db().execute("UPDATE recurring SET title=?,kind=?,amount=?,category=?,frequency=?,next_day=?,anchor_day=?,active=? WHERE id=?",(*fields,ident))
        db().commit()
        return jsonify(ok=True)

    @app.delete("/api/recurring/<int:ident>")
    def delete_recurring(ident):
        cur=db().execute("DELETE FROM recurring WHERE id=?",(ident,))
        db().commit()
        return (jsonify(ok=True) if cur.rowcount else (jsonify(error="Recurring rule not found."),404))

    @app.post("/api/recurring/post")
    def post_recurring():
        data=payload()
        through=date.fromisoformat(valid_day(data.get("through",date.today().isoformat())))
        if through>date.today(): raise ValueError("Only occurrences due through today can be posted.")
        conn=db(); conn.execute("BEGIN IMMEDIATE")
        count=0; skipped=0
        try:
            rules=conn.execute("SELECT * FROM recurring WHERE active=1 AND next_day<=?",(through.isoformat(),)).fetchall()
            for r in rules:
                due=date.fromisoformat(r["next_day"]); iterations=0
                while due<=through:
                    iterations+=1
                    if iterations>500 or count>2000:
                        raise ValueError("Too many overdue occurrences. Update the start date and try again.")
                    day=due.isoformat()
                    existing=conn.execute("SELECT 1 FROM recurring_history WHERE rule_id=? AND due_day=?",(r["id"],day)).fetchone()
                    if not existing:
                        cur=conn.execute("INSERT INTO transactions(title,kind,amount,category,day) VALUES(?,?,?,?,?)",(r["title"],r["kind"],r["amount"],r["category"],day))
                        conn.execute("INSERT INTO recurring_history VALUES(?,?,?)",(r["id"],day,cur.lastrowid));count+=1
                    else: skipped+=1
                    if r["frequency"]=="weekly": due+=timedelta(days=7)
                    else:
                        m=shift_month(due.strftime("%Y-%m"),1); y,mo=map(int,m.split("-"))
                        due=date(y,mo,min(r["anchor_day"],calendar.monthrange(y,mo)[1]))
                conn.execute("UPDATE recurring SET next_day=? WHERE id=?",(due.isoformat(),r["id"]))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return jsonify(posted=count,skipped=skipped)

    def parse_import(content):
        if not isinstance(content,str) or len(content.encode("utf-8"))>1024*1024:
            raise ValueError("Upload a CSV file up to 1 MB.")
        reader=csv.DictReader(io.StringIO(content.lstrip("\ufeff")),strict=True)
        if not reader.fieldnames or set(reader.fieldnames)!={"Date","Description","Type","Category","Amount (INR)"} or len(reader.fieldnames)!=5:
            raise ValueError("CSV must have Date, Description, Type, Category, Amount (INR) columns. Use the sample template.")
        existing=set(tuple(r) for r in db().execute("SELECT title,kind,amount,category,day FROM transactions"))
        incoming=set(); accepted=[]; errors=[]; duplicate=0
        try:
            for num,row in enumerate(reader,start=2):
                if num>5001: raise ValueError("Maximum 5,000 CSV data rows.")
                try:
                    if None in row or any(v is None for v in row.values()): raise ValueError("Wrong number of columns.")
                    fields=transaction_fields({"title":row["Description"],"kind":row["Type"].strip().lower(),"amount":row["Amount (INR)"],"category":row["Category"].strip() or "Auto","day":row["Date"].strip()})
                    if fields in existing or fields in incoming: duplicate+=1;continue
                    incoming.add(fields);accepted.append(fields)
                except (ValueError,TypeError) as e:
                    errors.append({"row":num,"error":str(e)})
        except csv.Error as e: raise ValueError("Invalid CSV: "+str(e))
        return accepted,duplicate,errors

    @app.post("/api/import/preview")
    def preview_import():
        items,duplicates,errors=parse_import(payload().get("csv"))
        return jsonify(valid=len(items),duplicates=duplicates,errors=errors[:20],error_count=len(errors),
                       sample=[dict(zip(("title","kind","amount","category","day"),t)) for t in items[:5]])

    @app.post("/api/import")
    def import_csv():
        conn=db();conn.execute("BEGIN IMMEDIATE")
        try:
            items,duplicates,errors=parse_import(payload().get("csv"))
            if errors:
                raise ValueError("CSV has invalid rows. Fix the errors shown in preview before importing.")
            conn.executemany("INSERT INTO transactions(title,kind,amount,category,day) VALUES(?,?,?,?,?)",items)
            conn.commit()
        except Exception:
            conn.rollback();raise
        return jsonify(imported=len(items),duplicates=duplicates)

    @app.get("/api/import/template")
    def csv_template():
        return Response("Date,Description,Type,Category,Amount (INR)\r\n"+date.today().isoformat()+",Sample groceries,expense,Auto,500.00\r\n",mimetype="text/csv",
                        headers={"Content-Disposition":'attachment; filename="budgetly-import-template.csv"'})

    @app.get("/api/backup")
    def backup():
        # SQLite's online backup provides a consistent snapshot even during concurrent reads/writes.
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/"budget.db"
            dest=sqlite3.connect(target)
            try:
                db().backup(dest)
            finally:
                dest.close()
            data=target.read_bytes()
        return send_file(io.BytesIO(data),mimetype="application/vnd.sqlite3",as_attachment=True,
                         download_name="budgetly-backup-"+date.today().isoformat()+".db")

    return app


from public_demo import create_public_demo

# Vercel imports this entrypoint; it never opens the private, local database.
app = create_public_demo(create_app, CATEGORIES)

if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
