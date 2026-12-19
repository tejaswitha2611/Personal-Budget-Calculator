import csv
import io
import tempfile
import unittest
from pathlib import Path
from datetime import date
from app import create_app


class BudgetAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "test.db")})
        self.client = self.app.test_client()
        self.month = "2025-06"

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, title="Weekly groceries", kind="expense", amount="12.10", day="2025-06-12", category="Auto"):
        return self.client.post("/api/transactions", json=dict(title=title, kind=kind, amount=amount, day=day, category=category))

    def dashboard(self, month=None):
        return self.client.get("/api/dashboard?month=" + (month or self.month)).get_json()

    def test_home_and_empty(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        data = self.dashboard()
        self.assertTrue(data["empty"])
        self.assertEqual(data["summary"]["balance"], 0)
        self.assertIsNone(data["forecast"]["estimate"])

    def test_auto_categories_precise_money_and_month_scope(self):
        self.assertEqual(self.add().status_code, 201)
        self.add("Salary", "income", "100.20")
        self.add("Electricity bill", amount="0.10")
        self.add("Outside this month", amount="99", day="2025-07-01")
        d = self.dashboard()
        self.assertEqual(d["summary"], {"income":10020,"expenses":1220,"balance":8800})
        self.assertEqual(d["categories"]["Food & groceries"],1210)
        self.assertEqual(d["categories"]["Bills & utilities"],10)
        self.assertEqual(len(d["transactions"]),3)

    def test_edit_delete(self):
        ident = self.add().get_json()["id"]
        update = self.client.put(f"/api/transactions/{ident}",json=dict(title="Bus",kind="expense",amount="25",day="2025-06-02",category="Auto"))
        self.assertEqual(update.status_code,200)
        self.assertEqual(self.dashboard()["categories"]["Transport"],2500)
        self.assertEqual(self.client.delete(f"/api/transactions/{ident}").status_code,200)
        self.assertEqual(self.dashboard()["transactions"],[])
        self.assertEqual(self.client.delete(f"/api/transactions/{ident}").status_code,404)

    def test_invalid_transactions(self):
        for amount in ("-1","0","NaN","Infinity","1.005","nonsense"):
            self.assertEqual(self.add(amount=amount).status_code,400)
        self.assertEqual(self.add(day="2025-02-30").status_code,400)
        self.assertEqual(self.add(category="Salary").status_code,400)
        self.assertEqual(self.add(kind="unknown").status_code,400)
        self.assertEqual(self.client.get("/api/dashboard?month=oops").status_code,400)
        self.assertEqual(self.add(title="").status_code,400)

    def test_budgets(self):
        self.add(amount="60")
        body={"month":self.month,"category":"Food & groceries","amount":"100"}
        self.assertEqual(self.client.post("/api/budgets",json=body).status_code,200)
        self.assertEqual(self.dashboard()["budgets"][0],{"category":"Food & groceries","limit":10000,"spent":6000})
        body["amount"]="55"
        self.client.post("/api/budgets",json=body)
        self.assertEqual(self.dashboard()["budgets"][0]["limit"],5500)
        self.assertEqual(self.dashboard("2025-07")["budgets"],[])
        self.client.delete("/api/budgets?month=2025-06&category=Food%20%26%20groceries")
        self.assertEqual(self.dashboard()["budgets"],[])
        self.assertEqual(len(self.dashboard()["transactions"]),1)

    def test_goals(self):
        goal={"name":"Laptop","target":"60000","saved":"10000","deadline":"2025-12-01"}
        ident=self.client.post("/api/goals",json=goal).get_json()["id"]
        goal["saved"]="12000"
        self.assertEqual(self.client.put(f"/api/goals/{ident}",json=goal).status_code,200)
        self.assertEqual(self.dashboard()["goals"][0]["saved"],1200000)
        self.assertEqual(self.dashboard()["summary"]["income"],0)
        self.assertEqual(self.client.delete(f"/api/goals/{ident}").status_code,200)
        self.assertEqual(self.dashboard()["goals"],[])

    def test_forecast_and_no_leakage_from_selected_month(self):
        self.add(amount="100",day="2025-04-01")
        self.add(amount="200",day="2025-05-01")
        self.add(amount="900",day="2025-06-01")
        f=self.dashboard()["forecast"]
        self.assertEqual(f["estimate"],15000)
        self.assertEqual([m["month"] for m in f["months"]],["2025-04","2025-05"])

    def test_csv_and_formula_safety(self):
        self.add(title="=1+2")
        self.add(amount="12345",day="2025-07-01")
        result=self.client.get("/api/export?month=2025-06")
        self.assertEqual(result.status_code,200)
        rows=list(csv.reader(io.StringIO(result.data.decode())))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1][1],"'=1+2")
        self.assertEqual(rows[1][-1],"12.10")

    def test_persistence(self):
        self.add()
        second=create_app({"TESTING":True,"DATABASE":self.app.config["DATABASE"]})
        d=second.test_client().get("/api/dashboard?month=2025-06").get_json()
        self.assertEqual(d["summary"]["expenses"],1210)

    def test_demo_safe(self):
        self.assertEqual(self.client.post("/api/demo").status_code,200)
        data=self.dashboard(date.today().strftime("%Y-%m"))
        self.assertFalse(data["empty"])
        self.assertGreaterEqual(len(data["transactions"]),1)
        self.assertEqual(len(data["goals"]),2)
        self.assertEqual(self.client.post("/api/demo").status_code,409)


if __name__=="__main__":
    unittest.main()
